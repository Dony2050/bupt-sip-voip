#include "MainWindow.h"

#include <QApplication>
#include <QCloseEvent>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QFormLayout>
#include <QHBoxLayout>
#include <QHostAddress>
#include <QJsonDocument>
#include <QMessageBox>
#include <QPainter>
#include <QPixmap>
#include <QScreen>
#include <QScrollBar>
#include <QStandardPaths>
#include <QStyle>
#include <QTabBar>
#include <QTimer>
#include <QVBoxLayout>
#include <algorithm>

namespace bupt {

// Sleek custom-painted segmented VU audio level bar
class VuMeterBar : public QWidget {
public:
    explicit VuMeterBar(QWidget* parent = nullptr) : QWidget(parent) {
        setFixedHeight(10);
        setMinimumWidth(68);
        setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed);
    }

    void setLevel(float lvl) {
        const float clamped = std::clamp(lvl, 0.0f, 1.0f);
        if (std::abs(clamped - level_) > 0.005f) {
            level_ = clamped;
            update();
        }
    }

    void setDarkTheme(bool dark) {
        dark_ = dark;
        update();
    }

protected:
    void paintEvent(QPaintEvent* /*event*/) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing, true);

        const QRectF r = QRectF(rect()).adjusted(0.5, 0.5, -0.5, -0.5);
        constexpr int kSegs = 14;
        const qreal gap = 2.0;
        const qreal segW = (r.width() - gap * (kSegs - 1)) / kSegs;
        const int activeSegs = qRound(level_ * kSegs);

        for (int i = 0; i < kSegs; ++i) {
            const QRectF seg(r.left() + i * (segW + gap), r.top(), segW, r.height());
            QColor col;
            if (i < activeSegs) {
                if (i < 9) {
                    col = QColor(16, 185, 129);  // emerald green
                } else if (i < 12) {
                    col = QColor(245, 158, 11);  // amber
                } else {
                    col = QColor(239, 68, 68);   // red peak
                }
            } else {
                col = dark_ ? QColor(30, 41, 59) : QColor(226, 232, 240);
            }
            p.setPen(Qt::NoPen);
            p.setBrush(col);
            p.drawRoundedRect(seg, 2.0, 2.0);
        }
    }

private:
    float level_ = 0.0f;
    bool dark_ = true;
};

// Crisp vector BUPT logo badge widget
class BuptLogoBadge : public QWidget {
public:
    explicit BuptLogoBadge(QWidget* parent = nullptr) : QWidget(parent) {
        setFixedSize(36, 36);
    }

protected:
    void paintEvent(QPaintEvent* /*event*/) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing, true);
        const QRectF r = rect().adjusted(1, 1, -1, -1);

        QLinearGradient grad(r.topLeft(), r.bottomRight());
        grad.setColorAt(0.0, QColor(37, 99, 235));
        grad.setColorAt(1.0, QColor(14, 165, 233));
        p.setPen(Qt::NoPen);
        p.setBrush(grad);
        p.drawRoundedRect(r, 9.0, 9.0);

        // Stylized signal wave + SIP handset glyph
        p.setPen(QPen(Qt::white, 2.0, Qt::SolidLine, Qt::RoundCap));
        p.setBrush(Qt::NoBrush);
        p.drawArc(QRectF(10, 10, 16, 16), 30 * 16, 120 * 16);
        p.drawArc(QRectF(6, 6, 24, 24), 35 * 16, 110 * 16);
        p.setBrush(Qt::white);
        p.setPen(Qt::NoPen);
        p.drawEllipse(QPointF(18, 22), 3.0, 3.0);
    }
};

namespace {
QString loadQssFile(bool dark) {
    const QString resPath =
        dark ? QStringLiteral(":/styles/bupt_theme.qss") : QStringLiteral(":/styles/bupt_light.qss");
    QFile resFile(resPath);
    if (resFile.open(QIODevice::ReadOnly | QIODevice::Text)) {
        return QString::fromUtf8(resFile.readAll());
    }
    // Fallback filesystem lookup relative to executable or workspace
    const QString fileName =
        dark ? QStringLiteral("bupt_theme.qss") : QStringLiteral("bupt_light.qss");
    const QStringList candidates = {
        QCoreApplication::applicationDirPath() + QStringLiteral("/resources/styles/") + fileName,
        QCoreApplication::applicationDirPath() + QStringLiteral("/../resources/styles/") + fileName,
        QCoreApplication::applicationDirPath() + QStringLiteral("/../../resources/styles/") + fileName,
        QDir::currentPath() + QStringLiteral("/resources/styles/") + fileName,
        QDir::currentPath() + QStringLiteral("/client/resources/styles/") + fileName,
    };
    for (const auto& path : candidates) {
        QFile f(path);
        if (f.open(QIODevice::ReadOnly | QIODevice::Text)) {
            return QString::fromUtf8(f.readAll());
        }
    }
    return QString();
}

void setPillStyle(QLabel* lbl, const char* pillType) {
    if (!lbl) {
        return;
    }
    lbl->setProperty("pill", QString::fromLatin1(pillType));
    lbl->style()->unpolish(lbl);
    lbl->style()->polish(lbl);
}

QString formatDurationSec(int secs) {
    const int m = secs / 60;
    const int s = secs % 60;
    return QStringLiteral("%1:%2").arg(m, 2, 10, QLatin1Char('0')).arg(s, 2, 10, QLatin1Char('0'));
}
}  // namespace

MainWindow::MainWindow(const bupt::AccountConfig& initialConfig,
                       std::unique_ptr<bupt::CallStorage> storage,
                       bool autoAnswer,
                       int controlPort,
                       QWidget* parent)
    : QMainWindow(parent),
      config_(initialConfig),
      storage_(std::move(storage)),
      autoAnswer_(autoAnswer),
      controlPort_(controlPort) {
    setWindowTitle(QStringLiteral("BUPT-SipPhone · 北邮音视频 SIP 通信终端"));
    setMinimumSize(1200, 760);
    resize(1360, 820);

    engine_ = new SipEngine(this);

    buildUi();
    connectEngineSignals();
    applyTheme(true);

    refreshContactsList();
    refreshHistoryList();
    refreshChatView();
    updatePresetComboFromConfig();
    refreshHeaderBadges();
    updateCallControlStates();

    dialPad_->setServerContext(config_.registrarHost, config_.registrarPort);
    videoStage_->setLocalSourceLabel(config_.useColorbarSource
                                         ? QStringLiteral("本地预览 (Colorbar)")
                                         : QStringLiteral("本地预览 (Camera)"));

    // Initialize PJSIP engine asynchronously after window constructs so UI stays snappy
    QTimer::singleShot(40, this, [this]() {
        const bool ok = engine_->initialize(config_);
        engineInitialized_ = ok;
        refreshHeaderBadges();
        if (ok && config_.enableVideo) {
            engine_->togglePreview(true);
            videoStage_->setPreviewActive(true);
        }
    });

    if (controlPort_ > 0) {
        startControlServer(controlPort_);
    }
}

MainWindow::~MainWindow() {
    if (controlServer_) {
        controlServer_->close();
    }
    if (engine_) {
        engine_->shutdown();
    }
}

void MainWindow::closeEvent(QCloseEvent* event) {
    if (settingsDialog_) {
        settingsDialog_->close();
    }
    if (storage_) {
        storage_->setAccountConfig(config_);
        storage_->save();
    }
    if (engine_) {
        engine_->shutdown();
    }
    QMainWindow::closeEvent(event);
}

void MainWindow::buildUi() {
    auto* central = new QWidget(this);
    setCentralWidget(central);

    auto* root = new QVBoxLayout(central);
    root->setContentsMargins(12, 10, 12, 10);
    root->setSpacing(10);

    // Top Header Bar
    root->addWidget(buildHeaderBar());

    // Three-Column Workspace
    auto* bodyRow = new QHBoxLayout();
    bodyRow->setSpacing(10);
    bodyRow->addWidget(buildLeftPanel());
    bodyRow->addWidget(buildCenterPanel(), 1);
    bodyRow->addWidget(buildRightPanel());
    root->addLayout(bodyRow, 1);
}

