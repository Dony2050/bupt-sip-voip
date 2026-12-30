#include "CallStorage.h"

#include <QDir>
#include <QFile>
#include <QSaveFile>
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
    const bool demo = cfg.registrarHost == QStringLiteral("127.0.0.1") &&
                      cfg.password == AccountConfig::demoPassword(cfg.username);
    obj.insert(QStringLiteral("rememberPasswords"), cfg.rememberPasswords);
    obj.insert(QStringLiteral("password"), cfg.rememberPasswords || demo ? cfg.password : QString());
    obj.insert(QStringLiteral("registrarHost"), cfg.registrarHost);
    obj.insert(QStringLiteral("registrarPort"), cfg.registrarPort);
    obj.insert(QStringLiteral("localUdpPort"), cfg.localUdpPort);
    obj.insert(QStringLiteral("localAddress"), cfg.localAddress);
    obj.insert(QStringLiteral("forceRelay"), cfg.forceRelay);
    obj.insert(QStringLiteral("useTcp"), cfg.useTcp);
    obj.insert(QStringLiteral("p2pMode"), cfg.p2pMode);
    obj.insert(QStringLiteral("enableIce"), cfg.enableIce);
    obj.insert(QStringLiteral("stunServer"), cfg.stunServer);
    obj.insert(QStringLiteral("enableTurn"), cfg.enableTurn);
    obj.insert(QStringLiteral("turnServer"), cfg.turnServer);
    obj.insert(QStringLiteral("turnUser"), cfg.turnUser);
    const bool demoTurn = cfg.turnServer.startsWith(QStringLiteral("127.0.0.1:")) &&
                          cfg.turnUser == QStringLiteral("bupt") && cfg.turnPass == QStringLiteral("bupt2026");
    obj.insert(QStringLiteral("turnPass"), cfg.rememberPasswords || demoTurn ? cfg.turnPass : QString());
    obj.insert(QStringLiteral("enableRport"), cfg.enableRport);
    obj.insert(QStringLiteral("allowContactRewrite"), cfg.allowContactRewrite);
    obj.insert(QStringLiteral("keepAliveSec"), cfg.keepAliveSec);
    obj.insert(QStringLiteral("enableVideo"), cfg.enableVideo);
    obj.insert(QStringLiteral("useColorbarSource"), cfg.useColorbarSource);
    obj.insert(QStringLiteral("audioCodec"), cfg.audioCodec);
    obj.insert(QStringLiteral("videoCodec"), cfg.videoCodec);
    obj.insert(QStringLiteral("videoSourceMode"), cfg.videoSourceMode);
    obj.insert(QStringLiteral("useNullAudio"), cfg.useNullAudio);
    return obj;
}

