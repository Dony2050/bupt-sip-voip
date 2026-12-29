#include "SipCaptureWidget.h"
#include "SipLesson.h"
#include "SipTrace.h"
#include <QApplication>
#include <QDateTime>
#include <QDebug>
#include <QFile>
#include <QPlainTextEdit>
#include <QPushButton>
#include <QTemporaryDir>
#include <QtEndian>

using namespace bupt;

#define CHECK(expr) do { if (!(expr)) { qCritical() << __LINE__ << #expr; return 1; } } while (0)

static QByteArray message(const QByteArray& line, const QByteArray& method, const QByteArray& more = {}) {
    return line + "\r\nVia: SIP/2.0/UDP lab;branch=z9hG4bK-test\r\n"
        "From: <sip:3001@lab>;tag=a\r\nTo: <sip:3002@lab>\r\n"
        "Call-ID: lab-only\r\nCSeq: 23 " + method + "\r\n" + more;
}

static QByteArray udp(const QByteArray& body) {
    QByteArray b = QByteArray::fromHex("02000000 45000000 10100000 40110000 7f000001 7f000001 13c613c4 00000000");
    qToBigEndian<quint16>(28 + body.size(), b.data()+6);
    qToBigEndian<quint16>(8 + body.size(), b.data()+28);
    return b + body;
}

int main(int argc, char** argv) {
    QApplication app(argc,argv);
    SipEndpoint ep{"127.0.0.1",5062,false,"127.0.0.1",5060,"3001",false};
    CHECK(ep.loopback() && ep.filter().contains("src port 5062"));
    SipEndpoint other{"192.0.2.9",5068,false,{},0,"3004",true};
    CHECK(!other.loopback() && !SipEndpoint{}.ready());
    const auto body = message("INVITE sip:3002@lab SIP/2.0","INVITE",
        "Authorization: Digest PRIVATE\r\nContent-Type: application/sdp\r\n\r\n"
        "v=0\r\nc=IN IP4 127.0.0.1\r\nm=audio 20000 RTP/AVP 0 98\r\na=rtpmap:98 opus/48000/2\r\n"
        "a=ice-pwd:PRIVATE\r\nm=video 0 RTP/AVP 120\r\n");
    auto record = SipCapture::decodeUdp(udp(body), 0, ep);
    CHECK(record.outgoing && record.hasSdp && record.srcAddr == "127.0.0.1:5062");
    auto invite = explainSip(record, {});
    CHECK(invite.title == "发起呼叫" && invite.key.contains("音频端口 20000"));
    CHECK(invite.key.contains("视频停用") && !record.rawMessage.contains("PRIVATE"));
    CHECK(SipCapture::decodeUdp(udp(body), 0, other).methodOrStatus.isEmpty());
    CHECK(SipCapture::decodeUdp(udp(body).chopped(5), 0, ep).methodOrStatus.isEmpty());
    CHECK(SipCapture::decodeUdp(udp("keepalive"), 0, ep).methodOrStatus.isEmpty());
    auto reply = [&](QByteArray code, QByteArray m) {
        auto row = SipCapture::decodeUdp(udp(message("SIP/2.0 " + code, m)), 0, ep);
        row.outgoing = false;
        row.id = 2;
        return row;
    };
    CHECK(explainSip(reply("200 OK","BYE"),{}).title == "挂断已确认");
    CHECK(explainSip(reply("200 OK","REGISTER"),{}).title == "注册请求成功");
    CHECK(explainSip(reply("200 OK","INVITE"),{}).title == "接受通话邀请");
    CHECK(explainSip(reply("401 Unauthorized","REGISTER"),{}).title == "要求身份验证");
    auto ack = SipCapture::decodeUdp(udp(message("ACK sip:3002@lab SIP/2.0","ACK")),0,ep);
    ack.id = 3;
    CHECK(explainSip(ack,{reply("486 Busy Here","INVITE")}).title == "确认未接通");
    auto hold = record;
    hold.rawMessage.replace("To: <sip:3002@lab>","To: <sip:3002@lab>;tag=b");
    CHECK(explainSip(hold,{}).title == "重新协商");

    // Unassigned TEST-NET address triggers the application-only path without
    // requiring privileges, a driver or any network traffic in CI.
    SipCaptureWidget widget;
    widget.setEndpoint(other);
    widget.start();
    CHECK(widget.capture().active() && !widget.capture().onWire());
    record.epochMs = QDateTime::currentMSecsSinceEpoch();
    record.methodOrStatus = "INVITE";
    widget.appendSignal(record);
    CHECK(widget.selectPacket(0) && widget.explanation().contains("发起呼叫"));
    auto* raw = widget.findChild<QPlainTextEdit*>("CaptureRawSip");
    CHECK(raw && raw->toPlainText().startsWith("INVITE sip:") && !raw->toPlainText().contains("PRIVATE"));
    CHECK(widget.explanation().split('\n').size() == 3);
    auto response = reply("200 OK","INVITE");
    response.epochMs = QDateTime::currentMSecsSinceEpoch();
    widget.appendSignal(response);
    CHECK(widget.explanation().contains("3001 邀请 3002") && widget.capture().frameCount()==2);
    CHECK(widget.selectPacket(1) && widget.explanation().contains("接受通话邀请"));
    CHECK(raw->toPlainText().startsWith("SIP/2.0 200 OK"));
    QTemporaryDir tmp;
    const QString path = tmp.filePath("中文 sample.pcapng");
    CHECK(!widget.capture().save(path));
    widget.setEndpoint(ep);
    widget.appendSignal(ack);
    CHECK(!widget.capture().active() && widget.capture().packets().size()==2);
    CHECK(widget.capture().save(path));
    QFile saved(path);
    CHECK(saved.open(QIODevice::ReadOnly));
    auto bytes = saved.readAll();
    CHECK(bytes.startsWith(QByteArray::fromHex("0a0d0d0a")) && bytes.contains("redacted") &&
          bytes.contains("INVITE sip:3002") && !bytes.contains("PRIVATE"));
    int blocks = 0;
    while (!bytes.isEmpty()) {
        CHECK(bytes.size() >= 12);
        const auto length = qFromLittleEndian<quint32>(bytes.constData()+4);
        CHECK(length >= 12 && length <= bytes.size() && length%4==0);
        CHECK(qFromLittleEndian<quint32>(bytes.constData()+length-4)==length);
        if (blocks == 1) CHECK(qFromLittleEndian<quint16>(bytes.constData()+8)==252);
        ++blocks;
        bytes.remove(0,length);
    }
    CHECK(blocks==4);
    if (argc == 2) CHECK(QFile::copy(path, QString::fromLocal8Bit(argv[1])));
    return 0;
}