QWidget* MainWindow::buildHeaderBar() {
    auto* bar = new QFrame(this);
    bar->setObjectName(QStringLiteral("TopHeaderBar"));
    auto* row = new QHBoxLayout(bar);
    row->setContentsMargins(14, 8, 14, 8);
    row->setSpacing(10);

    // Logo & Brand Title
    row->addWidget(new BuptLogoBadge(bar));

    auto* titleCol = new QVBoxLayout();
    titleCol->setSpacing(1);
    auto* titleLbl = new QLabel(QStringLiteral("BUPT-SipPhone · 基于 PJSIP 的音视频通信系统"), bar);
    titleLbl->setObjectName(QStringLiteral("AppTitleLabel"));
    auto* subLbl = new QLabel(QStringLiteral("北京邮电大学计算机网络课程设计 · SIP / SDP / RTP / ICE·STUN·TURN"), bar);
    subLbl->setObjectName(QStringLiteral("AppSubtitleLabel"));
    titleCol->addWidget(titleLbl);
    titleCol->addWidget(subLbl);
    row->addLayout(titleCol);

    row->addStretch(1);

    // Live Status Pills
    regStatusPill_ = new QLabel(QStringLiteral("正在初始化 PJSIP..."), bar);
    setPillStyle(regStatusPill_, "offline");

    localUriPill_ = new QLabel(QStringLiteral("本机: sip:--"), bar);
    localUriPill_->setProperty("mono", true);
    localUriPill_->setTextInteractionFlags(Qt::TextSelectableByMouse);
    setPillStyle(localUriPill_, "info");

    natIcePill_ = new QLabel(QStringLiteral("ICE: ON"), bar);
    natIcePill_->setProperty("mono", true);
    setPillStyle(natIcePill_, "info");

    reregisterBtn_ = new QPushButton(QStringLiteral("重注册"), bar);
    reregisterBtn_->setProperty("btnRole", "ghost");
    reregisterBtn_->setToolTip(QStringLiteral("立即向 SIP 服务器重新发起 REGISTER 注册"));
    connect(reregisterBtn_, &QPushButton::clicked, this, [this]() {
        if (engine_) {
            engine_->reregister();
        }
    });

    themeToggleBtn_ = new QPushButton(QStringLiteral("浅色主题"), bar);
    themeToggleBtn_->setProperty("btnRole", "ghost");
    connect(themeToggleBtn_, &QPushButton::clicked, this, [this]() { applyTheme(!darkTheme_); });

    settingsBtn_ = new QPushButton(QStringLiteral("系统设置"), bar);
    settingsBtn_->setProperty("btnRole", "primary");
    connect(settingsBtn_, &QPushButton::clicked, this, [this]() { openSettingsDialog(0, true); });

    row->addWidget(regStatusPill_);
    row->addWidget(localUriPill_);
    row->addWidget(natIcePill_);
    row->addWidget(reregisterBtn_);
    row->addWidget(themeToggleBtn_);
    row->addWidget(settingsBtn_);
    return bar;
}

QWidget* MainWindow::buildLeftPanel() {
    auto* leftWrap = new QWidget(this);
    leftWrap->setFixedWidth(272);
    auto* col = new QVBoxLayout(leftWrap);
    col->setContentsMargins(0, 0, 0, 0);
    col->setSpacing(10);

    // Quick Preset Selector Card
    auto* presetCard = new QFrame(leftWrap);
    presetCard->setProperty("card", true);
    auto* pLayout = new QVBoxLayout(presetCard);
    pLayout->setContentsMargins(10, 9, 10, 10);
    pLayout->setSpacing(6);

    auto* pTitle = new QLabel(QStringLiteral("通信模式快速预设"), presetCard);
    pTitle->setProperty("role", "sectionTitle");
    pLayout->addWidget(pTitle);

    auto* pRow = new QHBoxLayout();
    pRow->setSpacing(6);
    presetCombo_ = new QComboBox(presetCard);
    presetCombo_->addItem(QStringLiteral("本地 SIP 呼叫中心"), QStringLiteral("local"));
    presetCombo_->addItem(QStringLiteral("无代理 P2P 直连"), QStringLiteral("p2p"));
    presetCombo_->addItem(QStringLiteral("北邮 Freeiris2"), QStringLiteral("bupt"));

    auto* applyPresetBtn = new QPushButton(QStringLiteral("切换"), presetCard);
    applyPresetBtn->setProperty("btnRole", "primary");
    applyPresetBtn->setFixedWidth(56);
    connect(applyPresetBtn, &QPushButton::clicked, this, &MainWindow::onApplyQuickPreset);

    pRow->addWidget(presetCombo_, 1);
    pRow->addWidget(applyPresetBtn);
    pLayout->addLayout(pRow);
    col->addWidget(presetCard);

    // Contacts & Call History Tabs
    leftTabs_ = new QTabWidget(leftWrap);
    leftTabs_->tabBar()->setElideMode(Qt::ElideNone);
    leftTabs_->tabBar()->setUsesScrollButtons(false);
    leftTabs_->tabBar()->setExpanding(false);

    // Tab 0: Contacts
    auto* contactPage = new QWidget(leftTabs_);
    auto* cLayout = new QVBoxLayout(contactPage);
    cLayout->setContentsMargins(4, 6, 4, 4);
    cLayout->setSpacing(6);

    contactsList_ = new QListWidget(contactPage);
    contactsList_->setSpacing(2);
    connect(contactsList_, &QListWidget::itemClicked, this, [this](QListWidgetItem* item) {
        if (!item) {
            return;
        }
        const QString uri = item->data(Qt::UserRole).toString();
        dialPad_->setTargetUri(uri);
        imTargetEdit_->setText(uri);
    });
    connect(contactsList_, &QListWidget::itemDoubleClicked, this, [this](QListWidgetItem* item) {
        if (!item) {
            return;
        }
        const QString uri = item->data(Qt::UserRole).toString();
        dialPad_->setTargetUri(uri);
        onStartCall(uri, config_.enableVideo);
    });
    cLayout->addWidget(contactsList_, 1);

    auto* cBtnRow = new QHBoxLayout();
    cBtnRow->setSpacing(5);
    auto* addBtn = new QPushButton(QStringLiteral("+ 新增"), contactPage);
    addBtn->setProperty("btnRole", "ghost");
    connect(addBtn, &QPushButton::clicked, this, &MainWindow::onAddContactClicked);

    auto* delBtn = new QPushButton(QStringLiteral("删除"), contactPage);
    delBtn->setProperty("btnRole", "ghost");
    connect(delBtn, &QPushButton::clicked, this, &MainWindow::onDeleteContactClicked);

    auto* cVoiceBtn = new QPushButton(QStringLiteral("语音"), contactPage);
    cVoiceBtn->setProperty("btnRole", "voice");
    connect(cVoiceBtn, &QPushButton::clicked, this, [this]() {
        if (auto* it = contactsList_->currentItem()) {
            onStartCall(it->data(Qt::UserRole).toString(), false);
        }
    });

    auto* cVideoBtn = new QPushButton(QStringLiteral("视频"), contactPage);
    cVideoBtn->setProperty("btnRole", "video");
    connect(cVideoBtn, &QPushButton::clicked, this, [this]() {
        if (auto* it = contactsList_->currentItem()) {
            onStartCall(it->data(Qt::UserRole).toString(), true);
        }
    });

    cBtnRow->addWidget(addBtn);
    cBtnRow->addWidget(delBtn);
    cBtnRow->addWidget(cVoiceBtn);
    cBtnRow->addWidget(cVideoBtn);
    cLayout->addLayout(cBtnRow);

    // Tab 1: Call History
    auto* histPage = new QWidget(leftTabs_);
    auto* hLayout = new QVBoxLayout(histPage);
    hLayout->setContentsMargins(4, 6, 4, 4);
    hLayout->setSpacing(6);

    historyList_ = new QListWidget(histPage);
    historyList_->setSpacing(2);
    connect(historyList_, &QListWidget::itemDoubleClicked, this, [this](QListWidgetItem* item) {
        if (!item) {
            return;
        }
        const QString uri = item->data(Qt::UserRole).toString();
        const bool isVid = item->data(Qt::UserRole + 1).toBool();
        dialPad_->setTargetUri(uri);
        onStartCall(uri, isVid);
    });
    hLayout->addWidget(historyList_, 1);

    auto* hBtnRow = new QHBoxLayout();
    hBtnRow->setSpacing(6);
    auto* redialBtn = new QPushButton(QStringLiteral("回拨选中"), histPage);
    redialBtn->setProperty("btnRole", "primary");
    connect(redialBtn, &QPushButton::clicked, this, [this]() {
        if (auto* it = historyList_->currentItem()) {
            onStartCall(it->data(Qt::UserRole).toString(), it->data(Qt::UserRole + 1).toBool());
        }
    });
    auto* clearHistBtn = new QPushButton(QStringLiteral("清空记录"), histPage);
    clearHistBtn->setProperty("btnRole", "ghost");
    connect(clearHistBtn, &QPushButton::clicked, this, [this]() {
        if (storage_) {
            storage_->clearCallHistory();
            storage_->save();
        }
        refreshHistoryList();
    });
    hBtnRow->addWidget(redialBtn, 1);
    hBtnRow->addWidget(clearHistBtn);
    hLayout->addLayout(hBtnRow);

    leftTabs_->addTab(contactPage, QStringLiteral("联系人通讯录"));
    leftTabs_->addTab(histPage, QStringLiteral("通话记录"));
    col->addWidget(leftTabs_, 1);

    return leftWrap;
}