AccountConfig accountConfigFromJson(const QJsonObject& obj, const QString& fallbackProfile) {
    AccountConfig cfg;
    cfg.profileName = obj.value(QStringLiteral("profileName")).toString(fallbackProfile);
    cfg.displayName = obj.value(QStringLiteral("displayName")).toString(cfg.displayName);
    cfg.username = obj.value(QStringLiteral("username")).toString(cfg.username);
    cfg.rememberPasswords = obj.value(QStringLiteral("rememberPasswords")).toBool();
    cfg.password = obj.value(QStringLiteral("password")).toString();
    cfg.registrarHost = obj.value(QStringLiteral("registrarHost")).toString(cfg.registrarHost);
    cfg.registrarPort = obj.value(QStringLiteral("registrarPort")).toInt(cfg.registrarPort);
    cfg.localUdpPort = obj.value(QStringLiteral("localUdpPort")).toInt(cfg.localUdpPort);
    cfg.localAddress = obj.value(QStringLiteral("localAddress")).toString();
    cfg.forceRelay = obj.value(QStringLiteral("forceRelay")).toBool();
    cfg.useTcp = obj.value(QStringLiteral("useTcp")).toBool(cfg.useTcp);
    cfg.p2pMode = obj.value(QStringLiteral("p2pMode")).toBool(cfg.p2pMode);
    cfg.enableIce = obj.value(QStringLiteral("enableIce")).toBool(cfg.enableIce);
    cfg.stunServer = obj.value(QStringLiteral("stunServer")).toString(cfg.stunServer);
    cfg.enableTurn = obj.value(QStringLiteral("enableTurn")).toBool(cfg.enableTurn);
    cfg.turnServer = obj.value(QStringLiteral("turnServer")).toString(cfg.turnServer);
    cfg.turnUser = obj.value(QStringLiteral("turnUser")).toString(cfg.turnUser);
    cfg.turnPass = obj.value(QStringLiteral("turnPass")).toString();
    cfg.enableRport = obj.value(QStringLiteral("enableRport")).toBool(cfg.enableRport);
    cfg.allowContactRewrite = obj.value(QStringLiteral("allowContactRewrite")).toBool(cfg.allowContactRewrite);
    cfg.keepAliveSec = obj.value(QStringLiteral("keepAliveSec")).toInt(cfg.keepAliveSec);
    cfg.enableVideo = obj.value(QStringLiteral("enableVideo")).toBool(cfg.enableVideo);
    cfg.useColorbarSource = obj.value(QStringLiteral("useColorbarSource")).toBool(cfg.useColorbarSource);
    cfg.audioCodec = obj.value(QStringLiteral("audioCodec")).toString(cfg.audioCodec);
    cfg.videoCodec = obj.value(QStringLiteral("videoCodec")).toString(cfg.videoCodec);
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
    m_writable = !QFile::exists(storageFilePath());
    m_contacts.clear();
    m_callHistory.clear();
    m_chatMessages.clear();
    m_computerUser.clear();
    m_vpsPassword.clear();
    m_vpsTurnPass.clear();
    m_rememberVps = false;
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
    const QString key = canonicalAccountKey(m_accountConfig);
    if (m_contacts.contains(key)) return;
    QList<ContactItem> entries;
    // Direct endpoints are supplied by the other party, never inferred
    // from our own interface. Keep any previously saved address book intact.
    if (!m_accountConfig.p2pMode) {
        entries = defaultContacts(m_accountConfig.registrarHost, m_accountConfig.registrarPort);
        entries.removeIf([&](const ContactItem& c) { return canonicalPeerKey(c.sipUri) == key; });
    }
    m_contacts.insert(key, entries);
}

