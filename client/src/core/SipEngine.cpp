#include "SipEngine.h"

#include "MediaStatsCollector.h"
#include "SipPacketSniffer.h"
#include "StudioTestCam.h"
#include "VideoFrameSink.h"

#include <QByteArray>
#include <QDateTime>
#include <QHostAddress>
#include <QHostInfo>
#include <QMetaObject>
#include <QNetworkInterface>
#include <QRandomGenerator>
#include <QRegularExpression>
#include <QTimer>
#include <QUdpSocket>

#include <pjsua-lib/pjsua.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>
#include <mutex>
#include <string>

namespace bupt {

namespace {

std::mutex g_engineMutex;
SipEngine* g_activeEngine = nullptr;

QString pjStrToQString(const pj_str_t& s) {
    if (!s.ptr || s.slen <= 0) {
        return {};
    }
    return QString::fromUtf8(s.ptr, static_cast<int>(s.slen));
}

QString pjStatusToString(pj_status_t status) {
    char errBuf[160];
    pj_strerror(status, errBuf, sizeof(errBuf));
    return QString::fromUtf8(errBuf);
}

void ensurePjThreadRegistered() {
    if (!pj_thread_is_registered()) {
        thread_local pj_thread_desc desc;
        thread_local pj_thread_t* thread = nullptr;
        pj_bzero(desc, sizeof(desc));
        pj_thread_register("bupt-qt", desc, &thread);
    }
}

QString callStateToChinese(pjsip_inv_state state, pjsip_role_e role = PJSIP_ROLE_UAC) {
    switch (state) {
        case PJSIP_INV_STATE_NULL:
            return QStringLiteral("空闲");
        case PJSIP_INV_STATE_CALLING:
            return QStringLiteral("正在呼叫...");
        case PJSIP_INV_STATE_INCOMING:
            return QStringLiteral("收到来电，请点击上方接听");
        case PJSIP_INV_STATE_EARLY:
            return (role == PJSIP_ROLE_UAS)
                       ? QStringLiteral("收到来电，请点击上方接听")
                       : QStringLiteral("对方振铃中...");
        case PJSIP_INV_STATE_CONNECTING:
            return QStringLiteral("正在建立连接...");
        case PJSIP_INV_STATE_CONFIRMED:
            return QStringLiteral("通话中");
        case PJSIP_INV_STATE_DISCONNECTED:
            return QStringLiteral("已挂断");
        default:
            return QStringLiteral("未知状态");
    }
}

QString natTypeToRecommendation(const QString& natType, bool probeOk) {
    if (!probeOk) {
        return QStringLiteral("未能连通 STUN 服务器，请确认 coturn 服务已启动或检查 UDP 3478 防火墙；若处于内网/对称 NAT 环境，建议开启 ICE + TURN 中继。");
    }
    const QString lower = natType.toLower();
    if (lower.contains(QStringLiteral("open")) || lower.contains(QStringLiteral("loopback"))) {
        return QStringLiteral("网络为开放/直连环境，支持直连 RTP 或标准 ICE/STUN 穿透，无需 TURN 中继即可获得最低时延。");
    }
    if (lower.contains(QStringLiteral("full cone")) || lower.contains(QStringLiteral("restricted"))) {
        return QStringLiteral("当前为锥型 NAT，开启 ICE + STUN 即可完成 P2P UDP 打洞直连，配合 rport 与 Contact 重写可稳定保持信令通道。");
    }
    if (lower.contains(QStringLiteral("symmetric"))) {
        return QStringLiteral("检测到对称型 NAT 或严格防火墙，单纯 STUN 打洞可能失败，强烈建议开启 ICE + TURN 中继服务器确保音视频 100% 互通。");
    }
    return QStringLiteral("建议保持 ICE + STUN 开启，并启用 RFC 3581 rport 与 Contact 自动重写；若跨公网对称 NAT 无法互通，请勾选 TURN 中继。");
}

QString extractBareSipUri(const QString& rawUri) {
    QString trimmed = rawUri.trimmed();
    const int lt = trimmed.indexOf(QLatin1Char('<'));
    const int gt = trimmed.indexOf(QLatin1Char('>'), lt + 1);
    if (lt >= 0 && gt > lt) {
        trimmed = trimmed.mid(lt + 1, gt - lt - 1).trimmed();
    }
    return trimmed;
}

bool isLoopbackHost(const QString& host) {
    const QString h = host.trimmed();
    return h.isEmpty() ||
           h == QStringLiteral("127.0.0.1") ||
           h.compare(QStringLiteral("localhost"), Qt::CaseInsensitive) == 0;
}

bool isVirtualOrTunnelIpv4(const QString& ifaceName, const QHostAddress& addr) {
    const quint32 ip = addr.toIPv4Address();
    // Skip RFC 2544 benchmark / Clash-Mihomo fake-IP TUN range (198.18.0.0/15)
    if ((ip & 0xFFFE0000u) == 0xC6120000u) {
        return true;
    }
    // Skip link-local 169.254.0.0/16
    if ((ip & 0xFFFF0000u) == 0xA9FE0000u) {
        return true;
    }
    const QString lower = ifaceName.toLower();
    if (lower.startsWith(QStringLiteral("utun")) ||
        lower.startsWith(QStringLiteral("tun")) ||
        lower.startsWith(QStringLiteral("tap")) ||
        lower.startsWith(QStringLiteral("bridge")) ||
        lower.startsWith(QStringLiteral("vmenet")) ||
        lower.startsWith(QStringLiteral("vmnet")) ||
        lower.startsWith(QStringLiteral("docker")) ||
        lower.startsWith(QStringLiteral("awdl")) ||
        lower.startsWith(QStringLiteral("llw"))) {
        return true;
    }
    return false;
}

QString resolveLocalIpv4(const QString& targetHost) {
    if (isLoopbackHost(targetHost)) {
        return QStringLiteral("127.0.0.1");
    }

    QString fallbackIp;
    const QList<QNetworkInterface> interfaces = QNetworkInterface::allInterfaces();
    for (const QNetworkInterface& iface : interfaces) {
        const auto flags = iface.flags();
        if (!(flags & QNetworkInterface::IsUp) ||
            !(flags & QNetworkInterface::IsRunning) ||
            (flags & QNetworkInterface::IsLoopBack)) {
            continue;
        }
        for (const QNetworkAddressEntry& entry : iface.addressEntries()) {
            const QHostAddress addr = entry.ip();
            if (addr.protocol() != QAbstractSocket::IPv4Protocol || addr.isLoopback()) {
                continue;
            }
            const quint32 ip = addr.toIPv4Address();
            if ((ip & 0xFFFE0000u) == 0xC6120000u) {
                continue;  // Never pick 198.18.0.0/15 fake-IP TUN
            }
            if (!isVirtualOrTunnelIpv4(iface.name(), addr)) {
                return addr.toString();
            }
            if (fallbackIp.isEmpty()) {
                fallbackIp = addr.toString();
            }
        }
    }
    return fallbackIp.isEmpty() ? QStringLiteral("127.0.0.1") : fallbackIp;
}

// Perform a lightweight RFC 5389 STUN Binding Request to retrieve the exact XOR-MAPPED-ADDRESS / MAPPED-ADDRESS.
bool queryStunMappedAddress(const QString& stunServerSpec,
                            QString* outMappedAddr,
                            QString* outDetail) {
    QString host = stunServerSpec.trimmed();
    quint16 port = 3478;
    if (host.isEmpty()) {
        if (outDetail) {
            *outDetail = QStringLiteral("未配置 STUN 服务器地址");
        }
        return false;
    }

    const int colonIdx = host.lastIndexOf(QLatin1Char(':'));
    if (colonIdx > 0) {
        bool ok = false;
        const int parsedPort = host.mid(colonIdx + 1).toInt(&ok);
        if (ok && parsedPort > 0 && parsedPort <= 65535) {
            port = static_cast<quint16>(parsedPort);
            host = host.left(colonIdx);
        }
    }

    QHostAddress serverAddr;
    if (!serverAddr.setAddress(host)) {
        const QHostInfo info = QHostInfo::fromName(host);
        for (const QHostAddress& candidate : info.addresses()) {
            if (candidate.protocol() == QAbstractSocket::IPv4Protocol) {
                serverAddr = candidate;
                break;
            }
        }
        if (serverAddr.isNull() && !info.addresses().isEmpty()) {
            serverAddr = info.addresses().first();
        }
    }
    if (serverAddr.isNull()) {
        if (outDetail) {
            *outDetail = QStringLiteral("无法解析 STUN 服务器域名: %1").arg(host);
        }
        return false;
    }

    QUdpSocket sock;
    if (!sock.bind(QHostAddress::AnyIPv4, 0)) {
        if (outDetail) {
            *outDetail = QStringLiteral("无法绑定本地 UDP 套接字");
        }
        return false;
    }

    // Build RFC 5389 STUN Binding Request (20 bytes)
    QByteArray req(20, '\0');
    auto* r = reinterpret_cast<uint8_t*>(req.data());
    r[0] = 0x00;
    r[1] = 0x01;  // Binding Request
    r[2] = 0x00;
    r[3] = 0x00;  // Length = 0
    // Magic cookie 0x2112A442
    r[4] = 0x21;
    r[5] = 0x12;
    r[6] = 0xA4;
    r[7] = 0x42;
    for (int i = 8; i < 20; ++i) {
        r[i] = static_cast<uint8_t>(QRandomGenerator::global()->bounded(256));
    }

    if (sock.writeDatagram(req, serverAddr, port) != req.size()) {
        if (outDetail) {
            *outDetail = QStringLiteral("发送 STUN Binding 请求失败");
        }
        return false;
    }

    if (!sock.waitForReadyRead(1800)) {
        if (outDetail) {
            *outDetail = QStringLiteral("STUN 服务器 %1:%2 响应超时").arg(serverAddr.toString()).arg(port);
        }
        return false;
    }

    QByteArray resp;
    resp.resize(static_cast<int>(sock.pendingDatagramSize()));
    sock.readDatagram(resp.data(), resp.size());

    if (resp.size() < 20) {
        if (outDetail) {
            *outDetail = QStringLiteral("收到无效 STUN 响应 (长度不足)");
        }
        return false;
    }

    const auto* b = reinterpret_cast<const uint8_t*>(resp.constData());
    const uint16_t msgType = static_cast<uint16_t>((b[0] << 8) | b[1]);
    if (msgType != 0x0101) {  // Binding Success Response
        if (outDetail) {
            *outDetail = QStringLiteral("STUN 返回非成功响应类型 0x%1").arg(msgType, 4, 16, QLatin1Char('0'));
        }
        return false;
    }

    // Verify transaction ID matches
    if (std::memcmp(b + 8, r + 8, 12) != 0) {
        if (outDetail) {
            *outDetail = QStringLiteral("STUN Transaction ID 不匹配");
        }
        return false;
    }

    const int msgLen = static_cast<int>((b[2] << 8) | b[3]);
    const int endPos = std::min(static_cast<int>(resp.size()), 20 + msgLen);
    int pos = 20;
    while (pos + 4 <= endPos) {
        const uint16_t attrType = static_cast<uint16_t>((b[pos] << 8) | b[pos + 1]);
        const uint16_t attrLen = static_cast<uint16_t>((b[pos + 2] << 8) | b[pos + 3]);
        const int valPos = pos + 4;
        if (valPos + attrLen > endPos) {
            break;
        }

        if ((attrType == 0x0020 || attrType == 0x0001) && attrLen >= 8) {
            const uint8_t family = b[valPos + 1];
            uint16_t mappedPort = static_cast<uint16_t>((b[valPos + 2] << 8) | b[valPos + 3]);
            if (family == 0x01) {  // IPv4
                uint32_t ipRaw = (static_cast<uint32_t>(b[valPos + 4]) << 24) |
                                 (static_cast<uint32_t>(b[valPos + 5]) << 16) |
                                 (static_cast<uint32_t>(b[valPos + 6]) << 8) |
                                 static_cast<uint32_t>(b[valPos + 7]);
                if (attrType == 0x0020) {  // XOR-MAPPED-ADDRESS
                    mappedPort ^= 0x2112;
                    ipRaw ^= 0x2112A442u;
                }
                const QHostAddress mappedIp(ipRaw);
                if (outMappedAddr) {
                    *outMappedAddr = QStringLiteral("%1:%2").arg(mappedIp.toString()).arg(mappedPort);
                }
                if (outDetail) {
                    *outDetail = QStringLiteral("本地套接字 %1:%2 -> STUN(%3:%4) 反射地址 %5:%6")
                                     .arg(sock.localAddress().toString())
                                     .arg(sock.localPort())
                                     .arg(serverAddr.toString())
                                     .arg(port)
                                     .arg(mappedIp.toString())
                                     .arg(mappedPort);
                }
                return true;
            }
        }
        const int paddedLen = (attrLen + 3) & ~3;
        pos = valPos + paddedLen;
    }

    if (outDetail) {
        *outDetail = QStringLiteral("STUN 响应中未找到 XOR-MAPPED-ADDRESS / MAPPED-ADDRESS 属性");
    }
    return false;
}

}  // namespace

struct SipEngine::Impl {
    SipEngine* owner = nullptr;
    AccountConfig config;
    bool initialized = false;
    bool registered = false;
    bool forceNullAudio = false;
    bool micMuted = false;
    float micGain = 1.0f;
    float speakerGain = 1.0f;

