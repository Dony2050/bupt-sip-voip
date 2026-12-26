#include "SipTrace.h"

#include <QStringList>

namespace bupt {

void describeSignal(SipPacketRecord& packet) {
    auto raw = packet.rawMessage;
    raw.replace(QStringLiteral("\r\n"), QStringLiteral("\n"));
    const auto split = raw.indexOf(QStringLiteral("\n\n"));
    const QString body = split < 0 ? QString() : raw.mid(split + 2);
    auto headers = (split < 0 ? raw : raw.left(split)).split(QLatin1Char('\n'));
    packet.response = !headers.isEmpty() && headers.first().startsWith(QStringLiteral("SIP/2.0 "));
    bool hidden = false;
    bool sdpType = false;
    bool message = !headers.isEmpty() && headers.first().startsWith(QStringLiteral("MESSAGE "));
    static const QRegularExpression branch(QStringLiteral(R"((?:^|;)\s*branch\s*=\s*([^;,\s]+))"),
                                           QRegularExpression::CaseInsensitiveOption);
    static const QStringList protectedNames = {
        "authorization", "proxy-authorization", "authentication-info", "proxy-authentication-info",
        "www-authenticate", "proxy-authenticate"
    };
    for (int i = 1; i < headers.size(); ++i) {
        auto& line = headers[i];
        if (line.startsWith(' ') || line.startsWith('\t')) {
            if (hidden) line = QStringLiteral(" [已隐藏]");
            continue;
        }
        const int colon = line.indexOf(':');
        if (colon < 1) continue;
        const auto name = line.left(colon).trimmed().toLower();
        const auto value = line.mid(colon + 1).trimmed();
        hidden = protectedNames.contains(name);
        if (hidden) {
            line = line.left(colon + 1) + QStringLiteral(" [已隐藏]");
        } else if (name == "call-id" || name == "i") {
            packet.callId = value;
        } else if (name == "cseq") {
            packet.cseq = value.simplified();
            message |= packet.cseq.endsWith(QStringLiteral(" MESSAGE"), Qt::CaseInsensitive);
        } else if ((name == "via" || name == "v") && packet.branch.isEmpty()) {
            packet.branch = branch.match(value.section(',', 0, 0)).captured(1);
        } else if (name == "content-type" || name == "c") {
            sdpType = value.section(';', 0, 0).trimmed().compare(QStringLiteral("application/sdp"), Qt::CaseInsensitive) == 0;
        }
    }
    packet.hasSdp = !message && sdpType && body.trimmed().startsWith(QStringLiteral("v=0\n"));
    QString display = headers.join(QLatin1Char('\n'));
    if (!body.isEmpty()) {
        display += QStringLiteral("\n\n");
        if (message || !packet.hasSdp) {
            display += QStringLiteral("[非 SDP 正文已隐藏]");
        } else {
            auto lines = body.split(QLatin1Char('\n'));
            QStringList media;
            for (auto& line : lines) {
                const auto key = line.trimmed().section(':', 0, 0).toLower();
                if (key == "a=ice-pwd" || key == "a=crypto" || key == "k=" || key.startsWith("k=")) {
                    line = key + QStringLiteral(":[已隐藏]");
                } else if (line.startsWith("m=")) {
                    const auto fields = line.mid(2).simplified().split(' ');
                    if (fields.size() >= 4)
                        media << QStringLiteral("%1 %2").arg(fields[0], fields[1] == "0" ? QStringLiteral("拒绝") : fields[1]);
                } else if (line.startsWith("a=candidate:")) {
                    ++packet.candidateCount;
                }
            }
            packet.mediaSummary = media.join(QStringLiteral(" · "));
            display += lines.join(QLatin1Char('\n'));
        }
    }
    packet.rawMessage = display;
}

QString requestTiming(const QList<SipPacketRecord>& packets, int index) {
    if (index < 0 || index >= packets.size()) return {};
    const auto& response = packets[index];
    if (!response.response || response.callId.isEmpty() || response.cseq.isEmpty() || response.branch.isEmpty()) return {};
    // Match the original request of this transaction, not a different branch
    // at the proxy or a CANCEL with the INVITE sequence number.
    for (int i = 0; i < index; ++i) {
        const auto& r = packets[i];
        if (!r.response && r.outgoing != response.outgoing && r.callId == response.callId &&
            r.cseq == response.cseq && r.branch == response.branch && r.protocol == response.protocol &&
            response.monotonicMs >= r.monotonicMs) {
            return QStringLiteral("关联 #%1 · +%2 ms").arg(r.id).arg(response.monotonicMs - r.monotonicMs);
        }
    }
    return {};
}

}  // namespace bupt