QWidget* MainWindow::buildCenterPanel() {
    auto* centerWrap = new QWidget(this);
    auto* col = new QVBoxLayout(centerWrap);
    col->setContentsMargins(0, 0, 0, 0);
    col->setSpacing(10);

    // Main Video Stage
    videoStage_ = new VideoStageWidget(centerWrap);
    col->addWidget(videoStage_, 1);

    // Incoming Call Alert Banner (hidden when no ringing call)
    incomingBanner_ = new QFrame(centerWrap);
    incomingBanner_->setObjectName(QStringLiteral("IncomingCallBanner"));
    incomingBanner_->setVisible(false);
    auto* incRow = new QHBoxLayout(incomingBanner_);
    incRow->setContentsMargins(14, 10, 14, 10);
    incRow->setSpacing(10);

    incomingTypeLabel_ = new QLabel(QStringLiteral("来电振铃"), incomingBanner_);
    setPillStyle(incomingTypeLabel_, "ringing");

    incomingCallerLabel_ = new QLabel(QStringLiteral("sip:3001@127.0.0.1"), incomingBanner_);
    incomingCallerLabel_->setProperty("mono", true);
    QFont icf = incomingCallerLabel_->font();
    icf.setBold(true);
    icf.setPointSize(13);
    incomingCallerLabel_->setFont(icf);

    answerVoiceBtn_ = new QPushButton(QStringLiteral("语音接听"), incomingBanner_);
    answerVoiceBtn_->setProperty("btnRole", "voice");
    connect(answerVoiceBtn_, &QPushButton::clicked, this, [this]() { onAnswerIncoming(false); });

    answerVideoBtn_ = new QPushButton(QStringLiteral("视频接听"), incomingBanner_);
    answerVideoBtn_->setProperty("btnRole", "video");
    connect(answerVideoBtn_, &QPushButton::clicked, this, [this]() { onAnswerIncoming(true); });

    rejectCallBtn_ = new QPushButton(QStringLiteral("拒接"), incomingBanner_);
    rejectCallBtn_->setProperty("btnRole", "danger");
    connect(rejectCallBtn_, &QPushButton::clicked, this, &MainWindow::onRejectIncoming);

    incRow->addWidget(incomingTypeLabel_);
    incRow->addWidget(incomingCallerLabel_, 1);
    incRow->addWidget(answerVoiceBtn_);
    incRow->addWidget(answerVideoBtn_);
    incRow->addWidget(rejectCallBtn_);
    col->addWidget(incomingBanner_);

    // Bottom Call Control Dock
    auto* dock = new QFrame(centerWrap);
    dock->setObjectName(QStringLiteral("CallControlDock"));
    auto* dockLayout = new QVBoxLayout(dock);
    dockLayout->setContentsMargins(12, 10, 12, 10);
    dockLayout->setSpacing(9);

    // Control buttons row
    auto* ctrlRow = new QHBoxLayout();
    ctrlRow->setSpacing(8);

    micMuteBtn_ = new QPushButton(QStringLiteral("麦克风静音"), dock);
    micMuteBtn_->setProperty("btnRole", "control");
    micMuteBtn_->setProperty("controlDanger", true);
    micMuteBtn_->setCheckable(true);
    connect(micMuteBtn_, &QPushButton::toggled, this, &MainWindow::onMicMuteToggled);

    videoToggleBtn_ = new QPushButton(QStringLiteral("视频开启"), dock);
    videoToggleBtn_->setProperty("btnRole", "control");
    videoToggleBtn_->setCheckable(true);
    videoToggleBtn_->setChecked(config_.enableVideo);
    connect(videoToggleBtn_, &QPushButton::toggled, this, &MainWindow::onVideoToggleClicked);

    sourceToggleBtn_ = new QPushButton(config_.useColorbarSource ? QStringLiteral("源: 彩条")
                                                                 : QStringLiteral("源: 摄像头"),
                                       dock);
    sourceToggleBtn_->setProperty("btnRole", "control");
    sourceToggleBtn_->setCheckable(true);
    sourceToggleBtn_->setChecked(config_.useColorbarSource);
    sourceToggleBtn_->setToolTip(QStringLiteral("实时切换真实摄像头与内置 Colorbar 测试视频源"));
    connect(sourceToggleBtn_, &QPushButton::toggled, this, &MainWindow::onSourceToggleClicked);

    holdBtn_ = new QPushButton(QStringLiteral("保持 Hold"), dock);
    holdBtn_->setProperty("btnRole", "control");
    holdBtn_->setProperty("controlWarn", true);
    holdBtn_->setCheckable(true);
    holdBtn_->setToolTip(QStringLiteral("发送 SIP re-INVITE (a=sendonly) 保持或恢复通话"));
    connect(holdBtn_, &QPushButton::toggled, this, &MainWindow::onHoldToggled);

    recordBtn_ = new QPushButton(QStringLiteral("● 录音 WAV"), dock);
    recordBtn_->setProperty("btnRole", "control");
    recordBtn_->setProperty("controlDanger", true);
    recordBtn_->setCheckable(true);
    recordBtn_->setToolTip(QStringLiteral("将双向通话音频实时录制为本地 WAV 文件"));
    connect(recordBtn_, &QPushButton::toggled, this, &MainWindow::onRecordToggled);

    hangupBtn_ = new QPushButton(QStringLiteral("挂断"), dock);
    hangupBtn_->setProperty("btnRole", "danger");
    hangupBtn_->setMinimumWidth(82);
    connect(hangupBtn_, &QPushButton::clicked, this, &MainWindow::onHangupClicked);

    ctrlRow->addWidget(micMuteBtn_, 1);
    ctrlRow->addWidget(videoToggleBtn_, 1);
    ctrlRow->addWidget(sourceToggleBtn_, 1);
    ctrlRow->addWidget(holdBtn_, 1);
    ctrlRow->addWidget(recordBtn_, 1);
    ctrlRow->addWidget(hangupBtn_);
    dockLayout->addLayout(ctrlRow);

    // Audio Volume & Dual VU Meters Row
    auto* audioRow = new QHBoxLayout();
    audioRow->setSpacing(12);

    // TX Mic group
    auto* txLbl = new QLabel(QStringLiteral("麦克风 TX"), dock);
    txLbl->setProperty("role", "caption");
    txVuBar_ = new VuMeterBar(dock);
    micVolSlider_ = new QSlider(Qt::Horizontal, dock);
    micVolSlider_->setRange(0, 200);
    micVolSlider_->setValue(100);
    micVolSlider_->setFixedWidth(92);
    micVolValLabel_ = new QLabel(QStringLiteral("100%"), dock);
    micVolValLabel_->setProperty("mono", true);
    micVolValLabel_->setProperty("role", "caption");
    micVolValLabel_->setFixedWidth(36);
    connect(micVolSlider_, &QSlider::valueChanged, this, [this](int v) {
        micVolValLabel_->setText(QStringLiteral("%1%").arg(v));
        if (engine_) {
            engine_->setMicVolume(v / 100.0f);
        }
    });

    // RX Speaker group
    auto* rxLbl = new QLabel(QStringLiteral("扬声器 RX"), dock);
    rxLbl->setProperty("role", "caption");
    rxVuBar_ = new VuMeterBar(dock);
    spkVolSlider_ = new QSlider(Qt::Horizontal, dock);
    spkVolSlider_->setRange(0, 200);
    spkVolSlider_->setValue(100);
    spkVolSlider_->setFixedWidth(92);
    spkVolValLabel_ = new QLabel(QStringLiteral("100%"), dock);
    spkVolValLabel_->setProperty("mono", true);
    spkVolValLabel_->setProperty("role", "caption");
    spkVolValLabel_->setFixedWidth(36);
    connect(spkVolSlider_, &QSlider::valueChanged, this, [this](int v) {
        spkVolValLabel_->setText(QStringLiteral("%1%").arg(v));
        if (engine_) {
            engine_->setSpeakerVolume(v / 100.0f);
        }
    });

    audioRow->addWidget(txLbl);
    audioRow->addWidget(txVuBar_, 1);
    audioRow->addWidget(micVolSlider_);
    audioRow->addWidget(micVolValLabel_);
    audioRow->addSpacing(8);
    audioRow->addWidget(rxLbl);
    audioRow->addWidget(rxVuBar_, 1);
    audioRow->addWidget(spkVolSlider_);
    audioRow->addWidget(spkVolValLabel_);
    dockLayout->addLayout(audioRow);

    col->addWidget(dock);
    return centerWrap;
}

QWidget* MainWindow::buildRightPanel() {
    auto* rightWrap = new QWidget(this);
    rightWrap->setMinimumWidth(405);
    rightWrap->setMaximumWidth(455);
    auto* col = new QVBoxLayout(rightWrap);
    col->setContentsMargins(0, 0, 0, 0);

    rightTabs_ = new QTabWidget(rightWrap);
    rightTabs_->tabBar()->setElideMode(Qt::ElideNone);
    rightTabs_->tabBar()->setUsesScrollButtons(false);
    rightTabs_->tabBar()->setExpanding(false);

    dialPad_ = new DialPadWidget(rightTabs_);
    connect(dialPad_, &DialPadWidget::voiceCallRequested, this,
            [this](const QString& uri) { onStartCall(uri, false); });
    connect(dialPad_, &DialPadWidget::videoCallRequested, this,
            [this](const QString& uri) { onStartCall(uri, true); });
    connect(dialPad_, &DialPadWidget::dtmfRequested, this, &MainWindow::onSendDtmf);

    qosChart_ = new QosChartWidget(rightTabs_);
    sipInspector_ = new SipInspectorWidget(rightTabs_);

    rightTabs_->addTab(dialPad_, QStringLiteral("拨号盘"));
    rightTabs_->addTab(buildImTab(), QStringLiteral("即时消息"));
    rightTabs_->addTab(qosChart_, QStringLiteral("QoS 监控"));
    rightTabs_->addTab(sipInspector_, QStringLiteral("SIP 信令抓包"));

    col->addWidget(rightTabs_);
    return rightWrap;
}