    pjsua_acc_id accId = PJSUA_INVALID_ID;
    pjsua_transport_id udpTpId = PJSUA_INVALID_ID;
    pjsua_transport_id tcpTpId = PJSUA_INVALID_ID;
    int boundUdpPort = 0;
    QString localIp = QStringLiteral("127.0.0.1");

    std::atomic<int> currentCallId{PJSUA_INVALID_ID};
    pjmedia_vid_dev_index qtRenderDevId = PJMEDIA_VID_INVALID_DEV;
    pjmedia_vid_dev_index previewCapDev = PJMEDIA_VID_INVALID_DEV;
    bool previewActive = false;

    pjsua_recorder_id recorderId = PJSUA_INVALID_ID;
    pjsua_conf_port_id recorderSlot = PJSUA_INVALID_ID;
    int recorderCallId = PJSUA_INVALID_ID;

    // Pending NAT probe correlation
    bool natProbePending = false;
    QString natProbeMappedAddr;
    QString natProbeStunDetail;
    bool natProbeStunOk = false;

    SipPacketSniffer sniffer;
    VideoFrameSink remoteVideoSink;
    VideoFrameSink localVideoSink;
    MediaStatsCollector statsCollector;
    QTimer* statsTimer = nullptr;

    // Static PJSUA callbacks
    static SipEngine* activeEngine() {
        std::lock_guard<std::mutex> lock(g_engineMutex);
        return g_activeEngine;
    }

    static void onPjLog(int level, const char* data, int len) {
        SipEngine* eng = activeEngine();
        if (!eng || !data || len <= 0) {
            return;
        }
        QString msg = QString::fromUtf8(data, len).trimmed();
        if (msg.isEmpty()) {
            return;
        }
        QString lvlStr;
        if (level <= 1) {
            lvlStr = QStringLiteral("ERROR");
        } else if (level == 2) {
            lvlStr = QStringLiteral("WARN");
        } else if (level == 3) {
            lvlStr = QStringLiteral("INFO");
        } else {
            lvlStr = QStringLiteral("DEBUG");
        }
        if (level <= 2 || std::getenv("BUPT_SIP_LOG") != nullptr) {
            std::fwrite(data, 1, static_cast<size_t>(len), stderr);
            std::fflush(stderr);
        }
        QMetaObject::invokeMethod(
            eng,
            [eng, lvlStr, msg]() { emit eng->logMessage(lvlStr, msg); },
            Qt::QueuedConnection);
    }

    static void onRegState2(pjsua_acc_id accId, pjsua_reg_info* info) {
        SipEngine* eng = activeEngine();
        if (!eng) {
            return;
        }
        pjsua_acc_info ai;
        pj_bzero(&ai, sizeof(ai));
        int statusCode = 0;
        QString reason;
        bool isReg = false;
        if (pjsua_acc_get_info(accId, &ai) == PJ_SUCCESS) {
            statusCode = static_cast<int>(ai.status);
            reason = pjStrToQString(ai.status_text);
            isReg = (ai.status >= 200 && ai.status < 300 && ai.expires > 0);
        } else if (info && info->cbparam) {
            statusCode = info->cbparam->code;
            reason = pjStrToQString(info->cbparam->reason);
            isReg = (statusCode >= 200 && statusCode < 300 && info->cbparam->expiration > 0);
        }

        QMetaObject::invokeMethod(
            eng,
            [eng, isReg, statusCode, reason]() {
                if (eng->m_impl) {
                    eng->m_impl->registered = isReg;
                }
                emit eng->registrationStateChanged(isReg, statusCode, reason);
            },
            Qt::QueuedConnection);
    }

    static void onIncomingCall(pjsua_acc_id /*accId*/, pjsua_call_id callId, pjsip_rx_data* /*rdata*/) {
        SipEngine* eng = activeEngine();
        if (!eng) {
            return;
        }

        pjsua_call_info ci;
        pj_bzero(&ci, sizeof(ci));
        QString remoteUri;
        bool hasVideo = false;
        if (pjsua_call_get_info(callId, &ci) == PJ_SUCCESS) {
            remoteUri = pjStrToQString(ci.remote_info);
            hasVideo = (ci.rem_offerer && ci.rem_vid_cnt > 0);
        }

        // Send 180 Ringing immediately
        pjsua_call_answer(callId, 180, nullptr, nullptr);

        QMetaObject::invokeMethod(
            eng,
            [eng, callId, remoteUri, hasVideo]() {
                if (eng->m_impl && eng->m_impl->currentCallId.load() == PJSUA_INVALID_ID) {
                    eng->m_impl->currentCallId.store(callId);
                }
                emit eng->incomingCall(callId, remoteUri, hasVideo);
            },
            Qt::QueuedConnection);
    }

    static void onCallState(pjsua_call_id callId, pjsip_event* /*e*/) {
        SipEngine* eng = activeEngine();
        if (!eng) {
            return;
        }

        pjsua_call_info ci;
        pj_bzero(&ci, sizeof(ci));
        if (pjsua_call_get_info(callId, &ci) != PJ_SUCCESS) {
            return;
        }

        const QString stateText = callStateToChinese(ci.state, ci.role);
        const int sipStatus = static_cast<int>(ci.last_status);
        const QString remoteUri = pjStrToQString(ci.remote_info);
        const bool active = (ci.state == PJSIP_INV_STATE_CONFIRMED);
        const bool disconnected = (ci.state == PJSIP_INV_STATE_DISCONNECTED);

        if (disconnected && eng->m_impl) {
            eng->m_impl->remoteVideoSink.detach();
            if (eng->m_impl->currentCallId.load() == callId) {
                eng->m_impl->currentCallId.store(PJSUA_INVALID_ID);
            }
        }

        QMetaObject::invokeMethod(
            eng,
            [eng, callId, stateText, sipStatus, remoteUri, active, disconnected]() {
                if (disconnected && eng->m_impl) {
                    if (eng->m_impl->recorderCallId == callId) {
                        eng->stopCallRecording();
                    }
                    eng->m_impl->statsCollector.reset();
                    emit eng->audioLevelUpdated(0.0f, 0.0f);
                } else if (eng->m_impl && eng->m_impl->currentCallId.load() == PJSUA_INVALID_ID) {
                    eng->m_impl->currentCallId.store(callId);
                }
                emit eng->callStateChanged(callId, stateText, sipStatus, remoteUri, active, disconnected);
            },
            Qt::QueuedConnection);
    }

    static void onCallMediaState(pjsua_call_id callId) {
        SipEngine* eng = activeEngine();
        if (!eng || !eng->m_impl) {
            return;
        }

        pjsua_call_info ci;
        pj_bzero(&ci, sizeof(ci));
        if (pjsua_call_get_info(callId, &ci) != PJ_SUCCESS) {
            return;
        }

        bool audioActive = false;
        bool videoActive = false;
        bool onHold = false;
        pjsua_conf_port_id remoteDecSlot = PJSUA_INVALID_ID;
        pjmedia_vid_dev_index callCapDev = PJMEDIA_VID_INVALID_DEV;
        pjsua_conf_port_id activeAudSlot = PJSUA_INVALID_ID;

        for (unsigned i = 0; i < ci.media_cnt; ++i) {
            const auto& med = ci.media[i];
            if (med.status == PJSUA_CALL_MEDIA_LOCAL_HOLD || med.status == PJSUA_CALL_MEDIA_REMOTE_HOLD) {
                onHold = true;
            }
            if (med.type == PJMEDIA_TYPE_AUDIO && med.status == PJSUA_CALL_MEDIA_ACTIVE) {
                if (med.stream.aud.conf_slot != PJSUA_INVALID_ID) {
                    pjsua_conf_connect(med.stream.aud.conf_slot, 0);
                    pjsua_conf_connect(0, med.stream.aud.conf_slot);
                    activeAudSlot = med.stream.aud.conf_slot;
                    audioActive = true;
                }
            } else if (med.type == PJMEDIA_TYPE_VIDEO && med.status == PJSUA_CALL_MEDIA_ACTIVE) {
                videoActive = true;
                if (med.stream.vid.dec_slot != PJSUA_INVALID_ID) {
                    remoteDecSlot = med.stream.vid.dec_slot;
                }
                if (med.stream.vid.cap_dev != PJMEDIA_VID_INVALID_DEV) {
                    callCapDev = med.stream.vid.cap_dev;
                }
            }
        }

        // Re-apply mic mute & gains and attach video sinks on the main thread
        QMetaObject::invokeMethod(
            eng,
            [eng, callId, audioActive, videoActive, onHold, remoteDecSlot, callCapDev, activeAudSlot]() {
                if (!eng->m_impl || !eng->m_impl->initialized) {
                    return;
                }
                auto& impl = *eng->m_impl;

                if (audioActive && activeAudSlot != PJSUA_INVALID_ID) {
                    impl.applyAudioLevelsToSlot(activeAudSlot);
                    if (impl.recorderId != PJSUA_INVALID_ID && impl.recorderSlot != PJSUA_INVALID_ID) {
                        pjsua_conf_connect(activeAudSlot, impl.recorderSlot);
                        pjsua_conf_connect(0, impl.recorderSlot);
                    }
                }

                if (videoActive && remoteDecSlot != PJSUA_INVALID_ID) {
                    impl.attachRemoteVideoSlot(remoteDecSlot);
                } else if (!videoActive) {
                    impl.remoteVideoSink.detach();
                }

                if (videoActive && !impl.localVideoSink.isAttached()) {
                    const pjmedia_vid_dev_index capDev =
                        (callCapDev != PJMEDIA_VID_INVALID_DEV) ? callCapDev : impl.selectCaptureDevice(impl.config.useColorbarSource);
                    const pjsua_conf_port_id previewPort = pjsua_vid_preview_get_vid_conf_port(capDev);
                    if (previewPort != PJSUA_INVALID_ID) {
                        impl.attachLocalVideoSlot(previewPort);
                    }
                }

                emit eng->callMediaStateChanged(callId, audioActive, videoActive, onHold);
            },
            Qt::QueuedConnection);
    }