QList<ContactItem> CallStorage::defaultContacts(const QString& registrarHost, int registrarPort) {
    const QString host = registrarHost.trimmed().isEmpty() ? QStringLiteral("127.0.0.1") : registrarHost.trimmed();
    const int port = registrarPort > 0 ? registrarPort : 5060;
    const QString hostPort = (port == 5060) ? QStringLiteral("%1:5060").arg(host)
                                            : QStringLiteral("%1:%2").arg(host).arg(port);

    if (host == AccountConfig::vpsHost() && port == AccountConfig::vpsPort) {
        return {
            {"主机 3001", "sip:3001@" + hostPort, "VPS 穿透", "电脑 A"},
            {"电脑端 3004", "sip:3004@" + hostPort, "VPS 穿透", "电脑 B"},
        };
    }
    if (host == QStringLiteral("10.105.240.15")) {
        return {
            {QStringLiteral("北邮校内 IVR"), QStringLiteral("sip:12345@%1").arg(hostPort),
             QStringLiteral("北邮实验网"), QStringLiteral("需校内可达，按课程安排确认服务")},
            {QStringLiteral("校内 3005"), QStringLiteral("sip:3005@%1").arg(hostPort),
             QStringLiteral("北邮实验网"), QStringLiteral("校内默认占位分机，按现场分配修改")},
        };
    }
    QList<ContactItem> items;
    items.append(ContactItem{
        QStringLiteral("双端 3001"),
        QStringLiteral("sip:3001@%1").arg(hostPort),
        QStringLiteral("本机双端"),
        QStringLiteral("本机双端主端 (bupt3001)")
    });
    items.append(ContactItem{
        QStringLiteral("双端 3002"),
        QStringLiteral("sip:3002@%1").arg(hostPort),
        QStringLiteral("本机双端"),
        QStringLiteral("本机双端对端 (bupt3002)")
    });
    items.append(ContactItem{
        QStringLiteral("手机端 3003"),
        QStringLiteral("sip:3003@%1").arg(hostPort),
        QStringLiteral("跨设备分机"),
        QStringLiteral("手机端分机 (bupt3003)")
    });
    items.append(ContactItem{
        QStringLiteral("电脑端 3004"),
        QStringLiteral("sip:3004@%1").arg(hostPort),
        QStringLiteral("跨设备分机"),
        QStringLiteral("电脑端分机 (bupt3004)")
    });
    items.append(ContactItem{
        QStringLiteral("校内 3005"),
        QStringLiteral("sip:3005@%1").arg(hostPort),
        QStringLiteral("跨设备分机"),
        QStringLiteral("校内预留分机 (bupt3005)")
    });
    items.append(ContactItem{
        QStringLiteral("其他 3006"),
        QStringLiteral("sip:3006@%1").arg(hostPort),
        QStringLiteral("跨设备分机"),
        QStringLiteral("其他测试设备 (bupt3006)")
    });
    items.append(ContactItem{
        QStringLiteral("测试 IVR 12345"),
        QStringLiteral("sip:12345@%1").arg(hostPort),
        QStringLiteral("语音测试服务"),
        QStringLiteral("本地 SIP 服务器内置欢迎音与回声测试")
    });
    return items;
}

