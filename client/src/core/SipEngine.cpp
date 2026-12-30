#include "SipEngine.h"

#include "MediaStatsCollector.h"
#include "SipPacketSniffer.h"
#include "StudioTestCam.h"
#include "StunProbe.h"
#include "VideoFrameSink.h"

#include <QByteArray>
#include <QDateTime>
#include <QHostAddress>
#include <QPointer>
#include <QFileInfo>
#include <QMetaObject>
#include <QNetworkInterface>
#include <QRegularExpression>
#include <QTimer>
#include <QUdpSocket>

#include <pjsua-lib/pjsua.h>

// PJSIP's runtime setting is documented in pjsip/sip_config.h.
extern "C" pj_bool_t pjsip_include_allow_hdr_in_dlg;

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

bool isLoopbackHost(const QString& host) {
    const QString h = host.trimmed();
    return QHostAddress(h).isLoopback() ||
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

    const QHostAddress target(targetHost);
    if (target.protocol() == QAbstractSocket::IPv4Protocol) {
        // Ask the OS which local route it would use, without sending a UDP datagram.
        QUdpSocket route;
        route.connectToHost(target, 5060);
        const auto address = route.localAddress();
        if (address.toIPv4Address() && !address.isLoopback() && !isVirtualOrTunnelIpv4({}, address)) {
            return address.toString();
        }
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

QString configError(const AccountConfig& cfg) {
    if (!QRegularExpression(QStringLiteral(R"(^[A-Za-z0-9_.+*%~!'-]{1,128}$)")).match(cfg.username).hasMatch() ||
        cfg.displayName.contains(QRegularExpression(QStringLiteral(R"([\x00-\x1f])")))) {
        return QStringLiteral("请检查分机号和显示名，不能包含换行符");
    }
    if (cfg.localUdpPort < 0 || cfg.localUdpPort > 65535 || cfg.registrarPort <= 0 || cfg.registrarPort > 65535) {
        return QStringLiteral("SIP 端口超出范围");
    }
    if (!cfg.p2pMode && !QRegularExpression(QStringLiteral("^[A-Za-z0-9_.-]+$")).match(cfg.registrarHost).hasMatch()) {
        return QStringLiteral("请输入注册服务器 IPv4 地址或域名，端口单独填写");
    }
    if (!cfg.localAddress.isEmpty()) {
        const QHostAddress ip(cfg.localAddress);
        if (ip.protocol() != QAbstractSocket::IPv4Protocol || !QNetworkInterface::allAddresses().contains(ip)) {
            return QStringLiteral("本机没有此 IPv4 地址，请留空自动选择或重新选择网卡");
        }
    }
    if (cfg.enableTurn && (!cfg.enableIce || cfg.turnServer.trimmed().isEmpty() || cfg.turnUser.trimmed().isEmpty() ||
                           cfg.turnPass.isEmpty())) return QStringLiteral("TURN 需要 ICE、服务器地址和登录凭据");
    if (cfg.forceRelay && !cfg.enableTurn) return QStringLiteral("强制中继需要启用 TURN");
    for (const auto& server : {cfg.stunServer, cfg.enableTurn ? cfg.turnServer : QString()}) {
        if (server.isEmpty()) continue;
        const auto match = QRegularExpression(QStringLiteral(R"(^[a-zA-Z0-9_.-]+(?::([0-9]{1,5}))?$)")).match(server);
        if (!match.hasMatch() || (!match.captured(1).isEmpty() &&
            (match.captured(1).toInt() <= 0 || match.captured(1).toInt() > 65535))) {
            return QStringLiteral("STUN 和 TURN 地址应为主机名或 IPv4，可附有效端口");
        }
    }
    if (!QStringList{"auto", "opus", "pcmu", "pcma"}.contains(cfg.audioCodec) ||
        !QStringList{"h264", "vp8"}.contains(cfg.videoCodec))
        return QStringLiteral("音频可选 auto、opus、pcmu 或 pcma，视频可选 h264 或 vp8");
    if (!QStringList{"auto", "studio", "camera", "colorbar"}.contains(cfg.videoSourceMode))
        return QStringLiteral("视频源可选 auto、studio、camera 或 colorbar");
    if (cfg.audioFile.toUtf8().size() >= PJ_MAXPATH)
        return QStringLiteral("WAV 测试音路径过长，请移到较短的目录（完整路径须小于 %1 字节）").arg(PJ_MAXPATH);
    if (!cfg.audioFile.isEmpty() && (!cfg.useNullAudio || !QFileInfo(cfg.audioFile).isFile())) {
        return QStringLiteral("WAV 测试音源需要有效文件和 --null-audio");
    }
    return {};
}

}  // namespace

struct SipEngine::Impl {
    SipEngine* owner = nullptr;
    AccountConfig config;
    bool created = false;
    bool initialized = false;
    // PJSUA worker callbacks only enqueue against this instance. After destroy
    // joins the workers, deleting the receiver also discards late events.
    QObject* dispatch = nullptr;
    pjsua_player_id playerId = PJSUA_INVALID_ID;
    pjsua_conf_port_id micSlot = 0;
    std::shared_ptr<std::atomic_bool> localFramePending;
    std::shared_ptr<std::atomic_bool> remoteFramePending;
    bool registered = false;
    // Owned by the Qt thread. Final callbacks are queued to this stack's dispatch object.
    bool registrationPending = false;
    qint64 registrationDeadline = 0;
    qint64 registrationStartedAt = 0;
    qint64 requestSentAt = 0;
    QString registerCseq;
    bool challenged = false;
    bool expired = false;
    quintptr registrationTransport = 0;
    bool explicitUnregister = false;
    bool registeredBefore = false;
    bool routeLost = false;
    qint64 nextRouteCheck = 0;
    QString candidateAddress;

    void beginRegister(bool renew) {
        if (registrationPending) return;
        registrationPending = true;
        registrationStartedAt = QDateTime::currentMSecsSinceEpoch();
        requestSentAt = 0;
        registerCseq.clear();
        challenged = false;
        explicitUnregister = !renew;
        emit owner->registrationStarted(renew);
    }

    void invalidateRegistration(const QString& reason, int code = 0) {
        registered = false;
        expired = true;
        registrationDeadline = 0;
        registrationTransport = 0;
        emit owner->registrationStateChanged(false, code, reason);
    }

    void checkRoute() {
        if (!initialized || !config.isVps() || !config.localAddress.isEmpty() ||
            explicitUnregister || config.password.isEmpty()) return;
        const auto now = QDateTime::currentMSecsSinceEpoch();
        if (now < nextRouteCheck) return;
        nextRouteCheck = now + 2000;
        const auto routed = resolveLocalIpv4(config.registrarHost);
        if (routed == localIp && !routeLost) {
            candidateAddress.clear();
            return;
        }
        if (!SipEngine::isOwnIpv4(localIp) && !routeLost) {
            routeLost = true;
            invalidateRegistration(QStringLiteral("本机网络地址已变更"));
        }
        if (QHostAddress(routed).isLoopback() || currentCallId.load() != PJSUA_INVALID_ID) return;
        if (candidateAddress != routed) {
            candidateAddress = routed;
            return;
        }
        // The transport is explicitly bound to the old IP. Re-registering
        // that same socket cannot move it from Wi-Fi to a hotspot.
        nextRouteCheck = now + 10000;
        emit owner->networkRebindNeeded();
    }

    void observeRegistration(const SipPacketRecord& rec) {
        if (!initialized || config.p2pMode || !rec.cseq.endsWith(" REGISTER", Qt::CaseInsensitive)) return;
        // PJSIP refreshes via its own timer. These REGISTERs do not go through
        // requestRegistration(). Retransmissions must not restart our clock.
        if (rec.outgoing && !rec.response) {
            if (!registrationPending) beginRegister(true);
            if (registerCseq != rec.cseq) {
                requestSentAt = rec.epochMs;
                registerCseq = rec.cseq;
            }
        } else if (!rec.outgoing && rec.response && registrationPending && registerCseq == rec.cseq) {
            const auto code = rec.methodOrStatus.left(3).toInt();
            if (code == 401 || code == 407) challenged = true;
        }
    }

    AudioRoute audioRoute = AudioRoute::Unavailable;
    bool micMuted = false;
    float micGain = 1.0f;
    float speakerGain = 1.0f;

    pjsua_acc_id accId = PJSUA_INVALID_ID;
    pjsua_transport_id udpTpId = PJSUA_INVALID_ID;
    pjsua_transport_id tcpTpId = PJSUA_INVALID_ID;
    int boundSipPort = 0;
    QString localIp = QStringLiteral("127.0.0.1");

    std::atomic_bool videoAllowed{false};
    std::atomic_bool cameraConsent{false};
    // Only the UI thread owns this state. The user may cancel the request
    // while the previous offer/answer exchange or TURN allocation completes.
    struct VideoUpgrade {
        int call = PJSUA_INVALID_ID;
        qint64 deadline = 0;
        qint64 retryAt = 0;
        int attempts = 0;
        bool inFlight = false;
        bool openedPreview = false;
        bool callee = false;
    } upgrade;
    static constexpr int StartingOutgoing = -2;
    std::atomic<int> currentCallId{PJSUA_INVALID_ID};
    pjmedia_vid_dev_index qtRenderDevId = PJMEDIA_VID_INVALID_DEV;
    pjmedia_vid_dev_index previewCapDev = PJMEDIA_VID_INVALID_DEV;
    bool previewActive = false;

    pjsua_recorder_id recorderId = PJSUA_INVALID_ID;
    pjsua_conf_port_id recorderSlot = PJSUA_INVALID_ID;
    int recorderCallId = PJSUA_INVALID_ID;

    QPointer<StunProbe> probe;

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
        if (level > 1) return; // Do not turn routine stack warnings into UI notifications.
        // An automatic refresh may win the race with a click. Keep the raw log
        // on stderr and let the in-flight REGISTER report its actual outcome.
        if (msg.contains("Unable to create/send REGISTER") && msg.contains("PJSIP_EBUSY")) return;
        // Re-INVITE contention is handled by the per-call request below.
        if (msg.contains("another media operation is in progress") ||
            (msg.contains("Unable to create re-INVITE") && msg.contains("PJ_EINVALIDOP"))) return;
        QMetaObject::invokeMethod(
            eng->m_impl->dispatch,
            [eng, lvlStr, msg]() { emit eng->logMessage(lvlStr, msg); },
            Qt::QueuedConnection);
    }

    static void onTransportState(pjsip_transport* tp, pjsip_transport_state state,
                                 const pjsip_transport_state_info*) {
        auto* eng = activeEngine();
        if (!eng || !tp || state != PJSIP_TP_STATE_DISCONNECTED) return;
        const auto transport = reinterpret_cast<quintptr>(tp);
        QMetaObject::invokeMethod(eng->m_impl->dispatch, [eng, transport] {
            auto& impl = *eng->m_impl;
            if (impl.config.useTcp && impl.registered && impl.registrationTransport == transport &&
                !impl.explicitUnregister)
                impl.invalidateRegistration(QStringLiteral("SIP TCP 连接已断开"));
        }, Qt::QueuedConnection);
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
        unsigned ttl = 0;
        quintptr transport = 0;
        const auto receivedAt = QDateTime::currentMSecsSinceEpoch();
        if (info && info->cbparam) {
            const auto& response = *info->cbparam;
            ttl = response.expiration;
            if (response.rdata)
                transport = reinterpret_cast<quintptr>(response.rdata->tp_info.transport);
            statusCode = response.code;
            reason = response.status == PJ_SUCCESS ? pjStrToQString(response.reason) : pjStatusToString(response.status);
            // A successful removal also returns 200. ai.expires can be the
            // unsigned "not specified" sentinel after the binding disappears.
            isReg = info->renew && !response.is_unreg && response.status == PJ_SUCCESS &&
                    statusCode >= 200 && statusCode < 300 && response.expiration > 0;
        } else if (pjsua_acc_get_info(accId, &ai) == PJ_SUCCESS) {
            ttl = ai.expires;
            statusCode = static_cast<int>(ai.status);
            reason = pjStrToQString(ai.status_text);
            isReg = ai.status >= 200 && ai.status < 300 && ai.expires > 0 &&
                    ai.expires != PJSIP_REGC_EXPIRATION_NOT_SPECIFIED;
        }

        QMetaObject::invokeMethod(
            eng->m_impl->dispatch,
            [eng, isReg, statusCode, reason, ttl, transport, receivedAt, accId]() {
                auto& impl = *eng->m_impl;
                if (impl.accId != accId || !impl.initialized) return;
                const bool valid = isReg && ttl > 0 && ttl != PJSIP_REGC_EXPIRATION_NOT_SPECIFIED;
                // The server may already have processed the first copy of a
                // retransmitted request. Never extend a lease by the retry time.
                const auto base = impl.requestSentAt > 0 ? qMin(impl.requestSentAt, receivedAt) : receivedAt;
                // A lost UDP renewal reply does not cancel the prior binding.
                // Retain only the time left on the last confirmed lease.
                const bool uncertain = impl.config.isVps() && !impl.config.useTcp && !impl.explicitUnregister &&
                                       statusCode == 408 && !valid && eng->isRegistered();
                if (!uncertain)
                    impl.registrationDeadline = valid ? base + qint64(ttl) * 1000 : 0;
                impl.registrationTransport = valid ? transport : 0;
                impl.registered = !impl.routeLost && (valid || uncertain) &&
                                  impl.registrationDeadline > QDateTime::currentMSecsSinceEpoch();
                impl.expired = !impl.registered && (valid || impl.expired || impl.registeredBefore) &&
                               !impl.explicitUnregister;
                impl.registeredBefore = impl.registered || (!impl.explicitUnregister && impl.registeredBefore);
                impl.registrationPending = false;
                impl.registrationStartedAt = impl.requestSentAt = 0;
                impl.challenged = false;
                emit eng->registrationStateChanged(impl.registered, statusCode, reason);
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
        QString remoteUri, remoteContact;
        bool hasVideo = false;
        if (pjsua_call_get_info(callId, &ci) == PJ_SUCCESS) {
            remoteUri = pjStrToQString(ci.remote_info);
            remoteContact = pjStrToQString(ci.remote_contact);
            hasVideo = (ci.rem_offerer && ci.rem_vid_cnt > 0);
        }

        int idle = PJSUA_INVALID_ID;
        if (!eng->m_impl->currentCallId.compare_exchange_strong(idle, callId)) {
            pjsua_call_answer(callId, 486, nullptr, nullptr);
            return;
        }
        QMetaObject::invokeMethod(
            eng->m_impl->dispatch,
            [eng, callId, remoteUri, remoteContact, hasVideo]() {
                if (eng->m_impl->currentCallId.load() == callId && pjsua_call_is_active(callId))
                    emit eng->incomingCall(callId, replyUri(remoteUri, remoteContact, eng->m_impl->config), hasVideo);
            },
            Qt::QueuedConnection);
        pjsua_call_answer(callId, 180, nullptr, nullptr);
    }

    void cancelUpgrade(const QString& reason = {}) {
        if (upgrade.call < 0) return;
        const bool closePreview = upgrade.openedPreview;
        upgrade = {};
        cameraConsent.store(false);
        if (closePreview && previewActive) owner->togglePreview(false);
        if (!reason.isEmpty()) emit owner->logMessage(QStringLiteral("WARN"), reason);
    }

    static void onCallTransaction(pjsua_call_id id, pjsip_transaction* tsx, pjsip_event* event) {
        auto* eng = activeEngine();
        if (!eng || !tsx || tsx->role != PJSIP_ROLE_UAC ||
            tsx->method.id != PJSIP_INVITE_METHOD || tsx->status_code < 300 ||
            (tsx->state != PJSIP_TSX_STATE_COMPLETED && tsx->state != PJSIP_TSX_STATE_TERMINATED))
            return;
        const int code = tsx->status_code;
        if (code == 401 || code == 407) return; // Digest challenge
        const bool registrationRequired = code == 403 &&
            pjStrToQString(tsx->status_text).contains("Registration required", Qt::CaseInsensitive);
        const bool finalResponse = event && event->body.tsx_state.type == PJSIP_EVENT_RX_MSG;
        if (tsx->state == PJSIP_TSX_STATE_TERMINATED && !finalResponse && code != 408) return;
        QMetaObject::invokeMethod(eng->m_impl->dispatch, [eng, id, code, registrationRequired] {
            auto& impl = *eng->m_impl;
            if (registrationRequired && impl.config.isVps() && !impl.explicitUnregister) {
                impl.invalidateRegistration(QStringLiteral("服务器要求重新注册"), 403);
                if (!impl.registrationPending) eng->reregister();
            }
            if (impl.upgrade.call != id || !impl.upgrade.inFlight || id != eng->currentCallId()) return;
            if ((code == 491 || registrationRequired) && impl.upgrade.attempts < 2) {
                impl.upgrade.inFlight = false;
                impl.upgrade.retryAt = QDateTime::currentMSecsSinceEpoch() + (impl.upgrade.callee ? 1250 : 3100);
                return;
            }
            const QString what = code == 480 ? QStringLiteral("对方暂时离线，请等对方重新注册") :
                                 code == 488 ? QStringLiteral("对方未能建立视频通道，请检查对方的中继连接") :
                                 code == 408 ? QStringLiteral("对方未及时回应视频请求") :
                                               QStringLiteral("对方未接受视频请求");
            impl.cancelUpgrade(QStringLiteral("%1（%2），保留语音通话").arg(what).arg(code));
        }, Qt::QueuedConnection);
    }

    void advanceUpgrade() {
        const int id = upgrade.call;
        if (id < 0 || !initialized) return;
        if (id != currentCallId.load() || !pjsua_call_is_active(id)) {
            cancelUpgrade();
            return;
        }
        if (owner->isVideoSending()) {
            upgrade = {};
            return;
        }
        const auto now = QDateTime::currentMSecsSinceEpoch();
        if (now >= upgrade.deadline) {
            cancelUpgrade(QStringLiteral("视频协商超时，已保留语音。请确认两端在线后再开启视频"));
            return;
        }
        if (now < upgrade.retryAt) return;
        pjsua_call_info ci{};
        if (pjsua_call_get_info(id, &ci) != PJ_SUCCESS || ci.state != PJSIP_INV_STATE_CONFIRMED) return;
        // PJSUA 2.18 refuses another offer while provisional streams are
        // being added. Never submit a second offer while the first is live.
        if (ci.prov_media_cnt > ci.media_cnt) return;
        for (unsigned i = 0; i < ci.media_cnt; ++i) {
            const auto& media = ci.media[i];
            if (media.type == PJMEDIA_TYPE_AUDIO && media.status != PJSUA_CALL_MEDIA_ACTIVE) return;
            if (media.type == PJMEDIA_TYPE_VIDEO && media.status == PJSUA_CALL_MEDIA_ACTIVE &&
                (media.dir & PJMEDIA_DIR_ENCODING)) {
                startAuthorizedVideo(id);
                return;
            }
        }
        if (upgrade.inFlight || (config.isVps() && !owner->isRegistered())) return;
        pjsua_call_setting offer;
        pjsua_call_setting_default(&offer);
        offer.aud_cnt = 1;
        offer.txt_cnt = 0;
        offer.vid_cnt = 1;
        offer.flag |= PJSUA_CALL_SET_MEDIA_DIR;
        for (auto& direction : offer.media_dir) direction = PJMEDIA_DIR_ENCODING_DECODING;
        const auto st = pjsua_call_reinvite2(id, &offer, nullptr);
        if (st == PJ_SUCCESS || st == PJ_EPENDING) {
            upgrade.inFlight = true;
            ++upgrade.attempts;
        } else if (st == PJ_EINVALIDOP || st == PJ_EBUSY || st == PJSIP_EBUSY) {
            upgrade.retryAt = now + 700;
        } else {
            cancelUpgrade(QStringLiteral("无法发起视频协商，保留语音。%1").arg(pjStatusToString(st)));
        }
    }

    void startAuthorizedVideo(int callId) {
        // The account never auto-connects a camera. Every new or recreated
        // stream (ICE update, hold, re-INVITE) passes through this check.
        if (!initialized || !cameraConsent.load() || currentCallId.load() != callId) return;
        pjsua_call_info info{};
        if (pjsua_call_get_info(callId, &info) != PJ_SUCCESS ||
            info.state != PJSIP_INV_STATE_CONFIRMED) return;
        for (unsigned i = 0; i < info.media_cnt; ++i) {
            const auto& media = info.media[i];
            if (media.type != PJMEDIA_TYPE_VIDEO || !(media.dir & PJMEDIA_DIR_ENCODING) ||
                media.status != PJSUA_CALL_MEDIA_ACTIVE || media.stream.vid.enc_slot < 0) continue;
            pjsua_vid_conf_port_info port{};
            if (pjsua_vid_conf_get_port_info(media.stream.vid.enc_slot, &port) != PJ_SUCCESS ||
                port.transmitter_cnt) continue;
            pjsua_call_vid_strm_op_param param;
            pjsua_call_vid_strm_op_param_default(&param);
            param.med_idx = media.index;
            const auto st = pjsua_call_set_vid_strm(callId, PJSUA_CALL_VID_STRM_START_TRANSMIT, &param);
            if (st != PJ_SUCCESS) emitLog(QStringLiteral("WARN"),
                QStringLiteral("视频发送尚未启动，%1").arg(pjStatusToString(st)));
        }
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

        QMetaObject::invokeMethod(
            eng->m_impl->dispatch,
            [eng, callId, stateText, sipStatus, remoteUri, active, disconnected]() {
                auto& impl = *eng->m_impl;
                if (impl.currentCallId.load() != callId) return;
                if (disconnected) {
                    impl.cancelUpgrade();
                    impl.remoteFramePending.reset();
                    impl.remoteVideoSink.detach();
                    if (impl.cameraConsent.load() && !impl.config.usesVirtualSource()) eng->togglePreview(false);
                    impl.cameraConsent.store(false);
                    impl.currentCallId.store(PJSUA_INVALID_ID);
                    if (eng->m_impl->recorderCallId == callId) {
                        eng->stopCallRecording();
                    }
                    eng->m_impl->statsCollector.reset();
                    emit eng->audioLevelUpdated(0.0f, 0.0f);
                }
                if (active) impl.startAuthorizedVideo(callId);
                emit eng->callStateChanged(callId, stateText, sipStatus, remoteUri, active, disconnected);
            },
            Qt::QueuedConnection);
    }

    // Called only for forced-relay UDP accounts. Each m-line has a single
    // relay candidate and RTCP mux. SSRC and bandwidth hints are optional.
    static void compactRelaySdp(pjsua_call_id, pjmedia_sdp_session* sdp,
                                pj_pool_t*, const pjmedia_sdp_session* remote) {
        if (!sdp) return;
        sdp->bandw_count = 0;
        sdp->name = pj_str(const_cast<char*>("-"));
        for (unsigned i=0; i<sdp->media_count; ++i) {
            auto* m = sdp->media[i];
            if (!m || !m->desc.port) continue;
            m->bandw_count = 0;
            pjmedia_sdp_media_remove_all_attr(m, "ssrc");
            // A new offer would otherwise advertise every codec and clock
            // rate again. Keep the first (preferred) audio/video payload.
            // For answers let PJSIP select the match from the remote offer.
            if (remote || m->desc.fmt_count < 2 ||
                (pj_stricmp2(&m->desc.media, "audio") && pj_stricmp2(&m->desc.media, "video")))
                continue;
            const auto pt = m->desc.fmt[0];
            unsigned kept = 0;
            for (unsigned j=0; j<m->attr_count; ++j) {
                auto* attr = m->attr[j];
                if (!pj_stricmp2(&attr->name, "rtpmap") || !pj_stricmp2(&attr->name, "fmtp") ||
                    !pj_stricmp2(&attr->name, "rtcp-fb")) {
                    const auto& v = attr->value;
                    if (v.slen && v.ptr[0] != '*' && (v.slen <= pt.slen ||
                        v.ptr[pt.slen] != ' ' || pj_strncmp(&v, &pt, pt.slen) != 0))
                        continue;
                }
                m->attr[kept++] = attr;
            }
            m->attr_count = kept;
            m->desc.fmt_count = 1;
        }
    }

    static void onRxOffer(pjsua_call_id callId, const pjmedia_sdp_session* offer, void*,
                          pjsip_status_code*, pjsua_call_setting* opt) {
        auto* eng = activeEngine();
        if (!eng || !offer || !opt || eng->m_impl->currentCallId.load() != callId) return;
        auto& impl = *eng->m_impl;
        opt->txt_cnt = 0;
        if (!impl.videoAllowed) {
            opt->vid_cnt = 0;
            return;
        }
        for (unsigned i = 0; i < offer->media_count && i < PJMEDIA_MAX_SDP_MEDIA; ++i) {
            const auto& desc = offer->media[i]->desc;
            if (desc.port == 0 || pj_stricmp2(&desc.media, "video")) continue;
            // A peer can offer video, but cannot turn on this endpoint's
            // camera after a voice answer or a manual stop.
            const bool send = impl.cameraConsent.load();
            const bool upgrade = !send && !opt->vid_cnt;
            opt->vid_cnt = 1;
            opt->flag |= PJSUA_CALL_SET_MEDIA_DIR;
            opt->media_dir[i] = send ? PJMEDIA_DIR_ENCODING_DECODING : PJMEDIA_DIR_DECODING;
            if (upgrade) {
                QMetaObject::invokeMethod(impl.dispatch, [eng, callId] {
                    if (eng->currentCallId() == callId) emit eng->videoOffered();
                }, Qt::QueuedConnection);
            }
            break;
        }
    }

    static void onCallMediaState(pjsua_call_id callId) {
        SipEngine* eng = activeEngine();
        if (!eng || !eng->m_impl) {
            return;
        }

        QMetaObject::invokeMethod(eng->m_impl->dispatch, [eng, callId]() {
            auto& impl = *eng->m_impl;
            if (!impl.initialized || impl.currentCallId.load() != callId || !pjsua_call_is_active(callId)) return;
            pjsua_call_info ci{};
            if (pjsua_call_get_info(callId, &ci) != PJ_SUCCESS) return;

            bool audio = false, video = false, localHold = false, remoteHold = false;
            pjsua_conf_port_id decoder = PJSUA_INVALID_ID;
            for (unsigned i = 0; i < ci.media_cnt; ++i) {
                const auto& media = ci.media[i];
                if (media.type == PJMEDIA_TYPE_AUDIO) {
                    localHold |= media.status == PJSUA_CALL_MEDIA_LOCAL_HOLD;
                    remoteHold |= media.status == PJSUA_CALL_MEDIA_REMOTE_HOLD;
                    const auto slot = media.stream.aud.conf_slot;
                    if (media.status != PJSUA_CALL_MEDIA_ACTIVE || slot == PJSUA_INVALID_ID) continue;
                    impl.applyAudioLevels();
                    const auto rx = pjsua_conf_connect(slot, 0);
                    const auto tx = pjsua_conf_connect(impl.micSlot, slot);
                    audio = rx == PJ_SUCCESS && tx == PJ_SUCCESS;
                    if (!audio) {
                        emit eng->logMessage(QStringLiteral("WARN"), QStringLiteral("音频桥未接通，请检查设备和麦克风权限 (%1)")
                            .arg(pjStatusToString(rx != PJ_SUCCESS ? rx : tx)));
                    }
                    if (impl.recorderSlot != PJSUA_INVALID_ID) {
                        pjsua_conf_connect(slot, impl.recorderSlot);
                        pjsua_conf_connect(impl.micSlot, impl.recorderSlot);
                    }
                } else if (media.type == PJMEDIA_TYPE_VIDEO && media.dir != PJMEDIA_DIR_NONE &&
                           (media.status == PJSUA_CALL_MEDIA_ACTIVE || media.status == PJSUA_CALL_MEDIA_REMOTE_HOLD)) {
                    // PJSUA reports a negotiated recvonly stream as REMOTE_HOLD.
                    // The audio stream is authoritative for whole-call hold.
                    video = true;
                    if (media.dir & PJMEDIA_DIR_DECODING) decoder = media.stream.vid.dec_slot;
                }
            }
            if (!localHold && !remoteHold) impl.startAuthorizedVideo(callId);
            if (decoder != PJSUA_INVALID_ID) {
                impl.attachRemoteVideoSlot(decoder);
            } else {
                impl.remoteFramePending.reset();
                impl.remoteVideoSink.detach();
                emit eng->remoteVideoFrame({});
            }
            emit eng->callMediaStateChanged(callId, audio, video, localHold, remoteHold);
        }, Qt::QueuedConnection);
    }

    static void onCallMediaEvent(pjsua_call_id callId, unsigned medIdx, pjmedia_event* event) {
        SipEngine* eng = activeEngine();
        if (!eng || !event) {
            return;
        }
        if (event->type == PJMEDIA_EVENT_FMT_CHANGED) {
            QMetaObject::invokeMethod(
                eng->m_impl->dispatch,
                [eng, callId, medIdx]() {
                    if (eng->m_impl->currentCallId.load() != callId || !eng->m_impl->initialized || !pjsua_call_is_active(callId)) {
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
                         pjsip_rx_data* rdata,
                         pjsua_acc_id /*accId*/) {
        SipEngine* eng = activeEngine();
        if (!eng) {
            return;
        }
        const QString fromUri = from ? pjStrToQString(*from) : QString();
        // RFC 3428 §4 forbids Contact on MESSAGE. In single-hop direct
        // mode a matching top Via sent-by preserves the peer listening port.
        QString viaHost;
        int viaPort = 0;
        if (rdata && rdata->msg_info.via) {
            auto* via = rdata->msg_info.via;
            if (!pjsip_msg_find_hdr(rdata->msg_info.msg, PJSIP_H_VIA, via->next)) {
                viaHost = pjStrToQString(via->sent_by.host);
                viaPort = via->sent_by.port;
            }
        }
        const QString text = body ? pjStrToQString(*body) : QString();
        const QString ts = QDateTime::currentDateTime().toString(QStringLiteral("HH:mm:ss"));
        QMetaObject::invokeMethod(
            eng->m_impl->dispatch,
            [eng, fromUri, viaHost, viaPort, text, ts]() {
                const auto& config = eng->m_impl->config;
                auto sender = replyUri(fromUri, {}, config);
                if (config.p2pMode && !viaHost.isEmpty() && viaPort > 0 && viaPort <= 65535 &&
                    sender.endsWith(QLatin1Char('@') + viaHost, Qt::CaseInsensitive))
                    sender += QStringLiteral(":%1").arg(viaPort);
                emit eng->instantMessageReceived(sender, text, ts);
            },
            Qt::QueuedConnection);
    }

    static void onPagerStatus2(pjsua_call_id /*callId*/,
                               const pj_str_t* to,
                               const pj_str_t* /*body*/,
                               void* userData,
                               pjsip_status_code status,
                               const pj_str_t* reason,
                               pjsip_tx_data* /*tdata*/,
                               pjsip_rx_data* /*rdata*/,
                               pjsua_acc_id /*accId*/) {
        SipEngine* eng = activeEngine();
        if (!eng) {
            return;
        }
        if (status < 200) return;
        const auto token = reinterpret_cast<quintptr>(userData);
        const QString toUri = to ? pjStrToQString(*to) : QString();
        const bool ok = (status >= 200 && status < 300);
        const QString reasonStr = reason ? pjStrToQString(*reason) : QString::number(static_cast<int>(status));
        QMetaObject::invokeMethod(
            eng->m_impl->dispatch,
            [eng, token, toUri, ok, reasonStr]() { emit eng->instantMessageStatus(token, toUri, ok, reasonStr); },
            Qt::QueuedConnection);
    }

    static void onDtmf(pjsua_call_id callId, const pjsua_dtmf_info* info) {
        auto* eng = activeEngine();
        if (!eng || !info) return;
        const QString digit(QChar::fromLatin1(static_cast<char>(info->digit)));
        const QString method = info->method == PJSUA_DTMF_METHOD_SIP_INFO ? QStringLiteral("SIP INFO")
                                                                          : QStringLiteral("RTP telephone-event");
        QMetaObject::invokeMethod(eng->m_impl->dispatch, [eng, callId, digit, method] {
            if (eng->m_impl->currentCallId.load() == callId) emit eng->dtmfReceived(callId, digit, method);
        }, Qt::QueuedConnection);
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
            dispatch,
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
            return PJMEDIA_VID_INVALID_DEV;
        };

        if (mode == QStringLiteral("colorbar")) {
            return pickFirst({colorbarActive, colorbarAny, studioCam, nullCap});
        }
        if (mode == QStringLiteral("studio")) {
            return pickFirst({studioCam, colorbarActive, colorbarAny, nullCap});
        }
        if (mode == QStringLiteral("camera")) {
            return pickFirst({realCam, studioCam, colorbarActive, colorbarAny, nullCap});
        }

        // "auto" mode: useColorbar (e.g. --colorbar) prefers BUPT Studio Cam first
        if (useColorbar) {
            return pickFirst({studioCam, colorbarActive, colorbarAny, nullCap});
        }
        return pickFirst({realCam, studioCam, colorbarActive, colorbarAny, nullCap});
    }

    // Raise a preferred implementation without disabling interoperability.
    // Dynamic RTP payload numbers come from each SDP negotiation.
    void configureCodecs() {
        if (config.audioCodec != QStringLiteral("auto")) {
            pjsua_codec_info audio[64];
            unsigned n = 64;
            bool applied = false;
            if (pjsua_enum_codecs(audio, &n) == PJ_SUCCESS) {
                for (unsigned i = 0; i < n; ++i) {
                    if (!pjStrToQString(audio[i].codec_id).startsWith(config.audioCodec + '/', Qt::CaseInsensitive))
                        continue;
                    applied = pjsua_codec_set_priority(&audio[i].codec_id, 254) == PJ_SUCCESS;
                    break;
                }
            }
            if (!applied) emitLog(QStringLiteral("WARN"), QStringLiteral("首选音频编码不可用，保留默认顺序"));
        }
        pjsua_codec_info codecs[32];
        unsigned count = 32;
        if (pjsua_vid_enum_codecs(codecs, &count) != PJ_SUCCESS) {
            return;
        }
        bool firstH264 = true;
        for (unsigned i = 0; i < count; ++i) {
            const QString cid = pjStrToQString(codecs[i].codec_id);
            pjmedia_vid_codec_param param;
            pj_bzero(&param, sizeof(param));
            if (pjsua_vid_codec_get_param(&codecs[i].codec_id, &param) == PJ_SUCCESS) {
                param.enc_fmt.det.vid.size.w = 640;
                param.enc_fmt.det.vid.size.h = 480;
                param.enc_fmt.det.vid.fps.num = 15;
                param.enc_fmt.det.vid.fps.denum = 1;
                param.enc_fmt.det.vid.avg_bps = config.useTurnTcp() ? 256000 : 512000;
                param.enc_fmt.det.vid.max_bps = config.useTurnTcp() ? 448000 : 1024000;
                param.dec_fmt.det.vid.size.w = 640;
                param.dec_fmt.det.vid.size.h = 480;
                param.dec_fmt.det.vid.fps.num = 30;
                param.dec_fmt.det.vid.fps.denum = 1;
                pjsua_vid_codec_set_param(&codecs[i].codec_id, &param);
            }

            if (cid.startsWith(QStringLiteral("H264/"), Qt::CaseInsensitive)) {
                pjsua_vid_codec_set_priority(&codecs[i].codec_id, firstH264 ? 250 : 245);
                firstH264 = false;
            } else if (cid.startsWith(QStringLiteral("VP8/"), Qt::CaseInsensitive)) {
                pjsua_vid_codec_set_priority(&codecs[i].codec_id, config.videoCodec == QStringLiteral("vp8") ? 254 : 240);
            }
        }
    }

    void attachVideoSlot(pjsua_conf_port_id slot, bool remote) {
        if (slot == PJSUA_INVALID_ID) return;
        auto& sink = remote ? remoteVideoSink : localVideoSink;
        auto& pending = remote ? remoteFramePending : localFramePending;
        pending = std::make_shared<std::atomic_bool>(false);
        const QString name = remote ? QStringLiteral("qt-remote-video") : QStringLiteral("qt-local-video");
        if (!sink.attachToConfSlot(slot, name, [this, token = pending, remote](const QImage& frame) {
            if (token->exchange(true)) return; // At most one frame waiting for the UI per stream.
            QMetaObject::invokeMethod(dispatch, [this, token, frame, remote] {
                token->store(false);
                if (token != (remote ? remoteFramePending : localFramePending)) return;
                if (remote) emit owner->remoteVideoFrame(frame);
                else emit owner->localVideoFrame(frame);
            }, Qt::QueuedConnection);
        })) emitLog(QStringLiteral("WARN"), QStringLiteral("无法连接视频帧接收端"));
    }

    void attachRemoteVideoSlot(pjsua_conf_port_id slot) { attachVideoSlot(slot, true); }
    void attachLocalVideoSlot(pjsua_conf_port_id slot) { attachVideoSlot(slot, false); }

    void applyAudioLevels() {
        // RX is input to the bridge, TX is output from it. Apply each gain once.
        pjsua_conf_adjust_rx_level(micSlot, micMuted ? 0.0f : micGain);
        pjsua_conf_adjust_tx_level(0, speakerGain);
    }

    QString normalizeSipUri(const QString& input) const {
        QString uri = dialUri(input, config);
        if (!uri.isEmpty() && config.useTcp) uri += QStringLiteral(";transport=tcp");
        return uri;
    }

    bool applyCaptureDevice(pjmedia_vid_dev_index device) {
        if (accId == PJSUA_INVALID_ID || device == PJMEDIA_VID_INVALID_DEV) return false;
        pj_pool_t* pool = pjsua_pool_create("acc-video", 1024, 1024);
        if (!pool) return false;
        pjsua_acc_config cfg;
        auto status = pjsua_acc_get_config(accId, pool, &cfg);
        if (status == PJ_SUCCESS && cfg.vid_cap_dev != device) {
            cfg.vid_cap_dev = device;
            status = pjsua_acc_modify(accId, &cfg);
        }
        pj_pool_release(pool);
        return status == PJ_SUCCESS;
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

        const auto identity = [&cfg](const QString& uri) {
            QString name = cfg.displayName.trimmed();
            if (name.isEmpty()) return uri.toUtf8();
            name.replace(QStringLiteral("\\"), QStringLiteral("\\\\"));
            name.replace(QStringLiteral("\""), QStringLiteral("\\\""));
            return QStringLiteral("\"%1\" <%2>").arg(name, uri).toUtf8();
        };

        if (cfg.p2pMode) {
            const QString idStr = QStringLiteral("sip:%1@%2:%3").arg(user, localIp).arg(boundSipPort);
            idUtf8 = identity(idStr);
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
            idUtf8 = identity(idStr);
            regUriUtf8 = regStr.toUtf8();

            accCfg.id = pj_str(idUtf8.data());
            accCfg.reg_uri = pj_str(regUriUtf8.data());
            accCfg.reg_timeout = cfg.useTurnTcp() ? 75 : 300;
            if (cfg.useTurnTcp()) {
                accCfg.reg_first_retry_interval = 2;
                accCfg.reg_retry_interval = 12;
                accCfg.reg_retry_random_interval = 2;
            }
            // Renew well before expiry. A missed response on a cellular link
            // must not consume the whole lifetime of the contact.
            if (cfg.isVps()) {
                accCfg.reg_timeout = 180;
                accCfg.reg_delay_before_refresh = 150;
                accCfg.reg_first_retry_interval = 2;
                accCfg.reg_retry_interval = 6;
                accCfg.reg_retry_random_interval = 1;
            }
            // Use the same checked send path for the first REGISTER and retries.
            // pjsua_acc_add itself does not propagate errors from an automatic send.
            accCfg.register_on_acc_add = PJ_FALSE;
            accCfg.transport_id = (cfg.useTcp && tcpTpId != PJSUA_INVALID_ID) ? tcpTpId : udpTpId;

            accCfg.cred_count = 1;
            accCfg.cred_info[0].realm = pj_str(const_cast<char*>("*"));
            accCfg.cred_info[0].scheme = pj_str(const_cast<char*>("digest"));
            accCfg.cred_info[0].username = pj_str(userUtf8.data());
            accCfg.cred_info[0].data_type = PJSIP_CRED_DATA_PLAIN_PASSWD;
            accCfg.cred_info[0].data = pj_str(passUtf8.data());

            accCfg.allow_contact_rewrite = cfg.allowContactRewrite ? PJ_TRUE : PJ_FALSE;
            accCfg.allow_via_rewrite = cfg.enableRport ? PJ_TRUE : PJ_FALSE;
            accCfg.ka_interval = cfg.keepAliveSec > 0 ? static_cast<unsigned>(cfg.keepAliveSec) : 0;
            if (cfg.isVps() && accCfg.ka_interval > 10) accCfg.ka_interval = 10;
            accCfg.ka_data = pj_str(const_cast<char*>("\r\n"));
        }

        // ICE / STUN / TURN
        accCfg.ice_cfg_use = PJSUA_ICE_CONFIG_USE_CUSTOM;
        accCfg.ice_cfg.enable_ice = cfg.enableIce ? PJ_TRUE : PJ_FALSE;

        const bool hasStun = !cfg.stunServer.trimmed().isEmpty() && !(cfg.isVps() && cfg.forceRelay && cfg.enableTurn);
        accCfg.sip_stun_use = (hasStun && !cfg.p2pMode && !cfg.useTurnTcp()) ? PJSUA_STUN_USE_DEFAULT : PJSUA_STUN_USE_DISABLED;
        accCfg.media_stun_use = (hasStun && cfg.enableIce) ? PJSUA_STUN_USE_DEFAULT : PJSUA_STUN_USE_DISABLED;

        if (cfg.forceRelay) {
            accCfg.ice_cfg.ice_max_host_cands = 0;
            accCfg.media_stun_use = PJSUA_STUN_USE_DISABLED;
        }

        if (!cfg.p2pMode && cfg.enableIce && cfg.enableTurn && cfg.forceRelay) {
            // Offer RTCP multiplexing. One allocation per media line keeps
            // the handshake small on cellular links.
            accCfg.enable_rtcp_mux = PJ_TRUE;
            accCfg.ice_cfg.ice_no_rtcp = PJ_TRUE;
            // With only one relayed candidate per media line, the selected
            // address normally equals the one already offered. Keep the
            // stack's re-offer on address changes, not on every ICE check.
            accCfg.ice_cfg.ice_always_update = PJ_FALSE;
            if (!cfg.useTcp) {
                accCfg.use_timer = PJSUA_SIP_TIMER_INACTIVE;
            }
            emitLog(QStringLiteral("INFO"), cfg.useTurnTcp() ?
                    QStringLiteral("仅用中继 · TURN/TCP · RTCP 复用") :
                    QStringLiteral("仅用中继 · TURN/UDP · RTCP 复用"));
        }
        accCfg.turn_cfg_use = PJSUA_TURN_CONFIG_USE_CUSTOM;
        accCfg.turn_cfg.enable_turn = (cfg.enableTurn && !turnSrvUtf8.isEmpty()) ? PJ_TRUE : PJ_FALSE;
        if (accCfg.turn_cfg.enable_turn) {
            accCfg.turn_cfg.turn_server = pj_str(turnSrvUtf8.data());
            accCfg.turn_cfg.turn_conn_type = cfg.useTurnTcp() ? PJ_TURN_TP_TCP : PJ_TURN_TP_UDP;
            accCfg.turn_cfg.turn_auth_cred.type = PJ_STUN_AUTH_CRED_STATIC;
            accCfg.turn_cfg.turn_auth_cred.data.static_cred.realm = pj_str(const_cast<char*>("*"));
            accCfg.turn_cfg.turn_auth_cred.data.static_cred.username = pj_str(turnUserUtf8.data());
            accCfg.turn_cfg.turn_auth_cred.data.static_cred.data_type = PJ_STUN_PASSWD_PLAIN;
            accCfg.turn_cfg.turn_auth_cred.data.static_cred.data = pj_str(turnPassUtf8.data());
        }

        // Update live BUPT Studio Cam overlay label to identify this SIP endpoint
        if (cfg.p2pMode) {
            setStudioTestCamLabel(QStringLiteral("P2P Endpoint %1@%2:%3").arg(user, localIp).arg(boundSipPort));
        } else {
            setStudioTestCamLabel(QStringLiteral("SIP Endpoint %1@%2").arg(user, host));
        }

        // Video configuration: NEVER pop up external SDL windows!
        accCfg.vid_in_auto_show = PJ_FALSE;
        accCfg.vid_out_auto_transmit = PJ_FALSE;  // See startAuthorizedVideo().
        accCfg.vid_cap_dev = selectCaptureDevice(cfg.useColorbarSource, cfg.videoSourceMode);
        if (cfg.enableVideo && accCfg.vid_cap_dev == PJMEDIA_VID_INVALID_DEV) {
            emitLog(QStringLiteral("ERROR"), QStringLiteral("所选视频源不可用，请更换视频源或禁用视频"));
            return false;
        }
        accCfg.vid_rend_dev = qtRenderDevId;

        // Bind/advertise clean local IP for non-ICE RTP/RTCP media (avoids VPN fake-IP 198.18.x.x).
        // When ICE is enabled, leave rtp_cfg.bound_addr as 0.0.0.0 so PJNATH gathers valid non-loopback
        // host candidates required by RFC 8445 alongside STUN srflx / TURN relay candidates.
        accCfg.rtp_cfg.port = 16000;
        accCfg.rtp_cfg.port_range = 8000;
        accCfg.rtp_cfg.randomize_port = PJ_TRUE;
        QByteArray rtpIpUtf8 = localIp.toUtf8();
        if (!cfg.enableIce) {
            accCfg.rtp_cfg.bound_addr = pj_str(rtpIpUtf8.data());
            accCfg.rtp_cfg.public_addr = pj_str(rtpIpUtf8.data());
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
        } else if (!cfg.password.isEmpty()) {
            owner->reregister();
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
        pjsua_conf_get_signal_level(micSlot, &txLevel, &rxLevel);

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
            if (m_impl->initialized && m_impl->registered && !isRegistered())
                m_impl->invalidateRegistration(QStringLiteral("注册有效期已到，未收到续注册确认"), 408);
            m_impl->checkRoute();
            m_impl->advanceUpgrade();
            m_impl->onStatsTimerTick();
        }
    });
}

SipEngine::~SipEngine() {
    shutdown();
}

QString SipEngine::detectLanIpv4(const QString& targetHost) {
    return resolveLocalIpv4(targetHost);
}

bool SipEngine::isOwnIpv4(const QString& address) {
    const QHostAddress ip(address.trimmed());
    return ip.protocol() == QAbstractSocket::IPv4Protocol && QNetworkInterface::allAddresses().contains(ip);
}

bool SipEngine::initialize(const AccountConfig& cfg) {
    const QString validation = configError(cfg);
    if (!validation.isEmpty()) {
        emit logMessage(QStringLiteral("ERROR"), validation);
        emit engineReady(false, validation);
        return false;
    }
    if (currentCallId() != PJSUA_INVALID_ID) {
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("请先结束当前通话再切换账号"));
        return false;
    }
    shutdown();

    m_impl->config = cfg;

    {
        std::lock_guard<std::mutex> lock(g_engineMutex);
        if (g_activeEngine) return false;
        m_impl->dispatch = new QObject(this);
        g_activeEngine = this;
    }
    pj_status_t status = pjsua_create();
    if (status != PJ_SUCCESS) {
        const QString err = QStringLiteral("pjsua_create 失败: %1").arg(pjStatusToString(status));
        shutdown();
        emit logMessage(QStringLiteral("ERROR"), err);
        emit engineReady(false, err);
        return false;
    }

    m_impl->created = true;

    pjsua_config uaCfg;
    pjsua_config_default(&uaCfg);
    // An unanswered call can remain in PJSUA after local hangup while the
    // INVITE transaction waits for a response. Allow it to drain without
    // blocking a new call. currentCallId still admits only one live call.
    uaCfg.max_calls = std::min<unsigned>(PJSUA_MAX_CALLS, 4u);
    uaCfg.user_agent = pj_str(const_cast<char*>("BUPT-SipPhone/" BUPT_VERSION " (PJSIP 2.18)"));
    // Keep UDP answers compact when relaying through a SIP proxy. Its
    // Via and Record-Route headers are echoed in the 200 response.
    const bool smallUdp = !cfg.p2pMode && !cfg.useTcp && cfg.enableIce &&
                          cfg.enableTurn && cfg.forceRelay;
    pjsip_cfg()->endpt.use_compact_form = smallUdp ? PJ_TRUE : PJ_FALSE;
    pjsip_include_allow_hdr_in_dlg = smallUdp ? PJ_FALSE : PJSIP_INCLUDE_ALLOW_HDR_IN_DLG;
    uaCfg.nat_type_in_sdp = smallUdp ? 0 : 1;
    if (smallUdp) {
        uaCfg.cb.on_call_sdp_created = &Impl::compactRelaySdp;
        uaCfg.user_agent = pj_str(const_cast<char*>("BUPT/" BUPT_VERSION));
    }
    uaCfg.force_lr = PJ_FALSE;
    uaCfg.stun_ignore_failure = PJ_TRUE;

    uaCfg.cb.on_reg_state2 = &Impl::onRegState2;
    uaCfg.cb.on_transport_state = &Impl::onTransportState;
    uaCfg.cb.on_incoming_call = &Impl::onIncomingCall;
    uaCfg.cb.on_call_state = &Impl::onCallState;
    uaCfg.cb.on_call_tsx_state = &Impl::onCallTransaction;
    m_impl->videoAllowed.store(cfg.enableVideo);
    m_impl->cameraConsent.store(false);
    uaCfg.cb.on_call_rx_offer = &Impl::onRxOffer;
    uaCfg.cb.on_call_media_state = &Impl::onCallMediaState;
    uaCfg.cb.on_call_media_event = &Impl::onCallMediaEvent;
    uaCfg.cb.on_pager2 = &Impl::onPager2;
    uaCfg.cb.on_pager_status2 = &Impl::onPagerStatus2;
    uaCfg.cb.on_dtmf_digit2 = &Impl::onDtmf;
    uaCfg.cb.on_vid_conf_op_completed = &Impl::onVidConfOpCompleted;

    QByteArray stunUtf8 = cfg.stunServer.trimmed().toUtf8();
    // The VPS registers the observed source (rport) and only accepts
    // relay candidates. A separate STUN binding cannot change that route.
    if (!cfg.useTurnTcp() && !(cfg.isVps() && cfg.enableTurn && cfg.forceRelay) && !stunUtf8.isEmpty()) {
        uaCfg.stun_srv_cnt = 1;
        uaCfg.stun_srv[0] = pj_str(stunUtf8.data());
    }

    pjsua_logging_config logCfg;
    pjsua_logging_config_default(&logCfg);
    logCfg.msg_logging = PJ_FALSE; // The inspector applies redaction before retaining messages.
    logCfg.level = 4;
    logCfg.console_level = 3;
    logCfg.cb = &Impl::onPjLog;

    pjsua_media_config medCfg;
    pjsua_media_config_default(&medCfg);
    medCfg.clock_rate = 16000;
    medCfg.snd_clock_rate = 16000;
    // A sustained calibration tone is not speech. Keep VAD for normal calls.
    medCfg.no_vad = cfg.audioFile.isEmpty() ? PJ_FALSE : PJ_TRUE;
    medCfg.ec_tail_len = m_impl->config.useNullAudio ? 0 : 100;
    medCfg.enable_ice = cfg.enableIce ? PJ_TRUE : PJ_FALSE;
    medCfg.vid_preview_enable_native = PJ_FALSE;

    QByteArray turnSrvUtf8 = cfg.turnServer.trimmed().toUtf8();
    QByteArray turnUserUtf8 = cfg.turnUser.trimmed().toUtf8();
    QByteArray turnPassUtf8 = cfg.turnPass.toUtf8();
    if (cfg.enableTurn && !turnSrvUtf8.isEmpty()) {
        medCfg.enable_turn = PJ_TRUE;
        medCfg.turn_server = pj_str(turnSrvUtf8.data());
        medCfg.turn_conn_type = cfg.useTurnTcp() ? PJ_TURN_TP_TCP : PJ_TURN_TP_UDP;
        medCfg.turn_auth_cred.type = PJ_STUN_AUTH_CRED_STATIC;
        medCfg.turn_auth_cred.data.static_cred.realm = pj_str(const_cast<char*>("*"));
        medCfg.turn_auth_cred.data.static_cred.username = pj_str(turnUserUtf8.data());
        medCfg.turn_auth_cred.data.static_cred.data_type = PJ_STUN_PASSWD_PLAIN;
        medCfg.turn_auth_cred.data.static_cred.data = pj_str(turnPassUtf8.data());
    }

    status = pjsua_init(&uaCfg, &logCfg, &medCfg);
    if (status != PJ_SUCCESS) {
        const QString err = QStringLiteral("pjsua_init 失败: %1").arg(pjStatusToString(status));
        shutdown();
        emit logMessage(QStringLiteral("ERROR"), err);
        emit engineReady(false, err);
        return false;
    }

    // Only the VPS proxy has a matching short no-response timer. Restore
    // standard transaction timers on every switch back to LAN or P2P.
    pjsip_tsx_set_timers(0, cfg.isVps() ? 2000 : PJSIP_T2_TIMEOUT, 0,
                         cfg.isVps() ? 18000 : PJSIP_TD_TIMEOUT);

    // Register SIP packet sniffer BEFORE transport & registration so every packet is captured
    m_impl->sniffer.resetCounter();
    m_impl->sniffer.registerModule([this](const SipPacketRecord& rec) {
        QMetaObject::invokeMethod(
            m_impl->dispatch,
            [this, rec]() {
                m_impl->observeRegistration(rec);
                emit sipPacketCaptured(rec);
            },
            Qt::QueuedConnection);
    });

    // Register headless cross-platform QtSink renderer and built-in BUPT Studio Cam capture source
    m_impl->qtRenderDevId = ensureQtNullRendererRegistered();
    if (m_impl->qtRenderDevId == PJMEDIA_VID_INVALID_DEV) {
        m_impl->qtRenderDevId = m_impl->findFallbackNullRenderer();
    }
    ensureStudioTestCamRegistered();

    // pjsua_get_snd_dev() returns device IDs even before anything is open.
    // Check both directions without opening a microphone on startup. Keep
    // automatic fallback out of the saved preferences so a reapply can retry.
    bool input = false, output = false;
    if (!cfg.useNullAudio) {
        const auto count = pjmedia_aud_dev_count();
        for (unsigned i = 0; i < count && !(input && output); ++i) {
            pjmedia_aud_dev_info dev{};
            if (pjmedia_aud_dev_get_info(i, &dev) == PJ_SUCCESS) {
                input |= dev.input_count > 0;
                output |= dev.output_count > 0;
            }
        }
    }
    m_impl->audioRoute = selectAudioRoute(cfg, input, output);
    if (m_impl->audioRoute != AudioRoute::System) {
        status = pjsua_set_null_snd_dev();
        if (status != PJ_SUCCESS) {
            const auto reason = pjStatusToString(status);
            shutdown();
            emit engineReady(false, QStringLiteral("无法启动音频时钟 (%1)").arg(reason));
            return false;
        }
        if (m_impl->audioRoute == AudioRoute::NoDevice) {
            emit logMessage(QStringLiteral("WARN"),
                            QStringLiteral("缺少录音或播放设备，本机暂时无声。连接设备后请重新应用设置"));
        }
    }

    // Configure H.264 / VP8 video codec parameters (640x480 @ 15fps, 512kbps)
    m_impl->configureCodecs();
    if (smallUdp) {
        // The client already falls back to SIP INFO for DTMF.
        const pj_bool_t telephoneEvent = PJ_FALSE;
        pjmedia_endpt_set_flag(pjsua_get_pjmedia_endpt(),
                               PJMEDIA_ENDPT_HAS_TELEPHONE_EVENT_FLAG, &telephoneEvent);
    }

    // A direct call has no registrar. Never infer its interface from the
    // unused proxy field, and never announce an unopened transport.
    m_impl->localIp = cfg.localAddress.trimmed().isEmpty()
        ? resolveLocalIpv4(cfg.p2pMode ? QString() : cfg.registrarHost)
        : cfg.localAddress.trimmed();
    QByteArray bindIpUtf8 = m_impl->localIp.toUtf8();
    pjsua_transport_config tp{};
    pjsua_transport_config_default(&tp);
    tp.port = static_cast<unsigned>(cfg.localUdpPort);
    tp.bound_addr = pj_str(bindIpUtf8.data());
    tp.public_addr = pj_str(bindIpUtf8.data());
    auto& transport = cfg.useTcp ? m_impl->tcpTpId : m_impl->udpTpId;
    status = pjsua_transport_create(cfg.useTcp ? PJSIP_TRANSPORT_TCP : PJSIP_TRANSPORT_UDP, &tp, &transport);
    pjsua_transport_info tpInfo{};
    if (status == PJ_SUCCESS) status = pjsua_transport_get_info(transport, &tpInfo);
    if (status != PJ_SUCCESS || !tpInfo.local_name.port) {
        const QString err = QStringLiteral("无法监听 %1 %2:%3，请检查网卡和端口占用 (%4)")
            .arg(cfg.useTcp ? QStringLiteral("TCP") : QStringLiteral("UDP"), m_impl->localIp)
            .arg(cfg.localUdpPort).arg(pjStatusToString(status));
        shutdown();
        emit engineReady(false, err);
        return false;
    }
    m_impl->boundSipPort = static_cast<int>(tpInfo.local_name.port);

    status = pjsua_start();
    if (status != PJ_SUCCESS) {
        const QString err = QStringLiteral("pjsua_start 失败: %1").arg(pjStatusToString(status));
        shutdown();
        emit engineReady(false, err);
        return false;
    }

    m_impl->initialized = true;

    if (!cfg.audioFile.isEmpty()) {
        QByteArray path = cfg.audioFile.toUtf8();
        pj_str_t file = pj_str(path.data());
        status = pjsua_player_create(&file, 0, &m_impl->playerId);
        if (status != PJ_SUCCESS ||
            (m_impl->micSlot = pjsua_player_get_conf_port(m_impl->playerId)) == PJSUA_INVALID_ID) {
            shutdown();
            emit engineReady(false, QStringLiteral("无法加载 WAV 测试音源，请使用单声道 PCM16"));
            return false;
        }
    }
    m_impl->applyAudioLevels();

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

    if (m_impl->probe) {
        delete m_impl->probe.data();
        m_impl->probe = nullptr;
    }
    if (!m_impl->dispatch) return;
    unsigned destroyFlags = 0;
    if (m_impl->initialized) {
        ensurePjThreadRegistered();
        // Replacing an unanswered first REGISTER must not queue an unregister
        // against the same busy transaction. Recheck PJSUA in case a 200 has
        // arrived but its queued Qt callback hasn't run yet.
        if (m_impl->registrationPending && !m_impl->registered && pjsua_call_get_count() == 0) {
            pjsua_acc_info current{};
            if (pjsua_acc_get_info(m_impl->accId, &current) == PJ_SUCCESS &&
                (current.status < 200 || current.status >= 300))
                destroyFlags = PJSUA_DESTROY_NO_NETWORK;
        }
        stopCallRecording();
        togglePreview(false);
        m_impl->remoteFramePending.reset();
        m_impl->remoteVideoSink.detach();
        pjsua_call_hangup_all();
        if (m_impl->playerId != PJSUA_INVALID_ID) pjsua_player_destroy(m_impl->playerId);
    }
    m_impl->playerId = PJSUA_INVALID_ID;
    m_impl->micSlot = 0;
    m_impl->audioRoute = AudioRoute::Unavailable;
    m_impl->initialized = false;
    m_impl->upgrade = {};
    m_impl->registered = false;
    m_impl->registrationPending = false;
    m_impl->registrationStartedAt = m_impl->registrationDeadline = m_impl->requestSentAt = 0;
    m_impl->registerCseq.clear();
    m_impl->registrationTransport = 0;
    m_impl->routeLost = false;
    m_impl->nextRouteCheck = 0;
    m_impl->candidateAddress.clear();
    m_impl->expired = m_impl->registeredBefore = m_impl->explicitUnregister = m_impl->challenged = false;
    if (m_impl->sniffer.isRegistered()) m_impl->sniffer.unregisterModule();
    if (m_impl->created) {
        // PJMEDIA deinitializes all video factories after stopping the streams.
        pjsua_destroy2(destroyFlags);
        m_impl->created = false;
    }
    {
        std::lock_guard<std::mutex> lock(g_engineMutex);
        if (g_activeEngine == this) g_activeEngine = nullptr;
    }
    delete m_impl->dispatch;
    m_impl->dispatch = nullptr;
    m_impl->remoteVideoSink.releaseAllRetiredPools();
    m_impl->localVideoSink.releaseAllRetiredPools();
    m_impl->statsCollector.reset();

    m_impl->accId = PJSUA_INVALID_ID;
    m_impl->udpTpId = PJSUA_INVALID_ID;
    m_impl->tcpTpId = PJSUA_INVALID_ID;
    m_impl->boundSipPort = 0;
    m_impl->currentCallId.store(PJSUA_INVALID_ID);
    m_impl->previewActive = false;
    m_impl->previewCapDev = PJMEDIA_VID_INVALID_DEV;
    m_impl->recorderId = PJSUA_INVALID_ID;
    m_impl->recorderSlot = PJSUA_INVALID_ID;
    m_impl->recorderCallId = PJSUA_INVALID_ID;
}

bool SipEngine::applyAccountConfig(const AccountConfig& cfg) {
    // One PJSUA instance owns all transports, accounts, callbacks and devices.
    // Rebuild it as a unit, and restore the previous working instance on error.
    if (currentCallId() != PJSUA_INVALID_ID) return false;
    const AccountConfig old = m_impl->config;
    const bool restore = m_impl->initialized;
    if (initialize(cfg)) return true;
    if (restore && !m_impl->initialized) initialize(old);
    return false;
}

void SipEngine::reregister() {
    requestRegistration(true);
}

void SipEngine::unregister() {
    requestRegistration(false);
}

void SipEngine::requestRegistration(bool renew) {
    if (!m_impl->initialized || m_impl->accId == PJSUA_INVALID_ID || m_impl->config.p2pMode ||
        m_impl->registrationPending || (renew && m_impl->config.password.isEmpty())) {
        return;
    }
    ensurePjThreadRegistered();
    const auto status = pjsua_acc_set_registration(m_impl->accId, renew ? PJ_TRUE : PJ_FALSE);
    if (status == PJ_SUCCESS || status == PJSIP_EBUSY) {
        m_impl->beginRegister(renew);
    } else {
        const auto reason = pjStatusToString(status);
        QMetaObject::invokeMethod(m_impl->dispatch, [this, reason] {
            emit registrationStateChanged(m_impl->registered, 0, reason);
        }, Qt::QueuedConnection);
    }
}

int SipEngine::makeCall(const QString& dstUri, bool withVideo) {
    if (!m_impl->initialized || m_impl->accId == PJSUA_INVALID_ID) {
        emit logMessage(QStringLiteral("ERROR"), QStringLiteral("引擎尚未初始化，无法发起呼叫"));
        return PJSUA_INVALID_ID;
    }
    ensurePjThreadRegistered();

    if (m_impl->config.isVps() && !isRegistered()) {
        if (!registrationPending()) reregister();
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("正在确认 VPS 注册，显示「已注册」后再拨号"));
        return PJSUA_INVALID_ID;
    }
    if (currentCallId() != PJSUA_INVALID_ID || (withVideo && !m_impl->config.enableVideo)) {
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("已有通话或视频未启用"));
        return PJSUA_INVALID_ID;
    }
    const QString normalized = m_impl->normalizeSipUri(dstUri);
    if (normalized.isEmpty()) {
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("请填写有效的 SIP 地址"));
        return PJSUA_INVALID_ID;
    }

    // Reserve before starting media so an incoming call on a SIP thread
    // cannot win the same slot while make_call is running.
    int idle = PJSUA_INVALID_ID;
    if (!m_impl->currentCallId.compare_exchange_strong(idle, Impl::StartingOutgoing))
        return PJSUA_INVALID_ID;
    const bool enableVid = withVideo && m_impl->config.enableVideo;
    if (enableVid && !m_impl->previewActive) {
        togglePreview(true);
        if (!m_impl->previewActive) {
            m_impl->currentCallId.store(PJSUA_INVALID_ID);
            return PJSUA_INVALID_ID;
        }
    }

    pjsua_call_setting callOpt;
    pjsua_call_setting_default(&callOpt);
    callOpt.aud_cnt = 1;
    callOpt.txt_cnt = 0;  // IM uses SIP MESSAGE. No T.140 media endpoint.
    callOpt.vid_cnt = enableVid ? 1 : 0;
    m_impl->cameraConsent.store(enableVid);

    QByteArray uriUtf8 = normalized.toUtf8();
    pj_str_t pjUri = pj_str(uriUtf8.data());
    pjsua_call_id callId = PJSUA_INVALID_ID;

    const pj_status_t st = pjsua_call_make_call(m_impl->accId, &pjUri, &callOpt, nullptr, nullptr, &callId);
    if (st != PJ_SUCCESS) {
        m_impl->cameraConsent.store(false);
        if (enableVid && !m_impl->config.usesVirtualSource()) togglePreview(false);
        auto reason = pjStatusToString(st);
        m_impl->currentCallId.store(PJSUA_INVALID_ID);
        // The default sound port opens lazily inside pjsua_call_make_call.
        if (audioRoute() == AudioRoute::System && !pjsua_snd_is_active())
            reason += QStringLiteral("。请同时检查系统默认音频设备和麦克风权限");
        emit logMessage(QStringLiteral("ERROR"),
                        QStringLiteral("发起呼叫 %1 失败: %2").arg(normalized, reason));
        return PJSUA_INVALID_ID;
    }

    m_impl->currentCallId.store(callId);
    emit logMessage(QStringLiteral("INFO"),
                    QStringLiteral("发起%1呼叫 -> %2 (Call #%3)")
                        .arg(enableVid ? QStringLiteral("视频") : QStringLiteral("语音"), normalized)
                        .arg(callId));
    return callId;
}

