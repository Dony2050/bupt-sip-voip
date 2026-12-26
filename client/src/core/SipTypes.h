#pragma once

#include <QMetaType>
#include <QString>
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
    bool useTcp = false;
    bool p2pMode = false;  // true = direct sip:ip:port without SIP Registrar
    bool enableIce = true;
    QString stunServer = QStringLiteral("127.0.0.1:3478");
    bool enableTurn = false;
    QString turnServer = QStringLiteral("127.0.0.1:3478");
    QString turnUser = QStringLiteral("bupt");
    QString turnPass = QStringLiteral("bupt2026");
    bool enableRport = true;
    bool allowContactRewrite = true;
    int keepAliveSec = 15;
    bool enableVideo = true;
    bool useColorbarSource = false;
    QString videoSourceMode = QStringLiteral("auto");  // "auto" | "studio" | "camera" | "colorbar"
    bool useNullAudio = false;

    static AccountConfig localServerPreset(const QString& user = QStringLiteral("3001"),
                                           const QString& pass = QStringLiteral("bupt3001"),
                                           int localPort = 0) {
        AccountConfig cfg;
        cfg.profileName = user.isEmpty() ? QStringLiteral("local") : user;
        cfg.displayName = QStringLiteral("BUPT 分机 %1").arg(user);
        cfg.username = user;
        cfg.password = pass;
        cfg.registrarHost = QStringLiteral("127.0.0.1");
        cfg.registrarPort = 5060;
        cfg.localUdpPort = localPort;
        cfg.useTcp = false;
        cfg.p2pMode = false;
        cfg.enableIce = true;
        cfg.stunServer = QStringLiteral("127.0.0.1:3478");
        cfg.enableTurn = false;
        cfg.turnServer = QStringLiteral("127.0.0.1:3478");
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

    static AccountConfig buptCampusPreset(const QString& user = QStringLiteral("3001"),
                                          const QString& pass = QString()) {
        AccountConfig cfg;
        cfg.profileName = QStringLiteral("bupt_campus_%1").arg(user.isEmpty() ? QStringLiteral("3001") : user);
        cfg.displayName = QStringLiteral("北邮校内分机 %1").arg(user);
        cfg.username = user;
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
};

struct QosSnapshot {
    qint64 timestampMs = 0;
    double rttMs = 0.0;
    double jitterMs = 0.0;
    double lossPercent = 0.0;
    double audioTxKbps = 0.0;
    double audioRxKbps = 0.0;
    double videoTxKbps = 0.0;
    double videoRxKbps = 0.0;
    QString audioCodec;
    QString videoCodec;
    QString videoResolution;
    double videoFps = 0.0;
    quint32 txPackets = 0;
    quint32 rxPackets = 0;
    quint32 rxLost = 0;
    bool iceActive = false;
    QString icePairInfo;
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
    QString timestamp;
    QString peerUri;
    QString direction;  // "呼出" / "呼入" / "未接"
    bool isVideo = false;
    int durationSec = 0;
    QString status;
};

struct ChatMessageItem {
    QString timestamp;
    QString ownerKey;      // Canonical local account key (e.g. "3001@127.0.0.1") for account-level isolation
    QString peerUri;       // Cleaned peer SIP URI (without angle brackets or display name)
    bool outgoing = false;
    QString text;
    bool delivered = true;
    int deliveryState = 1; // 0 = sending, 1 = delivered (2xx), 2 = failed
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
    QString s = cleanSipUri(rawUri).toLower();
    if (s.isEmpty()) {
        return s;
    }
    if (s.startsWith(QStringLiteral("sips:"))) {
        s = s.mid(5);
    } else if (s.startsWith(QStringLiteral("sip:"))) {
        s = s.mid(4);
    }

    const int at = s.indexOf(QLatin1Char('@'));
    if (at < 0) {
        const QString host = defaultHost.trimmed().toLower();
        if (host.isEmpty()) {
            return s;
        }
        const int port = (defaultPort > 0) ? defaultPort : 5060;
        return (port == 5060) ? QStringLiteral("%1@%2").arg(s, host)
                              : QStringLiteral("%1@%2:%3").arg(s, host).arg(port);
    }

    const QString user = s.left(at).trimmed();
    QString hostPort = s.mid(at + 1).trimmed();
    if (hostPort.endsWith(QStringLiteral(":5060"))) {
        hostPort.chop(5);
    } else if (!defaultHost.trimmed().isEmpty() && defaultPort > 0 && defaultPort != 5060) {
        const QString regHostPort = QStringLiteral("%1:%2").arg(defaultHost.trimmed().toLower()).arg(defaultPort);
        if (hostPort == regHostPort) {
            hostPort = defaultHost.trimmed().toLower();
        }
    }
    return user + QLatin1Char('@') + hostPort;
}

inline QString canonicalAccountKey(const AccountConfig& cfg) {
    const QString user = cfg.username.trimmed().isEmpty()
                             ? QStringLiteral("default")
                             : cfg.username.trimmed().toLower();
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
