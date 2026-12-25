#pragma once

#include <QComboBox>
#include <QLabel>
#include <QPushButton>
#include <QTimer>
#include <QWidget>

namespace bupt {

class DialPadWidget : public QWidget {
    Q_OBJECT
public:
    explicit DialPadWidget(QWidget* parent = nullptr);

    QString targetUri() const;
    void setTargetUri(const QString& uri);
    void setInCall(bool inCall);
    void showDtmfFeedback(const QString& digits);
    void setServerContext(const QString& serverHost,
                          int serverPort,
                          const QString& p2pTargetUri = QString());

signals:
    void voiceCallRequested(const QString& targetUri);
    void videoCallRequested(const QString& targetUri);
    void dtmfRequested(const QString& digit);
    void targetUriChanged(const QString& targetUri);

private:
    void handleKeyPressed(const QString& digit);
    void handleBackspace();
    void appendDigitToTarget(const QString& digit);

    QComboBox* uriCombo_ = nullptr;
    QPushButton* backspaceBtn_ = nullptr;
    QPushButton* chipExt3002_ = nullptr;
    QPushButton* chipIvr_ = nullptr;
    QPushButton* chipP2p_ = nullptr;
    QLabel* modeHintLabel_ = nullptr;
    QLabel* dtmfFeedbackLabel_ = nullptr;
    QPushButton* voiceCallBtn_ = nullptr;
    QPushButton* videoCallBtn_ = nullptr;
    QTimer* dtmfClearTimer_ = nullptr;

    bool inCall_ = false;
    QString recentDtmf_;
    QString ext3002Uri_ = QStringLiteral("sip:3002@127.0.0.1:5060");
    QString ivrUri_ = QStringLiteral("sip:12345@127.0.0.1:5060");
    QString p2pUri_ = QStringLiteral("sip:3002@127.0.0.1:5064");
};

}  // namespace bupt
