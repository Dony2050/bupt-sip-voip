#pragma once

#include "../core/CallStorage.h"
#include "../core/SipEngine.h"
#include "../core/SipTypes.h"
#include "DialPadWidget.h"
#include "LocalDualSession.h"
#include "QosChartWidget.h"
#include "SettingsDialog.h"
#include "SipInspectorWidget.h"
#include "SipCaptureWidget.h"
#include "VideoStageWidget.h"

#include <QButtonGroup>
#include <QComboBox>
#include <QFrame>
#include <QHash>
#include <QJsonObject>
#include <QLabel>
#include <QLineEdit>
#include <QListWidget>
#include <QMainWindow>
#include <QPushButton>
#include <QSlider>
#include <QStackedWidget>
#include <QTcpServer>
#include <QTextBrowser>
#include <memory>

namespace bupt {

class NavRailButton;
class MiniPreviewWidget;
class VuMeterBar;

class MainWindow : public QMainWindow {
    Q_OBJECT
public:
    explicit MainWindow(const bupt::AccountConfig& initialConfig,
                        std::unique_ptr<bupt::CallStorage> storage,
                        bool autoAnswer = false,
                        int controlPort = 0,
                        bool externalServer = false,
                        QWidget* parent = nullptr);
    ~MainWindow() override;

    void applyTheme(bool dark);
    void selectPage(int index);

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
    void onCallMediaStateChanged(int callId, bool audioActive, bool videoActive, bool localHold, bool remoteHold);
    void onInstantMessageReceived(const QString& fromUri, const QString& text, const QString& timestamp);
    void onInstantMessageStatus(quintptr pendingId, const QString& toUri, bool ok, const QString& reason);
    void onSipPacketCaptured(const bupt::SipPacketRecord& record);
    void onQosUpdated(const bupt::QosSnapshot& stats);
    void onAudioLevelUpdated(float txLevel, float rxLevel);
    void onNatProbeFinished(const bupt::NatProbeResult& result);

    // UI actions
    void onHeaderPresetActivated(int comboIdx);
    void onStartCall(const QString& rawUri, bool withVideo);
    void onAnswerIncoming(bool withVideo);
    void onRejectIncoming();
    void onHangupClicked();
    void onHoldToggled(bool checked);
    void onMicMuteToggled(bool checked);
    void onVideoToggleClicked(bool checked);
    void onCycleVideoSource();
    void onRecordToggled(bool checked);
    void onSendDtmf(const QString& digits);
    void onSendImClicked();
    void onAddContactClicked();
    void onDeleteContactClicked();

    // Automation control server
    void onControlNewConnection();

private:
    void buildUi();
    QWidget* buildNavRail();
    QWidget* buildHeaderBar();
    QWidget* buildCallPage();
    QWidget* buildSceneGuideCard(QWidget* parent);
    QWidget* buildContactsDialPage();
    QWidget* buildMessagesPage();
    QWidget* buildDiagnosticsPage();
    void refreshCaptureEndpoint();
    QWidget* buildSettingsPage();

    void connectEngineSignals();
    void refreshContactsList();
    void refreshHistoryList();
    void refreshConversationsList();
    void refreshChatView();
    QString registrationHint(int statusCode) const;
    void refreshHeaderBadges();
    void refreshVideoSourceLabels();
    void updateCallControlStates();
    void refreshAudioRoute();
    void activatePresetByKey(const QString& key);
    AccountConfig computerPreset(bool vps) const;
    void updatePresetComboFromConfig();
    void refreshSceneGuide(bool syncToActive = false);
    void rememberServerEndpoints(const bupt::AccountConfig& cfg);
    QString resolveLanPresetHost() const;
    void startLocalPair(int port);
    void refreshLocalState();
    void ensureDefaultChatTarget();
    void selectChatPeer(const QString& rawUri, bool markRead = true);
    void markPeerRead(const QString& peerKey);
    void updateMessagesNavBadge();
    QString currentOwnerKey() const;
    bool isSelfPeerUri(const QString& uri) const;
    QString normalizeSipUri(const QString& raw) const;
    QString extractPeerKey(const QString& uri) const;
    QString peerDisplayName(const QString& uri) const;
    QString defaultRecordingPath() const;
    bool changeRecording(bool enabled, const QString& path);
    QString recordingPath_;
    QString currentSourceDisplayName() const;

