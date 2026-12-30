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

    // In relay-only TCP mode the TURN client-to-server connection must also
    // survive networks where UDP transactions time out before an INVITE.
    bool useTurnTcp() const {
        return !p2pMode && useTcp && enableIce && enableTurn && forceRelay;
    }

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

    static QString campusLanHost() {
        const auto env = qEnvironmentVariable("BUPT_CAMPUS_HOST").trimmed();
        return env.isEmpty() ? QStringLiteral("10.0.0.10") : env;
    }
    static QString vpsHost() {
        const auto env = qEnvironmentVariable("BUPT_VPS_HOST").trimmed();
        return env.isEmpty() ? QStringLiteral("203.0.113.10") : env;
    }
    static QString vpsTurnServer() { return vpsHost() + QStringLiteral(":3478"); }
    static constexpr int campusLanPort = 5060;
    static constexpr int vpsPort = 15060;
    static bool isComputerUser(const QString& user) { return user == "3001" || user == "3004"; }

    bool isCampusLan() const {
        return !p2pMode && isComputerUser(username) &&
               registrarHost == campusLanHost() && registrarPort == campusLanPort;
    }
    bool isVps() const {
        return !p2pMode && isComputerUser(username) &&
               registrarHost == vpsHost() && registrarPort == vpsPort;
    }

    // Start from a clean transport. Never carry a binding, port or password
    // from the other network. Private credentials belong to CallStorage.
    static AccountConfig computerPreset(const QString& user, bool vps) {
        if (!vps) return lanServerPreset(campusLanHost(), user, demoPassword(user), campusLanPort);
        auto cfg = lanServerPreset(vpsHost(), user, {}, vpsPort);
        cfg.useTcp = user == "3001";
        cfg.enableIce = cfg.enableTurn = cfg.forceRelay = true;
        cfg.stunServer = cfg.turnServer = vpsTurnServer();
        cfg.turnUser = user;
        cfg.turnPass.clear();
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
    qint64 epochMs = 0;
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
    if (cfg.isCampusLan()) return QStringLiteral("campus_lan");
    if (cfg.isVps()) return QStringLiteral("vps");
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
    QString dialTip;
    QString defaults;
    QString copyText;  // Empty when the displayed parameters cannot be shared.
};

SceneGuide buildSceneGuide(const QString& requestedKey,
                           const AccountConfig& activeCfg,
                           const QString& detectedLanHost,
                           const QString& localSipUri = QString(),
                           int boundSipPort = 0,
                           int demoSipPort = 5060);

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
