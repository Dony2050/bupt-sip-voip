#include "CallStorage.h"

#include <QDir>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QRegularExpression>

namespace bupt {

namespace {

constexpr int kMaxCallHistoryItems = 200;
constexpr int kMaxChatMessageItems = 500;

QJsonObject accountConfigToJson(const AccountConfig& cfg) {
    QJsonObject obj;
    obj.insert(QStringLiteral("profileName"), cfg.profileName);
    obj.insert(QStringLiteral("displayName"), cfg.displayName);
    obj.insert(QStringLiteral("username"), cfg.username);
    obj.insert(QStringLiteral("password"), cfg.password);
    obj.insert(QStringLiteral("registrarHost"), cfg.registrarHost);
    obj.insert(QStringLiteral("registrarPort"), cfg.registrarPort);
    obj.insert(QStringLiteral("localUdpPort"), cfg.localUdpPort);
    obj.insert(QStringLiteral("useTcp"), cfg.useTcp);
    obj.insert(QStringLiteral("p2pMode"), cfg.p2pMode);
    obj.insert(QStringLiteral("enableIce"), cfg.enableIce);
    obj.insert(QStringLiteral("stunServer"), cfg.stunServer);
    obj.insert(QStringLiteral("enableTurn"), cfg.enableTurn);
    obj.insert(QStringLiteral("turnServer"), cfg.turnServer);
    obj.insert(QStringLiteral("turnUser"), cfg.turnUser);
    obj.insert(QStringLiteral("turnPass"), cfg.turnPass);
    obj.insert(QStringLiteral("enableRport"), cfg.enableRport);
    obj.insert(QStringLiteral("allowContactRewrite"), cfg.allowContactRewrite);
    obj.insert(QStringLiteral("keepAliveSec"), cfg.keepAliveSec);
    obj.insert(QStringLiteral("enableVideo"), cfg.enableVideo);
    obj.insert(QStringLiteral("useColorbarSource"), cfg.useColorbarSource);
    obj.insert(QStringLiteral("videoSourceMode"), cfg.videoSourceMode);
    obj.insert(QStringLiteral("useNullAudio"), cfg.useNullAudio);
    return obj;
}

AccountConfig accountConfigFromJson(const QJsonObject& obj, const QString& fallbackProfile) {
    AccountConfig cfg;
    cfg.profileName = obj.value(QStringLiteral("profileName")).toString(fallbackProfile);
    cfg.displayName = obj.value(QStringLiteral("displayName")).toString(cfg.displayName);
    cfg.username = obj.value(QStringLiteral("username")).toString(cfg.username);
    cfg.password = obj.value(QStringLiteral("password")).toString(cfg.password);
    cfg.registrarHost = obj.value(QStringLiteral("registrarHost")).toString(cfg.registrarHost);
    cfg.registrarPort = obj.value(QStringLiteral("registrarPort")).toInt(cfg.registrarPort);
    cfg.localUdpPort = obj.value(QStringLiteral("localUdpPort")).toInt(cfg.localUdpPort);
    cfg.useTcp = obj.value(QStringLiteral("useTcp")).toBool(cfg.useTcp);
    cfg.p2pMode = obj.value(QStringLiteral("p2pMode")).toBool(cfg.p2pMode);
    cfg.enableIce = obj.value(QStringLiteral("enableIce")).toBool(cfg.enableIce);
    cfg.stunServer = obj.value(QStringLiteral("stunServer")).toString(cfg.stunServer);
    cfg.enableTurn = obj.value(QStringLiteral("enableTurn")).toBool(cfg.enableTurn);
    cfg.turnServer = obj.value(QStringLiteral("turnServer")).toString(cfg.turnServer);
    cfg.turnUser = obj.value(QStringLiteral("turnUser")).toString(cfg.turnUser);
    cfg.turnPass = obj.value(QStringLiteral("turnPass")).toString(cfg.turnPass);
    cfg.enableRport = obj.value(QStringLiteral("enableRport")).toBool(cfg.enableRport);
    cfg.allowContactRewrite = obj.value(QStringLiteral("allowContactRewrite")).toBool(cfg.allowContactRewrite);
    cfg.keepAliveSec = obj.value(QStringLiteral("keepAliveSec")).toInt(cfg.keepAliveSec);
    cfg.enableVideo = obj.value(QStringLiteral("enableVideo")).toBool(cfg.enableVideo);
    cfg.useColorbarSource = obj.value(QStringLiteral("useColorbarSource")).toBool(cfg.useColorbarSource);
    cfg.videoSourceMode = obj.value(QStringLiteral("videoSourceMode")).toString(cfg.videoSourceMode);
    cfg.useNullAudio = obj.value(QStringLiteral("useNullAudio")).toBool(cfg.useNullAudio);
    return cfg;
}

}  // namespace

CallStorage::CallStorage(const QString& profileName, const QString& dataDir) {
    setProfile(profileName, dataDir);
}

void CallStorage::setProfile(const QString& profileName, const QString& dataDir) {
    m_profileName = profileName.trimmed().isEmpty() ? QStringLiteral("default") : profileName.trimmed();
    if (!dataDir.trimmed().isEmpty()) {
        m_dataDir = dataDir.trimmed();
    } else {
        m_dataDir = QDir::homePath() + QStringLiteral("/.bupt_sipphone");
    }
    m_accountConfig = AccountConfig::localServerPreset();
    m_accountConfig.profileName = m_profileName;
    ensureDefaultContacts();
}

QString CallStorage::profileName() const {
    return m_profileName;
}

QString CallStorage::dataDirectory() const {
    return m_dataDir;
}

QString CallStorage::sanitizedProfileName(const QString& name) const {
    QString clean = name;
    clean.replace(QRegularExpression(QStringLiteral("[^A-Za-z0-9_.-]")), QStringLiteral("_"));
    if (clean.isEmpty()) {
        clean = QStringLiteral("default");
    }
    return clean;
}

QString CallStorage::storageFilePath() const {
    return QDir(m_dataDir).filePath(sanitizedProfileName(m_profileName) + QStringLiteral(".json"));
}

void CallStorage::ensureDefaultContacts() {
    if (m_contacts.isEmpty()) {
        m_contacts = defaultContacts(m_accountConfig.registrarHost, m_accountConfig.registrarPort);
    }
}

QList<ContactItem> CallStorage::defaultContacts(const QString& registrarHost, int registrarPort) {
    const QString host = registrarHost.trimmed().isEmpty() ? QStringLiteral("127.0.0.1") : registrarHost.trimmed();
    const int port = registrarPort > 0 ? registrarPort : 5060;
    const QString hostPort = (port == 5060) ? QStringLiteral("%1:5060").arg(host)
                                            : QStringLiteral("%1:%2").arg(host).arg(port);

    QList<ContactItem> items;
    items.append(ContactItem{
        QStringLiteral("分机 3001"),
        QStringLiteral("sip:3001@%1").arg(hostPort),
        QStringLiteral("本地呼叫中心"),
        QStringLiteral("测试终端 A (默认密码 bupt3001)")
    });
    items.append(ContactItem{
        QStringLiteral("分机 3002"),
        QStringLiteral("sip:3002@%1").arg(hostPort),
        QStringLiteral("本地呼叫中心"),
        QStringLiteral("测试终端 B (默认密码 bupt3002)")
    });
    items.append(ContactItem{
        QStringLiteral("分机 3003"),
        QStringLiteral("sip:3003@%1").arg(hostPort),
        QStringLiteral("本地呼叫中心"),
        QStringLiteral("扩展测试终端 (默认密码 bupt3003)")
    });
    items.append(ContactItem{
        QStringLiteral("测试 IVR 12345"),
        QStringLiteral("sip:12345@%1").arg(hostPort),
        QStringLiteral("语音测试服务"),
        QStringLiteral("本地 SIP 服务器内置欢迎音与回声测试")
    });
    items.append(ContactItem{
        QStringLiteral("北邮校内 IVR"),
        QStringLiteral("sip:12345@10.105.240.15:5060"),
        QStringLiteral("北邮实验网"),
        QStringLiteral("北邮通信实验平台 Freeiris2 测试号")
    });
    items.append(ContactItem{
        QStringLiteral("P2P 直连对端 (5064)"),
        QStringLiteral("sip:3002@127.0.0.1:5064"),
        QStringLiteral("P2P 直连"),
        QStringLiteral("无 SIP 代理端到端音视频直连示例")
    });
    return items;
}

bool CallStorage::load() {
    QFile file(storageFilePath());
    if (!file.exists()) {
        ensureDefaultContacts();
        return false;
    }
    if (!file.open(QIODevice::ReadOnly)) {
        ensureDefaultContacts();
        return false;
    }

    const QByteArray raw = file.readAll();
    file.close();

    QJsonParseError err{};
    const QJsonDocument doc = QJsonDocument::fromJson(raw, &err);
    if (err.error != QJsonParseError::NoError || !doc.isObject()) {
        ensureDefaultContacts();
        return false;
    }

    const QJsonObject root = doc.object();
    if (root.contains(QStringLiteral("accountConfig")) && root.value(QStringLiteral("accountConfig")).isObject()) {
        m_accountConfig = accountConfigFromJson(root.value(QStringLiteral("accountConfig")).toObject(), m_profileName);
    }

    m_contacts.clear();
    const QJsonArray contactsArr = root.value(QStringLiteral("contacts")).toArray();
    for (const QJsonValue& val : contactsArr) {
        if (!val.isObject()) {
            continue;
        }
        const QJsonObject obj = val.toObject();
        ContactItem item;
        item.name = obj.value(QStringLiteral("name")).toString();
        item.sipUri = obj.value(QStringLiteral("sipUri")).toString();
        item.group = obj.value(QStringLiteral("group")).toString();
        item.note = obj.value(QStringLiteral("note")).toString();
        if (!item.sipUri.isEmpty()) {
            m_contacts.append(item);
        }
    }
    ensureDefaultContacts();

    m_callHistory.clear();
    const QJsonArray historyArr = root.value(QStringLiteral("callHistory")).toArray();
    for (const QJsonValue& val : historyArr) {
        if (!val.isObject()) {
            continue;
        }
        const QJsonObject obj = val.toObject();
        CallHistoryItem item;
        item.timestamp = obj.value(QStringLiteral("timestamp")).toString();
        item.peerUri = obj.value(QStringLiteral("peerUri")).toString();
        item.direction = obj.value(QStringLiteral("direction")).toString();
        item.isVideo = obj.value(QStringLiteral("isVideo")).toBool();
        item.durationSec = obj.value(QStringLiteral("durationSec")).toInt();
        item.status = obj.value(QStringLiteral("status")).toString();
        m_callHistory.append(item);
    }

    m_chatMessages.clear();
    const QString fallbackOwner = canonicalAccountKey(m_accountConfig);
    const QJsonArray chatArr = root.value(QStringLiteral("chatMessages")).toArray();
    for (const QJsonValue& val : chatArr) {
        if (!val.isObject()) {
            continue;
        }
        const QJsonObject obj = val.toObject();
        ChatMessageItem item;
        item.timestamp = obj.value(QStringLiteral("timestamp")).toString();
        item.ownerKey = obj.value(QStringLiteral("ownerKey")).toString();
        if (item.ownerKey.trimmed().isEmpty()) {
            item.ownerKey = fallbackOwner;
        }
        item.peerUri = cleanSipUri(obj.value(QStringLiteral("peerUri")).toString());
        item.outgoing = obj.value(QStringLiteral("outgoing")).toBool();
        item.text = obj.value(QStringLiteral("text")).toString();
        item.delivered = obj.value(QStringLiteral("delivered")).toBool(true);
        if (obj.contains(QStringLiteral("deliveryState"))) {
            item.deliveryState = obj.value(QStringLiteral("deliveryState")).toInt(item.delivered ? 1 : 2);
        } else {
            item.deliveryState = item.delivered ? 1 : 2;
        }
        item.statusReason = obj.value(QStringLiteral("statusReason")).toString();
        m_chatMessages.append(item);
    }

    return true;
}

bool CallStorage::save() const {
    QDir dir(m_dataDir);
    if (!dir.exists() && !dir.mkpath(QStringLiteral("."))) {
        return false;
    }

    QJsonObject root;
    root.insert(QStringLiteral("schemaVersion"), 1);
    root.insert(QStringLiteral("accountConfig"), accountConfigToJson(m_accountConfig));

    QJsonArray contactsArr;
    for (const ContactItem& item : m_contacts) {
        QJsonObject obj;
        obj.insert(QStringLiteral("name"), item.name);
        obj.insert(QStringLiteral("sipUri"), item.sipUri);
        obj.insert(QStringLiteral("group"), item.group);
        obj.insert(QStringLiteral("note"), item.note);
        contactsArr.append(obj);
    }
    root.insert(QStringLiteral("contacts"), contactsArr);

    QJsonArray historyArr;
    for (const CallHistoryItem& item : m_callHistory) {
        QJsonObject obj;
        obj.insert(QStringLiteral("timestamp"), item.timestamp);
        obj.insert(QStringLiteral("peerUri"), item.peerUri);
        obj.insert(QStringLiteral("direction"), item.direction);
        obj.insert(QStringLiteral("isVideo"), item.isVideo);
        obj.insert(QStringLiteral("durationSec"), item.durationSec);
        obj.insert(QStringLiteral("status"), item.status);
        historyArr.append(obj);
    }
    root.insert(QStringLiteral("callHistory"), historyArr);

    QJsonArray chatArr;
    for (const ChatMessageItem& item : m_chatMessages) {
        QJsonObject obj;
        obj.insert(QStringLiteral("timestamp"), item.timestamp);
        obj.insert(QStringLiteral("ownerKey"), item.ownerKey);
        obj.insert(QStringLiteral("peerUri"), item.peerUri);
        obj.insert(QStringLiteral("outgoing"), item.outgoing);
        obj.insert(QStringLiteral("text"), item.text);
        obj.insert(QStringLiteral("delivered"), item.delivered);
        obj.insert(QStringLiteral("deliveryState"), item.deliveryState);
        if (!item.statusReason.isEmpty()) {
            obj.insert(QStringLiteral("statusReason"), item.statusReason);
        }
        chatArr.append(obj);
    }
    root.insert(QStringLiteral("chatMessages"), chatArr);

    QFile file(storageFilePath());
    if (!file.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        return false;
    }
    const QJsonDocument doc(root);
    const qint64 written = file.write(doc.toJson(QJsonDocument::Indented));
    file.close();
    return written >= 0;
}

AccountConfig CallStorage::accountConfig() const {
    return m_accountConfig;
}

void CallStorage::setAccountConfig(const AccountConfig& cfg) {
    m_accountConfig = cfg;
    if (m_accountConfig.profileName.isEmpty()) {
        m_accountConfig.profileName = m_profileName;
    }
}

QList<ContactItem> CallStorage::contacts() const {
    return m_contacts;
}

void CallStorage::setContacts(const QList<ContactItem>& contacts) {
    m_contacts = contacts;
}

void CallStorage::addContact(const ContactItem& contact) {
    m_contacts.append(contact);
}

bool CallStorage::removeContactAt(int index) {
    if (index < 0 || index >= m_contacts.size()) {
        return false;
    }
    m_contacts.removeAt(index);
    return true;
}

QList<CallHistoryItem> CallStorage::callHistory() const {
    return m_callHistory;
}

void CallStorage::addCallHistory(const CallHistoryItem& item) {
    m_callHistory.prepend(item);
    while (m_callHistory.size() > kMaxCallHistoryItems) {
        m_callHistory.removeLast();
    }
}

void CallStorage::clearCallHistory() {
    m_callHistory.clear();
}

QList<ChatMessageItem> CallStorage::chatMessages() const {
    return m_chatMessages;
}

QList<ChatMessageItem> CallStorage::chatMessagesForAccount(const QString& ownerKey) const {
    const QString normOwner = ownerKey.trimmed().toLower();
    if (normOwner.isEmpty()) {
        return m_chatMessages;
    }
    QList<ChatMessageItem> filtered;
    for (const auto& item : m_chatMessages) {
        if (item.ownerKey.trimmed().toLower() == normOwner) {
            filtered.append(item);
        }
    }
    return filtered;
}

QList<ChatMessageItem> CallStorage::chatMessagesForPeer(const QString& ownerKey,
                                                        const QString& peerKey,
                                                        const QString& defaultHost,
                                                        int defaultPort) const {
    const QString normOwner = ownerKey.trimmed().toLower();
    const QString normPeer = canonicalPeerKey(peerKey, defaultHost, defaultPort);
    if (normPeer.isEmpty()) {
        return {};
    }
    QList<ChatMessageItem> filtered;
    for (const auto& item : m_chatMessages) {
        if (!normOwner.isEmpty() && item.ownerKey.trimmed().toLower() != normOwner) {
            continue;
        }
        if (canonicalPeerKey(item.peerUri, defaultHost, defaultPort) == normPeer) {
            filtered.append(item);
        }
    }
    return filtered;
}

void CallStorage::addChatMessage(const ChatMessageItem& item) {
    ChatMessageItem stored = item;
    if (stored.ownerKey.trimmed().isEmpty()) {
        stored.ownerKey = canonicalAccountKey(m_accountConfig);
    }
    stored.peerUri = cleanSipUri(stored.peerUri);
    m_chatMessages.append(stored);
    while (m_chatMessages.size() > kMaxChatMessageItems) {
        m_chatMessages.removeFirst();
    }
}

bool CallStorage::updateLatestOutgoingMessageStatus(const QString& ownerKey,
                                                    const QString& peerKey,
                                                    bool delivered,
                                                    const QString& reason,
                                                    const QString& defaultHost,
                                                    int defaultPort) {
    const QString normOwner = ownerKey.trimmed().toLower();
    const QString normPeer = canonicalPeerKey(peerKey, defaultHost, defaultPort);
    if (normPeer.isEmpty()) {
        return false;
    }
    for (int i = m_chatMessages.size() - 1; i >= 0; --i) {
        auto& m = m_chatMessages[i];
        if (!m.outgoing) {
            continue;
        }
        if (!normOwner.isEmpty() && m.ownerKey.trimmed().toLower() != normOwner) {
            continue;
        }
        if (canonicalPeerKey(m.peerUri, defaultHost, defaultPort) != normPeer) {
            continue;
        }
        if (m.deliveryState == 0) {
            m.delivered = delivered;
            m.deliveryState = delivered ? 1 : 2;
            m.statusReason = delivered ? QString() : reason.trimmed();
            return true;
        }
    }
    return false;
}

void CallStorage::clearChatMessages() {
    m_chatMessages.clear();
}

void CallStorage::clearChatMessagesForPeer(const QString& ownerKey,
                                           const QString& peerKey,
                                           const QString& defaultHost,
                                           int defaultPort) {
    const QString normOwner = ownerKey.trimmed().toLower();
    const QString normPeer = canonicalPeerKey(peerKey, defaultHost, defaultPort);
    if (normPeer.isEmpty()) {
        return;
    }
    QList<ChatMessageItem> kept;
    kept.reserve(m_chatMessages.size());
    for (const auto& item : m_chatMessages) {
        const bool sameOwner = normOwner.isEmpty() || (item.ownerKey.trimmed().toLower() == normOwner);
        const bool samePeer = (canonicalPeerKey(item.peerUri, defaultHost, defaultPort) == normPeer);
        if (sameOwner && samePeer) {
            continue;
        }
        kept.append(item);
    }
    m_chatMessages = std::move(kept);
}

}  // namespace bupt