    bool sendInstantMessageTo(const QString& rawUri, const QString& text);
    void syncDialTargets();
    void syncVideoControls();
    void showNotice(const QString& message);
    void resetCallStats();
    void appendFinishedCall(const QString& status);
    bool saveStorage();
    bool applyNewConfig(const bupt::AccountConfig& cfg);

    void startControlServer(int port);
    void stopControlServer();
    QJsonObject handleControlCommand(const QJsonObject& cmd);

    bupt::AccountConfig config_;
    std::unique_ptr<bupt::CallStorage> storage_;
    SipEngine* engine_ = nullptr;

    LocalDualSession* localSession_ = nullptr;
    bool externalServer_ = false;
    bool awaitingMode_ = false;
    int testPeerPort_ = 0;
    int rememberedLocalPort_ = 5060;
    int rememberedTurnPort_ = 3478;
    QString rememberedLanHost_;
    bool customLanHost_ = false;

    bool darkTheme_ = false;  // Crisp Light Theme by default!
    bool autoAnswer_ = false;
    int controlPort_ = 0;
    int currentPage_ = 0;
    QHash<QString, int> unreadByPeer_;

    // Live runtime state
    bool engineInitialized_ = false;
    bool registered_ = false;
    QTimer* registrationTimer_ = nullptr;
    bool unregistering_ = false;
    int lastRegStatusCode_ = 0;
    QString lastRegReason_;
    int activeCallId_ = -1;
    int incomingCallId_ = -1;
    bool inCall_ = false;
    bool callAudioActive_ = false;
    bool callVideoActive_ = false;
    bool callOnHold_ = false;
    bool localVideoSending_ = false;
    bool localHold_ = false;
    bool remoteHold_ = false;
    int lastCallStatus_ = 0;
    int remoteFrames_ = 0;
    QSize remoteSize_;
    int localFrames_ = 0;
    quintptr nextMessageId_ = 1;
    quint64 callGeneration_ = 0;
    QString receivedDtmf_;
    QString dtmfTransport_;
    QosSnapshot lastStats_;
    QHash<QString, QString> drafts_;
    QString draftPeer_;
    QString lastError_;
    QLabel* notice_ = nullptr;
    QTimer* noticeTimer_ = nullptr;
    QPushButton* answerVideoBtn_ = nullptr;
    QPushButton* idleVideoBtn_ = nullptr;
    QPushButton* idleVoiceBtn_ = nullptr;
    QPushButton* idleSourceBtn_ = nullptr;
    QFrame* demoExtensions_ = nullptr;
    QPushButton* quickExtension_ = nullptr;
    QPushButton* quickLanComputer_ = nullptr;
    QPushButton* quickIvr_ = nullptr;
    QString callStateText_ = QStringLiteral("待机中");
    QString activePeerUri_;
    QString activeCallDirection_;
    bool activeCallIsVideo_ = false;
    bool activeCallConnected_ = false;
    bupt::NatProbeResult lastNatResult_;

    // Left Nav Rail
    NavRailButton* navButtons_[5] = {nullptr, nullptr, nullptr, nullptr, nullptr};
    NavRailButton* themeRailBtn_ = nullptr;

    // Top Header Bar
    QLabel* pageTitleLabel_ = nullptr;
    QLabel* pageSubtitleLabel_ = nullptr;
    QLabel* regStatusPill_ = nullptr;
    QComboBox* presetCombo_ = nullptr;
    QPushButton* reregisterBtn_ = nullptr;