    static void onCallMediaEvent(pjsua_call_id callId, unsigned medIdx, pjmedia_event* event) {
        SipEngine* eng = activeEngine();
        if (!eng || !event) {
            return;
        }
        if (event->type == PJMEDIA_EVENT_FMT_CHANGED) {
            QMetaObject::invokeMethod(
                eng,
                [eng, callId, medIdx]() {
                    if (!eng->m_impl || !eng->m_impl->initialized || !pjsua_call_is_active(callId)) {
                        return;
                    }
                    pjsua_call_info ci;
                    pj_bzero(&ci, sizeof(ci));
                    if (pjsua_call_get_info(callId, &ci) != PJ_SUCCESS) {
                        return;
                    }
                    for (unsigned i = 0; i < ci.media_cnt; ++i) {
                        if (ci.media[i].index == medIdx &&
                            ci.media[i].type == PJMEDIA_TYPE_VIDEO &&
                            ci.media[i].stream.vid.dec_slot != PJSUA_INVALID_ID) {
                            eng->m_impl->attachRemoteVideoSlot(ci.media[i].stream.vid.dec_slot);
                            break;
                        }
                    }
                },
                Qt::QueuedConnection);
        }
    }

    static void onPager2(pjsua_call_id /*callId*/,
                         const pj_str_t* from,
                         const pj_str_t* /*to*/,
                         const pj_str_t* /*contact*/,
                         const pj_str_t* /*mimeType*/,
                         const pj_str_t* body,
                         pjsip_rx_data* /*rdata*/,
                         pjsua_acc_id /*accId*/) {
        SipEngine* eng = activeEngine();
        if (!eng) {
            return;
        }
        const QString fromUri = from ? pjStrToQString(*from) : QString();
        const QString text = body ? pjStrToQString(*body) : QString();
        const QString ts = QDateTime::currentDateTime().toString(QStringLiteral("HH:mm:ss"));
        QMetaObject::invokeMethod(
            eng,
            [eng, fromUri, text, ts]() { emit eng->instantMessageReceived(fromUri, text, ts); },
            Qt::QueuedConnection);
    }

    static void onPagerStatus2(pjsua_call_id /*callId*/,
                               const pj_str_t* to,
                               const pj_str_t* /*body*/,
                               void* /*userData*/,
                               pjsip_status_code status,
                               const pj_str_t* reason,
                               pjsip_tx_data* /*tdata*/,
                               pjsip_rx_data* /*rdata*/,
                               pjsua_acc_id /*accId*/) {
        SipEngine* eng = activeEngine();
        if (!eng) {
            return;
        }
        const QString toUri = to ? pjStrToQString(*to) : QString();
        const bool ok = (status >= 200 && status < 300);
        const QString reasonStr = reason ? pjStrToQString(*reason) : QString::number(static_cast<int>(status));
        QMetaObject::invokeMethod(
            eng,
            [eng, toUri, ok, reasonStr]() { emit eng->instantMessageStatus(toUri, ok, reasonStr); },
            Qt::QueuedConnection);
    }

    static void onNatDetect(const pj_stun_nat_detect_result* res) {
        SipEngine* eng = activeEngine();
        if (!eng || !res) {
            return;
        }
        const bool pjOk = (res->status == PJ_SUCCESS);
        const QString pjNatType = (res->nat_type_name && res->nat_type_name[0] != '\0')
                                      ? QString::fromUtf8(res->nat_type_name)
                                      : QStringLiteral("Unknown");
        const QString pjStatusTxt = (res->status_text && res->status_text[0] != '\0')
                                        ? QString::fromUtf8(res->status_text)
                                        : pjStatusToString(res->status);

        QMetaObject::invokeMethod(
            eng,
            [eng, pjOk, pjNatType, pjStatusTxt]() {
                if (!eng->m_impl) {
                    return;
                }
                auto& impl = *eng->m_impl;
                impl.natProbePending = false;

                NatProbeResult out;
                out.success = pjOk || impl.natProbeStunOk;
                out.mappedAddress = impl.natProbeMappedAddr.isEmpty() ? QStringLiteral("未知") : impl.natProbeMappedAddr;

                if (pjOk && pjNatType != QStringLiteral("Unknown")) {
                    out.natType = pjNatType;
                } else if (impl.natProbeStunOk) {
                    if (impl.natProbeMappedAddr.startsWith(QStringLiteral("127."))) {
                        out.natType = QStringLiteral("Open / Loopback (STUN 反射成功)");
                    } else {
                        out.natType = QStringLiteral("STUN 可达 (单 IP 服务器仅完成 Binding 反射)");
                    }
                } else {
                    out.natType = QStringLiteral("探测失败");
                }

                QStringList details;
                if (!impl.natProbeStunDetail.isEmpty()) {
                    details.append(impl.natProbeStunDetail);
                }
                details.append(QStringLiteral("PJSIP RFC3489 检测: %1 (%2)").arg(pjNatType, pjStatusTxt));
                out.detail = details.join(QStringLiteral(" | "));
                out.recommendation = natTypeToRecommendation(out.natType, out.success);

                emit eng->natProbeFinished(out);
            },
            Qt::QueuedConnection);
    }

    static void onVidConfOpCompleted(const pjmedia_vid_conf_op_info* info) {
        SipEngine* eng = activeEngine();
        if (!eng || !eng->m_impl || !info) {
            return;
        }
        eng->m_impl->remoteVideoSink.handleVidConfOpCompleted(info);
        eng->m_impl->localVideoSink.handleVidConfOpCompleted(info);
    }

    // Helpers
    void emitLog(const QString& level, const QString& msg) {
        if (!owner) {
            return;
        }
        QMetaObject::invokeMethod(
            owner,
            [eng = owner, level, msg]() { emit eng->logMessage(level, msg); },
            Qt::QueuedConnection);
    }

    pjmedia_vid_dev_index findFallbackNullRenderer() const {
        const unsigned cnt = pjsua_vid_dev_count();
        for (unsigned i = 0; i < cnt; ++i) {
            pjmedia_vid_dev_info info;
            if (pjsua_vid_dev_get_info(static_cast<pjmedia_vid_dev_index>(i), &info) == PJ_SUCCESS) {
                if ((info.dir & PJMEDIA_DIR_RENDER) && std::strcmp(info.driver, "Null") == 0) {
                    return static_cast<pjmedia_vid_dev_index>(i);
                }
            }
        }
        return PJMEDIA_VID_DEFAULT_RENDER_DEV;
    }

    pjmedia_vid_dev_index selectCaptureDevice(bool useColorbar, const QString& explicitMode = QString()) const {
        pjmedia_vid_dev_index studioCam = PJMEDIA_VID_INVALID_DEV;
        pjmedia_vid_dev_index colorbarActive = PJMEDIA_VID_INVALID_DEV;
        pjmedia_vid_dev_index colorbarAny = PJMEDIA_VID_INVALID_DEV;
        pjmedia_vid_dev_index realCam = PJMEDIA_VID_INVALID_DEV;
        pjmedia_vid_dev_index nullCap = PJMEDIA_VID_INVALID_DEV;

        const unsigned cnt = pjsua_vid_dev_count();
        for (unsigned i = 0; i < cnt; ++i) {
            pjmedia_vid_dev_info info;
            if (pjsua_vid_dev_get_info(static_cast<pjmedia_vid_dev_index>(i), &info) != PJ_SUCCESS) {
                continue;
            }
            if (!(info.dir & PJMEDIA_DIR_CAPTURE)) {
                continue;
            }
            const QString name = QString::fromUtf8(info.name);
            const QString drv = QString::fromUtf8(info.driver);
            const auto devIdx = static_cast<pjmedia_vid_dev_index>(i);

            if (drv.compare(QStringLiteral("BUPTStudio"), Qt::CaseInsensitive) == 0 ||
                name.contains(QStringLiteral("BUPT Studio Cam"), Qt::CaseInsensitive)) {
                if (studioCam == PJMEDIA_VID_INVALID_DEV) {
                    studioCam = devIdx;
                }
            } else if (drv.compare(QStringLiteral("Colorbar"), Qt::CaseInsensitive) == 0 ||
                       name.contains(QStringLiteral("Colorbar"), Qt::CaseInsensitive)) {
                if (name.contains(QStringLiteral("active"), Qt::CaseInsensitive) &&
                    colorbarActive == PJMEDIA_VID_INVALID_DEV) {
                    colorbarActive = devIdx;
                }
                if (colorbarAny == PJMEDIA_VID_INVALID_DEV) {
                    colorbarAny = devIdx;
                }
            } else if (drv.compare(QStringLiteral("Null"), Qt::CaseInsensitive) == 0) {
                if (nullCap == PJMEDIA_VID_INVALID_DEV) {
                    nullCap = devIdx;
                }
            } else {
                if (realCam == PJMEDIA_VID_INVALID_DEV) {
                    realCam = devIdx;
                }
            }
        }

        const QString mode = (explicitMode.isEmpty() ? config.videoSourceMode : explicitMode).trimmed().toLower();
        auto pickFirst = [](std::initializer_list<pjmedia_vid_dev_index> order) -> pjmedia_vid_dev_index {
            for (pjmedia_vid_dev_index d : order) {
                if (d != PJMEDIA_VID_INVALID_DEV) {
                    return d;
                }
            }
            return PJMEDIA_VID_DEFAULT_CAPTURE_DEV;
        };

        if (mode == QStringLiteral("colorbar")) {
            return pickFirst({colorbarActive, colorbarAny, studioCam, realCam, nullCap});
        }
        if (mode == QStringLiteral("studio")) {
            return pickFirst({studioCam, colorbarActive, colorbarAny, realCam, nullCap});
        }
        if (mode == QStringLiteral("camera")) {
            return pickFirst({realCam, studioCam, colorbarActive, colorbarAny, nullCap});
        }

        // "auto" mode: useColorbar (e.g. --colorbar) prefers BUPT Studio Cam first
        if (useColorbar) {
            return pickFirst({studioCam, colorbarActive, colorbarAny, realCam, nullCap});
        }
        return pickFirst({realCam, studioCam, colorbarActive, colorbarAny, nullCap});
    }

