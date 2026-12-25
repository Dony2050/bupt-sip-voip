#pragma once

#include "../core/CallStorage.h"
#include "../core/SipEngine.h"
#include "../core/SipTypes.h"
#include "DialPadWidget.h"
#include "QosChartWidget.h"
#include "SettingsDialog.h"
#include "SipInspectorWidget.h"
#include "VideoStageWidget.h"

#include <QComboBox>
#include <QFrame>
#include <QHash>
#include <QJsonObject>
#include <QLabel>
#include <QLineEdit>
#include <QListWidget>
#include <QMainWindow>
#include <QPointer>
#include <QPushButton>
#include <QSlider>
#include <QTabWidget>
#include <QTcpServer>
#include <QTcpSocket>
#include <QTextBrowser>
#include <memory>

namespace bupt {

class VuMeterBar;

class MainWindow : public QMainWindow {
    Q_OBJECT
public:
    explicit MainWindow(const bupt::AccountConfig& initialConfig,
                        std::unique_ptr<bupt::CallStorage> storage,
                        bool autoAnswer = false,
                        int controlPort = 0,
                        QWidget* parent = nullptr);
    ~MainWindow() override;

    void applyTheme(bool dark);

protected:
    void closeEvent(QCloseEvent* event) override;

private slots:
    // Engine signal handlers
    void onEngineReady(bool ok, const QString& message);
    void onRegistrationStateChanged(bool registered, int statusCode, const QString& reason);
    void onIncomingCall(int callId, const QString& remoteUri, bool hasVideo);
    void onCallStateChanged(int callId,
                            const QString& stateText,
                            int sipStatusCode,
                            const QString& remoteUri,
                            bool active,
                            bool disconnected);
    void onCallMediaStateChanged(int callId, bool audioActive, bool videoActive, bool onHold);
    void onInstantMessageReceived(const QString& fromUri, const QString& text, const QString& timestamp);
    void onInstantMessageStatus(const QString& toUri, bool ok, const QString& reason);
    void onSipPacketCaptured(const bupt::SipPacketRecord& record);
    void onQosUpdated(const bupt::QosSnapshot& stats);
    void onAudioLevelUpdated(float txLevel, float rxLevel);
    void onNatProbeFinished(const bupt::NatProbeResult& result);

    // UI actions
    void onApplyQuickPreset();
    void onStartCall(const QString& rawUri, bool withVideo);
    void onAnswerIncoming(bool withVideo);
    void onRejectIncoming();
    void onHangupClicked();
    void onHoldToggled(bool checked);
    void onMicMuteToggled(bool checked);
    void onVideoToggleClicked(bool checked);
    void onSourceToggleClicked(bool checked);
    void onRecordToggled(bool checked);
    void onSendDtmf(const QString& digits);
    void onSendImClicked();
    void onAddContactClicked();
    void onDeleteContactClicked();

    // Automation control server
    void onControlNewConnection();
    void onControlSocketReadyRead();

private:
    void buildUi();
    QWidget* buildHeaderBar();
    QWidget* buildLeftPanel();
    QWidget* buildCenterPanel();
    QWidget* buildRightPanel();
    QWidget* buildImTab();

    void connectEngineSignals();
    void refreshContactsList();
    void refreshHistoryList();
    void refreshChatView();
    void refreshHeaderBadges();
    void updateCallControlStates();
    void updatePresetComboFromConfig();
    QString normalizeSipUri(const QString& raw) const;
    QString defaultRecordingPath() const;

    bool sendInstantMessageTo(const QString& rawUri, const QString& text);
    void openSettingsDialog(int tabIndex = 0, bool modal = true);
    void closeSettingsDialog();
    bool applyNewConfig(const bupt::AccountConfig& cfg);

    void startControlServer(int port);
    QJsonObject handleControlCommand(const QJsonObject& cmd);

    bupt::AccountConfig config_;
    std::unique_ptr<bupt::CallStorage> storage_;
    SipEngine* engine_ = nullptr;

    bool darkTheme_ = true;
    bool autoAnswer_ = false;
    int controlPort_ = 0;

    // Live runtime state
    bool engineInitialized_ = false;
    bool registered_ = false;
    int lastRegStatusCode_ = 0;
    QString lastRegReason_;
    int activeCallId_ = -1;
    int incomingCallId_ = -1;
    bool inCall_ = false;
    bool callAudioActive_ = false;
    bool callVideoActive_ = false;
    bool callOnHold_ = false;
    bool localVideoSending_ = true;
    QString callStateText_ = QStringLiteral("待机中");
    QString activePeerUri_;
    QString activeCallDirection_;
    bool activeCallIsVideo_ = false;
    bool activeCallConnected_ = false;
    bupt::NatProbeResult lastNatResult_;

    // Header bar widgets
    QLabel* regStatusPill_ = nullptr;
    QLabel* localUriPill_ = nullptr;
    QLabel* natIcePill_ = nullptr;
    QPushButton* reregisterBtn_ = nullptr;
    QPushButton* themeToggleBtn_ = nullptr;
    QPushButton* settingsBtn_ = nullptr;

    // Left column widgets
    QComboBox* presetCombo_ = nullptr;
    QTabWidget* leftTabs_ = nullptr;
    QListWidget* contactsList_ = nullptr;
    QListWidget* historyList_ = nullptr;

    // Center column widgets
    VideoStageWidget* videoStage_ = nullptr;
    QFrame* incomingBanner_ = nullptr;
    QLabel* incomingCallerLabel_ = nullptr;
    QLabel* incomingTypeLabel_ = nullptr;
    QPushButton* answerVoiceBtn_ = nullptr;
    QPushButton* answerVideoBtn_ = nullptr;
    QPushButton* rejectCallBtn_ = nullptr;

    QPushButton* micMuteBtn_ = nullptr;
    QPushButton* videoToggleBtn_ = nullptr;
    QPushButton* sourceToggleBtn_ = nullptr;
    QPushButton* holdBtn_ = nullptr;
    QPushButton* recordBtn_ = nullptr;
    QPushButton* hangupBtn_ = nullptr;
    VuMeterBar* txVuBar_ = nullptr;
    VuMeterBar* rxVuBar_ = nullptr;
    QSlider* micVolSlider_ = nullptr;
    QSlider* spkVolSlider_ = nullptr;
    QLabel* micVolValLabel_ = nullptr;
    QLabel* spkVolValLabel_ = nullptr;

    // Right column widgets
    QTabWidget* rightTabs_ = nullptr;
    DialPadWidget* dialPad_ = nullptr;
    QLineEdit* imTargetEdit_ = nullptr;
    QTextBrowser* chatView_ = nullptr;
    QLineEdit* imInputEdit_ = nullptr;
    QPushButton* imSendBtn_ = nullptr;
    QosChartWidget* qosChart_ = nullptr;
    SipInspectorWidget* sipInspector_ = nullptr;

    // Active settings dialog (modeless-friendly for automation)
    QPointer<SettingsDialog> settingsDialog_;

    // Automation TCP server
    QTcpServer* controlServer_ = nullptr;
    QHash<QTcpSocket*, QByteArray> socketBuffers_;
};

}  // namespace bupt