    // Main 5-page Stack
    QStackedWidget* pageStack_ = nullptr;

    // Page 0: Call Page
    QFrame* incomingBanner_ = nullptr;
    QLabel* incomingCallerLabel_ = nullptr;
    QLabel* incomingTypeLabel_ = nullptr;
    QStackedWidget* callStageStack_ = nullptr;
    QLineEdit* idleUriEdit_ = nullptr;
    QLabel* idleLocalUriLabel_ = nullptr;
    MiniPreviewWidget* idlePreviewWidget_ = nullptr;
    QLabel* idleSourceLabel_ = nullptr;
    QLabel* idleAudioLabel_ = nullptr;
    QPushButton* idlePreviewToggleBtn_ = nullptr;
    QString guideSelectedKey_ = QStringLiteral("local");
    QString guideCopyText_;
    QPushButton* guideCopyBtn_ = nullptr;
    QLabel* guideActivePill_ = nullptr;
    QPushButton* guideTabBtns_[6] = {};
    QLabel* guideSubtitleLabel_ = nullptr;
    QWidget* guideBodyWidget_ = nullptr;
    QLabel* guideDefaultsLabel_ = nullptr;
    QPushButton* guideActionBtn_ = nullptr;

    VideoStageWidget* videoStage_ = nullptr;
    QFrame* dtmfDrawer_ = nullptr;
    QLabel* dtmfDrawerLabel_ = nullptr;
    QFrame* audioDrawer_ = nullptr;
    QLabel* txLabel_ = nullptr;
    QLabel* rxLabel_ = nullptr;
    VuMeterBar* txVuBar_ = nullptr;
    VuMeterBar* rxVuBar_ = nullptr;
    QSlider* micVolSlider_ = nullptr;
    QSlider* spkVolSlider_ = nullptr;
    QLabel* micVolValLabel_ = nullptr;
    QLabel* spkVolValLabel_ = nullptr;

    QPushButton* micMuteBtn_ = nullptr;
    QPushButton* videoToggleBtn_ = nullptr;
    QPushButton* sourceToggleBtn_ = nullptr;
    QPushButton* holdBtn_ = nullptr;
    QPushButton* recordBtn_ = nullptr;
    QPushButton* dtmfDrawerBtn_ = nullptr;
    QPushButton* audioDrawerBtn_ = nullptr;
    QPushButton* hangupBtn_ = nullptr;

    // Page 1: Contacts & Dialpad
    QLineEdit* contactSearchEdit_ = nullptr;
    QPushButton* segContactsBtn_ = nullptr;
    QPushButton* segHistoryBtn_ = nullptr;
    QStackedWidget* listModeStack_ = nullptr;
    QListWidget* contactsList_ = nullptr;
    QListWidget* historyList_ = nullptr;
    QPushButton* addContactBtn_ = nullptr;
    QPushButton* delContactBtn_ = nullptr;
    QPushButton* clearHistBtn_ = nullptr;
    DialPadWidget* dialPad_ = nullptr;

    // Page 2: Messages (IM)
    QListWidget* convList_ = nullptr;
    QLabel* chatPeerTitleLabel_ = nullptr;
    QLineEdit* imTargetEdit_ = nullptr;
    QTextBrowser* chatView_ = nullptr;
    QLineEdit* imInputEdit_ = nullptr;
    QPushButton* imSendBtn_ = nullptr;

    // Page 3: Diagnostics (QoS + SIP Inspector)
    QosChartWidget* qosChart_ = nullptr;
    SipInspectorWidget* sipInspector_ = nullptr;
    SipCaptureWidget* sipCapture_ = nullptr;
    QPushButton* showCapture_ = nullptr;
    QPushButton* showOverview_ = nullptr;
    QPushButton* captureIndicator_ = nullptr;

    // Page 4: Settings
    SettingsPageWidget* settingsPage_ = nullptr;

    // Automation TCP server
    QTcpServer* controlServer_ = nullptr;
};

}  // namespace bupt
