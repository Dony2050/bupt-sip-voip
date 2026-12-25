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

double computeKbps(quint64 currentBytes, quint64 prevBytes, double dtSec) {
    if (dtSec <= 0.01 || currentBytes < prevBytes) {
        return 0.0;
    }
    return static_cast<double>(currentBytes - prevBytes) * 8.0 / (dtSec * 1000.0);
}

}  // namespace

void MediaStatsCollector::reset() {
    m_lastCallId = PJSUA_INVALID_ID;
    m_prevTimestampMs = 0;
    m_prevAudioTxBytes = 0;
    m_prevAudioRxBytes = 0;
    m_prevVideoTxBytes = 0;
    m_prevVideoRxBytes = 0;
}

QosSnapshot MediaStatsCollector::collect(pjsua_call_id callId) {
    QosSnapshot snap;
    const qint64 nowMs = QDateTime::currentMSecsSinceEpoch();
    snap.timestampMs = nowMs;

    if (callId == PJSUA_INVALID_ID || !pjsua_call_is_active(callId)) {
        reset();
        return snap;
    }

    if (callId != m_lastCallId) {
        reset();
        m_lastCallId = callId;
    }

    pjsua_call_info ci;
    pj_bzero(&ci, sizeof(ci));
    if (pjsua_call_get_info(callId, &ci) != PJ_SUCCESS) {
        return snap;
    }

    const double dtSec = (m_prevTimestampMs > 0) ? static_cast<double>(nowMs - m_prevTimestampMs) / 1000.0 : 0.0;

    quint64 curAudioTxBytes = m_prevAudioTxBytes;
    quint64 curAudioRxBytes = m_prevAudioRxBytes;
    quint64 curVideoTxBytes = m_prevVideoTxBytes;
    quint64 curVideoRxBytes = m_prevVideoRxBytes;

    bool hasAudioRtt = false;
    bool hasAudioJitter = false;
    int iceInspectMedIdx = -1;

    for (unsigned i = 0; i < ci.media_cnt; ++i) {
        const auto& med = ci.media[i];
        const bool usable = (med.status == PJSUA_CALL_MEDIA_ACTIVE ||
                             med.status == PJSUA_CALL_MEDIA_LOCAL_HOLD ||
                             med.status == PJSUA_CALL_MEDIA_REMOTE_HOLD);
        if (!usable) {
            continue;
        }

        if (iceInspectMedIdx < 0) {
            iceInspectMedIdx = static_cast<int>(med.index);
        }

        pjsua_stream_stat stat;
        pj_bzero(&stat, sizeof(stat));
        const bool gotStat = (pjsua_call_get_stream_stat(callId, med.index, &stat) == PJ_SUCCESS);

        pjsua_stream_info sinfo;
        pj_bzero(&sinfo, sizeof(sinfo));
        const bool gotInfo = (pjsua_call_get_stream_info(callId, med.index, &sinfo) == PJ_SUCCESS);

        if (med.type == PJMEDIA_TYPE_AUDIO) {
            if (gotStat) {
                curAudioTxBytes = stat.rtcp.tx.bytes;
                curAudioRxBytes = stat.rtcp.rx.bytes;
                snap.txPackets += stat.rtcp.tx.pkt;
                snap.rxPackets += stat.rtcp.rx.pkt;
                snap.rxLost += static_cast<quint32>(stat.rtcp.rx.loss);

                const unsigned rttUsec = stat.rtcp.rtt.last > 0 ? stat.rtcp.rtt.last : stat.rtcp.rtt.mean;
                if (rttUsec > 0) {
                    snap.rttMs = static_cast<double>(rttUsec) / 1000.0;
                    hasAudioRtt = true;
                }
                const unsigned jitUsec = stat.rtcp.rx.jitter.last > 0 ? stat.rtcp.rx.jitter.last : stat.rtcp.rx.jitter.mean;
                if (jitUsec > 0) {
                    snap.jitterMs = static_cast<double>(jitUsec) / 1000.0;
                    hasAudioJitter = true;
                }
            }
            if (gotInfo && sinfo.type == PJMEDIA_TYPE_AUDIO) {
                const QString enc = pjStrToQString(sinfo.info.aud.fmt.encoding_name);
                const unsigned rateKhz = sinfo.info.aud.fmt.clock_rate / 1000;
                if (!enc.isEmpty()) {
                    snap.audioCodec = rateKhz > 0 ? QStringLiteral("%1/%2kHz").arg(enc).arg(rateKhz) : enc;
                }
            }
        } else if (med.type == PJMEDIA_TYPE_VIDEO) {
            if (gotStat) {
                curVideoTxBytes = stat.rtcp.tx.bytes;
                curVideoRxBytes = stat.rtcp.rx.bytes;
                snap.txPackets += stat.rtcp.tx.pkt;
                snap.rxPackets += stat.rtcp.rx.pkt;
                snap.rxLost += static_cast<quint32>(stat.rtcp.rx.loss);

                if (!hasAudioRtt) {
                    const unsigned rttUsec = stat.rtcp.rtt.last > 0 ? stat.rtcp.rtt.last : stat.rtcp.rtt.mean;
                    if (rttUsec > 0) {
                        snap.rttMs = static_cast<double>(rttUsec) / 1000.0;
                    }
                }
                if (!hasAudioJitter) {
                    const unsigned jitUsec = stat.rtcp.rx.jitter.last > 0 ? stat.rtcp.rx.jitter.last : stat.rtcp.rx.jitter.mean;
                    if (jitUsec > 0) {
                        snap.jitterMs = static_cast<double>(jitUsec) / 1000.0;
                    }
                }
            }

            if (gotInfo && sinfo.type == PJMEDIA_TYPE_VIDEO) {
                const QString enc = pjStrToQString(sinfo.info.vid.codec_info.encoding_name);
                if (!enc.isEmpty()) {
                    snap.videoCodec = enc;
                }
                if (sinfo.info.vid.codec_param) {
                    const auto* encVfd = pjmedia_format_get_video_format_detail(
                        &sinfo.info.vid.codec_param->enc_fmt, PJ_TRUE);
                    if (encVfd && encVfd->size.w > 0 && encVfd->size.h > 0) {
                        snap.videoResolution = QStringLiteral("%1x%2").arg(encVfd->size.w).arg(encVfd->size.h);
                        if (encVfd->fps.denum > 0) {
                            snap.videoFps = static_cast<double>(encVfd->fps.num) / static_cast<double>(encVfd->fps.denum);
                        }
                    }
                }
            }

            if (med.stream.vid.dec_slot != PJSUA_INVALID_ID) {
                pjsua_vid_conf_port_info vinfo;
                pj_bzero(&vinfo, sizeof(vinfo));
                if (pjsua_vid_conf_get_port_info(med.stream.vid.dec_slot, &vinfo) == PJ_SUCCESS) {
                    const auto* decVfd = pjmedia_format_get_video_format_detail(&vinfo.format, PJ_TRUE);
                    if (decVfd && decVfd->size.w > 0 && decVfd->size.h > 0) {
                        snap.videoResolution = QStringLiteral("%1x%2").arg(decVfd->size.w).arg(decVfd->size.h);
                        if (decVfd->fps.denum > 0) {
                            snap.videoFps = static_cast<double>(decVfd->fps.num) / static_cast<double>(decVfd->fps.denum);
                        }
                    }
                }
            }
        }
    }

    if (m_prevTimestampMs > 0 && dtSec > 0.05) {
        snap.audioTxKbps = computeKbps(curAudioTxBytes, m_prevAudioTxBytes, dtSec);
        snap.audioRxKbps = computeKbps(curAudioRxBytes, m_prevAudioRxBytes, dtSec);
        snap.videoTxKbps = computeKbps(curVideoTxBytes, m_prevVideoTxBytes, dtSec);
        snap.videoRxKbps = computeKbps(curVideoRxBytes, m_prevVideoRxBytes, dtSec);
    }

    m_prevTimestampMs = nowMs;
    m_prevAudioTxBytes = curAudioTxBytes;
    m_prevAudioRxBytes = curAudioRxBytes;
    m_prevVideoTxBytes = curVideoTxBytes;
    m_prevVideoRxBytes = curVideoRxBytes;

    const quint64 totalExpected = static_cast<quint64>(snap.rxPackets) + static_cast<quint64>(snap.rxLost);
    if (totalExpected > 0) {
        snap.lossPercent = std::min(100.0, 100.0 * static_cast<double>(snap.rxLost) / static_cast<double>(totalExpected));
    }

    if (iceInspectMedIdx >= 0) {
        pjmedia_transport_info tpInfo;
        pjmedia_transport_info_init(&tpInfo);
        if (pjsua_call_get_med_transport_info(callId, static_cast<unsigned>(iceInspectMedIdx), &tpInfo) == PJ_SUCCESS) {
            bool foundIce = false;
            for (unsigned k = 0; k < tpInfo.specific_info_cnt; ++k) {
                if (tpInfo.spc_info[k].type == PJMEDIA_TRANSPORT_TYPE_ICE) {
                    const auto* iceInfo = reinterpret_cast<const pjmedia_ice_transport_info*>(
                        tpInfo.spc_info[k].buffer);
                    if (iceInfo && iceInfo->active) {
                        foundIce = true;
                        snap.iceActive = true;
                        const QString roleStr = (iceInfo->role == PJ_ICE_SESS_ROLE_CONTROLLING)
                                                    ? QStringLiteral("Controlling")
                                                    : QStringLiteral("Controlled");
                        const QString stateStr = iceStateName(iceInfo->sess_state);
                        if (iceInfo->comp_cnt > 0) {
                            const char* ltype = pj_ice_get_cand_type_name(iceInfo->comp[0].lcand_type);
                            const char* rtype = pj_ice_get_cand_type_name(iceInfo->comp[0].rcand_type);
                            snap.icePairInfo = QStringLiteral("ICE %1 (%2): %3(%4) <-> %5(%6)")
                                                   .arg(stateStr,
                                                        roleStr,
                                                        QString::fromUtf8(ltype ? ltype : "?"),
                                                        formatSockAddr(iceInfo->comp[0].lcand_addr),
                                                        QString::fromUtf8(rtype ? rtype : "?"),
                                                        formatSockAddr(iceInfo->comp[0].rcand_addr));
                        } else {
                            snap.icePairInfo = QStringLiteral("ICE %1 (%2)").arg(stateStr, roleStr);
                        }
                    }
                    break;
                }
            }
            if (!foundIce) {
                snap.iceActive = false;
                const QString remoteRtp = formatSockAddr(tpInfo.src_rtp_name);
                snap.icePairInfo = (remoteRtp != QStringLiteral("-"))
                                       ? QStringLiteral("Direct RTP -> %1").arg(remoteRtp)
                                       : QStringLiteral("Direct RTP (ICE 未启用)");
            }
        }
    }

    return snap;
}

}  // namespace bupt