QWidget* MainWindow::buildImTab() {
    auto* page = new QWidget(this);
    auto* layout = new QVBoxLayout(page);
    layout->setContentsMargins(6, 8, 6, 6);
    layout->setSpacing(8);

    auto* targetRow = new QHBoxLayout();
    targetRow->setSpacing(6);
    auto* targetLbl = new QLabel(QStringLiteral("接收方:"), page);
    targetLbl->setProperty("role", "caption");

    imTargetEdit_ = new QLineEdit(page);
    imTargetEdit_->setProperty("mono", true);
    imTargetEdit_->setPlaceholderText(QStringLiteral("sip:3002@127.0.0.1:5060"));
    imTargetEdit_->setText(QStringLiteral("sip:3002@%1:%2")
                               .arg(config_.registrarHost)
                               .arg(config_.registrarPort));

    auto* clearImBtn = new QPushButton(QStringLiteral("清空"), page);
    clearImBtn->setProperty("btnRole", "ghost");
    connect(clearImBtn, &QPushButton::clicked, this, [this]() {
        if (storage_) {
            storage_->clearChatMessages();
            storage_->save();
        }
        refreshChatView();
    });

    targetRow->addWidget(targetLbl);
    targetRow->addWidget(imTargetEdit_, 1);
    targetRow->addWidget(clearImBtn);
    layout->addLayout(targetRow);

    chatView_ = new QTextBrowser(page);
    chatView_->setOpenExternalLinks(false);
    chatView_->setReadOnly(true);
    layout->addWidget(chatView_, 1);

    auto* composeRow = new QHBoxLayout();
    composeRow->setSpacing(6);
    imInputEdit_ = new QLineEdit(page);
    imInputEdit_->setPlaceholderText(QStringLiteral("输入 SIP MESSAGE 文本消息，按 Enter 发送..."));
    connect(imInputEdit_, &QLineEdit::returnPressed, this, &MainWindow::onSendImClicked);

    imSendBtn_ = new QPushButton(QStringLiteral("发送"), page);
    imSendBtn_->setProperty("btnRole", "primary");
    connect(imSendBtn_, &QPushButton::clicked, this, &MainWindow::onSendImClicked);

    composeRow->addWidget(imInputEdit_, 1);
    composeRow->addWidget(imSendBtn_);
    layout->addLayout(composeRow);

    return page;
}

void MainWindow::connectEngineSignals() {
    connect(engine_, &SipEngine::engineReady, this, &MainWindow::onEngineReady);
    connect(engine_, &SipEngine::registrationStateChanged, this, &MainWindow::onRegistrationStateChanged);
    connect(engine_, &SipEngine::incomingCall, this, &MainWindow::onIncomingCall);
    connect(engine_, &SipEngine::callStateChanged, this, &MainWindow::onCallStateChanged);
    connect(engine_, &SipEngine::callMediaStateChanged, this, &MainWindow::onCallMediaStateChanged);
    connect(engine_, &SipEngine::instantMessageReceived, this, &MainWindow::onInstantMessageReceived);
    connect(engine_, &SipEngine::instantMessageStatus, this, &MainWindow::onInstantMessageStatus);
    connect(engine_, &SipEngine::sipPacketCaptured, this, &MainWindow::onSipPacketCaptured);
    connect(engine_, &SipEngine::qosUpdated, this, &MainWindow::onQosUpdated);
    connect(engine_, &SipEngine::audioLevelUpdated, this, &MainWindow::onAudioLevelUpdated);
    connect(engine_, &SipEngine::natProbeFinished, this, &MainWindow::onNatProbeFinished);
    connect(engine_, &SipEngine::remoteVideoFrame, videoStage_, &VideoStageWidget::setRemoteFrame);
    connect(engine_, &SipEngine::localVideoFrame, videoStage_, &VideoStageWidget::setLocalFrame);
}

void MainWindow::applyTheme(bool dark) {
    darkTheme_ = dark;
    const QString qss = loadQssFile(dark);
    if (!qss.isEmpty()) {
        qApp->setStyleSheet(qss);
    }
    if (themeToggleBtn_) {
        themeToggleBtn_->setText(dark ? QStringLiteral("浅色主题") : QStringLiteral("深色主题"));
    }
    if (videoStage_) {
        videoStage_->setDarkTheme(dark);
    }
    if (qosChart_) {
        qosChart_->setDarkTheme(dark);
    }
    if (sipInspector_) {
        sipInspector_->setDarkTheme(dark);
    }
    if (txVuBar_) {
        txVuBar_->setDarkTheme(dark);
    }
    if (rxVuBar_) {
        rxVuBar_->setDarkTheme(dark);
    }
    refreshChatView();
}

void MainWindow::onEngineReady(bool ok, const QString& message) {
    engineInitialized_ = ok;
    if (!ok) {
        regStatusPill_->setText(QStringLiteral("引擎初始化失败"));
        setPillStyle(regStatusPill_, "danger");
        videoStage_->setCallState(QStringLiteral("PJSIP 初始化异常: %1").arg(message),
                                  QString(), false, false, false);
    } else {
        refreshHeaderBadges();
    }
}

void MainWindow::onRegistrationStateChanged(bool registered, int statusCode, const QString& reason) {
    registered_ = registered;
    lastRegStatusCode_ = statusCode;
    lastRegReason_ = reason;
    refreshHeaderBadges();
}

void MainWindow::onIncomingCall(int callId, const QString& remoteUri, bool hasVideo) {
    incomingCallId_ = callId;
    activeCallId_ = callId;
    activePeerUri_ = remoteUri;
    activeCallDirection_ = QStringLiteral("呼入");
    activeCallIsVideo_ = hasVideo;
    activeCallConnected_ = false;

    incomingCallerLabel_->setText(remoteUri);
    incomingTypeLabel_->setText(hasVideo ? QStringLiteral("视频来电振铃") : QStringLiteral("语音来电振铃"));
    incomingBanner_->setVisible(true);

    videoStage_->setCallState(hasVideo ? QStringLiteral("收到视频来电 · 请接听")
                                       : QStringLiteral("收到语音来电 · 请接听"),
                              remoteUri, true, hasVideo, false);
    imTargetEdit_->setText(remoteUri);
    updateCallControlStates();

    if (autoAnswer_) {
        const bool answerWithVideo = hasVideo && config_.enableVideo;
        QTimer::singleShot(350, this, [this, callId, answerWithVideo]() {
            if (incomingCallId_ == callId) {
                onAnswerIncoming(answerWithVideo);
            }
        });
    }
}

void MainWindow::onCallStateChanged(int callId,
                                    const QString& stateText,
                                    int sipStatusCode,
                                    const QString& remoteUri,
                                    bool active,
                                    bool disconnected) {
    callStateText_ = stateText;
    if (!remoteUri.isEmpty()) {
        activePeerUri_ = remoteUri;
    }

    if (disconnected) {
        const int dur = videoStage_->callDurationSeconds();
        if (storage_ && !activePeerUri_.isEmpty()) {
            CallHistoryItem item;
            item.timestamp = QDateTime::currentDateTime().toString(QStringLiteral("MM-dd HH:mm:ss"));
            item.peerUri = activePeerUri_;
            item.direction = (!activeCallConnected_ && activeCallDirection_ == QStringLiteral("呼入"))
                                 ? QStringLiteral("未接")
                                 : (activeCallDirection_.isEmpty() ? QStringLiteral("呼出")
                                                                   : activeCallDirection_);
            item.isVideo = activeCallIsVideo_;
            item.durationSec = dur;
            item.status = stateText.isEmpty() ? QStringLiteral("已挂断 (%1)").arg(sipStatusCode)
                                              : stateText;
            storage_->addCallHistory(item);
            storage_->save();
            refreshHistoryList();
        }

        if (callId == activeCallId_ || activeCallId_ < 0) {
            activeCallId_ = -1;
        }
        if (callId == incomingCallId_) {
            incomingCallId_ = -1;
        }
        inCall_ = false;
        callAudioActive_ = false;
        callVideoActive_ = false;
        callOnHold_ = false;
        incomingBanner_->setVisible(false);
        videoStage_->stopCallTimer();
        videoStage_->resetCallTimer();
        videoStage_->clearRemoteFrame();
        videoStage_->setRecording(false);
        videoStage_->setCallState(QStringLiteral("待机中 · 上次通话已结束"),
                                  QString(), false, false, false);
        videoStage_->setHudInfo(QStringLiteral("待机 · H.264 / VP8 | %1")
                                    .arg(config_.enableIce ? QStringLiteral("ICE 就绪")
                                                           : QStringLiteral("UDP RTP")));
        dialPad_->setInCall(false);
        holdBtn_->blockSignals(true);
        holdBtn_->setChecked(false);
        holdBtn_->blockSignals(false);
        recordBtn_->blockSignals(true);
        recordBtn_->setChecked(false);
        recordBtn_->blockSignals(false);
        txVuBar_->setLevel(0.0f);
        rxVuBar_->setLevel(0.0f);
    } else {
        activeCallId_ = callId;
        inCall_ = true;
        if (active) {
            activeCallConnected_ = true;
            incomingCallId_ = -1;
            incomingBanner_->setVisible(false);
            videoStage_->startCallTimer();
        }
        dialPad_->setInCall(active);
        const QString displayState =
            callOnHold_ ? QStringLiteral("通话已保持 (Hold · re-INVITE)")
                        : (active ? (callVideoActive_ ? QStringLiteral("高清视频通话中")
                                                      : QStringLiteral("语音通话中"))
                                  : QStringLiteral("%1 (%2)").arg(stateText).arg(sipStatusCode));
        videoStage_->setCallState(displayState, activePeerUri_, true, callVideoActive_, callOnHold_);
    }

    updateCallControlStates();
}