bool SipEngine::answerCall(int callId, bool withVideo) {
    if (!m_impl->initialized) {
        return false;
    }
    ensurePjThreadRegistered();
    const int targetId = (callId >= 0) ? callId : m_impl->currentCallId.load();
    if (targetId == PJSUA_INVALID_ID || !pjsua_call_is_active(targetId)) {
        return false;
    }

    pjsua_call_info info{};
    if (pjsua_call_get_info(targetId, &info) != PJ_SUCCESS || info.role != PJSIP_ROLE_UAS ||
        (info.state != PJSIP_INV_STATE_INCOMING && info.state != PJSIP_INV_STATE_EARLY)) return false;
    const bool enableVid = withVideo && m_impl->config.enableVideo && (!info.rem_offerer || info.rem_vid_cnt > 0);
    if (enableVid && !m_impl->previewActive) {
        togglePreview(true);
        if (!m_impl->previewActive) return false;
    }

    pjsua_call_setting callOpt;
    pjsua_call_setting_default(&callOpt);
    callOpt.aud_cnt = 1;
    callOpt.txt_cnt = 0;  // IM uses SIP MESSAGE. No T.140 media endpoint.
    callOpt.vid_cnt = enableVid ? 1 : 0;
    m_impl->cameraConsent.store(enableVid);

    const pj_status_t st = pjsua_call_answer2(targetId, &callOpt, 200, nullptr, nullptr);
    if (st != PJ_SUCCESS) {
        m_impl->cameraConsent.store(false);
        if (enableVid && !m_impl->config.usesVirtualSource()) togglePreview(false);
        emit logMessage(QStringLiteral("ERROR"),
                        QStringLiteral("接听呼叫 #%1 失败: %2").arg(targetId).arg(pjStatusToString(st)));
    } else {
        m_impl->currentCallId.store(targetId);
    }
    return st == PJ_SUCCESS;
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
    if (m_impl->upgrade.call == targetId) m_impl->cancelUpgrade();
    pjsua_call_hangup(targetId, 0, nullptr, nullptr);
}