bool CallStorage::load() {
    QFile file(storageFilePath());
    m_writable = !file.exists();
    if (m_writable) {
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
    const int version = root.value(QStringLiteral("schemaVersion")).toInt(1);
    if ((version != 1 && version != 2) || !root.value(QStringLiteral("accountConfig")).isObject()) return false;
    const auto account = root.value(QStringLiteral("accountConfig")).toObject();
    const auto model = accountConfigToJson(AccountConfig{});
    if (!account.contains(QStringLiteral("username"))) return false;
    for (auto it = account.constBegin(); it != account.constEnd(); ++it) {
        if (model.contains(it.key()) && model.value(it.key()).type() != it.value().type()) return false;
    }
    for (const auto& k : {QStringLiteral("callHistory"), QStringLiteral("chatMessages"), QStringLiteral("contacts")}) {
        if (root.contains(k) && !root.value(k).isArray()) return false;
        for (const auto& entry : root.value(k).toArray()) if (!entry.isObject()) return false;
    }
    AccountConfig cfg = accountConfigFromJson(account, m_profileName);
    if (cfg.isCampusLan() && cfg.password.isEmpty() && !cfg.rememberPasswords)
        cfg.password = AccountConfig::demoPassword(cfg.username);
    if (cfg.username.trimmed().isEmpty() || cfg.registrarPort < 1 || cfg.registrarPort > 65535 ||
        cfg.localUdpPort < 0 || cfg.localUdpPort > 65535) return false;
    const QString fallbackOwner = canonicalAccountKey(cfg);
    QJsonObject books;
    if (version == 2) {
        if (!root.value(QStringLiteral("contactBooks")).isObject()) return false;
        books = root.value(QStringLiteral("contactBooks")).toObject();
    } else if (root.contains(QStringLiteral("contacts"))) {
        books.insert(fallbackOwner, root.value(QStringLiteral("contacts")));
    }
    QMap<QString, QList<ContactItem>> contacts;
    for (auto it = books.constBegin(); it != books.constEnd(); ++it) {
        if (!it.value().isArray()) return false;
        auto& entries = contacts[it.key()];
        for (const auto& val : it.value().toArray()) {
            const auto obj = val.toObject();
            ContactItem item{obj.value(QStringLiteral("name")).toString(), obj.value(QStringLiteral("sipUri")).toString(),
                             obj.value(QStringLiteral("group")).toString(), obj.value(QStringLiteral("note")).toString()};
            if (item.sipUri.isEmpty()) return false;
            entries.append(item);
        }
    }
    m_contacts = contacts;
    const auto pair = root.value("computerPreset").toObject();
    m_computerUser = pair.value("username").toString();
    if (!AccountConfig::isComputerUser(m_computerUser)) m_computerUser.clear();
    const auto relay = AccountConfig::computerPreset(m_computerUser, true);
    m_rememberVps = !m_computerUser.isEmpty() && pair.value("account").toString() == canonicalAccountKey(relay) &&
                    pair.value("turnServer").toString() == relay.turnServer;
    m_vpsPassword = m_rememberVps ? pair.value("password").toString() : QString();
    m_vpsTurnPass = m_rememberVps ? pair.value("turnPass").toString() : QString();
    // An existing R3 account is authoritative even before the first switch.
    setAccountConfig(cfg);

    m_callHistory.clear();
    const QJsonArray historyArr = root.value(QStringLiteral("callHistory")).toArray();
    for (const QJsonValue& val : historyArr) {
        if (!val.isObject()) {
            continue;
        }
        const QJsonObject obj = val.toObject();
        CallHistoryItem item;
        item.ownerKey = obj.value(QStringLiteral("ownerKey")).toString(fallbackOwner);
        item.timestamp = obj.value(QStringLiteral("timestamp")).toString();
        item.peerUri = obj.value(QStringLiteral("peerUri")).toString();
        item.direction = obj.value(QStringLiteral("direction")).toString();
        item.isVideo = obj.value(QStringLiteral("isVideo")).toBool();
        item.durationSec = obj.value(QStringLiteral("durationSec")).toInt();
        item.status = obj.value(QStringLiteral("status")).toString();
        m_callHistory.append(item);
    }

    m_chatMessages.clear();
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

    expirePendingMessages();
    m_writable = true;
    return true;
}

bool CallStorage::save() const {
    if (!m_writable) return false;
    QDir dir(m_dataDir);
    if (!dir.exists() && !dir.mkpath(QStringLiteral("."))) {
        return false;
    }

    QJsonObject root;
    root.insert(QStringLiteral("schemaVersion"), 2);
    root.insert(QStringLiteral("accountConfig"), accountConfigToJson(m_accountConfig));
    // Store the inactive account only when the user chose to remember it.
    // The active VPS account is already written above, including by R3.
    if (!m_computerUser.isEmpty() && !m_accountConfig.isVps()) {
        QJsonObject pair{{"username", m_computerUser}};
        if (m_rememberVps) {
            const auto relay = AccountConfig::computerPreset(m_computerUser, true);
            pair.insert("account", canonicalAccountKey(relay));
            pair.insert("turnServer", relay.turnServer);
            pair.insert("password", m_vpsPassword);
            pair.insert("turnPass", m_vpsTurnPass);
        }
        root.insert("computerPreset", pair);
    }

    QJsonObject books;
    for (auto it = m_contacts.constBegin(); it != m_contacts.constEnd(); ++it) {
        QJsonArray entries;
        for (const auto& item : it.value()) {
            entries.append(QJsonObject{{QStringLiteral("name"), item.name},
                                       {QStringLiteral("sipUri"), item.sipUri},
                                       {QStringLiteral("group"), item.group},
                                       {QStringLiteral("note"), item.note}});
        }
        books.insert(it.key(), entries);
    }
    root.insert(QStringLiteral("contactBooks"), books);

    QJsonArray historyArr;
    for (const CallHistoryItem& item : m_callHistory) {
        QJsonObject obj;
        obj.insert(QStringLiteral("timestamp"), item.timestamp);
        obj.insert(QStringLiteral("peerUri"), item.peerUri);
        obj.insert(QStringLiteral("ownerKey"), item.ownerKey);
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

    QSaveFile file(storageFilePath());
    if (!file.open(QIODevice::WriteOnly)) return false;
#ifndef Q_OS_WIN
    if (!file.setPermissions(QFileDevice::ReadOwner | QFileDevice::WriteOwner)) return false;
#endif
    const QByteArray raw = QJsonDocument(root).toJson(QJsonDocument::Indented);
    return file.write(raw) == raw.size() && file.commit();
}

AccountConfig CallStorage::accountConfig() const {
    return m_accountConfig;
}

void CallStorage::setAccountConfig(const AccountConfig& cfg) {
    if (cfg.isVps() || cfg.isCampusLan()) {
        if (m_computerUser != cfg.username) {
            m_vpsPassword.clear();
            m_vpsTurnPass.clear();
            m_rememberVps = false;
        }
        m_computerUser = cfg.username;
        if (cfg.isVps()) {
            m_vpsPassword = cfg.password;
            m_vpsTurnPass = cfg.turnUser == cfg.username && cfg.turnServer == AccountConfig::vpsTurnServer()
                                ? cfg.turnPass : QString();
            m_rememberVps = cfg.rememberPasswords;
        }
    }
    m_accountConfig = cfg;
    ensureDefaultContacts();
    if (m_accountConfig.profileName.isEmpty()) {
        m_accountConfig.profileName = m_profileName;
    }
}

AccountConfig CallStorage::computerPreset(bool vps, const QString& fallbackUser) const {
    const auto user = m_computerUser.isEmpty() ? fallbackUser : m_computerUser;
    auto cfg = AccountConfig::computerPreset(user, vps);
    cfg.profileName = m_profileName;
    cfg.copyMediaFrom(m_accountConfig);
    if (vps) {
        cfg.password = m_vpsPassword;
        cfg.turnPass = m_vpsTurnPass;
        cfg.rememberPasswords = m_rememberVps;
    }
    return cfg;
}

QList<ContactItem> CallStorage::contacts() const {
    auto entries = m_contacts.value(canonicalAccountKey(m_accountConfig));
    // Present the new label for the old bundled entry without rewriting saved contacts.
    if (!m_accountConfig.p2pMode) {
        const auto originalUri = QStringLiteral("sip:3004@%1:%2")
                                     .arg(m_accountConfig.registrarHost).arg(m_accountConfig.registrarPort);
        for (auto& entry : entries) {
            if (entry.sipUri == originalUri && entry.name == QStringLiteral("队友 3004") &&
                entry.group == QStringLiteral("跨设备分机") && entry.note == QStringLiteral("队友电脑分机 (bupt3004)")) {
                entry.name = QStringLiteral("电脑端 3004");
                entry.note = QStringLiteral("电脑端分机 (bupt3004)");
            }
        }
    }
    return entries;
}

void CallStorage::setContacts(const QList<ContactItem>& contacts) {
    m_contacts[canonicalAccountKey(m_accountConfig)] = contacts;
}

void CallStorage::addContact(const ContactItem& contact) {
    m_contacts[canonicalAccountKey(m_accountConfig)].append(contact);
}

bool CallStorage::removeContactAt(int index) {
    auto& entries = m_contacts[canonicalAccountKey(m_accountConfig)];
    if (index < 0 || index >= entries.size()) return false;
    entries.removeAt(index);
    return true;
}

QList<CallHistoryItem> CallStorage::callHistory() const {
    QList<CallHistoryItem> filtered;
    const auto key = canonicalAccountKey(m_accountConfig);
    for (const auto& row : m_callHistory) if (row.ownerKey == key) filtered.append(row);
    return filtered;
}

void CallStorage::addCallHistory(const CallHistoryItem& item) {
    auto row = item;
    row.ownerKey = canonicalAccountKey(m_accountConfig);
    m_callHistory.prepend(row);
    int count = 0;
    m_callHistory.removeIf([&](const auto& h) { return h.ownerKey == row.ownerKey && ++count > kMaxCallHistoryItems; });
}

void CallStorage::clearCallHistory() {
    const auto key = canonicalAccountKey(m_accountConfig);
    m_callHistory.removeIf([&](const auto& h) { return h.ownerKey == key; });
}

QList<ChatMessageItem> CallStorage::chatMessages() const {
    return chatMessagesForAccount(canonicalAccountKey(m_accountConfig));
}

QList<ChatMessageItem> CallStorage::chatMessagesForAccount(const QString& ownerKey) const {
    const QString normOwner = ownerKey.trimmed().isEmpty() ? canonicalAccountKey(m_accountConfig) : ownerKey.trimmed();
    QList<ChatMessageItem> filtered;
    for (const auto& item : m_chatMessages) {
        if (item.ownerKey.trimmed() == normOwner) {
            filtered.append(item);
        }
    }
    return filtered;
}

QList<ChatMessageItem> CallStorage::chatMessagesForPeer(const QString& ownerKey,
                                                        const QString& peerKey,
                                                        const QString& defaultHost,
                                                        int defaultPort) const {
    const QString normOwner = ownerKey.trimmed().isEmpty() ? canonicalAccountKey(m_accountConfig) : ownerKey.trimmed();
    const QString normPeer = canonicalPeerKey(peerKey, defaultHost, defaultPort);
    if (normPeer.isEmpty()) {
        return {};
    }
    QList<ChatMessageItem> filtered;
    for (const auto& item : m_chatMessages) {
        if (!normOwner.isEmpty() && item.ownerKey.trimmed() != normOwner) {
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
    int excess = chatMessagesForAccount(stored.ownerKey).size() - kMaxChatMessageItems;
    if (excess > 0) {
        m_chatMessages.removeIf([&](const auto& m) { return m.ownerKey == stored.ownerKey && excess-- > 0; });
    }
}

bool CallStorage::updateOutgoingMessageStatus(const QString& ownerKey, quintptr pendingId,
                                              bool delivered, const QString& reason) {
    if (!pendingId) return false;
    for (auto& m : m_chatMessages) {
        if (m.outgoing && m.ownerKey == ownerKey && m.pendingId == pendingId && m.deliveryState == 0) {
            m.delivered = delivered;
            m.deliveryState = delivered ? 1 : 2;
            m.statusReason = delivered ? QString() : reason.trimmed();
            m.pendingId = 0;
            return true;
        }
    }
    return false;
}

void CallStorage::expirePendingMessages() {
    for (auto& m : m_chatMessages) {
        if (m.outgoing && m.deliveryState == 0) {
            m.deliveryState = 3;
            m.delivered = false;
            m.pendingId = 0;
            m.statusReason = QStringLiteral("会话已结束，未收到最终响应");
        }
    }
}

void CallStorage::clearChatMessages() {
    const auto key = canonicalAccountKey(m_accountConfig);
    m_chatMessages.removeIf([&](const auto& m) { return m.ownerKey == key; });
}

void CallStorage::clearChatMessagesForPeer(const QString& ownerKey,
                                           const QString& peerKey,
                                           const QString& defaultHost,
                                           int defaultPort) {
    const QString normOwner = ownerKey.trimmed().isEmpty() ? canonicalAccountKey(m_accountConfig) : ownerKey.trimmed();
    const QString normPeer = canonicalPeerKey(peerKey, defaultHost, defaultPort);
    if (normPeer.isEmpty()) {
        return;
    }
    QList<ChatMessageItem> kept;
    kept.reserve(m_chatMessages.size());
    for (const auto& item : m_chatMessages) {
        const bool sameOwner = normOwner.isEmpty() || (item.ownerKey.trimmed() == normOwner);
        const bool samePeer = (canonicalPeerKey(item.peerUri, defaultHost, defaultPort) == normPeer);
        if (sameOwner && samePeer) {
            continue;
        }
        kept.append(item);
    }
    m_chatMessages = std::move(kept);
}

}  // namespace bupt