    void configureVideoCodecs() {
        pjsua_codec_info codecs[32];
        unsigned count = 32;
        if (pjsua_vid_enum_codecs(codecs, &count) != PJ_SUCCESS) {
            return;
        }
        for (unsigned i = 0; i < count; ++i) {
            const QString cid = pjStrToQString(codecs[i].codec_id);
            pjmedia_vid_codec_param param;
            pj_bzero(&param, sizeof(param));
            if (pjsua_vid_codec_get_param(&codecs[i].codec_id, &param) == PJ_SUCCESS) {
                param.enc_fmt.det.vid.size.w = 640;
                param.enc_fmt.det.vid.size.h = 480;
                param.enc_fmt.det.vid.fps.num = 15;
                param.enc_fmt.det.vid.fps.denum = 1;
                param.enc_fmt.det.vid.avg_bps = 512000;
                param.enc_fmt.det.vid.max_bps = 1024000;
                param.dec_fmt.det.vid.size.w = 640;
                param.dec_fmt.det.vid.size.h = 480;
                param.dec_fmt.det.vid.fps.num = 30;
                param.dec_fmt.det.vid.fps.denum = 1;
                pjsua_vid_codec_set_param(&codecs[i].codec_id, &param);
            }

            if (cid.startsWith(QStringLiteral("H264/97"), Qt::CaseInsensitive)) {
                pjsua_vid_codec_set_priority(&codecs[i].codec_id, 250);
            } else if (cid.startsWith(QStringLiteral("H264"), Qt::CaseInsensitive)) {
                pjsua_vid_codec_set_priority(&codecs[i].codec_id, 245);
            } else if (cid.startsWith(QStringLiteral("VP8"), Qt::CaseInsensitive)) {
                pjsua_vid_codec_set_priority(&codecs[i].codec_id, 240);
            }
        }
    }

    void attachRemoteVideoSlot(pjsua_conf_port_id decSlot) {
        if (decSlot == PJSUA_INVALID_ID) {
            return;
        }
        SipEngine* eng = owner;
        remoteVideoSink.attachToConfSlot(decSlot, QStringLiteral("qt-remote-video"), [eng](const QImage& frame) {
            if (!eng) {
                return;
            }
            QMetaObject::invokeMethod(
                eng,
                [eng, frame]() { emit eng->remoteVideoFrame(frame); },
                Qt::QueuedConnection);
        });
    }

    void attachLocalVideoSlot(pjsua_conf_port_id previewSlot) {
        if (previewSlot == PJSUA_INVALID_ID) {
            return;
        }
        SipEngine* eng = owner;
        localVideoSink.attachToConfSlot(previewSlot, QStringLiteral("qt-local-video"), [eng](const QImage& frame) {
            if (!eng) {
                return;
            }
            QMetaObject::invokeMethod(
                eng,
                [eng, frame]() { emit eng->localVideoFrame(frame); },
                Qt::QueuedConnection);
        });
    }

    void applyAudioLevelsToSlot(pjsua_conf_port_id callAudSlot) {
        const float effectiveMic = micMuted ? 0.0f : std::clamp(micGain, 0.0f, 2.0f);
        const float effectiveSpk = std::clamp(speakerGain, 0.0f, 2.0f);
        pjsua_conf_adjust_rx_level(0, effectiveMic);
        pjsua_conf_adjust_tx_level(0, effectiveSpk);
        if (callAudSlot != PJSUA_INVALID_ID) {
            pjsua_conf_adjust_tx_level(callAudSlot, effectiveMic);
            pjsua_conf_adjust_rx_level(callAudSlot, effectiveSpk);
        }
    }

    QString normalizeSipUri(const QString& input) const {
        QString uri = extractBareSipUri(input);
        if (uri.isEmpty()) {
            return {};
        }
        if (uri.startsWith(QStringLiteral("sip:"), Qt::CaseInsensitive) ||
            uri.startsWith(QStringLiteral("sips:"), Qt::CaseInsensitive)) {
            if (config.useTcp && !uri.contains(QStringLiteral("transport="), Qt::CaseInsensitive)) {
                uri += QStringLiteral(";transport=tcp");
            }
            return uri;
        }
        if (uri.contains(QLatin1Char('@'))) {
            uri = QStringLiteral("sip:%1").arg(uri);
            if (config.useTcp && !uri.contains(QStringLiteral("transport="), Qt::CaseInsensitive)) {
                uri += QStringLiteral(";transport=tcp");
            }
            return uri;
        }

        const QString host = config.registrarHost.trimmed().isEmpty() ? QStringLiteral("127.0.0.1") : config.registrarHost.trimmed();
        const int port = config.registrarPort > 0 ? config.registrarPort : 5060;
        uri = QStringLiteral("sip:%1@%2:%3").arg(uri, host).arg(port);
        if (config.useTcp) {
            uri += QStringLiteral(";transport=tcp");
        }
        return uri;
    }

    bool setupAccount(const AccountConfig& cfg) {
        if (accId != PJSUA_INVALID_ID) {
            pjsua_acc_del(accId);
            accId = PJSUA_INVALID_ID;
            registered = false;
        }

        // Apply global RFC 3581 rport & UDP/TCP switch preferences
        pjsip_cfg()->endpt.disable_rport = cfg.enableRport ? PJ_FALSE : PJ_TRUE;
        pjsip_cfg()->endpt.disable_tcp_switch = cfg.useTcp ? PJ_FALSE : PJ_TRUE;

        pjsua_acc_config accCfg;
        pjsua_acc_config_default(&accCfg);

        const QString user = cfg.username.trimmed().isEmpty() ? QStringLiteral("3001") : cfg.username.trimmed();
        const QString host = cfg.registrarHost.trimmed().isEmpty() ? QStringLiteral("127.0.0.1") : cfg.registrarHost.trimmed();
        const int regPort = cfg.registrarPort > 0 ? cfg.registrarPort : 5060;

        // Backing UTF-8 buffers kept alive until pjsua_acc_add returns
        QByteArray idUtf8;
        QByteArray regUriUtf8;
        QByteArray userUtf8 = user.toUtf8();
        QByteArray passUtf8 = cfg.password.toUtf8();
        QByteArray turnSrvUtf8 = cfg.turnServer.trimmed().toUtf8();
        QByteArray turnUserUtf8 = cfg.turnUser.trimmed().toUtf8();
        QByteArray turnPassUtf8 = cfg.turnPass.toUtf8();

        if (cfg.p2pMode) {
            const QString idStr = QStringLiteral("sip:%1@%2:%3").arg(user, localIp).arg(boundUdpPort);
            idUtf8 = idStr.toUtf8();
            accCfg.id = pj_str(idUtf8.data());
            accCfg.reg_uri = pj_str(const_cast<char*>(""));
            accCfg.transport_id = (cfg.useTcp && tcpTpId != PJSUA_INVALID_ID) ? tcpTpId : udpTpId;
            accCfg.allow_contact_rewrite = PJ_FALSE;
            accCfg.allow_via_rewrite = PJ_FALSE;
            accCfg.ka_interval = 0;
        } else {
            const QString idStr = (regPort == 5060)
                                      ? QStringLiteral("sip:%1@%2").arg(user, host)
                                      : QStringLiteral("sip:%1@%2:%3").arg(user, host).arg(regPort);
            QString regStr = QStringLiteral("sip:%1:%2").arg(host).arg(regPort);
            if (cfg.useTcp) {
                regStr += QStringLiteral(";transport=tcp");
            }
            idUtf8 = idStr.toUtf8();
            regUriUtf8 = regStr.toUtf8();

            accCfg.id = pj_str(idUtf8.data());
            accCfg.reg_uri = pj_str(regUriUtf8.data());
            accCfg.reg_timeout = 300;
            accCfg.transport_id = (cfg.useTcp && tcpTpId != PJSUA_INVALID_ID) ? tcpTpId : udpTpId;

            accCfg.cred_count = 1;
            accCfg.cred_info[0].realm = pj_str(const_cast<char*>("*"));
            accCfg.cred_info[0].scheme = pj_str(const_cast<char*>("digest"));
            accCfg.cred_info[0].username = pj_str(userUtf8.data());
            accCfg.cred_info[0].data_type = PJSIP_CRED_DATA_PLAIN_PASSWD;
            accCfg.cred_info[0].data = pj_str(passUtf8.data());

            accCfg.allow_contact_rewrite = cfg.allowContactRewrite ? PJ_TRUE : PJ_FALSE;
            accCfg.contact_rewrite_method = PJSUA_CONTACT_REWRITE_ALWAYS_UPDATE;
            accCfg.allow_via_rewrite = cfg.enableRport ? PJ_TRUE : PJ_FALSE;
            accCfg.ka_interval = cfg.keepAliveSec > 0 ? static_cast<unsigned>(cfg.keepAliveSec) : 0;
            accCfg.ka_data = pj_str(const_cast<char*>("\r\n"));
        }

        // ICE / STUN / TURN
        accCfg.ice_cfg_use = PJSUA_ICE_CONFIG_USE_CUSTOM;
        accCfg.ice_cfg.enable_ice = cfg.enableIce ? PJ_TRUE : PJ_FALSE;

        const bool hasStun = !cfg.stunServer.trimmed().isEmpty();
        accCfg.sip_stun_use = (hasStun && !cfg.p2pMode) ? PJSUA_STUN_USE_DEFAULT : PJSUA_STUN_USE_DISABLED;
        accCfg.media_stun_use = (hasStun && cfg.enableIce) ? PJSUA_STUN_USE_DEFAULT : PJSUA_STUN_USE_DISABLED;

        accCfg.turn_cfg_use = PJSUA_TURN_CONFIG_USE_CUSTOM;
        accCfg.turn_cfg.enable_turn = (cfg.enableTurn && !turnSrvUtf8.isEmpty()) ? PJ_TRUE : PJ_FALSE;
        if (accCfg.turn_cfg.enable_turn) {
            accCfg.turn_cfg.turn_server = pj_str(turnSrvUtf8.data());
            accCfg.turn_cfg.turn_conn_type = PJ_TURN_TP_UDP;
            accCfg.turn_cfg.turn_auth_cred.type = PJ_STUN_AUTH_CRED_STATIC;
            accCfg.turn_cfg.turn_auth_cred.data.static_cred.realm = pj_str(const_cast<char*>("*"));
            accCfg.turn_cfg.turn_auth_cred.data.static_cred.username = pj_str(turnUserUtf8.data());
            accCfg.turn_cfg.turn_auth_cred.data.static_cred.data_type = PJ_STUN_PASSWD_PLAIN;
            accCfg.turn_cfg.turn_auth_cred.data.static_cred.data = pj_str(turnPassUtf8.data());
        }

        // Update live BUPT Studio Cam overlay label to identify this SIP endpoint
        if (cfg.p2pMode) {
            setStudioTestCamLabel(QStringLiteral("P2P Endpoint %1@%2:%3").arg(user, localIp).arg(boundUdpPort));
        } else {
            setStudioTestCamLabel(QStringLiteral("SIP Endpoint %1@%2").arg(user, host));
        }

        // Video configuration: NEVER pop up external SDL windows!
        accCfg.vid_in_auto_show = PJ_FALSE;
        accCfg.vid_out_auto_transmit = cfg.enableVideo ? PJ_TRUE : PJ_FALSE;
        accCfg.vid_cap_dev = selectCaptureDevice(cfg.useColorbarSource, cfg.videoSourceMode);
        accCfg.vid_rend_dev = qtRenderDevId;

        // Bind/advertise clean local IP for non-ICE RTP/RTCP media (avoids VPN fake-IP 198.18.x.x).
        // When ICE is enabled, leave rtp_cfg.bound_addr as 0.0.0.0 so PJNATH gathers valid non-loopback
        // host candidates required by RFC 8445 alongside STUN srflx / TURN relay candidates.
        QByteArray rtpIpUtf8 = localIp.toUtf8();
        if (!cfg.enableIce) {
            if (isLoopbackHost(cfg.registrarHost)) {
                accCfg.rtp_cfg.bound_addr = pj_str(rtpIpUtf8.data());
                accCfg.rtp_cfg.public_addr = pj_str(rtpIpUtf8.data());
            } else if (!rtpIpUtf8.isEmpty() && localIp != QStringLiteral("127.0.0.1")) {
                accCfg.rtp_cfg.public_addr = pj_str(rtpIpUtf8.data());
            }
        }

        const pj_status_t status = pjsua_acc_add(&accCfg, PJ_TRUE, &accId);
        if (status != PJ_SUCCESS) {
            emitLog(QStringLiteral("ERROR"),
                    QStringLiteral("添加 SIP 账号失败: %1").arg(pjStatusToString(status)));
            return false;
        }

        if (cfg.p2pMode) {
            registered = false;
            emit owner->registrationStateChanged(false, 0, QStringLiteral("P2P 直连模式"));
        }

        emitLog(QStringLiteral("INFO"),
                QStringLiteral("SIP 账号就绪: %1 (视频采集设备 #%2, 渲染设备 #%3)")
                    .arg(QString::fromUtf8(idUtf8))
                    .arg(accCfg.vid_cap_dev)
                    .arg(accCfg.vid_rend_dev));
        return true;
    }

