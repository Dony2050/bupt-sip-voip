#pragma once

#include <QList>
#include <QMetaType>
#include <QString>
#include <QStringList>
#include <QRegularExpression>
#include <QtGlobal>

namespace bupt {

struct AccountConfig {
    QString profileName = QStringLiteral("default");
    QString displayName = QStringLiteral("BUPT 分机 3001");
    QString username = QStringLiteral("3001");
    QString password = QStringLiteral("bupt3001");
    QString registrarHost = QStringLiteral("127.0.0.1");
    int registrarPort = 5060;
    int localUdpPort = 0;  // 0 = auto ephemeral port, or explicit e.g. 5062
    QString localAddress;  // Empty = select an active IPv4 interface automatically
    bool useTcp = false;
    QString audioFile;     // Runtime only. WAV test input on the null sound clock.
    bool forceRelay = false;
    bool p2pMode = false;  // true = direct sip:ip:port without SIP Registrar
    bool rememberPasswords = false;
    bool enableIce = false;
    QString stunServer;
    bool enableTurn = false;
    QString turnServer = QStringLiteral("127.0.0.1:3478");
    QString turnUser = QStringLiteral("bupt");
    QString turnPass = QStringLiteral("bupt2026");
    bool enableRport = true;
    bool allowContactRewrite = true;
    int keepAliveSec = 15;
    QString audioCodec = QStringLiteral("auto");
    QString videoCodec = QStringLiteral("h264");
    bool enableVideo = true;
    bool useColorbarSource = false;
    QString videoSourceMode = QStringLiteral("auto");  // "auto" | "studio" | "camera" | "colorbar"
    bool useNullAudio = false;

    bool usesVirtualSource() const {
        return videoSourceMode == QStringLiteral("studio") || videoSourceMode == QStringLiteral("colorbar") ||
               (videoSourceMode == QStringLiteral("auto") && useColorbarSource);
    }

    void copyMediaFrom(const AccountConfig& source) {
        enableVideo = source.enableVideo;
        videoSourceMode = source.videoSourceMode;
        useColorbarSource = source.useColorbarSource;
        audioFile = source.audioFile;
        useNullAudio = source.useNullAudio;
        videoCodec = source.videoCodec;
        audioCodec = source.audioCodec;
    }

    static QString demoPassword(const QString& user) {
        if (user == QStringLiteral("3001") || user == QStringLiteral("3002") ||
            user == QStringLiteral("3003") || user == QStringLiteral("3004") ||
            user == QStringLiteral("3005") || user == QStringLiteral("3006"))
            return QStringLiteral("bupt") + user;
        return {};
    }

    static int defaultP2pPort(const QString& user) {
        if (user == QStringLiteral("3002")) return 5064;
        if (user == QStringLiteral("3003")) return 5066;
        if (user == QStringLiteral("3004")) return 5068;
        if (user == QStringLiteral("3005")) return 5070;
        if (user == QStringLiteral("3006")) return 5072;
        return 5062;
    }

    static AccountConfig localServerPreset(const QString& user = QStringLiteral("3001"),
                                           const QString& pass = QStringLiteral("bupt3001"),
                                           int localPort = 0,
                                           int serverPort = 5060,
                                           int turnPort = 3478) {
        const int sipPort = (serverPort > 0 && serverPort <= 65535) ? serverPort : 5060;
        const int tPort = (turnPort > 0 && turnPort <= 65535) ? turnPort : 3478;
        AccountConfig cfg;
        cfg.profileName = user.isEmpty() ? QStringLiteral("local") : user;
        cfg.displayName = QStringLiteral("BUPT 分机 %1").arg(user);
        cfg.username = user;
        cfg.password = pass;
        cfg.registrarHost = QStringLiteral("127.0.0.1");
        cfg.registrarPort = sipPort;
        cfg.localUdpPort = localPort;
        cfg.useTcp = false;
        cfg.p2pMode = false;
        cfg.enableIce = false;
        cfg.stunServer.clear();
        cfg.enableTurn = false;
        cfg.turnServer = QStringLiteral("127.0.0.1:%1").arg(tPort);
        cfg.turnUser = QStringLiteral("bupt");
        cfg.turnPass = QStringLiteral("bupt2026");
        cfg.enableRport = true;
        cfg.allowContactRewrite = true;
        cfg.keepAliveSec = 15;
        cfg.enableVideo = true;
        cfg.useColorbarSource = false;
        cfg.useNullAudio = false;
        return cfg;
    }