void MainWindow::onCallMediaStateChanged(int callId, bool audioActive, bool videoActive, bool onHold) {
    if (activeCallId_ >= 0 && callId != activeCallId_) {
        return;
    }
    callAudioActive_ = audioActive;
    callVideoActive_ = videoActive;
    callOnHold_ = onHold;
    if (videoActive) {
        activeCallIsVideo_ = true;
    }

    holdBtn_->blockSignals(true);
    holdBtn_->setChecked(onHold);
    holdBtn_->blockSignals(false);

    if (inCall_) {
        const QString st = onHold ? QStringLiteral("通话已保持 (Hold · re-INVITE)")
                                  : (videoActive ? QStringLiteral("高清视频通话中")
                                                 : QStringLiteral("语音通话中"));
        videoStage_->setCallState(st, activePeerUri_, true, videoActive, onHold);
    }
    updateCallControlStates();
}

void MainWindow::onInstantMessageReceived(const QString& fromUri,
                                          const QString& text,
                                          const QString& timestamp) {
    ChatMessageItem msg;
    msg.timestamp = timestamp.isEmpty()
                        ? QDateTime::currentDateTime().toString(QStringLiteral("HH:mm:ss"))
                        : timestamp;
    msg.peerUri = fromUri;
    msg.outgoing = false;
    msg.text = text;
    msg.delivered = true;

    if (storage_) {
        storage_->addChatMessage(msg);
        storage_->save();
    }
    if (!fromUri.isEmpty()) {
        imTargetEdit_->setText(fromUri);
    }
    refreshChatView();
}

void MainWindow::onInstantMessageStatus(const QString& /*toUri*/, bool /*ok*/, const QString& /*reason*/) {
    refreshChatView();
}

void MainWindow::onSipPacketCaptured(const bupt::SipPacketRecord& record) {
    if (sipInspector_) {
        sipInspector_->appendPacket(record);
    }
}

void MainWindow::onQosUpdated(const bupt::QosSnapshot& stats) {
    if (qosChart_) {
        qosChart_->pushSnapshot(stats);
    }
    if (videoStage_) {
        QStringList parts;
        if (!stats.videoCodec.isEmpty()) {
            parts << stats.videoCodec;
            parts << (stats.videoResolution.isEmpty() ? QStringLiteral("640x480")
                                                      : stats.videoResolution);
            if (stats.videoFps > 0.1) {
                parts << QStringLiteral("%1 fps").arg(stats.videoFps, 0, 'f', 1);
            }
        } else if (!stats.audioCodec.isEmpty()) {
            parts << stats.audioCodec;
        }
        parts << QStringLiteral("RTT %1ms").arg(stats.rttMs, 0, 'f', 1);
        if (stats.iceActive) {
            QString iceStr = stats.icePairInfo.trimmed();
            if (iceStr.isEmpty()) {
                parts << QStringLiteral("ICE: Active");
            } else {
                // Compact verbose "ICE Connected (Controlling): srflx <-> srflx" for crisp HUD display
                const int colonIdx = iceStr.indexOf(QLatin1Char(':'));
                if (iceStr.startsWith(QStringLiteral("ICE"), Qt::CaseInsensitive) && colonIdx > 0) {
                    const QString pairPart = iceStr.mid(colonIdx + 1).trimmed();
                    parts << (pairPart.isEmpty() ? iceStr : (QStringLiteral("ICE: ") + pairPart));
                } else if (iceStr.startsWith(QStringLiteral("ICE"), Qt::CaseInsensitive)) {
                    parts << iceStr;
                } else {
                    parts << QStringLiteral("ICE: ") + iceStr;
                }
            }
        } else {
            parts << (config_.p2pMode ? QStringLiteral("P2P Direct") : QStringLiteral("UDP RTP"));
        }
        videoStage_->setHudInfo(parts.join(QStringLiteral(" | ")));
    }
}

void MainWindow::onAudioLevelUpdated(float txLevel, float rxLevel) {
    if (txVuBar_) {
        txVuBar_->setLevel(txLevel);
    }
    if (rxVuBar_) {
        rxVuBar_->setLevel(rxLevel);
    }
    if (videoStage_) {
        videoStage_->setAudioLevels(txLevel, rxLevel);
    }
}

void MainWindow::onNatProbeFinished(const bupt::NatProbeResult& result) {
    lastNatResult_ = result;
    refreshHeaderBadges();
    if (settingsDialog_) {
        settingsDialog_->updateNatProbeResult(result);
    }
}

void MainWindow::onApplyQuickPreset() {
    const QString key = presetCombo_->currentData().toString();
    AccountConfig nextCfg;
    const QString user = config_.username.isEmpty() ? QStringLiteral("3001") : config_.username;
    const QString pass = config_.password.isEmpty() ? QStringLiteral("bupt3001") : config_.password;

    if (key == QStringLiteral("p2p")) {
        nextCfg = AccountConfig::p2pDirectPreset(user, config_.localUdpPort > 0 ? config_.localUdpPort : 5062);
    } else if (key == QStringLiteral("bupt")) {
        nextCfg = AccountConfig::buptCampusPreset(user, pass);
    } else {
        nextCfg = AccountConfig::localServerPreset(user, pass, config_.localUdpPort);
    }
    nextCfg.profileName = config_.profileName;
    nextCfg.useColorbarSource = config_.useColorbarSource;
    nextCfg.useNullAudio = config_.useNullAudio;
    applyNewConfig(nextCfg);
}

void MainWindow::onStartCall(const QString& rawUri, bool withVideo) {
    if (!engine_) {
        return;
    }
    const QString uri = normalizeSipUri(rawUri);
    if (uri.isEmpty()) {
        return;
    }
    activePeerUri_ = uri;
    activeCallDirection_ = QStringLiteral("呼出");
    activeCallIsVideo_ = withVideo;
    activeCallConnected_ = false;
    imTargetEdit_->setText(uri);
    qosChart_->clear();

    const int cid = engine_->makeCall(uri, withVideo);
    if (cid >= 0) {
        activeCallId_ = cid;
        inCall_ = true;
        videoStage_->setCallState(withVideo ? QStringLiteral("正在发起视频呼叫...")
                                            : QStringLiteral("正在发起语音呼叫..."),
                                  uri, true, withVideo, false);
        updateCallControlStates();
    }
}

void MainWindow::onAnswerIncoming(bool withVideo) {
    if (!engine_ || incomingCallId_ < 0) {
        return;
    }
    activeCallIsVideo_ = withVideo;
    incomingBanner_->setVisible(false);
    engine_->answerCall(incomingCallId_, withVideo);
    incomingCallId_ = -1;
}

void MainWindow::onRejectIncoming() {
    if (!engine_ || incomingCallId_ < 0) {
        return;
    }
    engine_->hangupCall(incomingCallId_);
    incomingCallId_ = -1;
    incomingBanner_->setVisible(false);
}

void MainWindow::onHangupClicked() {
    if (!engine_) {
        return;
    }
    if (activeCallId_ >= 0) {
        engine_->hangupCall(activeCallId_);
    } else {
        engine_->hangupAll();
    }
    incomingBanner_->setVisible(false);
}

void MainWindow::onHoldToggled(bool checked) {
    if (!engine_ || activeCallId_ < 0) {
        holdBtn_->blockSignals(true);
        holdBtn_->setChecked(false);
        holdBtn_->blockSignals(false);
        return;
    }
    engine_->setCallHold(activeCallId_, checked);
}

void MainWindow::onMicMuteToggled(bool checked) {
    if (engine_) {
        engine_->setMicMuted(checked);
    }
    micMuteBtn_->setText(checked ? QStringLiteral("已静音") : QStringLiteral("麦克风静音"));
}

void MainWindow::onVideoToggleClicked(bool checked) {
    localVideoSending_ = checked;
    videoToggleBtn_->setText(checked ? QStringLiteral("视频开启") : QStringLiteral("视频已关"));
    if (engine_) {
        if (activeCallId_ >= 0) {
            engine_->setVideoSending(activeCallId_, checked);
        }
        engine_->togglePreview(checked);
    }
    videoStage_->setPreviewActive(checked);
}

void MainWindow::onSourceToggleClicked(bool checked) {
    config_.useColorbarSource = checked;
    sourceToggleBtn_->setText(checked ? QStringLiteral("源: 彩条") : QStringLiteral("源: 摄像头"));
    videoStage_->setLocalSourceLabel(checked ? QStringLiteral("本地预览 (Colorbar)")
                                             : QStringLiteral("本地预览 (Camera)"));
    if (engine_) {
        engine_->setUseColorbarVideo(checked);
    }
    if (storage_) {
        storage_->setAccountConfig(config_);
        storage_->save();
    }
}

