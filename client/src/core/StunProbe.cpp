#include "StunProbe.h"

#include <QHostInfo>
#include <QNetworkDatagram>
#include <QRandomGenerator>
#include <QTimer>
#include <QtEndian>

namespace bupt {

StunProbe::StunProbe(QObject* parent) : QObject(parent) {
    connect(&socket_, &QUdpSocket::readyRead, this, &StunProbe::receive);
}

void StunProbe::start(const QString& server) {
    server_ = server.trimmed();
    const auto match = QRegularExpression(QStringLiteral(R"(^([a-zA-Z0-9_.-]+)(?::([0-9]{1,5}))?$)")).match(server_);
    const int port = match.captured(2).isEmpty() ? 3478 : match.captured(2).toInt();
    if (!match.hasMatch() || port < 1 || port > 65535) {
        finish(QStringLiteral("请填写 STUN 主机名或 IPv4 地址，可附端口 1–65535"));
        return;
    }
    port_ = static_cast<quint16>(port);
    request_ = QByteArray::fromHex("000100002112a442");
    for (int i = 0; i < 3; ++i) {
        const auto word = QRandomGenerator::system()->generate();
        request_.append(reinterpret_cast<const char*>(&word), sizeof(word));
    }
    QTimer::singleShot(3500, this, [this] { finish(QStringLiteral("超时，未收到匹配的 IPv4 Binding 响应")); });
    QHostInfo::lookupHost(match.captured(1), this, [this](const QHostInfo& info) {
        if (done_) return;
        for (const auto& ip : info.addresses()) {
            if (ip.protocol() == QAbstractSocket::IPv4Protocol) {
                address_ = ip;
                break;
            }
        }
        if (address_.isNull()) {
            finish(QStringLiteral("无法解析 IPv4 地址"));
            return;
        }
        if (!socket_.bind(QHostAddress(QHostAddress::AnyIPv4), 0)) {
            finish(socket_.errorString());
            return;
        }
        const auto send = [this] {
            if (!done_ && socket_.writeDatagram(request_, address_, port_) != request_.size()) {
                finish(socket_.errorString());
            }
        };
        send();
        QTimer::singleShot(500, this, send);
        QTimer::singleShot(1500, this, send);
    });
}

void StunProbe::receive() {
    while (!done_ && socket_.hasPendingDatagrams()) {
        const auto datagram = socket_.receiveDatagram();
        if (datagram.senderAddress() != address_ || datagram.senderPort() != port_) continue;
        const auto data = datagram.data();
        if (data.size() < 20 || data.mid(4, 16) != request_.mid(4)) continue;
        const auto u16 = [&](int i) { return qFromBigEndian<quint16>(data.constData() + i); };
        if (u16(2) != data.size() - 20 || (u16(2) % 4) != 0) continue;
        if (u16(0) == 0x0111) {
            finish(QStringLiteral("服务器返回 Binding Error Response"));
            return;
        }
        if (u16(0) != 0x0101) continue;
        QString mapped;
        bool seenXor = false;
        int i = 20;
        while (i + 4 <= data.size()) {
            const auto type = u16(i);
            const auto size = u16(i + 2);
            i += 4;
            if (i + size > data.size()) {
                i = -1;
                break;
            }
            const bool xored = type == 0x0020;
            if ((xored || (type == 0x0001 && !seenXor)) && size == 8 && data[i + 1] == 1) {
                const quint16 port = u16(i + 2) ^ (xored ? 0x2112 : 0);
                const quint32 ip = qFromBigEndian<quint32>(data.constData() + i + 4) ^ (xored ? 0x2112a442u : 0u);
                if (ip && port) {
                    mapped = QStringLiteral("%1:%2").arg(QHostAddress(ip).toString()).arg(port);
                    seenXor = xored;
                }
            }
            i += (size + 3) & ~3;
        }
        if (i == data.size() && !mapped.isEmpty()) {
            finish(QStringLiteral("UDP 本地端口 %1，%2").arg(socket_.localPort())
                       .arg(seenXor ? QStringLiteral("XOR-MAPPED-ADDRESS") : QStringLiteral("MAPPED-ADDRESS")), mapped);
        }
    }
}

void StunProbe::finish(const QString& detail, const QString& mapped) {
    if (done_) return;
    done_ = true;
    socket_.close();
    NatProbeResult result;
    result.success = !mapped.isEmpty();
    result.mappedAddress = mapped;
    result.natType = result.success ? QStringLiteral("Binding 成功") : QStringLiteral("探测失败");
    result.detail = QStringLiteral("%1 · %2").arg(server_, detail);
    result.recommendation = result.success
        ? QStringLiteral("仅反映本次探测套接字的映射，无法判定 NAT 类型或媒体可达性。通话时请核对 ICE 选定的候选对。")
        : QStringLiteral("请检查服务器地址和 UDP 可达性。单次失败无法判定 NAT 类型。");
    emit finished(result);
    deleteLater();
}

}  // namespace bupt