void SipEngine::hangupAll() {
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();
    pjsua_call_hangup_all();
}

bool SipEngine::setCallHold(int callId, bool hold) {
    if (!m_impl->initialized) {
        return false;
    }
    ensurePjThreadRegistered();
    const int targetId = (callId >= 0) ? callId : m_impl->currentCallId.load();
    pjsua_call_info info{};
    if (targetId != currentCallId() || targetId < 0 || pjsua_call_get_info(targetId, &info) != PJ_SUCCESS ||
        info.state != PJSIP_INV_STATE_CONFIRMED) {
        return false;
    }

    auto offer = info.setting;
    offer.flag = PJSUA_CALL_UNHOLD | PJSUA_CALL_SET_MEDIA_DIR;
    offer.txt_cnt = 0;
    for (unsigned i = 0; i < info.media_cnt; ++i) {
        const auto& media = info.media[i];
        if (media.index >= PJMEDIA_MAX_SDP_MEDIA) continue;
        offer.media_dir[media.index] = (media.type == PJMEDIA_TYPE_VIDEO && !m_impl->cameraConsent.load())
            ? PJMEDIA_DIR_DECODING : PJMEDIA_DIR_ENCODING_DECODING;
    }
    const pj_status_t st = hold ? pjsua_call_set_hold(targetId, nullptr)
                                : pjsua_call_reinvite2(targetId, &offer, nullptr);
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
    return st == PJ_SUCCESS;
}