void MainWindow::onRecordToggled(bool checked) {
    if (!engine_) {
        return;
    }
    if (checked) {
        if (activeCallId_ < 0) {
            recordBtn_->blockSignals(true);
            recordBtn_->setChecked(false);
            recordBtn_->blockSignals(false);
            return;
        }
        const QString wavPath = defaultRecordingPath();
        const bool ok = engine_->startCallRecording(activeCallId_, wavPath);
        videoStage_->setRecording(ok);
        if (!ok) {
            recordBtn_->blockSignals(true);
            recordBtn_->setChecked(false);
            recordBtn_->blockSignals(false);
        } else {
            recordBtn_->setText(QStringLiteral("■ 停止录音"));
        }
    } else {
        engine_->stopCallRecording();
        videoStage_->setRecording(false);
        recordBtn_->setText(QStringLiteral("● 录音 WAV"));
    }
}

void MainWindow::onSendDtmf(const QString& digits) {
    if (!engine_ || activeCallId_ < 0 || digits.isEmpty()) {
        return;
    }
    engine_->sendDtmf(activeCallId_, digits);
}

void MainWindow::onSendImClicked() {
    if (sendInstantMessageTo(imTargetEdit_->text(), imInputEdit_->text())) {
        imInputEdit_->clear();
    }
}

bool MainWindow::sendInstantMessageTo(const QString& rawUri, const QString& rawText) {
    const QString text = rawText.trimmed();
    const QString target = normalizeSipUri(rawUri);
    if (text.isEmpty() || target.isEmpty() || !engine_) {
        return false;
    }
    const bool ok = engine_->sendInstantMessage(target, text);
    ChatMessageItem item;
    item.timestamp = QDateTime::currentDateTime().toString(QStringLiteral("HH:mm:ss"));
    item.peerUri = target;
    item.outgoing = true;
    item.text = text;
    item.delivered = ok;
    if (storage_) {
        storage_->addChatMessage(item);
        storage_->save();
    }
    refreshChatView();
    return ok;
}

void MainWindow::onAddContactClicked() {
    QDialog dlg(this);
    dlg.setWindowTitle(QStringLiteral("新增 SIP 联系人"));
    dlg.setMinimumWidth(380);
    auto* root = new QVBoxLayout(&dlg);
    auto* form = new QFormLayout();

    auto* nameEdit = new QLineEdit(&dlg);
    nameEdit->setPlaceholderText(QStringLiteral("例如: 分机 3003"));
    auto* uriEdit = new QLineEdit(&dlg);
    uriEdit->setProperty("mono", true);
    uriEdit->setPlaceholderText(QStringLiteral("sip:3003@%1:%2")
                                    .arg(config_.registrarHost)
                                    .arg(config_.registrarPort));
    auto* groupEdit = new QLineEdit(QStringLiteral("常用联系人"), &dlg);
    auto* noteEdit = new QLineEdit(&dlg);

    form->addRow(QStringLiteral("姓名:"), nameEdit);
    form->addRow(QStringLiteral("SIP URI:"), uriEdit);
    form->addRow(QStringLiteral("分组:"), groupEdit);
    form->addRow(QStringLiteral("备注:"), noteEdit);
    root->addLayout(form);

    auto* btnRow = new QHBoxLayout();
    btnRow->addStretch(1);
    auto* cancelBtn = new QPushButton(QStringLiteral("取消"), &dlg);
    auto* okBtn = new QPushButton(QStringLiteral("保存"), &dlg);
    okBtn->setProperty("btnRole", "primary");
    connect(cancelBtn, &QPushButton::clicked, &dlg, &QDialog::reject);
    connect(okBtn, &QPushButton::clicked, &dlg, &QDialog::accept);
    btnRow->addWidget(cancelBtn);
    btnRow->addWidget(okBtn);
    root->addLayout(btnRow);

    if (dlg.exec() == QDialog::Accepted) {
        const QString name = nameEdit->text().trimmed();
        const QString uri = normalizeSipUri(uriEdit->text());
        if (!name.isEmpty() && !uri.isEmpty() && storage_) {
            ContactItem c;
            c.name = name;
            c.sipUri = uri;
            c.group = groupEdit->text().trimmed();
            c.note = noteEdit->text().trimmed();
            storage_->addContact(c);
            storage_->save();
            refreshContactsList();
        }
    }
}

void MainWindow::onDeleteContactClicked() {
    const int row = contactsList_->currentRow();
    if (row < 0 || !storage_) {
        return;
    }
    if (storage_->removeContactAt(row)) {
        storage_->save();
        refreshContactsList();
    }
}

void MainWindow::refreshContactsList() {
    contactsList_->clear();
    if (!storage_) {
        return;
    }
    for (const auto& c : storage_->contacts()) {
        const QString groupTag = c.group.isEmpty() ? QString() : QStringLiteral("  [%1]").arg(c.group);
        auto* item = new QListWidgetItem(QStringLiteral("%1%2\n%3").arg(c.name, groupTag, c.sipUri));
        item->setData(Qt::UserRole, c.sipUri);
        item->setToolTip(c.note.isEmpty() ? c.sipUri : c.note);
        contactsList_->addItem(item);
    }
}

void MainWindow::refreshHistoryList() {
    historyList_->clear();
    if (!storage_) {
        return;
    }
    const auto list = storage_->callHistory();
    for (int i = list.size() - 1; i >= 0; --i) {
        const auto& h = list[i];
        const QString icon = (h.direction == QStringLiteral("呼出"))
                                 ? QStringLiteral("↗")
                                 : (h.direction == QStringLiteral("呼入") ? QStringLiteral("↙")
                                                                          : QStringLiteral("✕"));
        const QString media = h.isVideo ? QStringLiteral("视频") : QStringLiteral("语音");
        const QString text = QStringLiteral("%1 %2 [%3]  %4\n%5  ·  %6")
                                 .arg(icon, h.direction, media, formatDurationSec(h.durationSec),
                                      h.peerUri, h.timestamp);
        auto* item = new QListWidgetItem(text);
        item->setData(Qt::UserRole, h.peerUri);
        item->setData(Qt::UserRole + 1, h.isVideo);
        historyList_->addItem(item);
    }
}

void MainWindow::refreshChatView() {
    if (!chatView_) {
        return;
    }
    const QString bgText = darkTheme_ ? QStringLiteral("#E2E8F0") : QStringLiteral("#0F172A");
    const QString mutedCol = darkTheme_ ? QStringLiteral("#94A3B8") : QStringLiteral("#64748B");
    const QString inBubbleBg = darkTheme_ ? QStringLiteral("#1E293B") : QStringLiteral("#F1F5F9");
    const QString inBubbleBorder = darkTheme_ ? QStringLiteral("#334155") : QStringLiteral("#CBD5E1");
    const QString outBubbleBg = darkTheme_ ? QStringLiteral("#1D4ED8") : QStringLiteral("#2563EB");

    QString html = QStringLiteral(
                       "<html><body style='font-family:PingFang SC,Microsoft YaHei,sans-serif;"
                       "font-size:12px;color:%1;margin:4px;'>")
                       .arg(bgText);

    const auto msgs = storage_ ? storage_->chatMessages() : QList<ChatMessageItem>{};
    if (msgs.isEmpty()) {
        html += QStringLiteral(
                    "<div style='text-align:center;color:%1;margin-top:42px;'>"
                    "暂无即时消息 · 基于 RFC 3428 SIP MESSAGE 协议收发</div>")
                    .arg(mutedCol);
    } else {
        for (const auto& m : msgs) {
            const QString escaped = m.text.toHtmlEscaped().replace(QLatin1Char('\n'), QStringLiteral("<br/>"));
            const QString peerEsc = m.peerUri.toHtmlEscaped();
            if (m.outgoing) {
                html += QStringLiteral(
                            "<table width='100%' cellspacing='0' cellpadding='3'><tr>"
                            "<td width='14%'></td>"
                            "<td align='right'>"
                            "<div style='font-size:10px;color:%1;margin-bottom:3px;'>我 → %2 · %3</div>"
                            "<table cellspacing='0' cellpadding='8'><tr>"
                            "<td style='background-color:%4;color:#FFFFFF;'>%5</td>"
                            "</tr></table>"
                            "</td></tr></table>")
                            .arg(mutedCol, peerEsc, m.timestamp, outBubbleBg, escaped);
            } else {
                html += QStringLiteral(
                            "<table width='100%' cellspacing='0' cellpadding='3'><tr>"
                            "<td align='left'>"
                            "<div style='font-size:10px;color:%1;margin-bottom:3px;'>%2 · %3</div>"
                            "<table cellspacing='0' cellpadding='8'><tr>"
                            "<td style='background-color:%4;border:1px solid %5;color:%6;'>%7</td>"
                            "</tr></table>"
                            "</td><td width='14%'></td></tr></table>")
                            .arg(mutedCol, peerEsc, m.timestamp, inBubbleBg, inBubbleBorder, bgText, escaped);
            }
        }
    }
    html += QStringLiteral("</body></html>");
    chatView_->setHtml(html);
    if (auto* sb = chatView_->verticalScrollBar()) {
        sb->setValue(sb->maximum());
    }
}