    void onStatsTimerTick() {
        if (!initialized) {
            return;
        }
        const int cid = currentCallId.load();
        if (cid == PJSUA_INVALID_ID || !pjsua_call_is_active(cid)) {
            return;
        }

        const QosSnapshot snap = statsCollector.collect(cid);
        emit owner->qosUpdated(snap);

        // Compute normalized TX (local mic) and RX (remote call audio) VU levels
        unsigned txLevel = 0;
        unsigned rxLevel = 0;
        pjsua_conf_get_signal_level(0, &txLevel, &rxLevel);

        unsigned callTx = 0;
        unsigned callRx = 0;
        pjsua_call_info ci;
        pj_bzero(&ci, sizeof(ci));
        if (pjsua_call_get_info(cid, &ci) == PJ_SUCCESS) {
            for (unsigned i = 0; i < ci.media_cnt; ++i) {
                if (ci.media[i].type == PJMEDIA_TYPE_AUDIO &&
                    ci.media[i].status == PJSUA_CALL_MEDIA_ACTIVE &&
                    ci.media[i].stream.aud.conf_slot != PJSUA_INVALID_ID) {
                    pjsua_conf_get_signal_level(ci.media[i].stream.aud.conf_slot, &callTx, &callRx);
                    break;
                }
            }
        }

        // Convert PJSIP 0..255 signal level into smooth perceptual 0.0..1.0 bar meter
        auto normalizeLevel = [](unsigned raw) -> float {
            if (raw == 0) {
                return 0.0f;
            }
            const float linear = std::min(1.0f, static_cast<float>(raw) / 255.0f);
            return std::min(1.0f, std::sqrt(linear) * 1.15f);
        };
        const float txNorm = micMuted ? 0.0f : normalizeLevel(std::max(rxLevel, callTx));
        const float rxNorm = normalizeLevel(std::max(txLevel, callRx));
        emit owner->audioLevelUpdated(txNorm, rxNorm);
    }
};

SipEngine::SipEngine(QObject* parent) : QObject(parent), m_impl(std::make_unique<Impl>()) {
    registerSipMetaTypes();
    m_impl->owner = this;
    m_impl->statsTimer = new QTimer(this);
    m_impl->statsTimer->setInterval(500);
    connect(m_impl->statsTimer, &QTimer::timeout, this, [this]() {
        if (m_impl) {
            m_impl->onStatsTimerTick();
        }
    });
}

SipEngine::~SipEngine() {
    shutdown();
}

bool SipEngine::initialize(const AccountConfig& cfg) {
    shutdown();

    m_impl->config = cfg;
    if (m_impl->forceNullAudio) {
        m_impl->config.useNullAudio = true;
    }

    pj_status_t status = pjsua_create();
    if (status != PJ_SUCCESS) {
        const QString err = QStringLiteral("pjsua_create 失败: %1").arg(pjStatusToString(status));
        emit logMessage(QStringLiteral("ERROR"), err);
        emit engineReady(false, err);
        return false;
    }

    {
        std::lock_guard<std::mutex> lock(g_engineMutex);
        g_activeEngine = this;
    }

    pjsua_config uaCfg;
    pjsua_config_default(&uaCfg);
    uaCfg.max_calls = 4;
    uaCfg.user_agent = pj_str(const_cast<char*>("BUPT-SipPhone/2.0 (PJSIP 2.18)"));
    uaCfg.nat_type_in_sdp = 1;
    uaCfg.force_lr = PJ_FALSE;
    uaCfg.stun_ignore_failure = PJ_TRUE;

    uaCfg.cb.on_reg_state2 = &Impl::onRegState2;
    uaCfg.cb.on_incoming_call = &Impl::onIncomingCall;
    uaCfg.cb.on_call_state = &Impl::onCallState;
    uaCfg.cb.on_call_media_state = &Impl::onCallMediaState;
    uaCfg.cb.on_call_media_event = &Impl::onCallMediaEvent;
    uaCfg.cb.on_pager2 = &Impl::onPager2;
    uaCfg.cb.on_pager_status2 = &Impl::onPagerStatus2;
    uaCfg.cb.on_nat_detect = &Impl::onNatDetect;
    uaCfg.cb.on_vid_conf_op_completed = &Impl::onVidConfOpCompleted;

    QByteArray stunUtf8 = cfg.stunServer.trimmed().toUtf8();
    if (!stunUtf8.isEmpty()) {
        uaCfg.stun_srv_cnt = 1;
        uaCfg.stun_srv[0] = pj_str(stunUtf8.data());
    }

    pjsua_logging_config logCfg;
    pjsua_logging_config_default(&logCfg);
    logCfg.level = 4;
    logCfg.console_level = 3;
    logCfg.cb = &Impl::onPjLog;

    pjsua_media_config medCfg;
    pjsua_media_config_default(&medCfg);
    medCfg.clock_rate = 16000;
    medCfg.snd_clock_rate = 16000;
    medCfg.ec_tail_len = m_impl->config.useNullAudio ? 0 : 100;
    medCfg.enable_ice = cfg.enableIce ? PJ_TRUE : PJ_FALSE;
    medCfg.vid_preview_enable_native = PJ_FALSE;

    QByteArray turnSrvUtf8 = cfg.turnServer.trimmed().toUtf8();
    QByteArray turnUserUtf8 = cfg.turnUser.trimmed().toUtf8();
    QByteArray turnPassUtf8 = cfg.turnPass.toUtf8();
    if (cfg.enableTurn && !turnSrvUtf8.isEmpty()) {
        medCfg.enable_turn = PJ_TRUE;
        medCfg.turn_server = pj_str(turnSrvUtf8.data());
        medCfg.turn_conn_type = PJ_TURN_TP_UDP;
        medCfg.turn_auth_cred.type = PJ_STUN_AUTH_CRED_STATIC;
        medCfg.turn_auth_cred.data.static_cred.realm = pj_str(const_cast<char*>("*"));
        medCfg.turn_auth_cred.data.static_cred.username = pj_str(turnUserUtf8.data());
        medCfg.turn_auth_cred.data.static_cred.data_type = PJ_STUN_PASSWD_PLAIN;
        medCfg.turn_auth_cred.data.static_cred.data = pj_str(turnPassUtf8.data());
    }

    status = pjsua_init(&uaCfg, &logCfg, &medCfg);
    if (status != PJ_SUCCESS) {
        const QString err = QStringLiteral("pjsua_init 失败: %1").arg(pjStatusToString(status));
        pjsua_destroy();
        {
            std::lock_guard<std::mutex> lock(g_engineMutex);
            if (g_activeEngine == this) {
                g_activeEngine = nullptr;
            }
        }
        emit logMessage(QStringLiteral("ERROR"), err);
        emit engineReady(false, err);
        return false;
    }

    // Register SIP packet sniffer BEFORE transport & registration so every packet is captured
    m_impl->sniffer.resetCounter();
    m_impl->sniffer.registerModule([this](const SipPacketRecord& rec) {
        QMetaObject::invokeMethod(
            this,
            [this, rec]() { emit sipPacketCaptured(rec); },
            Qt::QueuedConnection);
    });

    // Register headless cross-platform QtSink renderer and built-in BUPT Studio Cam capture source
    m_impl->qtRenderDevId = ensureQtNullRendererRegistered();
    if (m_impl->qtRenderDevId == PJMEDIA_VID_INVALID_DEV) {
        m_impl->qtRenderDevId = m_impl->findFallbackNullRenderer();
    }
    ensureStudioTestCamRegistered();

    // Configure audio device with automatic null-audio fallback
    if (m_impl->config.useNullAudio) {
        pjsua_set_null_snd_dev();
        emit logMessage(QStringLiteral("INFO"), QStringLiteral("已启用虚拟空音频设备 (Null Audio Mode)"));
    } else {
        pjmedia_aud_dev_info devs[32];
        unsigned devCnt = 32;
        const pj_status_t enumStatus = pjsua_enum_aud_devs(devs, &devCnt);
        if (enumStatus != PJ_SUCCESS || devCnt == 0) {
            pjsua_set_null_snd_dev();
            emit logMessage(QStringLiteral("WARN"), QStringLiteral("未检测到硬件音频设备，自动回退至虚拟空音频设备"));
        } else {
            int capDev = -1;
            int playDev = -1;
            if (pjsua_get_snd_dev(&capDev, &playDev) != PJ_SUCCESS) {
                if (pjsua_set_snd_dev(PJMEDIA_AUD_DEFAULT_CAPTURE_DEV, PJMEDIA_AUD_DEFAULT_PLAYBACK_DEV) != PJ_SUCCESS) {
                    pjsua_set_null_snd_dev();
                    emit logMessage(QStringLiteral("WARN"), QStringLiteral("打开默认硬件音频设备失败，自动回退至虚拟空音频设备"));
                }
            }
        }
    }

    // Configure H.264 / VP8 video codec parameters (640x480 @ 15fps, 512kbps)
    m_impl->configureVideoCodecs();

    // Resolve clean local IPv4 (loopback for local testbed, physical LAN IP for campus/LAN, skipping VPN 198.18.x.x)
    const bool loopbackTarget = isLoopbackHost(cfg.registrarHost);
    m_impl->localIp = resolveLocalIpv4(cfg.registrarHost);
    QByteArray bindIpUtf8 = m_impl->localIp.toUtf8();

    // Create UDP SIP transport
    pjsua_transport_config udpCfg;
    pjsua_transport_config_default(&udpCfg);
    udpCfg.port = (cfg.localUdpPort > 0) ? static_cast<unsigned>(cfg.localUdpPort) : 0;
    if (loopbackTarget) {
        udpCfg.bound_addr = pj_str(bindIpUtf8.data());
        udpCfg.public_addr = pj_str(bindIpUtf8.data());
    } else if (!bindIpUtf8.isEmpty() && m_impl->localIp != QStringLiteral("127.0.0.1")) {
        udpCfg.public_addr = pj_str(bindIpUtf8.data());
    }

    status = pjsua_transport_create(PJSIP_TRANSPORT_UDP, &udpCfg, &m_impl->udpTpId);
    if (status != PJ_SUCCESS && cfg.localUdpPort > 0) {
        emit logMessage(QStringLiteral("WARN"),
                        QStringLiteral("UDP 端口 %1 占用，回退为自动端口").arg(cfg.localUdpPort));
        udpCfg.port = 0;
        status = pjsua_transport_create(PJSIP_TRANSPORT_UDP, &udpCfg, &m_impl->udpTpId);
    }
    if (status != PJ_SUCCESS) {
        const QString err = QStringLiteral("创建 UDP SIP 传输失败: %1").arg(pjStatusToString(status));
        shutdown();
        emit engineReady(false, err);
        return false;
    }

    pjsua_transport_info tpInfo;
    pj_bzero(&tpInfo, sizeof(tpInfo));
    if (pjsua_transport_get_info(m_impl->udpTpId, &tpInfo) == PJ_SUCCESS) {
        m_impl->boundUdpPort = static_cast<int>(tpInfo.local_name.port);
    } else {
        m_impl->boundUdpPort = cfg.localUdpPort;
    }

    // Optionally create TCP transport (when TCP requested)
    if (cfg.useTcp) {
        pjsua_transport_config tcpCfg;
        pjsua_transport_config_default(&tcpCfg);
        tcpCfg.port = (cfg.localUdpPort > 0) ? static_cast<unsigned>(cfg.localUdpPort) : 0;
        if (loopbackTarget) {
            tcpCfg.bound_addr = pj_str(bindIpUtf8.data());
            tcpCfg.public_addr = pj_str(bindIpUtf8.data());
        } else if (!bindIpUtf8.isEmpty() && m_impl->localIp != QStringLiteral("127.0.0.1")) {
            tcpCfg.public_addr = pj_str(bindIpUtf8.data());
        }
        if (pjsua_transport_create(PJSIP_TRANSPORT_TCP, &tcpCfg, &m_impl->tcpTpId) != PJ_SUCCESS) {
            tcpCfg.port = 0;
            pjsua_transport_create(PJSIP_TRANSPORT_TCP, &tcpCfg, &m_impl->tcpTpId);
        }
    }

    status = pjsua_start();
    if (status != PJ_SUCCESS) {
        const QString err = QStringLiteral("pjsua_start 失败: %1").arg(pjStatusToString(status));
        shutdown();
        emit engineReady(false, err);
        return false;
    }

    m_impl->initialized = true;

    if (!m_impl->setupAccount(m_impl->config)) {
        const QString err = QStringLiteral("初始化 SIP 账号配置失败");
        shutdown();
        emit engineReady(false, err);
        return false;
    }

    m_impl->statsTimer->start();

    const QString readyMsg = QStringLiteral("PJSIP 2.18 引擎已就绪 (本地端点 %1)")
                                 .arg(localSipUri());
    emit logMessage(QStringLiteral("INFO"), readyMsg);
    emit engineReady(true, readyMsg);
    return true;
}

void SipEngine::shutdown() {
    if (!m_impl) {
        return;
    }

    if (m_impl->statsTimer) {
        m_impl->statsTimer->stop();
    }

    const bool wasInit = m_impl->initialized;
    m_impl->initialized = false;
    m_impl->registered = false;

    if (wasInit) {
        ensurePjThreadRegistered();
        stopCallRecording();
        togglePreview(false);
        m_impl->remoteVideoSink.detach();
        m_impl->localVideoSink.detach();
        pjsua_call_hangup_all();
        m_impl->sniffer.unregisterModule();
        unregisterStudioTestCam();
        unregisterQtNullRenderer();
    }

    {
        std::lock_guard<std::mutex> lock(g_engineMutex);
        if (g_activeEngine == this) {
            g_activeEngine = nullptr;
        }
    }

    if (wasInit) {
        pjsua_destroy();
    }

    m_impl->remoteVideoSink.releaseAllRetiredPools();
    m_impl->localVideoSink.releaseAllRetiredPools();
    m_impl->statsCollector.reset();

    m_impl->accId = PJSUA_INVALID_ID;
    m_impl->udpTpId = PJSUA_INVALID_ID;
    m_impl->tcpTpId = PJSUA_INVALID_ID;
    m_impl->boundUdpPort = 0;
    m_impl->currentCallId.store(PJSUA_INVALID_ID);
    m_impl->previewActive = false;
    m_impl->previewCapDev = PJMEDIA_VID_INVALID_DEV;
    m_impl->recorderId = PJSUA_INVALID_ID;
    m_impl->recorderSlot = PJSUA_INVALID_ID;
    m_impl->recorderCallId = PJSUA_INVALID_ID;
    m_impl->natProbePending = false;
}

bool SipEngine::applyAccountConfig(const AccountConfig& cfg) {
    AccountConfig nextCfg = cfg;
    if (m_impl->forceNullAudio) {
        nextCfg.useNullAudio = true;
    }

    const bool needsReinit =
        !m_impl->initialized ||
        (isLoopbackHost(nextCfg.registrarHost) != isLoopbackHost(m_impl->config.registrarHost)) ||
        (nextCfg.localUdpPort != m_impl->config.localUdpPort) ||
        (nextCfg.useTcp != m_impl->config.useTcp) ||
        (nextCfg.stunServer.trimmed() != m_impl->config.stunServer.trimmed()) ||
        (nextCfg.enableIce != m_impl->config.enableIce) ||
        (nextCfg.enableTurn != m_impl->config.enableTurn) ||
        (nextCfg.turnServer.trimmed() != m_impl->config.turnServer.trimmed()) ||
        (nextCfg.turnUser != m_impl->config.turnUser) ||
        (nextCfg.turnPass != m_impl->config.turnPass) ||
        (nextCfg.useNullAudio != m_impl->config.useNullAudio);

    if (needsReinit) {
        return initialize(nextCfg);
    }

    ensurePjThreadRegistered();
    m_impl->config = nextCfg;
    m_impl->localIp = resolveLocalIpv4(nextCfg.registrarHost);
    return m_impl->setupAccount(nextCfg);
}

void SipEngine::reregister() {
    if (!m_impl->initialized || m_impl->accId == PJSUA_INVALID_ID || m_impl->config.p2pMode) {
        return;
    }
    ensurePjThreadRegistered();
    const pj_status_t st = pjsua_acc_set_registration(m_impl->accId, PJ_TRUE);
    if (st != PJ_SUCCESS) {
        emit logMessage(QStringLiteral("WARN"),
                        QStringLiteral("重新注册请求失败: %1").arg(pjStatusToString(st)));
    }
}

void SipEngine::unregister() {
    if (!m_impl->initialized || m_impl->accId == PJSUA_INVALID_ID || m_impl->config.p2pMode) {
        return;
    }
    ensurePjThreadRegistered();
    pjsua_acc_set_registration(m_impl->accId, PJ_FALSE);
}

int SipEngine::makeCall(const QString& dstUri, bool withVideo) {
    if (!m_impl->initialized || m_impl->accId == PJSUA_INVALID_ID) {
        emit logMessage(QStringLiteral("ERROR"), QStringLiteral("引擎尚未初始化，无法发起呼叫"));
        return PJSUA_INVALID_ID;
    }
    ensurePjThreadRegistered();

    const QString normalized = m_impl->normalizeSipUri(dstUri);
    if (normalized.isEmpty()) {
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("目标 SIP URI 为空"));
        return PJSUA_INVALID_ID;
    }