void SipEngine::setMicMuted(bool muted) {
    m_impl->micMuted = muted;
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();
    m_impl->applyAudioLevels();
}

void SipEngine::setSpeakerVolume(float gain) {
    m_impl->speakerGain = std::clamp(gain, 0.0f, 2.0f);
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();
    m_impl->applyAudioLevels();
}

void SipEngine::setMicVolume(float gain) {
    m_impl->micGain = std::clamp(gain, 0.0f, 2.0f);
    if (!m_impl->micMuted) {
        setMicMuted(false);
    }
}

bool SipEngine::videoUpgradePending() const {
    return m_impl->upgrade.call >= 0 && m_impl->upgrade.call == currentCallId();
}

bool SipEngine::setVideoSending(int callId, bool enabled) {
    if (!m_impl->initialized) {
        return false;
    }
    ensurePjThreadRegistered();
    const int targetId = (callId >= 0) ? callId : m_impl->currentCallId.load();
    pjsua_call_info info{};
    if (targetId != currentCallId() || targetId < 0 || pjsua_call_get_info(targetId, &info) != PJ_SUCCESS ||
        info.state != PJSIP_INV_STATE_CONFIRMED) {
        return false;
    }

    if (enabled && !m_impl->config.enableVideo) return false;
    if (videoUpgradePending()) {
        if (enabled) return true;
        m_impl->cancelUpgrade();
    }
    if (enabled == isVideoSending()) {
        m_impl->cameraConsent.store(enabled);
        return true;
    }
    const bool openForSend = enabled && !m_impl->previewActive;
    if (openForSend) {
        togglePreview(true);
        if (!m_impl->previewActive) return false;
    }
    const int vidIdx = pjsua_call_get_vid_stream_idx(targetId);
    bool negotiatedSend = false;
    for (unsigned i = 0; i < info.media_cnt; ++i) {
        if (info.media[i].type == PJMEDIA_TYPE_VIDEO && info.media[i].status == PJSUA_CALL_MEDIA_ACTIVE &&
            (info.media[i].dir & PJMEDIA_DIR_ENCODING)) negotiatedSend = true;
    }
    pjsua_call_vid_strm_op_param param;
    pjsua_call_vid_strm_op_param_default(&param);
    param.cap_dev = m_impl->previewActive ? m_impl->previewCapDev :
        m_impl->selectCaptureDevice(m_impl->config.useColorbarSource);

    pj_status_t st = PJ_SUCCESS;
    const bool previousConsent = m_impl->cameraConsent.exchange(enabled);
    if (enabled && !negotiatedSend) {
        // On simultaneous clicks give the original caller the first offer.
        // Consent is already set, so the callee can answer it with sendrecv
        // and skip its own re-INVITE altogether.
        const auto now = QDateTime::currentMSecsSinceEpoch();
        const bool callee = info.role == PJSIP_ROLE_UAS;
        const int delay = callee ? (m_impl->config.isVps() ? 1200 : 450) : 0;
        m_impl->upgrade = {targetId, now + 23000, now + delay, 0, false, openForSend, callee};
        if (m_impl->config.isVps() && !isRegistered() && !registrationPending()) reregister();
        m_impl->advanceUpgrade();
        return videoUpgradePending() || isVideoSending();
    } else if (vidIdx >= 0) {
        param.med_idx = vidIdx;
        st = pjsua_call_set_vid_strm(targetId, enabled ? PJSUA_CALL_VID_STRM_START_TRANSMIT
                                                       : PJSUA_CALL_VID_STRM_STOP_TRANSMIT, &param);
    }

    if (st != PJ_SUCCESS) {
        m_impl->cameraConsent.store(previousConsent);
        if (openForSend) togglePreview(false);
        emit logMessage(QStringLiteral("WARN"),
                        QStringLiteral("切换视频发送状态失败: %1").arg(pjStatusToString(st)));
    }
    return st == PJ_SUCCESS;
}

