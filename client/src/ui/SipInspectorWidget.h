#pragma once

#include "../core/SipTypes.h"

#include <QCheckBox>
#include <QLabel>
#include <QLineEdit>
#include <QList>
#include <QPlainTextEdit>
#include <QPushButton>
#include <QSyntaxHighlighter>
#include <QStackedWidget>
#include <QTableWidget>
#include <QWidget>

namespace bupt {

class SipSdpSyntaxHighlighter;

class SipInspectorWidget : public QWidget {
    Q_OBJECT
public:
    explicit SipInspectorWidget(QWidget* parent = nullptr);

    void appendPacket(const bupt::SipPacketRecord& record);
    void clear();
    void setDarkTheme(bool dark);

    void updateMedia(const QosSnapshot& stats, bool videoSending, int remoteFrames);
    void resetMedia();
    void finishMedia();
    bool showMedia(bool visible);
    bool focusMediaCall();
    bool writeTrace(const QString& path) const;
    int visibleCount() const { return packetTable_->rowCount(); }
    int packetCount() const { return packets_.size(); }
    QList<bupt::SipPacketRecord> packets() const { return packets_; }

private:
    bool matchesFilter(const bupt::SipPacketRecord& record) const;
    void addRowForPacket(const bupt::SipPacketRecord& record, int storageIndex);
    void rebuildTable();
    void showPacketDetails(int storageIndex);
    void exportLogs();
    void copySelectedRaw();

    QLineEdit* filterEdit_ = nullptr;
    QCheckBox* sdpOnlyCheck_ = nullptr;
    QLabel* countLabel_ = nullptr;
    QStackedWidget* detailStack_ = nullptr;
    QPushButton* mediaBtn_ = nullptr;
    QLabel* mediaTitle_ = nullptr;
    QPlainTextEdit* mediaText_ = nullptr;
    QString mediaCall_;
    QPushButton* focusBtn_ = nullptr;
    QString focusedCall_;
    QLabel* transactionLabel_ = nullptr;
    bool manualSelection_ = false;
    QPushButton* clearBtn_ = nullptr;
    QPushButton* exportBtn_ = nullptr;

    QTableWidget* packetTable_ = nullptr;
    QLabel* detailMetaLabel_ = nullptr;
    QPushButton* copyBtn_ = nullptr;
    QPlainTextEdit* detailText_ = nullptr;
    SipSdpSyntaxHighlighter* highlighter_ = nullptr;

    QList<bupt::SipPacketRecord> packets_;
    int selectedStorageIndex_ = -1;
    bool darkTheme_ = false;
};

}  // namespace bupt