void MainWindow::refreshHeaderBadges() {
    if (config_.p2pMode) {
        regStatusPill_->setText(QStringLiteral("P2P 直连模式"));
        setPillStyle(regStatusPill_, "p2p");
    } else if (registered_) {
        regStatusPill_->setText(QStringLiteral("已注册 %1@%2")
                                    .arg(config_.username, config_.registrarHost));
        setPillStyle(regStatusPill_, "online");
    } else if (lastRegStatusCode_ >= 400) {
        regStatusPill_->setText(QStringLiteral("注册失败 (%1)").arg(lastRegStatusCode_));
        setPillStyle(regStatusPill_, "danger");
    } else if (engineInitialized_) {
        regStatusPill_->setText(QStringLiteral("未注册 · %1").arg(config_.username));
        setPillStyle(regStatusPill_, "offline");
    } else {
        regStatusPill_->setText(QStringLiteral("初始化中..."));
        setPillStyle(regStatusPill_, "ringing");
    }

    const QString localUri = engine_ ? engine_->localSipUri() : QString();
    localUriPill_->setText(localUri.isEmpty() ? QStringLiteral("本机: sip:%1@127.0.0.1").arg(config_.username)
                                              : QStringLiteral("本机: %1").arg(localUri));
    videoStage_->setLocalEndpointHint(localUri);

    if (!lastNatResult_.natType.isEmpty()) {
        natIcePill_->setText(QStringLiteral("NAT: %1%2")
                                 .arg(lastNatResult_.natType,
                                      config_.enableIce ? QStringLiteral(" · ICE") : QString()));
        setPillStyle(natIcePill_, lastNatResult_.success ? "online" : "warn");
    } else {
        QStringList natTags;
        if (config_.enableIce) {
            natTags << QStringLiteral("ICE");
        }
        if (!config_.stunServer.isEmpty()) {
            natTags << QStringLiteral("STUN");
        }
        if (config_.enableTurn) {
            natTags << QStringLiteral("TURN");
        }
        if (config_.enableRport) {
            natTags << QStringLiteral("rport");
        }
        natIcePill_->setText(natTags.isEmpty() ? QStringLiteral("NAT: 直连")
                                               : natTags.join(QStringLiteral(" · ")));
        setPillStyle(natIcePill_, config_.enableIce ? "p2p" : "info");
    }

    reregisterBtn_->setEnabled(!config_.p2pMode);
}

void MainWindow::updateCallControlStates() {
    holdBtn_->setEnabled(inCall_ && activeCallId_ >= 0);
    recordBtn_->setEnabled(inCall_ && activeCallId_ >= 0);
    hangupBtn_->setEnabled(inCall_ || incomingCallId_ >= 0);
}

void MainWindow::updatePresetComboFromConfig() {
    presetCombo_->blockSignals(true);
    if (config_.p2pMode) {
        presetCombo_->setCurrentIndex(1);
    } else if (config_.registrarHost == QStringLiteral("10.105.240.15")) {
        presetCombo_->setCurrentIndex(2);
    } else {
        presetCombo_->setCurrentIndex(0);
    }
    presetCombo_->blockSignals(false);
}

QString MainWindow::normalizeSipUri(const QString& raw) const {
    QString s = raw.trimmed();
    if (s.isEmpty()) {
        return s;
    }
    if (s.startsWith(QStringLiteral("sip:"), Qt::CaseInsensitive) ||
        s.startsWith(QStringLiteral("sips:"), Qt::CaseInsensitive)) {
        return s;
    }
    if (s.contains(QLatin1Char('@'))) {
        return QStringLiteral("sip:") + s;
    }
    const QString host = config_.registrarHost.isEmpty() ? QStringLiteral("127.0.0.1")
                                                         : config_.registrarHost;
    const int port = config_.registrarPort > 0 ? config_.registrarPort : 5060;
    return QStringLiteral("sip:%1@%2:%3").arg(s, host).arg(port);
}

QString MainWindow::defaultRecordingPath() const {
    const QString baseDir = storage_ ? storage_->dataDirectory()
                                     : (QDir::homePath() + QStringLiteral("/.bupt_sipphone"));
    QDir recDir(baseDir + QStringLiteral("/recordings"));
    recDir.mkpath(QStringLiteral("."));
    return recDir.filePath(QStringLiteral("call_%1.wav")
                               .arg(QDateTime::currentDateTime().toString(QStringLiteral("yyyyMMdd_HHmmss"))));
}

void MainWindow::openSettingsDialog(int tabIndex, bool modal) {
    if (!settingsDialog_) {
        settingsDialog_ = new SettingsDialog(config_, engine_, this);
        settingsDialog_->setAttribute(Qt::WA_DeleteOnClose, true);
        if (!lastNatResult_.natType.isEmpty()) {
            settingsDialog_->updateNatProbeResult(lastNatResult_);
        }
        connect(settingsDialog_, &QDialog::accepted, this, [this]() {
            if (settingsDialog_) {
                applyNewConfig(settingsDialog_->config());
            }
        });
    } else {
        settingsDialog_->loadConfig(config_);
    }

    settingsDialog_->selectTab(tabIndex);
    settingsDialog_->setModal(modal);
    settingsDialog_->show();
    settingsDialog_->raise();
    settingsDialog_->activateWindow();
}

void MainWindow::closeSettingsDialog() {
    if (settingsDialog_) {
        settingsDialog_->close();
    }
}

bool MainWindow::applyNewConfig(const bupt::AccountConfig& cfg) {
    config_ = cfg;
    if (storage_) {
        storage_->setAccountConfig(config_);
        storage_->save();
    }
    updatePresetComboFromConfig();
    dialPad_->setServerContext(config_.registrarHost, config_.registrarPort);

    sourceToggleBtn_->blockSignals(true);
    sourceToggleBtn_->setChecked(config_.useColorbarSource);
    sourceToggleBtn_->setText(config_.useColorbarSource ? QStringLiteral("源: 彩条")
                                                        : QStringLiteral("源: 摄像头"));
    sourceToggleBtn_->blockSignals(false);
    videoStage_->setLocalSourceLabel(config_.useColorbarSource
                                         ? QStringLiteral("本地预览 (Colorbar)")
                                         : QStringLiteral("本地预览 (Camera)"));

    const bool ok = engine_ ? engine_->applyAccountConfig(config_) : false;
    refreshHeaderBadges();
    if (ok && config_.enableVideo) {
        engine_->togglePreview(true);
        videoStage_->setPreviewActive(true);
    }
    return ok;
}

// ============================================================================
// Local Loopback JSON-Line Automation Server (--control-port)
// ============================================================================

void MainWindow::startControlServer(int port) {
    controlServer_ = new QTcpServer(this);
    connect(controlServer_, &QTcpServer::newConnection, this, &MainWindow::onControlNewConnection);
    controlServer_->listen(QHostAddress::LocalHost, static_cast<quint16>(port));
}

void MainWindow::onControlNewConnection() {
    while (controlServer_ && controlServer_->hasPendingConnections()) {
        auto* sock = controlServer_->nextPendingConnection();
        socketBuffers_.insert(sock, QByteArray());
        connect(sock, &QTcpSocket::readyRead, this, &MainWindow::onControlSocketReadyRead);
        connect(sock, &QTcpSocket::disconnected, this, [this, sock]() {
            socketBuffers_.remove(sock);
            sock->deleteLater();
        });
    }
}

void MainWindow::onControlSocketReadyRead() {
    auto* sock = qobject_cast<QTcpSocket*>(sender());
    if (!sock) {
        return;
    }
    auto& buf = socketBuffers_[sock];
    buf.append(sock->readAll());

    while (true) {
        const int nl = buf.indexOf('\n');
        if (nl < 0) {
            break;
        }
        const QByteArray line = buf.left(nl).trimmed();
        buf.remove(0, nl + 1);
        if (line.isEmpty()) {
            continue;
        }

        QJsonParseError err{};
        const QJsonDocument doc = QJsonDocument::fromJson(line, &err);
        QJsonObject resp;
        if (err.error != QJsonParseError::NoError || !doc.isObject()) {
            resp[QStringLiteral("ok")] = false;
            resp[QStringLiteral("error")] = QStringLiteral("invalid_json");
        } else {
            resp = handleControlCommand(doc.object());
        }
        sock->write(QJsonDocument(resp).toJson(QJsonDocument::Compact) + "\n");
        sock->flush();
    }
}