    static AccountConfig lanServerPreset(const QString& lanHost,
                                         const QString& user = QStringLiteral("3001"),
                                         const QString& pass = QStringLiteral("bupt3001"),
                                         int serverPort = 5060,
                                         int turnPort = 3478) {
        const QString host = lanHost.trimmed().isEmpty() ? QStringLiteral("127.0.0.1") : lanHost.trimmed();
        const int sipPort = (serverPort > 0 && serverPort <= 65535) ? serverPort : 5060;
        const int tPort = (turnPort > 0 && turnPort <= 65535) ? turnPort : 3478;
        AccountConfig cfg;
        cfg.profileName = user.isEmpty() ? QStringLiteral("lan") : user;
        cfg.displayName = QStringLiteral("BUPT 分机 %1").arg(user);
        cfg.username = user;
        cfg.password = pass;
        cfg.registrarHost = host;
        cfg.registrarPort = sipPort;
        cfg.localUdpPort = 0;
        cfg.localAddress.clear();
        cfg.useTcp = false;
        cfg.p2pMode = false;
        cfg.enableIce = false;
        cfg.stunServer.clear();
        cfg.enableTurn = false;
        cfg.turnServer = QStringLiteral("%1:%2").arg(host).arg(tPort);
        cfg.turnUser = QStringLiteral("bupt");
        cfg.turnPass = QStringLiteral("bupt2026");
        cfg.enableRport = true;
        cfg.allowContactRewrite = true;
        cfg.keepAliveSec = 15;
        cfg.enableVideo = true;
        cfg.useColorbarSource = false;
        cfg.useNullAudio = false;
        return cfg;
    }

    static AccountConfig p2pDirectPreset(const QString& user = QStringLiteral("3001"),
                                         int localPort = 5062) {
        AccountConfig cfg;
        cfg.profileName = QStringLiteral("p2p_%1").arg(user.isEmpty() ? QStringLiteral("peer") : user);
        cfg.displayName = QStringLiteral("P2P 节点 %1").arg(user);
        cfg.username = user.isEmpty() ? QStringLiteral("peer") : user;
        cfg.password.clear();
        cfg.registrarHost = QStringLiteral("127.0.0.1");
        cfg.registrarPort = 5060;
        cfg.localUdpPort = localPort;
        cfg.useTcp = false;
        cfg.p2pMode = true;
        cfg.enableIce = false;
        cfg.stunServer.clear();
        cfg.enableTurn = false;
        cfg.turnServer.clear();
        cfg.turnUser = QStringLiteral("bupt");
        cfg.turnPass = QStringLiteral("bupt2026");
        cfg.enableRport = true;
        cfg.allowContactRewrite = false;
        cfg.keepAliveSec = 15;
        cfg.enableVideo = true;
        cfg.useColorbarSource = false;
        cfg.useNullAudio = false;
        return cfg;
    }

    static AccountConfig buptCampusPreset(const QString& user = QStringLiteral("3005"),
                                          const QString& pass = QString()) {
        const QString effectiveUser = user.trimmed().isEmpty() ? QStringLiteral("3005") : user.trimmed();
        AccountConfig cfg;
        cfg.profileName = QStringLiteral("bupt_campus_%1").arg(effectiveUser);
        cfg.displayName = QStringLiteral("北邮校内分机 %1").arg(effectiveUser);
        cfg.username = effectiveUser;
        cfg.password = pass;
        cfg.registrarHost = QStringLiteral("10.105.240.15");
        cfg.registrarPort = 5060;
        cfg.localUdpPort = 0;
        cfg.useTcp = false;
        cfg.p2pMode = false;
        cfg.enableIce = false;
        cfg.stunServer.clear();
        cfg.enableTurn = false;
        cfg.turnServer.clear();
        cfg.turnUser = QStringLiteral("bupt");
        cfg.turnPass = QStringLiteral("bupt2026");
        cfg.enableRport = true;
        cfg.allowContactRewrite = true;
        cfg.keepAliveSec = 15;
        cfg.enableVideo = true;
        cfg.useColorbarSource = false;
        cfg.useNullAudio = false;
        return cfg;
    }
};

// What is attached to the conference bridge. System means default devices
// have been selected, not that the OS has granted access to the microphone.
enum class AudioRoute { Unavailable, System, ClockOnly, WaveFile, NoDevice };

inline AudioRoute selectAudioRoute(const AccountConfig& cfg, bool input, bool output) {
    if (cfg.useNullAudio) return cfg.audioFile.isEmpty() ? AudioRoute::ClockOnly : AudioRoute::WaveFile;
    return input && output ? AudioRoute::System : AudioRoute::NoDevice;
}

inline QString audioRouteId(AudioRoute route) {
    switch (route) {
    case AudioRoute::System: return QStringLiteral("system");
    case AudioRoute::ClockOnly: return QStringLiteral("clock");
    case AudioRoute::WaveFile: return QStringLiteral("wav");
    case AudioRoute::NoDevice: return QStringLiteral("fallback");
    default: return QStringLiteral("unavailable");
    }
}

struct SipPacketRecord {
    int id = 0;
    QString timestamp;
    bool outgoing = false;
    QString methodOrStatus;
    QString summary;
    QString srcAddr;
    QString dstAddr;
    QString protocol;
    QString rawMessage;
    bool hasSdp = false;
    bool response = false;
    qint64 monotonicMs = 0;
    QString callId;
    QString cseq;
    QString branch;
    QString mediaSummary;
    int candidateCount = 0;
};

struct RtpStreamSnapshot {
    QString codec;
    QString path;
    QString direction;
    quint32 txPackets = 0;
    quint32 rxPackets = 0;
    quint32 rxLost = 0;
    quint32 rxReordered = 0;
    quint32 rxDuplicate = 0;
    double txKbps = -1.0;
    double rxKbps = -1.0;
    int txPt = -1;
    int rxPt = -1;
    quint32 localSsrc = 0;
    bool hasStats = false;
    bool iceSelected = false;
    bool expectingRtp = false;
    qint64 withoutRxMs = 0;  // Based on changes between samples, not exact packet arrival times.
};

struct QosSnapshot {
    QString callId;
    qint64 timestampMs = 0;
    double rttMs = 0.0;
    double jitterMs = 0.0;
    double lossPercent = 0.0;
    bool hasRtt = false;
    bool hasJitter = false;
    quint64 txPackets = 0;
    quint64 rxPackets = 0;
    quint64 rxLost = 0;
    RtpStreamSnapshot audio;
    RtpStreamSnapshot video;
    bool iceActive = false;

