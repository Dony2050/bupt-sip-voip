#include "SipInspectorWidget.h"
#include "SipTrace.h"
#include <QApplication>
#include <QDebug>
#include <QFile>
#include <QTemporaryDir>

using namespace bupt;

#define CHECK(expr) do { if (!(expr)) { qCritical() << __LINE__ << #expr; return 1; } } while (0)

static SipPacketRecord packet(const QString& id, int n, bool response) {
    SipPacketRecord item;
    item.outgoing = !response;
    item.protocol = QStringLiteral("UDP");
    item.id = n;
    item.monotonicMs = n * 15;
    item.methodOrStatus = response ? "200 OK" : "INVITE";
    item.rawMessage = (response ? QStringLiteral("SIP/2.0 200 OK") : QStringLiteral("INVITE sip:peer@lab SIP/2.0")) +
        QStringLiteral("\r\nCall-ID: %1\r\nCSeq: 31 INVITE\r\nVia: SIP/2.0/UDP lab;branch=z9hG4bK-%1\r\n"
                       "Authorization: Digest private-field\r\nContent-Type: application/sdp\r\n\r\n"
                       "v=0\r\nm=audio 8888 RTP/AVP 0\r\na=ice-pwd:private-field\r\n").arg(id);
    describeSignal(item);
    return item;
}

int main(int argc, char** argv) {
    QApplication app(argc, argv);
    SipInspectorWidget panel;
    panel.resize(1060, 366);
    panel.show();
    auto* search = panel.findChild<QLineEdit*>("SipFilter");
    auto* focus = panel.findChild<QPushButton*>("SipFocus");
    auto* label = panel.findChild<QLabel*>("TransactionInfo");
    auto* raw = panel.findChild<QPlainTextEdit*>("RawSipText");
    auto* media = panel.findChild<QPlainTextEdit*>("MediaDetails");
    auto* table = panel.findChild<QTableWidget*>();
    CHECK(search && focus && label && raw && media && table);
    CHECK(!panel.showMedia(true));
    panel.appendPacket(packet("first", 1, false));
    panel.appendPacket(packet("second", 2, false));
    panel.appendPacket(packet("first", 3, true));
    panel.appendPacket(packet("second", 4, true));
    CHECK(panel.packetCount() == 4 && panel.visibleCount() == 4);
    table->selectRow(2);
    CHECK(label->text().contains("30 ms") && label->text().contains("#1"));
    focus->click();
    CHECK(panel.visibleCount() == 2);
    search->setText("absent");
    CHECK(panel.visibleCount() == 0 && raw->toPlainText().isEmpty() && label->text().isEmpty());
    search->clear();
    CHECK(panel.visibleCount() == 2 && raw->toPlainText().contains("first"));

    QTemporaryDir folder;
    QFile trace(folder.filePath("trace.log"));
    CHECK(panel.writeTrace(trace.fileName()));
    CHECK(trace.open(QIODevice::ReadOnly));
    const QByteArray content = trace.readAll();
    CHECK(content.contains("first") && !content.contains("second") && !content.contains("private-field"));
    CHECK(content.contains("not a PCAP"));
    trace.close();

    QosSnapshot snapshot;
    snapshot.callId = "second";
    snapshot.audio.txPt = 8;
    snapshot.audio.rxPt = 8;
    snapshot.audio.codec = "PCMA/8kHz";
    snapshot.audio.localSsrc = 0x01234567;
    snapshot.audio.hasStats = true;
    snapshot.audio.path = "ICE relay A - relay B";
    CHECK(!snapshot.noIncomingMedia());
    snapshot.audio.expectingRtp = true;
    snapshot.audio.withoutRxMs = 2800;
    CHECK(snapshot.noIncomingMedia());
    snapshot.video.expectingRtp = true;
    CHECK(!snapshot.noIncomingMedia());
    snapshot.video.withoutRxMs = 3100;
    CHECK(snapshot.noIncomingMedia());
    snapshot.audio.withoutRxMs = 0;
    CHECK(!snapshot.noIncomingMedia());
    panel.updateMedia(snapshot, false, 0);
    CHECK(panel.showMedia(true));
    CHECK(media->toPlainText().contains("0x01234567") && media->toPlainText().contains("8/8"));
    CHECK(panel.focusMediaCall());
    CHECK(panel.visibleCount() == 2 && raw->toPlainText().contains("second") && label->text().contains("#2"));
    panel.finishMedia();
    CHECK(panel.showMedia(true));
    panel.resetMedia();
    CHECK(!panel.showMedia(true) && !panel.focusMediaCall());

    // Evict the focused dialog while a filter is still set. Recover to
    // all rows without a stale index, even after theme rebuild and clear.
    for (int n = 5; n <= 1001; ++n) panel.appendPacket(packet("other", n, false));
    CHECK(panel.packetCount() == 901 && panel.visibleCount() == 0);
    CHECK(raw->toPlainText().isEmpty() && label->text().isEmpty());
    panel.setDarkTheme(true);
    focus->click();
    CHECK(panel.visibleCount() == 901 && raw->toPlainText().contains("other"));
    panel.clear();
    CHECK(!focus->isEnabled() && panel.visibleCount() == 0 && !panel.writeTrace(trace.fileName()));
    CHECK(raw->toPlainText().isEmpty());
    return 0;
}
