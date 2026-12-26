#pragma once

#include "SipTypes.h"

#include <QList>
#include <QString>

namespace bupt {

class CallStorage {
public:
    explicit CallStorage(const QString& profileName = QStringLiteral("default"),
                         const QString& dataDir = QString());

    void setProfile(const QString& profileName, const QString& dataDir = QString());

    QString profileName() const;
    QString dataDirectory() const;
    QString storageFilePath() const;

    bool load();
    bool save() const;

    AccountConfig accountConfig() const;
    void setAccountConfig(const AccountConfig& cfg);

    QList<ContactItem> contacts() const;
    void setContacts(const QList<ContactItem>& contacts);
    void addContact(const ContactItem& contact);
    bool removeContactAt(int index);

    QList<CallHistoryItem> callHistory() const;
    void addCallHistory(const CallHistoryItem& item);
    void clearCallHistory();

    QList<ChatMessageItem> chatMessages() const;
    QList<ChatMessageItem> chatMessagesForAccount(const QString& ownerKey) const;
    QList<ChatMessageItem> chatMessagesForPeer(const QString& ownerKey,
                                               const QString& peerKey,
                                               const QString& defaultHost = QString(),
                                               int defaultPort = 5060) const;
    void addChatMessage(const ChatMessageItem& item);
    bool updateLatestOutgoingMessageStatus(const QString& ownerKey,
                                           const QString& peerKey,
                                           bool delivered,
                                           const QString& reason,
                                           const QString& defaultHost = QString(),
                                           int defaultPort = 5060);
    void clearChatMessages();
    void clearChatMessagesForPeer(const QString& ownerKey,
                                  const QString& peerKey,
                                  const QString& defaultHost = QString(),
                                  int defaultPort = 5060);

    static QList<ContactItem> defaultContacts(const QString& registrarHost = QStringLiteral("127.0.0.1"),
                                              int registrarPort = 5060);

private:
    QString sanitizedProfileName(const QString& name) const;
    void ensureDefaultContacts();

    QString m_profileName;
    QString m_dataDir;
    AccountConfig m_accountConfig;
    QList<ContactItem> m_contacts;
    QList<CallHistoryItem> m_callHistory;
    QList<ChatMessageItem> m_chatMessages;
};

}  // namespace bupt