    bool noIncomingMedia() const {
        // Silence suppression or a paused camera can also stop RTP. Only
        // indicate the observation if every expected stream has stopped.
        return (audio.expectingRtp || video.expectingRtp) &&
               (!audio.expectingRtp || audio.withoutRxMs >= 2500) &&
               (!video.expectingRtp || video.withoutRxMs >= 2500);
    }
};

struct NatProbeResult {
    bool success = false;
    QString natType;
    QString mappedAddress;
    QString detail;
    QString recommendation;
};

struct ContactItem {
    QString name;
    QString sipUri;
    QString group;
    QString note;
};

struct CallHistoryItem {
    QString ownerKey;
    QString timestamp;
    QString peerUri;
    QString direction;  // "呼出" / "呼入" / "未接"
    bool isVideo = false;
    int durationSec = 0;
    QString status;
};

struct ChatMessageItem {
    quintptr pendingId = 0; // In-process correlation token, never persisted.
    QString timestamp;
    QString ownerKey;      // Canonical local account key (e.g. "3001@127.0.0.1") for account-level isolation
    QString peerUri;       // Cleaned peer SIP URI (without angle brackets or display name)
    bool outgoing = false;
    QString text;
    bool delivered = true;
    int deliveryState = 1; // 0 = sending, 1 = delivered (2xx), 2 = failed, 3 = no final response saved
    QString statusReason;  // Optional SIP status reason when failed
};

inline QString cleanSipUri(const QString& raw) {
    QString s = raw.trimmed();
    if (s.isEmpty()) {
        return s;
    }
    const int lt = s.indexOf(QLatin1Char('<'));
    const int gt = (lt >= 0) ? s.indexOf(QLatin1Char('>'), lt + 1) : -1;
    if (lt >= 0 && gt > lt) {
        s = s.mid(lt + 1, gt - lt - 1).trimmed();
    }
    const int semi = s.indexOf(QLatin1Char(';'));
    if (semi > 0) {
        s = s.left(semi).trimmed();
    }
    const int qmark = s.indexOf(QLatin1Char('?'));
    if (qmark > 0) {
        s = s.left(qmark).trimmed();
    }
    return s;
}

inline QString canonicalPeerKey(const QString& rawUri,
                                const QString& defaultHost = QString(),
                                int defaultPort = 5060) {
    QString s = cleanSipUri(rawUri);
    if (s.isEmpty()) return {};
    const bool secure = s.startsWith(QStringLiteral("sips:"), Qt::CaseInsensitive);
    const bool hasScheme = secure || s.startsWith(QStringLiteral("sip:"), Qt::CaseInsensitive);
    if (hasScheme) s.remove(0, secure ? 5 : 4);
    if (s.isEmpty()) return {};

    // SIP userinfo is case-sensitive. An explicit domain with an omitted port
    // does not inherit the registrar's custom listening port.
    const int at = s.lastIndexOf(QLatin1Char('@'));
    if (at < 0 && !hasScheme && !s.contains(QLatin1Char(':')) && !s.contains(QLatin1Char('.'))) {
        if (defaultHost.trimmed().isEmpty()) return s;
        s += QLatin1Char('@') + defaultHost.trimmed();
        if (defaultPort > 0 && defaultPort != 5060) s += QLatin1Char(':') + QString::number(defaultPort);
    }
    const int split = s.lastIndexOf(QLatin1Char('@'));
    QString hostPort = s.mid(split + 1).trimmed().toLower();
    if (hostPort.endsWith(secure ? QStringLiteral(":5061") : QStringLiteral(":5060"))) {
        hostPort.chop(5);
    }
    if (hostPort.isEmpty()) return {};
    if (secure) return QStringLiteral("sips:") + s.left(split + 1) + hostPort;
    return (split < 0 ? QStringLiteral("sip:") : s.left(split + 1)) + hostPort;
}

// Narrow, explicit input grammar for this IPv4 SIP/UDP or SIP/TCP endpoint.
// Never reinterpret a bare extension as a host when working without a proxy.
inline QString dialUri(const QString& raw, const AccountConfig& cfg) {
    QString value = cleanSipUri(raw);
    if (value.isEmpty() || value.startsWith(QStringLiteral("sips:"), Qt::CaseInsensitive)) return {};
    const bool explicitSip = value.startsWith(QStringLiteral("sip:"), Qt::CaseInsensitive);
    if (explicitSip) value.remove(0, 4);
    if (!explicitSip && !value.contains(QLatin1Char('@')) && !value.contains(QLatin1Char(':')) &&
        !value.contains(QLatin1Char('.'))) {
        if (cfg.p2pMode) return {};
        value += QStringLiteral("@%1:%2").arg(cfg.registrarHost).arg(cfg.registrarPort);
    }
    static const QRegularExpression pattern(QStringLiteral(
        R"(^(?:[a-zA-Z0-9_.+*%~!'-]+@)?[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)*(?::([0-9]{1,5}))?$)"));
    const auto match = pattern.match(value);
    if (!match.hasMatch()) return {};
    const QString port = match.captured(1);
    if (!port.isEmpty() && (port.toInt() < 1 || port.toInt() > 65535)) return {};
    return QStringLiteral("sip:") + value;
}

// From/To identify an address-of-record. PJSIP usually omits the port
// there even when the direct endpoint listens on an ephemeral port. Use
// Contact for a direct reply, never for a proxied address-book entry.
inline QString replyUri(const QString& from, const QString& contact, const AccountConfig& cfg) {
    QString uri = cleanSipUri(from);
    if (cfg.p2pMode) {
        const QString target = dialUri(contact, cfg);
        if (!target.isEmpty()) return target;
    } else if (cfg.registrarPort > 0 && cfg.registrarPort != 5060 &&
               !cfg.registrarHost.trimmed().isEmpty() &&
               uri.endsWith(QLatin1Char('@') + cfg.registrarHost.trimmed(), Qt::CaseInsensitive)) {
        uri += QStringLiteral(":%1").arg(cfg.registrarPort);
    }
    return uri;
}

inline QString canonicalAccountKey(const AccountConfig& cfg) {
    const QString user = cfg.username.trimmed().isEmpty()
                             ? QStringLiteral("default")
                             : cfg.username.trimmed();
    if (cfg.p2pMode) {
        return QStringLiteral("p2p:%1").arg(user);
    }
    const QString host = cfg.registrarHost.trimmed().isEmpty()
                             ? QStringLiteral("127.0.0.1")
                             : cfg.registrarHost.trimmed().toLower();
    const int port = (cfg.registrarPort > 0) ? cfg.registrarPort : 5060;
    return (port == 5060) ? QStringLiteral("%1@%2").arg(user, host)
                          : QStringLiteral("%1@%2:%3").arg(user, host).arg(port);
}

inline bool isLoopbackHost(const QString& rawHost) {
    const QString h = rawHost.trimmed().toLower();
    if (h.isEmpty() || h == QStringLiteral("localhost") || h == QStringLiteral("::1")) {
        return true;
    }
    return h.startsWith(QStringLiteral("127."));
}

inline QString activeSceneKey(const AccountConfig& cfg) {
    if (cfg.p2pMode) {
        return QStringLiteral("p2p");
    }
    const QString host = cfg.registrarHost.trimmed();
    if (host == QStringLiteral("10.105.240.15")) {
        return QStringLiteral("bupt");
    }
    return isLoopbackHost(host) ? QStringLiteral("local") : QStringLiteral("lan");
}

struct SceneGuideRow {
    QString label;
    QString value;
    bool mono = true;
};

struct SceneGuideSection {
    QString heading;
    QList<SceneGuideRow> rows;
    QString note;
};

struct SceneGuide {
    QString key;
    QString title;
    QString subtitle;
    QList<SceneGuideSection> sections;
    QString footerTip;
    QString copyText;
};

inline SceneGuide buildSceneGuide(const QString& requestedKey,
                                  const AccountConfig& activeCfg,
                                  const QString& detectedLanHost,
                                  const QString& localSipUri = QString(),
                                  int boundSipPort = 0,
                                  int demoSipPort = 5060,
                                  int demoTurnPort = 3478,
                                  const QString& parallelsHostIp = QString(),
                                  const QString& parallelsVmIp = QString()) {
    const QString key = (requestedKey == QStringLiteral("lan") ||
                         requestedKey == QStringLiteral("p2p") ||
                         requestedKey == QStringLiteral("bupt"))
                            ? requestedKey
                            : QStringLiteral("local");
    const QString currentMode = activeSceneKey(activeCfg);
    const QString selfUser = activeCfg.username.trimmed().isEmpty()
                                 ? QStringLiteral("3001")
                                 : activeCfg.username.trimmed();
    const QString peerUser = (selfUser == QStringLiteral("3002"))
                                 ? QStringLiteral("3001")
                                 : QStringLiteral("3002");
    const QString peerPass = AccountConfig::demoPassword(peerUser).isEmpty()
                                 ? QStringLiteral("bupt3002")
                                 : AccountConfig::demoPassword(peerUser);

    const int safeDemoSip = (demoSipPort > 0 && demoSipPort <= 65535) ? demoSipPort : 5060;
    const int safeTurnPort = (demoTurnPort > 0 && demoTurnPort <= 65535) ? demoTurnPort : 3478;
    const int localSipPort = (currentMode == QStringLiteral("local") && activeCfg.registrarPort > 0)
                                 ? activeCfg.registrarPort
                                 : safeDemoSip;
    const int lanSipPort = (currentMode == QStringLiteral("lan") && activeCfg.registrarPort > 0)
                               ? activeCfg.registrarPort
                               : safeDemoSip;

    QString lanHost = detectedLanHost.trimmed();
    if (currentMode == QStringLiteral("lan") && !activeCfg.registrarHost.trimmed().isEmpty()) {
        lanHost = activeCfg.registrarHost.trimmed();
    }
    const bool hasLanIp = !isLoopbackHost(lanHost);
    const QString lanDisplay = hasLanIp ? lanHost : QStringLiteral("<本机局域网IP>");

    SceneGuide g;
    g.key = key;

    if (key == QStringLiteral("local")) {
        g.title = QStringLiteral("本地双端回环配置");
        g.subtitle = QStringLiteral("同一台电脑开启两个客户端窗口，经 127.0.0.1 本地 SIP 服务互通。");

        SceneGuideSection peerSec;
        peerSec.heading = QStringLiteral("另一端窗口填写参数（分机 %1）").arg(peerUser);
        peerSec.rows = {
            {QStringLiteral("SIP 服务器"), QStringLiteral("127.0.0.1 : %1 (UDP)").arg(localSipPort), true},
            {QStringLiteral("账号 / 密码"), QStringLiteral("%1 / %2").arg(peerUser, peerPass), true},
            {QStringLiteral("本机 IP/端口"), QStringLiteral("127.0.0.1 · 端口 0 (自动)"), true},
            {QStringLiteral("回拨本机"), QStringLiteral("sip:%1@127.0.0.1:%2").arg(selfUser).arg(localSipPort), true},
            {QStringLiteral("试音 IVR"), QStringLiteral("sip:12345@127.0.0.1:%1").arg(localSipPort), true},
        };
        peerSec.note = QStringLiteral("本机当前为分机 %1；使用 demo/start_classroom_demo.command 会自动配置并注册 3001 与 3002。")
                           .arg(selfUser);

        SceneGuideSection natSec;
        natSec.heading = QStringLiteral("回环媒体与穿透验证（可选）");
        natSec.rows = {
            {QStringLiteral("STUN / TURN"), QStringLiteral("127.0.0.1:%1（账号 bupt / bupt2026）").arg(safeTurnPort), true},
            {QStringLiteral("双窗音视频"), QStringLiteral("3001 真实摄像头 · 3002 Studio Cam + 空声卡"), false},
        };
        natSec.note = QStringLiteral("单机双开建议 3002 保持空声卡与虚拟画面，防止麦克风啸叫和摄像头占用冲突。");

        g.sections = {peerSec, natSec};
        g.footerTip = QStringLiteral("左侧已自动填入默认目标，直接点击「语音呼叫」或「视频呼叫」即可。");
    } else if (key == QStringLiteral("lan")) {
        g.title = QStringLiteral("局域网跨设备接入");
        g.subtitle = QStringLiteral("本机运行 SIP + TURN 服务，同 Wi-Fi / 校园网 / 热点下的手机和队友电脑可直接注册互通。");

        SceneGuideSection phoneSec;
        phoneSec.heading = QStringLiteral("手机端填写参数（Linphone / Zoiper · 分机 3003）");
        phoneSec.rows = {
            {QStringLiteral("服务器 / 域名"), QStringLiteral("%1:%2").arg(lanDisplay).arg(lanSipPort), true},
            {QStringLiteral("账号 / 密码"), QStringLiteral("3003 / bupt3003"), true},
            {QStringLiteral("协议 / 认证域"), QStringLiteral("SIP UDP · Realm: bupt-voip"), true},
            {QStringLiteral("STUN / TURN"), QStringLiteral("%1:%2（bupt / bupt2026）").arg(lanDisplay).arg(safeTurnPort), true},
            {QStringLiteral("手机拨本机"), QStringLiteral("%1 或 sip:%1@%2:%3").arg(selfUser, lanDisplay).arg(lanSipPort), true},
        };
        phoneSec.note = QStringLiteral("手机 App 请选择 UDP 并关闭 TLS/SRTP；本机呼叫手机直接输入 3003。");

        SceneGuideSection mateSec;
        mateSec.heading = QStringLiteral("队友电脑填写参数（BUPT-SipPhone · 分机 3004）");
        mateSec.rows = {
            {QStringLiteral("服务器 / 端口"), QStringLiteral("%1 : %2 (UDP)").arg(lanDisplay).arg(lanSipPort), true},
            {QStringLiteral("账号 / 密码"), QStringLiteral("3004 / bupt3004（其他设备 3006 / bupt3006）"), true},
            {QStringLiteral("本机 IP/端口"), QStringLiteral("留空（自动选局域网网卡）· 端口 0"), true},
            {QStringLiteral("队友拨本机"), QStringLiteral("%1 或 sip:%1@%2:%3").arg(selfUser, lanDisplay).arg(lanSipPort), true},
        };
        mateSec.note = QStringLiteral("不同设备务必使用不同分机号（3003 手机 / 3004 队友 / 3006 其他），避免同号注册互相顶掉。");

        g.sections = {phoneSec, mateSec};
        g.footerTip = hasLanIp
                          ? QStringLiteral("确保双方同网段可达 %1:%2；若校园网有 AP 隔离，可改连同一手机热点。")
                                .arg(lanDisplay)
                                .arg(lanSipPort)
                          : QStringLiteral("当前未检测到可用局域网 IPv4，请先连接 Wi-Fi 或手机热点后再切换。");
    } else if (key == QStringLiteral("p2p")) {
        const int selfP2pPort = (currentMode == QStringLiteral("p2p") && boundSipPort > 0)
                                    ? boundSipPort
                                    : ((currentMode == QStringLiteral("p2p") && activeCfg.localUdpPort > 0)
                                           ? activeCfg.localUdpPort
                                           : AccountConfig::defaultP2pPort(selfUser));
        const int peerP2pPort = AccountConfig::defaultP2pPort(peerUser);

        QString selfBindIp = activeCfg.localAddress.trimmed();
        if (!localSipUri.trimmed().isEmpty()) {
            const int atIdx = localSipUri.indexOf(QLatin1Char('@'));
            if (atIdx >= 0) {
                selfBindIp = localSipUri.mid(atIdx + 1).section(QLatin1Char(':'), 0, 0).section(QLatin1Char(';'), 0, 0).trimmed();
            }
        }
        const QString pHost = parallelsHostIp.trimmed();
        const QString pVm = parallelsVmIp.trimmed();
        const bool isParallelsHost = !pHost.isEmpty() && !pVm.isEmpty();
        const bool isParallelsGuest = !isParallelsHost &&
                                      selfBindIp.startsWith(QStringLiteral("10.211.55.")) &&
                                      selfBindIp != QStringLiteral("10.211.55.2");

        if (isParallelsHost) {
            const QString macP2pUri = (currentMode == QStringLiteral("p2p") && !localSipUri.trimmed().isEmpty())
                                          ? localSipUri.trimmed()
                                          : QStringLiteral("sip:%1@%2:%3").arg(selfUser, pHost).arg(selfP2pPort);
            const QString macP2pDisplay = (currentMode == QStringLiteral("p2p") && !localSipUri.trimmed().isEmpty())
                                              ? macP2pUri
                                              : (macP2pUri + QStringLiteral("（切换后生效）"));
            const QString winP2pUri = QStringLiteral("sip:3004@%1:5068").arg(pVm);

            g.title = QStringLiteral("无服务器 P2P 直连（Mac ↔ Win）");
            g.subtitle = QStringLiteral("已检测到 Parallels Windows 11 虚拟机，切换至此模式将自动绑定共享网桥并加载 Windows 端 3004。");

            SceneGuideSection selfSec;
            selfSec.heading = QStringLiteral("Mac 宿主机直连地址（本机）");
            selfSec.rows = {
                {QStringLiteral("Mac 监听 URI"), macP2pDisplay, true},
                {QStringLiteral("共享网桥 / 端口"), QStringLiteral("%1 · 3001:5062 · 3004:5068").arg(pHost), true},
                {QStringLiteral("模式与协议"), QStringLiteral("无代理直连（免密码）· 传输 UDP"), false},
            };
            selfSec.note = QStringLiteral("切换至 P2P 后左侧将自动填入 Windows 端 URI，也可点「复制」按钮发给其他队友直连。");

            SceneGuideSection peerSec;
            peerSec.heading = QStringLiteral("Windows 11 虚拟机对端（自动加载）");
            peerSec.rows = {
                {QStringLiteral("Win 端监听 URI"), winP2pUri, true},
                {QStringLiteral("Mac 呼叫 Win"), winP2pUri, true},
                {QStringLiteral("Win 呼叫 Mac"), macP2pUri, true},
                {QStringLiteral("其他跨机直连"), QStringLiteral("队友端选 P2P，账号 3004 · 端口 5068，互填对方局域网 IP:端口"), false},
            };
            peerSec.note = QStringLiteral("P2P 模式无需 SIP 服务器，必须填写包含 IP 和端口的完整 SIP URI。");

            g.sections = {selfSec, peerSec};
            g.footerTip = QStringLiteral("右上角选择「P2P 直连 (Mac ↔ Win)」即自动加载双端，左侧点「语音呼叫」或「视频呼叫」即可互通。");
        } else if (isParallelsGuest) {
            const QString winUri = (currentMode == QStringLiteral("p2p") && !localSipUri.trimmed().isEmpty())
                                       ? localSipUri.trimmed()
                                       : QStringLiteral("sip:%1@%2:%3").arg(selfUser, selfBindIp).arg(selfP2pPort);
            const QString macUri = QStringLiteral("sip:3001@10.211.55.2:5062");

            g.title = QStringLiteral("无服务器 P2P 直连（Win ↔ Mac）");
            g.subtitle = QStringLiteral("当前位于 Parallels 共享网桥，可直接与 Mac 宿主机 3001 进行跨系统音视频与消息直连。");

            SceneGuideSection selfSec;
            selfSec.heading = QStringLiteral("Windows 端监听地址（本机）");
            selfSec.rows = {
                {QStringLiteral("本机监听 URI"), winUri, true},
                {QStringLiteral("端口约定"), QStringLiteral("3004:5068（Win 端）· 3001:5062（Mac 端）"), true},
                {QStringLiteral("模式与协议"), QStringLiteral("无代理直连（免密码）· 传输 UDP"), false},
            };
            selfSec.note = QStringLiteral("已自动绑定共享网桥地址，直接与 Mac 宿主机互通。");

            SceneGuideSection peerSec;
            peerSec.heading = QStringLiteral("Mac 宿主机对端（Parallels 共享网桥）");
            peerSec.rows = {
                {QStringLiteral("Mac 端监听 URI"), macUri, true},
                {QStringLiteral("Win 呼叫 Mac"), macUri, true},
                {QStringLiteral("Mac 呼叫 Win"), winUri, true},
            };
            peerSec.note = QStringLiteral("左侧已自动填入 Mac 宿主机地址，直接点击「语音呼叫」或「视频呼叫」即可回拨。");

            g.sections = {selfSec, peerSec};
            g.footerTip = QStringLiteral("若需与其他局域网电脑直连，可改填对方局域网 IP:端口（如 sip:3002@<IP>:5064）。");
        } else {
            const QString selfUri = (currentMode == QStringLiteral("p2p") && !localSipUri.trimmed().isEmpty())
                                        ? localSipUri.trimmed()
                                        : QStringLiteral("sip:%1@%2:%3").arg(selfUser, lanDisplay).arg(selfP2pPort);
            const QString selfUriDisplay = (currentMode == QStringLiteral("p2p") && !localSipUri.trimmed().isEmpty())
                                               ? selfUri
                                               : (selfUri + QStringLiteral("（切换后生效）"));

            g.title = QStringLiteral("无服务器 P2P 直连");
            g.subtitle = QStringLiteral("无需 SIP 注册服务器与密码，两端直接向对方的 IP:端口 发起 INVITE 建链。");

            SceneGuideSection selfSec;
            selfSec.heading = QStringLiteral("本机直连地址（发给对方拨打）");
            selfSec.rows = {
                {QStringLiteral("本机监听 URI"), selfUriDisplay, true},
                {QStringLiteral("端口约定"), QStringLiteral("3001:5062 · 3002:5064 · 3003:5066\n3004:5068 · 3005:5070 · 3006:5072"), true},
                {QStringLiteral("模式与协议"), QStringLiteral("无代理直连（免密码）· 传输 UDP"), false},
            };
            selfSec.note = QStringLiteral("切换至 P2P 后可点左侧「复制」按钮一键复制本机实时监听 URI。");

            SceneGuideSection peerSec;
            peerSec.heading = QStringLiteral("对端填写与互拨方式");
            peerSec.rows = {
                {QStringLiteral("单机双开直连"), QStringLiteral("两窗选 P2P、本机 IP 填 127.0.0.1\n拨打 sip:%1@127.0.0.1:%2")
                                                     .arg(peerUser)
                                                     .arg(peerP2pPort), true},
                {QStringLiteral("队友电脑设置"), QStringLiteral("勾选「无代理 P2P」，账号 3004 · 端口 5068 · 本机 IP 留空"), false},
                {QStringLiteral("跨机互相拨打"), QStringLiteral("队友拨 %1\n本机拨 sip:3004@<队友IP>:5068").arg(selfUri), true},
            };
            peerSec.note = QStringLiteral("P2P 模式必须输入带 IP 和端口的完整 SIP URI，不能仅输入分机号。");

            g.sections = {selfSec, peerSec};
            g.footerTip = QStringLiteral("同网段可达且关闭防火墙拦截 UDP 5062–5072 与 RTP 媒体端口即可直连。");
        }
    } else {
        const QString campusUser = (currentMode == QStringLiteral("bupt") && !activeCfg.username.trimmed().isEmpty())
                                       ? activeCfg.username.trimmed()
                                       : QStringLiteral("3005");

        g.title = QStringLiteral("北邮校内呼叫中心");
        g.subtitle = QStringLiteral("连接课程实验专用校内 SIP 服务器，用于实网注册、IVR 试音与课堂验收。");

        SceneGuideSection srvSec;
        srvSec.heading = QStringLiteral("本机与队友统一填写的服务器参数");
        srvSec.rows = {
            {QStringLiteral("SIP 服务器"), QStringLiteral("10.105.240.15 : 5060 (UDP)"), true},
            {QStringLiteral("分机 / 密码"), QStringLiteral("%1（占位） / 填课程现场分配密码").arg(campusUser), true},
            {QStringLiteral("本机 IP/端口"), QStringLiteral("留空（自动选校园网网卡）· 端口 0 (自动)"), true},
            {QStringLiteral("NAT 信令辅助"), QStringLiteral("启用 Via rport + Contact 重写 · Keep-Alive 15 秒"), false},
        };
        srvSec.note = QStringLiteral("出于安全默认不保存校内密码；切换「北邮校内」后请到设置页填入实际分机和密码并点击「保存并应用」。");

        SceneGuideSection callSec;
        callSec.heading = QStringLiteral("校内测试与互拨方式");
        callSec.rows = {
            {QStringLiteral("校内测试台"), QStringLiteral("sip:12345@10.105.240.15:5060（或直接填 12345）"), true},
            {QStringLiteral("呼叫队友端"), QStringLiteral("sip:<对方校内分机>@10.105.240.15:5060"), true},
            {QStringLiteral("接入前提"), QStringLiteral("连接北邮校园网或校园 VPN，确保可达 10.105.240.15"), false},
        };

        g.sections = {srvSec, callSec};
        g.footerTip = QStringLiteral("队友端同样连接 10.105.240.15:5060 并登录各自被分配的分机号即可互拨。");
    }

    QStringList lines;
    lines << QStringLiteral("【BUPT-SipPhone · %1】").arg(g.title);
    for (const auto& sec : g.sections) {
        lines << QStringLiteral("\n[%1]").arg(sec.heading);
        for (const auto& r : sec.rows) {
            lines << QStringLiteral("- %1: %2").arg(r.label, r.value);
        }
        if (!sec.note.isEmpty()) {
            lines << QStringLiteral("  注: %1").arg(sec.note);
        }
    }
    if (!g.footerTip.isEmpty()) {
        lines << QStringLiteral("\n%1").arg(g.footerTip);
    }
    g.copyText = lines.join(QLatin1Char('\n'));
    return g;
}

inline void registerSipMetaTypes() {
    qRegisterMetaType<bupt::AccountConfig>("bupt::AccountConfig");
    qRegisterMetaType<bupt::SipPacketRecord>("bupt::SipPacketRecord");
    qRegisterMetaType<bupt::QosSnapshot>("bupt::QosSnapshot");
    qRegisterMetaType<bupt::NatProbeResult>("bupt::NatProbeResult");
    qRegisterMetaType<bupt::ContactItem>("bupt::ContactItem");
    qRegisterMetaType<bupt::CallHistoryItem>("bupt::CallHistoryItem");
    qRegisterMetaType<bupt::ChatMessageItem>("bupt::ChatMessageItem");
}

}  // namespace bupt

Q_DECLARE_METATYPE(bupt::AccountConfig)
Q_DECLARE_METATYPE(bupt::SipPacketRecord)
Q_DECLARE_METATYPE(bupt::QosSnapshot)
Q_DECLARE_METATYPE(bupt::NatProbeResult)
Q_DECLARE_METATYPE(bupt::ContactItem)
Q_DECLARE_METATYPE(bupt::CallHistoryItem)
Q_DECLARE_METATYPE(bupt::ChatMessageItem)