    const bool enableVid = withVideo && m_impl->config.enableVideo;
    if (enableVid && !m_impl->previewActive) {
        togglePreview(true);
    }

    pjsua_call_setting callOpt;
    pjsua_call_setting_default(&callOpt);
    callOpt.aud_cnt = 1;
    callOpt.vid_cnt = enableVid ? 1 : 0;

    QByteArray uriUtf8 = normalized.toUtf8();
    pj_str_t pjUri = pj_str(uriUtf8.data());
    pjsua_call_id callId = PJSUA_INVALID_ID;

    const pj_status_t st = pjsua_call_make_call(m_impl->accId, &pjUri, &callOpt, nullptr, nullptr, &callId);
    if (st != PJ_SUCCESS) {
        emit logMessage(QStringLiteral("ERROR"),
                        QStringLiteral("发起呼叫 %1 失败: %2").arg(normalized, pjStatusToString(st)));
        return PJSUA_INVALID_ID;
    }

    m_impl->currentCallId.store(callId);
    emit logMessage(QStringLiteral("INFO"),
                    QStringLiteral("发起%1呼叫 -> %2 (Call #%3)")
                        .arg(enableVid ? QStringLiteral("视频") : QStringLiteral("语音"), normalized)
                        .arg(callId));
    return callId;
}

void SipEngine::answerCall(int callId, bool withVideo) {
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();
    const int targetId = (callId >= 0) ? callId : m_impl->currentCallId.load();
    if (targetId == PJSUA_INVALID_ID || !pjsua_call_is_active(targetId)) {
        return;
    }

    const bool enableVid = withVideo && m_impl->config.enableVideo;
    if (enableVid && !m_impl->previewActive) {
        togglePreview(true);
    }

    pjsua_call_setting callOpt;
    pjsua_call_setting_default(&callOpt);
    callOpt.aud_cnt = 1;
    callOpt.vid_cnt = enableVid ? 1 : 0;

    const pj_status_t st = pjsua_call_answer2(targetId, &callOpt, 200, nullptr, nullptr);
    if (st != PJ_SUCCESS) {
        emit logMessage(QStringLiteral("ERROR"),
                        QStringLiteral("接听呼叫 #%1 失败: %2").arg(targetId).arg(pjStatusToString(st)));
    } else {
        m_impl->currentCallId.store(targetId);
    }
}

void SipEngine::hangupCall(int callId) {
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();
    const int targetId = (callId >= 0) ? callId : m_impl->currentCallId.load();
    if (targetId == PJSUA_INVALID_ID) {
        return;
    }
    pjsua_call_hangup(targetId, 0, nullptr, nullptr);
}

void SipEngine::hangupAll() {
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();
    pjsua_call_hangup_all();
}

void SipEngine::setCallHold(int callId, bool hold) {
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();
    const int targetId = (callId >= 0) ? callId : m_impl->currentCallId.load();
    if (targetId == PJSUA_INVALID_ID || !pjsua_call_is_active(targetId)) {
        return;
    }

    const pj_status_t st = hold ? pjsua_call_set_hold(targetId, nullptr)
                                : pjsua_call_reinvite(targetId, PJSUA_CALL_UNHOLD, nullptr);
    if (st != PJ_SUCCESS) {
        emit logMessage(QStringLiteral("WARN"),
                        QStringLiteral("%1呼叫失败: %2")
                            .arg(hold ? QStringLiteral("保持") : QStringLiteral("恢复"),
                                 pjStatusToString(st)));
    } else {
        emit logMessage(QStringLiteral("INFO"),
                        QStringLiteral("已发送 re-INVITE %1通话 #%2")
                            .arg(hold ? QStringLiteral("保持") : QStringLiteral("恢复"))
                            .arg(targetId));
    }
}