void SipEngine::togglePreview(bool enabled) {
    if (!m_impl->initialized) {
        return;
    }
    ensurePjThreadRegistered();

    if (enabled && !m_impl->config.enableVideo) return;
    if (!enabled) {
        m_impl->localFramePending.reset();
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

    if (!m_impl->applyCaptureDevice(activeDev)) {
        pjsua_vid_preview_stop(activeDev);
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("无法同步预览与通话采集设备"));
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

bool SipEngine::setVideoSourceMode(const QString& mode) {
    const auto norm = mode.trimmed().toLower();
    if (!m_impl->initialized || !m_impl->config.enableVideo ||
        (norm != QStringLiteral("studio") && norm != QStringLiteral("camera") &&
         norm != QStringLiteral("colorbar") && norm != QStringLiteral("auto"))) return false;
    ensurePjThreadRegistered();
    const auto previous = m_impl->config;
    const bool preview = m_impl->previewActive;
    const auto oldDevice = preview ? m_impl->previewCapDev : m_impl->selectCaptureDevice(previous.useColorbarSource);
    m_impl->config.videoSourceMode = norm;
    m_impl->config.useColorbarSource = (norm == QStringLiteral("studio") || norm == QStringLiteral("colorbar"));
    if (preview) {
        togglePreview(false);
        togglePreview(true);
    }
    const auto device = m_impl->previewActive ? m_impl->previewCapDev :
        m_impl->selectCaptureDevice(m_impl->config.useColorbarSource);
    bool ok = preview ? m_impl->previewActive : m_impl->applyCaptureDevice(device);
    const int cid = currentCallId();
    if (ok && cid >= 0 && isVideoSending() && device != oldDevice && pjsua_call_is_active(cid) && pjsua_call_get_vid_stream_idx(cid) >= 0) {
        pjsua_call_vid_strm_op_param param;
        pjsua_call_vid_strm_op_param_default(&param);
        param.cap_dev = device;
        ok = pjsua_call_set_vid_strm(cid, PJSUA_CALL_VID_STRM_CHANGE_CAP_DEV, &param) == PJ_SUCCESS;
    }
    if (!ok) {
        m_impl->config = previous;
        m_impl->applyCaptureDevice(oldDevice);
        if (preview) {
            togglePreview(false);
            togglePreview(true);
        }
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("无法切换采集设备，已尝试恢复上一视频源"));
    }
    return ok;
}

AudioRoute SipEngine::audioRoute() const {
    return m_impl->initialized ? m_impl->audioRoute : AudioRoute::Unavailable;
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

bool SipEngine::sendInstantMessage(const QString& dstUri, const QString& text, quintptr pendingId) {
    if (!m_impl->initialized || m_impl->accId == PJSUA_INVALID_ID) {
        return false;
    }
    if (text.isEmpty() || !pendingId || text.toUtf8().size() > 3072) {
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

    const pj_status_t st = pjsua_im_send(m_impl->accId, &pjTo, &pjMime, &pjBody, nullptr, reinterpret_cast<void*>(pendingId));
    if (st != PJ_SUCCESS) {
        const QString err = pjStatusToString(st);
        emit logMessage(QStringLiteral("WARN"),
                        QStringLiteral("发送即时消息至 %1 失败: %2").arg(normalized, err));
        return false;
    }
    return true;
}

bool SipEngine::startCallRecording(int callId, const QString& wavPath) {
    if (!m_impl->initialized || wavPath.trimmed().isEmpty()) {
        return false;
    }
    ensurePjThreadRegistered();
    // A second start must never stop, overwrite or hide the active recording.
    if (isRecording() || QFileInfo::exists(wavPath)) {
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("已有录音任务或同名文件，请先停止录音并使用新路径"));
        return false;
    }

    const int targetId = (callId >= 0) ? callId : m_impl->currentCallId.load();
    if (targetId == PJSUA_INVALID_ID || targetId != currentCallId() || !pjsua_call_is_active(targetId)) {
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("当前无活跃通话，无法开始录音"));
        return false;
    }

    QByteArray pathUtf8 = wavPath.toUtf8();
    if (pathUtf8.size() >= PJ_MAXPATH) {
        emit logMessage(QStringLiteral("WARN"),
                        QStringLiteral("录音路径过长，请缩短数据目录（完整路径须小于 %1 字节）").arg(PJ_MAXPATH));
        return false;
    }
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

    // Record both input and the decoded remote stream. Do not report a
    // successful recording when one of the bridge connections failed.
    bool connected = false;
    const auto mic = pjsua_conf_connect(m_impl->micSlot, recSlot);
    pjsua_call_info ci;
    pj_bzero(&ci, sizeof(ci));
    if (pjsua_call_get_info(targetId, &ci) == PJ_SUCCESS) {
        for (unsigned i = 0; i < ci.media_cnt; ++i) {
            if (ci.media[i].type == PJMEDIA_TYPE_AUDIO &&
                ci.media[i].stream.aud.conf_slot != PJSUA_INVALID_ID) {
                connected = ci.state == PJSIP_INV_STATE_CONFIRMED && ci.media[i].status == PJSUA_CALL_MEDIA_ACTIVE &&
                    pjsua_conf_connect(ci.media[i].stream.aud.conf_slot, recSlot) == PJ_SUCCESS;
            }
        }
    }

    if (mic != PJ_SUCCESS || !connected) {
        pjsua_recorder_destroy(recId);
        emit logMessage(QStringLiteral("WARN"), QStringLiteral("录音未能接入音频桥，请确认通话已接通且未保持"));
        return false;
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
            pjsua_conf_disconnect(m_impl->micSlot, m_impl->recorderSlot);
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

void SipEngine::runNatDetection(const QString& server) {
    if (m_impl->probe) delete m_impl->probe.data();
    auto* probe = new StunProbe(this);
    m_impl->probe = probe;
    connect(probe, &StunProbe::finished, this, [this, probe](const NatProbeResult& result) {
        if (m_impl->probe != probe) return;
        m_impl->probe = nullptr;
        emit natProbeFinished(result);
    });
    probe->start(server);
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
    if (m_impl->boundSipPort > 0) {
        return QStringLiteral("sip:%1@%2:%3").arg(user, m_impl->localIp).arg(m_impl->boundSipPort)
            + (m_impl->config.useTcp ? QStringLiteral(";transport=tcp") : QString());
    }
    return {};
}

int SipEngine::currentCallId() const {
    return m_impl->currentCallId.load();
}

QString SipEngine::boundSipAddress() const {
    return m_impl->localIp;
}

int SipEngine::boundSipPort() const {
    return m_impl->boundSipPort;
}

bool SipEngine::isInitialized() const {
    return m_impl->initialized;
}

bool SipEngine::isRegistered() const {
    return m_impl->registered && !m_impl->routeLost && registrationSecondsLeft() > 0;
}

int SipEngine::registrationSecondsLeft() const {
    return int((qMax<qint64>(0, m_impl->registrationDeadline - QDateTime::currentMSecsSinceEpoch()) + 999) / 1000);
}

int SipEngine::registrationWaitSeconds() const {
    return !m_impl->registrationPending ? 0 :
        int(qMax<qint64>(0, QDateTime::currentMSecsSinceEpoch() - m_impl->registrationStartedAt) / 1000);
}

bool SipEngine::registrationExpired() const {
    return m_impl->expired || (m_impl->registered && !isRegistered());
}

bool SipEngine::registrationChallenged() const {
    return m_impl->challenged;
}

bool SipEngine::registrationPending() const {
    return m_impl->registrationPending;
}

bool SipEngine::isMicMuted() const {
    return m_impl->micMuted;
}

bool SipEngine::isRecording() const {
    return m_impl->recorderId != PJSUA_INVALID_ID;
}

bool SipEngine::isVideoSending() const {
    const int id = currentCallId();
    if (!m_impl->initialized || id < 0) return false;
    // Query a locked call snapshot first. PJSUA 2.18 asserts on video
    // stream -1 while ringing or when the call has no video m-line.
    pjsua_call_info ci{};
    if (pjsua_call_get_info(id, &ci) != PJ_SUCCESS || ci.state != PJSIP_INV_STATE_CONFIRMED) return false;
    for (unsigned i = 0; i < ci.media_cnt; ++i) {
        const auto& med = ci.media[i];
        if (med.type != PJMEDIA_TYPE_VIDEO || med.status != PJSUA_CALL_MEDIA_ACTIVE ||
            !(med.dir & PJMEDIA_DIR_ENCODING) || med.stream.vid.enc_slot < 0) continue;
        pjsua_vid_conf_port_info port{};
        if (pjsua_vid_conf_get_port_info(med.stream.vid.enc_slot, &port) == PJ_SUCCESS && port.transmitter_cnt) return true;
    }
    return false;
}

QString SipEngine::videoSourceName() const {
    if (!m_impl->initialized || !m_impl->previewActive) return {};
    pjmedia_vid_dev_info info{};
    if (pjsua_vid_dev_get_info(m_impl->previewCapDev, &info) != PJ_SUCCESS) return {};
    const QString driver = QString::fromUtf8(info.driver);
    if (driver == QStringLiteral("BUPTStudio")) return QStringLiteral("Studio Cam");
    if (driver.contains(QStringLiteral("Colorbar"), Qt::CaseInsensitive)) return QStringLiteral("彩条测试源");
    return QString::fromUtf8(info.name);
}

bool SipEngine::isPreviewActive() const {
    return m_impl->previewActive;
}

AccountConfig SipEngine::activeConfig() const {
    return m_impl->config;
}

}  // namespace bupt
