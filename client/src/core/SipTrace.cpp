#include "SipTrace.h"

#include <QStringList>

namespace bupt {

QString mediaSummary(const QosSnapshot& stats, bool videoSending, int remoteFrames) {
    QStringList lines;
    auto stream = [&lines](const QString& kind, const RtpStreamSnapshot& s) {
        if (s.path.isEmpty() && !s.hasStats) {
            lines << kind + QStringLiteral("  ·  无活动流");
            return;
        }
        lines << QStringLiteral("%1  ·  %2  ·  %3").arg(kind, s.codec.isEmpty() ? QStringLiteral("待采样") : s.codec, s.direction);
        if (s.iceSelected) lines << s.path.split(QStringLiteral(" · "));
        else lines << s.path;
        if (s.txPt >= 0 && s.rxPt >= 0) {
            lines << QStringLiteral("PT 发/收 %1/%2   本端 SSRC 0x%3")
                .arg(s.txPt).arg(s.rxPt).arg(s.localSsrc, 8, 16, QLatin1Char('0'));
        }
        if (s.hasStats) {
            if (s.expectingRtp && s.withoutRxMs >= 2500)
                lines << QStringLiteral("最近 %1 秒未观察到新收包").arg(s.withoutRxMs / 1000., 0, 'f', 1);
            lines << QStringLiteral("RTP 发 %1  收 %2   丢 %3  乱序 %4  重复 %5")
                .arg(s.txPackets).arg(s.rxPackets).arg(s.rxLost).arg(s.rxReordered).arg(s.rxDuplicate);
        }
    };
    if (stats.noIncomingMedia())
        lines << QStringLiteral("暂未收到 RTP，请核对对端是否静音、停止视频或网络中断。");
    stream(QStringLiteral("音频"), stats.audio);
    lines << QString();
    stream(QStringLiteral("视频"), stats.video);
    lines << QStringLiteral("本机视频%1  ·  本次已解码 %2 帧")
             .arg(videoSending ? QStringLiteral("发送中") : QStringLiteral("未发送")).arg(remoteFrames);
    lines << QString() << QStringLiteral("Call-ID  ") + stats.callId;
    return lines.join(QLatin1Char('\n'));
}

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