void SipEngine::setMicMuted(bool muted) {
    m_impl->micMuted = muted;
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();
    const float level = muted ? 0.0f : std::clamp(m_impl->micGain, 0.0f, 2.0f);
    pjsua_conf_adjust_rx_level(0, level);

    const int cid = m_impl->currentCallId.load();
    if (cid != PJSUA_INVALID_ID && pjsua_call_is_active(cid)) {
        pjsua_call_info ci;
        pj_bzero(&ci, sizeof(ci));
        if (pjsua_call_get_info(cid, &ci) == PJ_SUCCESS) {
            for (unsigned i = 0; i < ci.media_cnt; ++i) {
                if (ci.media[i].type == PJMEDIA_TYPE_AUDIO &&
                    ci.media[i].stream.aud.conf_slot != PJSUA_INVALID_ID) {
                    pjsua_conf_adjust_tx_level(ci.media[i].stream.aud.conf_slot, level);
                }
            }
        }
    }
}

void SipEngine::setSpeakerVolume(float gain) {
    m_impl->speakerGain = std::clamp(gain, 0.0f, 2.0f);
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();
    pjsua_conf_adjust_tx_level(0, m_impl->speakerGain);

    const int cid = m_impl->currentCallId.load();
    if (cid != PJSUA_INVALID_ID && pjsua_call_is_active(cid)) {
        pjsua_call_info ci;
        pj_bzero(&ci, sizeof(ci));
        if (pjsua_call_get_info(cid, &ci) == PJ_SUCCESS) {
            for (unsigned i = 0; i < ci.media_cnt; ++i) {
                if (ci.media[i].type == PJMEDIA_TYPE_AUDIO &&
                    ci.media[i].stream.aud.conf_slot != PJSUA_INVALID_ID) {
                    pjsua_conf_adjust_rx_level(ci.media[i].stream.aud.conf_slot, m_impl->speakerGain);
                }
            }
        }
    }
}

void SipEngine::setMicVolume(float gain) {
    m_impl->micGain = std::clamp(gain, 0.0f, 2.0f);
    if (!m_impl->micMuted) {
        setMicMuted(false);
    }
}

void SipEngine::setVideoSending(int callId, bool enabled) {
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();
    const int targetId = (callId >= 0) ? callId : m_impl->currentCallId.load();
    if (targetId == PJSUA_INVALID_ID || !pjsua_call_is_active(targetId)) {
        return;
    }

    const int vidIdx = pjsua_call_get_vid_stream_idx(targetId);
    pjsua_call_vid_strm_op_param param;
    pjsua_call_vid_strm_op_param_default(&param);
    param.cap_dev = m_impl->selectCaptureDevice(m_impl->config.useColorbarSource);

    pj_status_t st = PJ_SUCCESS;
    if (vidIdx < 0) {
        if (enabled) {
            if (!m_impl->previewActive) {
                togglePreview(true);
            }
            st = pjsua_call_set_vid_strm(targetId, PJSUA_CALL_VID_STRM_ADD, &param);
        }
    } else {
        param.med_idx = vidIdx;
        st = pjsua_call_set_vid_strm(targetId,
                                     enabled ? PJSUA_CALL_VID_STRM_START_TRANSMIT
                                             : PJSUA_CALL_VID_STRM_STOP_TRANSMIT,
                                     &param);
    }

    if (st != PJ_SUCCESS) {
        emit logMessage(QStringLiteral("WARN"),
                        QStringLiteral("切换视频发送状态失败: %1").arg(pjStatusToString(st)));
    }
}

void SipEngine::togglePreview(bool enabled) {
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();

    if (!enabled) {
        m_impl->localVideoSink.detach();
        if (m_impl->previewActive && m_impl->previewCapDev != PJMEDIA_VID_INVALID_DEV) {
            pjsua_vid_preview_stop(m_impl->previewCapDev);
        }
        m_impl->previewActive = false;
        m_impl->previewCapDev = PJMEDIA_VID_INVALID_DEV;
        emit localVideoFrame(QImage());
        return;
    }

    const pjmedia_vid_dev_index capDev = m_impl->selectCaptureDevice(m_impl->config.useColorbarSource);
    if (capDev == PJMEDIA_VID_INVALID_DEV) {
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("没有可用的视频采集设备"));
        return;
    }

    if (m_impl->previewActive && m_impl->previewCapDev == capDev && m_impl->localVideoSink.isAttached()) {
        return;
    }

    if (m_impl->previewActive && m_impl->previewCapDev != PJMEDIA_VID_INVALID_DEV) {
        m_impl->localVideoSink.detach();
        pjsua_vid_preview_stop(m_impl->previewCapDev);
        m_impl->previewActive = false;
    }

    pjsua_vid_preview_param p;
    pjsua_vid_preview_param_default(&p);
    p.rend_id = m_impl->qtRenderDevId;
    p.show = PJ_FALSE;

    pj_status_t st = pjsua_vid_preview_start(capDev, &p);
    pjmedia_vid_dev_index activeDev = capDev;

    // Automatic fallback to BUPT Studio Cam (then Colorbar) if hardware camera is unavailable/locked
    if (st != PJ_SUCCESS && !m_impl->config.useColorbarSource) {
        const pjmedia_vid_dev_index fallbackDev = m_impl->selectCaptureDevice(true, QStringLiteral("studio"));
        if (fallbackDev != PJMEDIA_VID_INVALID_DEV && fallbackDev != capDev) {
            emit logMessage(QStringLiteral("WARN"),
                            QStringLiteral("打开物理摄像头失败 (%1)，自动回退至 BUPT Studio Cam 测试源")
                                .arg(pjStatusToString(st)));
            st = pjsua_vid_preview_start(fallbackDev, &p);
            if (st == PJ_SUCCESS) {
                activeDev = fallbackDev;
            }
        }
    }

    if (st != PJ_SUCCESS) {
        emit logMessage(QStringLiteral("WARN"),
                        QStringLiteral("启动本地视频预览失败: %1").arg(pjStatusToString(st)));
        return;
    }

    m_impl->previewCapDev = activeDev;
    m_impl->previewActive = true;

    const pjsua_conf_port_id previewSlot = pjsua_vid_preview_get_vid_conf_port(activeDev);
    if (previewSlot != PJSUA_INVALID_ID) {
        m_impl->attachLocalVideoSlot(previewSlot);
    }
}

void SipEngine::setUseColorbarVideo(bool useColorbar) {
    setVideoSourceMode(useColorbar ? QStringLiteral("studio") : QStringLiteral("camera"));
}

void SipEngine::setVideoSourceMode(const QString& mode) {
    const QString norm = mode.trimmed().toLower();
    if (norm == QStringLiteral("studio") ||
        norm == QStringLiteral("camera") ||
        norm == QStringLiteral("colorbar") ||
        norm == QStringLiteral("auto")) {
        m_impl->config.videoSourceMode = norm;
    } else {
        m_impl->config.videoSourceMode = QStringLiteral("auto");
    }
    m_impl->config.useColorbarSource =
        (m_impl->config.videoSourceMode == QStringLiteral("studio") ||
         m_impl->config.videoSourceMode == QStringLiteral("colorbar"));

    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();

    const pjmedia_vid_dev_index capDev =
        m_impl->selectCaptureDevice(m_impl->config.useColorbarSource, m_impl->config.videoSourceMode);
    if (m_impl->accId != PJSUA_INVALID_ID) {
        pj_pool_t* pool = pjsua_pool_create("acc-mod", 1024, 1024);
        if (pool) {
            pjsua_acc_config accCfg;
            if (pjsua_acc_get_config(m_impl->accId, pool, &accCfg) == PJ_SUCCESS) {
                accCfg.vid_cap_dev = capDev;
                pjsua_acc_modify(m_impl->accId, &accCfg);
            }
            pj_pool_release(pool);
        }
    }

    if (m_impl->previewActive) {
        togglePreview(false);
        togglePreview(true);
    }

    const int cid = m_impl->currentCallId.load();
    if (cid != PJSUA_INVALID_ID && pjsua_call_is_active(cid) && pjsua_call_get_vid_stream_idx(cid) >= 0) {
        pjsua_call_vid_strm_op_param param;
        pjsua_call_vid_strm_op_param_default(&param);
        param.cap_dev = capDev;
        pjsua_call_set_vid_strm(cid, PJSUA_CALL_VID_STRM_CHANGE_CAP_DEV, &param);
    }
}

void SipEngine::setUseNullAudio(bool useNullAudio) {
    m_impl->forceNullAudio = useNullAudio;
    m_impl->config.useNullAudio = useNullAudio;
    if (m_impl->initialized && useNullAudio) {
        ensurePjThreadRegistered();
        pjsua_set_null_snd_dev();
    }
}

bool SipEngine::sendDtmf(int callId, const QString& digits) {
    if (!m_impl->initialized || digits.isEmpty()) {
        return false;
    }
    ensurePjThreadRegistered();
    const int targetId = (callId >= 0) ? callId : m_impl->currentCallId.load();
    if (targetId == PJSUA_INVALID_ID || !pjsua_call_is_active(targetId)) {
        return false;
    }

    QByteArray digitsUtf8 = digits.toLatin1();
    pjsua_call_send_dtmf_param param;
    pjsua_call_send_dtmf_param_default(&param);
    param.method = PJSUA_DTMF_METHOD_RFC2833;
    param.digits = pj_str(digitsUtf8.data());

    pj_status_t st = pjsua_call_send_dtmf(targetId, &param);
    if (st != PJ_SUCCESS) {
        // Fallback to SIP INFO DTMF if remote did not negotiate RFC 2833 telephone-event
        param.method = PJSUA_DTMF_METHOD_SIP_INFO;
        st = pjsua_call_send_dtmf(targetId, &param);
    }
    if (st != PJ_SUCCESS) {
        emit logMessage(QStringLiteral("WARN"),
                        QStringLiteral("发送 DTMF '%1' 失败: %2").arg(digits, pjStatusToString(st)));
        return false;
    }
    emit logMessage(QStringLiteral("INFO"), QStringLiteral("已发送 DTMF 按键: %1").arg(digits));
    return true;
}

bool SipEngine::sendInstantMessage(const QString& dstUri, const QString& text) {
    if (!m_impl->initialized || m_impl->accId == PJSUA_INVALID_ID) {
        return false;
    }
    if (text.isEmpty()) {
        return false;
    }
    ensurePjThreadRegistered();

    const QString normalized = m_impl->normalizeSipUri(dstUri);
    if (normalized.isEmpty()) {
        return false;
    }

    QByteArray uriUtf8 = normalized.toUtf8();
    QByteArray bodyUtf8 = text.toUtf8();
    QByteArray mimeUtf8("text/plain; charset=UTF-8");

    pj_str_t pjTo = pj_str(uriUtf8.data());
    pj_str_t pjMime = pj_str(mimeUtf8.data());
    pj_str_t pjBody = pj_str(bodyUtf8.data());

    const pj_status_t st = pjsua_im_send(m_impl->accId, &pjTo, &pjMime, &pjBody, nullptr, nullptr);
    if (st != PJ_SUCCESS) {
        const QString err = pjStatusToString(st);
        emit logMessage(QStringLiteral("WARN"),
                        QStringLiteral("发送即时消息至 %1 失败: %2").arg(normalized, err));
        emit instantMessageStatus(normalized, false, err);
        return false;
    }
    return true;
}