QJsonObject MainWindow::handleControlCommand(const QJsonObject& obj) {
    const QString cmd = obj.value(QStringLiteral("cmd")).toString();
    QJsonObject res;
    res[QStringLiteral("cmd")] = cmd;

    if (cmd == QStringLiteral("status")) {
        res[QStringLiteral("ok")] = true;
        res[QStringLiteral("initialized")] = engine_ ? engine_->isInitialized() : false;
        res[QStringLiteral("registered")] = engine_ ? engine_->isRegistered() : registered_;
        res[QStringLiteral("regStatusCode")] = lastRegStatusCode_;
        res[QStringLiteral("regReason")] = lastRegReason_;
        res[QStringLiteral("p2pMode")] = config_.p2pMode;
        res[QStringLiteral("localUri")] = engine_ ? engine_->localSipUri() : QString();
        res[QStringLiteral("boundPort")] = engine_ ? engine_->boundUdpPort() : 0;
        res[QStringLiteral("currentCallId")] = engine_ ? engine_->currentCallId() : activeCallId_;
        res[QStringLiteral("incomingCallId")] = incomingCallId_;
        res[QStringLiteral("inCall")] = inCall_;
        res[QStringLiteral("callState")] = callStateText_;
        res[QStringLiteral("audioActive")] = callAudioActive_;
        res[QStringLiteral("videoActive")] = callVideoActive_;
        res[QStringLiteral("onHold")] = callOnHold_;
        res[QStringLiteral("micMuted")] = engine_ ? engine_->isMicMuted() : false;
        res[QStringLiteral("recording")] = engine_ ? engine_->isRecording() : false;
        res[QStringLiteral("packetCount")] = sipInspector_ ? sipInspector_->packetCount() : 0;
        res[QStringLiteral("qosSampleCount")] = qosChart_ ? qosChart_->sampleCount() : 0;
        res[QStringLiteral("chatCount")] = storage_ ? storage_->chatMessages().size() : 0;
        res[QStringLiteral("lastNatType")] = lastNatResult_.natType;
        res[QStringLiteral("lastNatMapped")] = lastNatResult_.mappedAddress;
        res[QStringLiteral("darkTheme")] = darkTheme_;
        return res;
    }

    if (cmd == QStringLiteral("register")) {
        if (engine_) {
            engine_->reregister();
        }
        res[QStringLiteral("ok")] = true;
        return res;
    }

    if (cmd == QStringLiteral("unregister")) {
        if (engine_) {
            engine_->unregister();
        }
        res[QStringLiteral("ok")] = true;
        return res;
    }

    if (cmd == QStringLiteral("apply_preset")) {
        const QString preset = obj.value(QStringLiteral("preset")).toString(QStringLiteral("local"));
        const QString user = obj.value(QStringLiteral("user")).toString(config_.username);
        const QString pass = obj.value(QStringLiteral("password")).toString(config_.password);
        const int port = obj.value(QStringLiteral("port")).toInt(config_.localUdpPort);
        AccountConfig nextCfg;
        if (preset == QStringLiteral("p2p")) {
            nextCfg = AccountConfig::p2pDirectPreset(user, port > 0 ? port : 5062);
        } else if (preset == QStringLiteral("bupt")) {
            nextCfg = AccountConfig::buptCampusPreset(user, pass);
        } else {
            nextCfg = AccountConfig::localServerPreset(user, pass, port);
        }
        nextCfg.profileName = config_.profileName;
        nextCfg.useColorbarSource = config_.useColorbarSource;
        nextCfg.useNullAudio = config_.useNullAudio;
        res[QStringLiteral("ok")] = applyNewConfig(nextCfg);
        return res;
    }

    if (cmd == QStringLiteral("call")) {
        const QString uri = obj.value(QStringLiteral("uri")).toString();
        const bool video = obj.value(QStringLiteral("video")).toBool(true);
        dialPad_->setTargetUri(uri);
        onStartCall(uri, video);
        res[QStringLiteral("ok")] = (activeCallId_ >= 0);
        res[QStringLiteral("callId")] = activeCallId_;
        return res;
    }

    if (cmd == QStringLiteral("answer")) {
        const bool video = obj.value(QStringLiteral("video")).toBool(true);
        if (incomingCallId_ >= 0) {
            onAnswerIncoming(video);
            res[QStringLiteral("ok")] = true;
        } else if (engine_ && engine_->currentCallId() >= 0) {
            engine_->answerCall(engine_->currentCallId(), video);
            res[QStringLiteral("ok")] = true;
        } else {
            res[QStringLiteral("ok")] = false;
            res[QStringLiteral("error")] = QStringLiteral("no_incoming_call");
        }
        return res;
    }

    if (cmd == QStringLiteral("hold")) {
        const bool on = obj.value(QStringLiteral("on")).toBool(true);
        const int cid = (activeCallId_ >= 0) ? activeCallId_ : (engine_ ? engine_->currentCallId() : -1);
        if (engine_ && cid >= 0) {
            engine_->setCallHold(cid, on);
            res[QStringLiteral("ok")] = true;
        } else {
            res[QStringLiteral("ok")] = false;
            res[QStringLiteral("error")] = QStringLiteral("no_active_call");
        }
        return res;
    }

    if (cmd == QStringLiteral("hangup")) {
        onHangupClicked();
        res[QStringLiteral("ok")] = true;
        return res;
    }

    if (cmd == QStringLiteral("dtmf")) {
        const QString digits = obj.value(QStringLiteral("digits")).toString();
        const int cid = (activeCallId_ >= 0) ? activeCallId_ : (engine_ ? engine_->currentCallId() : -1);
        const bool ok = (engine_ && cid >= 0 && !digits.isEmpty()) ? engine_->sendDtmf(cid, digits) : false;
        if (ok && dialPad_) {
            dialPad_->showDtmfFeedback(digits);
        }
        res[QStringLiteral("ok")] = ok;
        return res;
    }

    if (cmd == QStringLiteral("im")) {
        const QString uri = obj.value(QStringLiteral("uri")).toString(imTargetEdit_->text());
        const QString text = obj.value(QStringLiteral("text")).toString();
        imTargetEdit_->setText(uri);
        res[QStringLiteral("ok")] = sendInstantMessageTo(uri, text);
        return res;
    }

    if (cmd == QStringLiteral("record")) {
        const bool on = obj.value(QStringLiteral("on")).toBool(true);
        const QString path = obj.value(QStringLiteral("path")).toString();
        if (on && engine_) {
            const int cid = (activeCallId_ >= 0) ? activeCallId_ : engine_->currentCallId();
            const QString targetPath = path.isEmpty() ? defaultRecordingPath() : path;
            const bool ok = (cid >= 0) && engine_->startCallRecording(cid, targetPath);
            videoStage_->setRecording(ok);
            recordBtn_->blockSignals(true);
            recordBtn_->setChecked(ok);
            recordBtn_->setText(ok ? QStringLiteral("■ 停止录音") : QStringLiteral("● 录音 WAV"));
            recordBtn_->blockSignals(false);
            res[QStringLiteral("ok")] = ok;
            res[QStringLiteral("path")] = targetPath;
        } else if (engine_) {
            engine_->stopCallRecording();
            videoStage_->setRecording(false);
            recordBtn_->blockSignals(true);
            recordBtn_->setChecked(false);
            recordBtn_->setText(QStringLiteral("● 录音 WAV"));
            recordBtn_->blockSignals(false);
            res[QStringLiteral("ok")] = true;
        }
        return res;
    }

    if (cmd == QStringLiteral("nat_probe")) {
        if (settingsDialog_) {
            settingsDialog_->triggerNatProbe();
        } else if (engine_) {
            engine_->runNatDetection();
        }
        res[QStringLiteral("ok")] = true;
        return res;
    }

    if (cmd == QStringLiteral("select_tab")) {
        const int index = obj.value(QStringLiteral("index")).toInt(0);
        if (rightTabs_ && index >= 0 && index < rightTabs_->count()) {
            rightTabs_->setCurrentIndex(index);
            res[QStringLiteral("ok")] = true;
        } else {
            res[QStringLiteral("ok")] = false;
        }
        return res;
    }

    if (cmd == QStringLiteral("theme")) {
        const bool dark = obj.value(QStringLiteral("dark")).toBool(true);
        applyTheme(dark);
        res[QStringLiteral("ok")] = true;
        return res;
    }

    if (cmd == QStringLiteral("open_settings")) {
        const int tab = obj.value(QStringLiteral("tab")).toInt(0);
        openSettingsDialog(tab, false);
        res[QStringLiteral("ok")] = true;
        return res;
    }

    if (cmd == QStringLiteral("close_settings")) {
        closeSettingsDialog();
        res[QStringLiteral("ok")] = true;
        return res;
    }

    if (cmd == QStringLiteral("screenshot")) {
        const QString path = obj.value(QStringLiteral("path")).toString();
        const QString target = obj.value(QStringLiteral("target")).toString(QStringLiteral("main"));
        QWidget* widget = (target == QStringLiteral("settings") && settingsDialog_)
                              ? static_cast<QWidget*>(settingsDialog_.data())
                              : static_cast<QWidget*>(this);
        if (path.isEmpty() || !widget) {
            res[QStringLiteral("ok")] = false;
            res[QStringLiteral("error")] = QStringLiteral("invalid_path_or_target");
            return res;
        }
        QFileInfo fi(path);
        QDir().mkpath(fi.absolutePath());
        widget->repaint();
        QApplication::processEvents();
        const QPixmap pm = widget->grab();
        const bool saved = pm.save(path, "PNG");
        res[QStringLiteral("ok")] = saved;
        res[QStringLiteral("path")] = path;
        res[QStringLiteral("width")] = pm.width();
        res[QStringLiteral("height")] = pm.height();
        return res;
    }

    if (cmd == QStringLiteral("quit")) {
        res[QStringLiteral("ok")] = true;
        QTimer::singleShot(80, qApp, &QApplication::quit);
        return res;
    }

    res[QStringLiteral("ok")] = false;
    res[QStringLiteral("error")] = QStringLiteral("unknown_cmd");
    return res;
}

}  // namespace bupt
