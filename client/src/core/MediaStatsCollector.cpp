#include "MediaStatsCollector.h"

#include <QDateTime>

#include <algorithm>
#include <cstring>

namespace bupt {

namespace {

QString pjStrToQString(const pj_str_t& s) {
    if (!s.ptr || s.slen <= 0) {
        return {};
    }
    return QString::fromUtf8(s.ptr, static_cast<int>(s.slen));
}

QString formatSockAddr(const pj_sockaddr& addr) {
    if (!pj_sockaddr_has_addr(&addr)) {
        return QStringLiteral("-");
    }
    char buf[PJ_INET6_ADDRSTRLEN + 16];
    pj_bzero(buf, sizeof(buf));
    pj_sockaddr_print(&addr, buf, sizeof(buf), 3);
    return QString::fromUtf8(buf);
}

QString iceStateName(pj_ice_strans_state state) {
    switch (state) {
        case PJ_ICE_STRANS_STATE_NULL:
            return QStringLiteral("Null");
        case PJ_ICE_STRANS_STATE_INIT:
            return QStringLiteral("Init");
        case PJ_ICE_STRANS_STATE_READY:
            return QStringLiteral("Ready");
        case PJ_ICE_STRANS_STATE_SESS_READY:
            return QStringLiteral("SessionReady");
        case PJ_ICE_STRANS_STATE_NEGO:
            return QStringLiteral("Negotiating");
        case PJ_ICE_STRANS_STATE_RUNNING:
            return QStringLiteral("Connected");
        case PJ_ICE_STRANS_STATE_FAILED:
            return QStringLiteral("Failed");
        default:
            return QStringLiteral("Unknown");
    }
}

QString mediaPath(pjsua_call_id id, unsigned index, bool& connected) {
    pjmedia_transport_info tp;
    pjmedia_transport_info_init(&tp);
    if (pjsua_call_get_med_transport_info(id, index, &tp) != PJ_SUCCESS) return QStringLiteral("待采样");
    for (unsigned k = 0; k < tp.specific_info_cnt; ++k) {
        const auto& entry = tp.spc_info[k];
        if (entry.type != PJMEDIA_TRANSPORT_TYPE_ICE || entry.cbsize < static_cast<int>(sizeof(pjmedia_ice_transport_info))) continue;
        pjmedia_ice_transport_info ice{};
        std::memcpy(&ice, entry.buffer, sizeof(ice));
        if (!ice.active) break;
        if (ice.sess_state != PJ_ICE_STRANS_STATE_RUNNING || !ice.comp_cnt) {
            return QStringLiteral("ICE ") + iceStateName(ice.sess_state);
        }
        const auto& pair = ice.comp[0];  // component 1, RTP
        if (!pj_sockaddr_has_addr(&pair.lcand_addr) || !pj_sockaddr_has_addr(&pair.rcand_addr))
            return QStringLiteral("ICE 等待候选对");
        connected = true;
        return QStringLiteral("ICE %1 · %2 %3 ↔ %4 %5").arg(
            ice.role == PJ_ICE_SESS_ROLE_CONTROLLING ? QStringLiteral("controlling") : QStringLiteral("controlled"),
            QString::fromLatin1(pj_ice_get_cand_type_name(pair.lcand_type)), formatSockAddr(pair.lcand_addr),
            QString::fromLatin1(pj_ice_get_cand_type_name(pair.rcand_type)), formatSockAddr(pair.rcand_addr));
    }
    return QStringLiteral("RTP 来源 %1 · 未使用 ICE").arg(formatSockAddr(tp.src_rtp_name));
}

double computeKbps(quint64 currentBytes, quint64 prevBytes, double dtSec) {
    if (dtSec <= 0.01 || currentBytes < prevBytes) {
        return -1.0;
    }
    return static_cast<double>(currentBytes - prevBytes) * 8.0 / (dtSec * 1000.0);
}

}  // namespace

void MediaStatsCollector::reset() {
    m_lastCallId = PJSUA_INVALID_ID;
    m_interval.invalidate();
    m_audio = {};
    m_video = {};
}

QosSnapshot MediaStatsCollector::collect(pjsua_call_id callId) {
    QosSnapshot snap;
    if (callId == PJSUA_INVALID_ID || !pjsua_call_is_active(callId)) {
        reset();
        return snap;
    }
    if (callId != m_lastCallId) {
        reset();
        m_lastCallId = callId;
    }
    pjsua_call_info ci{};
    if (pjsua_call_get_info(callId, &ci) != PJ_SUCCESS) return snap;
    snap.callId = pjStrToQString(ci.call_id);
    snap.timestampMs = QDateTime::currentMSecsSinceEpoch();
    const qint64 elapsedMs = m_interval.isValid() ? m_interval.elapsed() : 0;
    const double interval = elapsedMs / 1000.0;
    m_interval.start();

    // The call policy allows one audio and one video stream. A re-INVITE
    // can recreate a stream and reset its counters independently of the other.
    for (unsigned i = 0; i < ci.media_cnt; ++i) {
        const auto& med = ci.media[i];
        const bool audio = med.type == PJMEDIA_TYPE_AUDIO;
        if (!audio && med.type != PJMEDIA_TYPE_VIDEO) continue;
        if (med.status != PJSUA_CALL_MEDIA_ACTIVE && med.status != PJSUA_CALL_MEDIA_LOCAL_HOLD &&
            med.status != PJSUA_CALL_MEDIA_REMOTE_HOLD) continue;
        auto& stream = audio ? snap.audio : snap.video;
        auto& previous = audio ? m_audio : m_video;
        stream.path = mediaPath(callId, med.index, stream.iceSelected);
        stream.direction = med.dir == PJMEDIA_DIR_ENCODING_DECODING ? QStringLiteral("sendrecv")
                         : med.dir == PJMEDIA_DIR_ENCODING ? QStringLiteral("sendonly")
                         : med.dir == PJMEDIA_DIR_DECODING ? QStringLiteral("recvonly")
                                                          : QStringLiteral("inactive");
        pjsua_stream_info info{};
        if (pjsua_call_get_stream_info(callId, med.index, &info) == PJ_SUCCESS && info.type == med.type) {
            const auto readRtp = [&stream](const auto& data) {
                stream.txPt = int(data.tx_pt);
                stream.rxPt = int(data.rx_pt);
                stream.localSsrc = data.ssrc;
            };
            if (audio) {
                const auto& fmt = info.info.aud.fmt;
                readRtp(info.info.aud);
                stream.codec = pjStrToQString(fmt.encoding_name);
                if (!stream.codec.isEmpty() && fmt.clock_rate)
                    stream.codec += QStringLiteral("/%1kHz").arg(fmt.clock_rate / 1000.0, 0, 'g', 4);
            } else {
                readRtp(info.info.vid);
                stream.codec = pjStrToQString(info.info.vid.codec_info.encoding_name);
            }
        }
        pjsua_stream_stat stat{};
        if (pjsua_call_get_stream_stat(callId, med.index, &stat) != PJ_SUCCESS) continue;
        const auto& rx = stat.rtcp.rx;
        const auto& tx = stat.rtcp.tx;
        stream.txPackets = tx.pkt;
        stream.rxPackets = rx.pkt;
        stream.rxLost = rx.loss;
        stream.rxReordered = rx.reorder;
        stream.rxDuplicate = rx.dup;
        stream.hasStats = true;
        stream.expectingRtp = med.status == PJSUA_CALL_MEDIA_ACTIVE && (med.dir & PJMEDIA_DIR_DECODING);
        if (previous.valid && previous.ssrc == stream.localSsrc) {
            stream.txKbps = computeKbps(tx.bytes, previous.tx, interval);
            stream.rxKbps = computeKbps(rx.bytes, previous.rx, interval);
            if (previous.expecting && stream.expectingRtp && rx.pkt == previous.received)
                stream.withoutRxMs = previous.quietMs + elapsedMs;
        }
        previous = {tx.bytes, rx.bytes, stream.localSsrc, true, stream.expectingRtp, rx.pkt, stream.withoutRxMs};
        snap.txPackets += tx.pkt;
        snap.rxPackets += rx.pkt;
        snap.rxLost += rx.loss;
        if (stat.rtcp.rtt.n && (audio || !snap.hasRtt)) {
            snap.rttMs = stat.rtcp.rtt.last / 1000.0;
            snap.hasRtt = true;
        }
        if (rx.jitter.n && (audio || !snap.hasJitter)) {
            snap.jitterMs = rx.jitter.last / 1000.0;
            snap.hasJitter = true;
        }
    }
    if (!snap.audio.hasStats) m_audio.valid = false;
    if (!snap.video.hasStats) m_video.valid = false;
    const auto expected = snap.rxPackets + snap.rxLost;
    if (expected) snap.lossPercent = 100.0 * double(snap.rxLost) / double(expected);
    snap.iceActive = snap.audio.iceSelected || snap.video.iceSelected;
    return snap;
}

}  // namespace bupt