bool SipEngine::startCallRecording(int callId, const QString& wavPath) {
    if (!m_impl->initialized || wavPath.trimmed().isEmpty()) {
        return false;
    }
    ensurePjThreadRegistered();
    stopCallRecording();

    const int targetId = (callId >= 0) ? callId : m_impl->currentCallId.load();
    if (targetId == PJSUA_INVALID_ID || !pjsua_call_is_active(targetId)) {
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("当前无活跃通话，无法开始录音"));
        return false;
    }

    QByteArray pathUtf8 = wavPath.toUtf8();
    pj_str_t pjPath = pj_str(pathUtf8.data());
    pjsua_recorder_id recId = PJSUA_INVALID_ID;
    const pj_status_t st = pjsua_recorder_create(&pjPath, 0, nullptr, 0, 0, &recId);
    if (st != PJ_SUCCESS) {
        emit logMessage(QStringLiteral("ERROR"),
                        QStringLiteral("创建 WAV 录音文件失败 (%1): %2").arg(wavPath, pjStatusToString(st)));
        return false;
    }

    const pjsua_conf_port_id recSlot = pjsua_recorder_get_conf_port(recId);
    if (recSlot == PJSUA_INVALID_ID) {
        pjsua_recorder_destroy(recId);
        return false;
    }

    // Record both local mic (slot 0) and remote call audio slot into one WAV file
    pjsua_conf_connect(0, recSlot);
    pjsua_call_info ci;
    pj_bzero(&ci, sizeof(ci));
    if (pjsua_call_get_info(targetId, &ci) == PJ_SUCCESS) {
        for (unsigned i = 0; i < ci.media_cnt; ++i) {
            if (ci.media[i].type == PJMEDIA_TYPE_AUDIO &&
                ci.media[i].stream.aud.conf_slot != PJSUA_INVALID_ID) {
                pjsua_conf_connect(ci.media[i].stream.aud.conf_slot, recSlot);
            }
        }
    }

    m_impl->recorderId = recId;
    m_impl->recorderSlot = recSlot;
    m_impl->recorderCallId = targetId;
    emit logMessage(QStringLiteral("INFO"), QStringLiteral("开始通话 WAV 录音: %1").arg(wavPath));
    return true;
}

void SipEngine::stopCallRecording() {
    if (!m_impl || m_impl->recorderId == PJSUA_INVALID_ID) {
        return;
    }
    if (m_impl->initialized) {
        ensurePjThreadRegistered();
        if (m_impl->recorderSlot != PJSUA_INVALID_ID) {
            pjsua_conf_disconnect(0, m_impl->recorderSlot);
            if (m_impl->recorderCallId != PJSUA_INVALID_ID && pjsua_call_is_active(m_impl->recorderCallId)) {
                pjsua_call_info ci;
                pj_bzero(&ci, sizeof(ci));
                if (pjsua_call_get_info(m_impl->recorderCallId, &ci) == PJ_SUCCESS) {
                    for (unsigned i = 0; i < ci.media_cnt; ++i) {
                        if (ci.media[i].type == PJMEDIA_TYPE_AUDIO &&
                            ci.media[i].stream.aud.conf_slot != PJSUA_INVALID_ID) {
                            pjsua_conf_disconnect(ci.media[i].stream.aud.conf_slot, m_impl->recorderSlot);
                        }
                    }
                }
            }
        }
        pjsua_recorder_destroy(m_impl->recorderId);
        emit logMessage(QStringLiteral("INFO"), QStringLiteral("已停止通话 WAV 录音"));
    }
    m_impl->recorderId = PJSUA_INVALID_ID;
    m_impl->recorderSlot = PJSUA_INVALID_ID;
    m_impl->recorderCallId = PJSUA_INVALID_ID;
}

void SipEngine::runNatDetection() {
    if (!m_impl->initialized) {
        NatProbeResult res;
        res.success = false;
        res.natType = QStringLiteral("引擎未就绪");
        res.mappedAddress = QStringLiteral("-");
        res.detail = QStringLiteral("请先初始化 SIP 引擎后再执行 NAT 探测");
        res.recommendation = natTypeToRecommendation(res.natType, false);
        emit natProbeFinished(res);
        return;
    }

    ensurePjThreadRegistered();

    const QString stunSpec = m_impl->config.stunServer.trimmed().isEmpty()
                                 ? QStringLiteral("127.0.0.1:3478")
                                 : m_impl->config.stunServer.trimmed();

    QString mappedAddr;
    QString stunDetail;
    const bool stunOk = queryStunMappedAddress(stunSpec, &mappedAddr, &stunDetail);

    m_impl->natProbeMappedAddr = mappedAddr;
    m_impl->natProbeStunDetail = stunDetail;
    m_impl->natProbeStunOk = stunOk;

    const pj_status_t st = pjsua_detect_nat_type();
    if (st == PJ_SUCCESS) {
        m_impl->natProbePending = true;
        // Safety fallback timer in case STUN server doesn't support RFC 3489 Change-Request
        QTimer::singleShot(1600, this, [this]() {
            if (!m_impl || !m_impl->natProbePending) {
                return;
            }
            m_impl->natProbePending = false;
            NatProbeResult out;
            out.success = m_impl->natProbeStunOk;
            out.mappedAddress = m_impl->natProbeMappedAddr.isEmpty() ? QStringLiteral("未知") : m_impl->natProbeMappedAddr;
            if (m_impl->natProbeStunOk) {
                out.natType = m_impl->natProbeMappedAddr.startsWith(QStringLiteral("127."))
                                  ? QStringLiteral("Open / Loopback (RFC 5389 STUN Binding 成功)")
                                  : QStringLiteral("NAT 映射已探测 (RFC 5389 STUN Binding)");
            } else {
                out.natType = QStringLiteral("STUN 不可达");
            }
            out.detail = m_impl->natProbeStunDetail;
            out.recommendation = natTypeToRecommendation(out.natType, out.success);
            emit natProbeFinished(out);
        });
        return;
    }

    // Direct RFC 5389 result when PJSIP had no global STUN server configured at init time
    NatProbeResult out;
    out.success = stunOk;
    out.mappedAddress = mappedAddr.isEmpty() ? QStringLiteral("未知") : mappedAddr;
    if (stunOk) {
        out.natType = mappedAddr.startsWith(QStringLiteral("127."))
                          ? QStringLiteral("Open / Loopback (RFC 5389 STUN Binding 成功)")
                          : QStringLiteral("NAT 映射已探测 (RFC 5389 STUN Binding)");
    } else {
        out.natType = QStringLiteral("探测失败");
    }
    out.detail = QStringLiteral("%1 | PJSIP detect_nat: %2").arg(stunDetail, pjStatusToString(st));
    out.recommendation = natTypeToRecommendation(out.natType, out.success);
    emit natProbeFinished(out);
}

QStringList SipEngine::listAudioDevices() const {
    QStringList out;
    if (!m_impl->initialized) {
        return out;
    }
    ensurePjThreadRegistered();
    pjmedia_aud_dev_info devs[64];
    unsigned count = 64;
    if (pjsua_enum_aud_devs(devs, &count) == PJ_SUCCESS) {
        for (unsigned i = 0; i < count; ++i) {
            out.append(QStringLiteral("[%1] %2 (%3, in:%4/out:%5)")
                           .arg(i)
                           .arg(QString::fromUtf8(devs[i].name))
                           .arg(QString::fromUtf8(devs[i].driver))
                           .arg(devs[i].input_count)
                           .arg(devs[i].output_count));
        }
    }
    return out;
}

QStringList SipEngine::listVideoDevices() const {
    QStringList out;
    if (!m_impl->initialized) {
        return out;
    }
    ensurePjThreadRegistered();
    const unsigned count = pjsua_vid_dev_count();
    for (unsigned i = 0; i < count; ++i) {
        pjmedia_vid_dev_info info;
        if (pjsua_vid_dev_get_info(static_cast<pjmedia_vid_dev_index>(i), &info) == PJ_SUCCESS) {
            QString dir;
            if ((info.dir & PJMEDIA_DIR_CAPTURE) && (info.dir & PJMEDIA_DIR_RENDER)) {
                dir = QStringLiteral("cap+rend");
            } else if (info.dir & PJMEDIA_DIR_CAPTURE) {
                dir = QStringLiteral("capture");
            } else if (info.dir & PJMEDIA_DIR_RENDER) {
                dir = QStringLiteral("render");
            }
            out.append(QStringLiteral("[%1] %2 [%3][%4]")
                           .arg(i)
                           .arg(QString::fromUtf8(info.name))
                           .arg(QString::fromUtf8(info.driver))
                           .arg(dir));
        }
    }
    return out;
}

QStringList SipEngine::listCodecs() const {
    QStringList out;
    if (!m_impl->initialized) {
        return out;
    }
    ensurePjThreadRegistered();

    pjsua_codec_info codecs[64];
    unsigned count = 64;
    if (pjsua_enum_codecs(codecs, &count) == PJ_SUCCESS) {
        for (unsigned i = 0; i < count; ++i) {
            out.append(QStringLiteral("AUDIO: %1 (prio=%2)")
                           .arg(pjStrToQString(codecs[i].codec_id))
                           .arg(codecs[i].priority));
        }
    }

    count = 64;
    if (pjsua_vid_enum_codecs(codecs, &count) == PJ_SUCCESS) {
        for (unsigned i = 0; i < count; ++i) {
            out.append(QStringLiteral("VIDEO: %1 (prio=%2)")
                           .arg(pjStrToQString(codecs[i].codec_id))
                           .arg(codecs[i].priority));
        }
    }
    return out;
}

QString SipEngine::localSipUri() const {
    const QString user = m_impl->config.username.trimmed().isEmpty() ? QStringLiteral("3001") : m_impl->config.username.trimmed();
    if (m_impl->boundUdpPort > 0) {
        return QStringLiteral("sip:%1@%2:%3").arg(user, m_impl->localIp).arg(m_impl->boundUdpPort);
    }
    return QStringLiteral("sip:%1@%2").arg(user, m_impl->localIp);
}

int SipEngine::currentCallId() const {
    return m_impl->currentCallId.load();
}

int SipEngine::boundUdpPort() const {
    return m_impl->boundUdpPort;
}

bool SipEngine::isInitialized() const {
    return m_impl->initialized;
}

bool SipEngine::isRegistered() const {
    return m_impl->registered;
}

bool SipEngine::isMicMuted() const {
    return m_impl->micMuted;
}

bool SipEngine::isRecording() const {
    return m_impl->recorderId != PJSUA_INVALID_ID;
}

bool SipEngine::isPreviewActive() const {
    return m_impl->previewActive;
}

AccountConfig SipEngine::activeConfig() const {
    return m_impl->config;
}

}  // namespace bupt
