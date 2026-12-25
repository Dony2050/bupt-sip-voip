#include "SettingsDialog.h"

#include <QGridLayout>
#include <QHBoxLayout>
#include <QStyle>
#include <QVBoxLayout>

namespace bupt {

namespace {
QFrame* makeDivider(QWidget* parent) {
    auto* line = new QFrame(parent);
    line->setProperty("divider", true);
    return line;
}

int videoModeToComboIndex(const AccountConfig& cfg) {
    const QString m = cfg.videoSourceMode.trimmed().toLower();
    if (m == QStringLiteral("studio")) {
        return 0;
    }
    if (m == QStringLiteral("camera")) {
        return 1;
    }
    if (m == QStringLiteral("colorbar")) {
        return 2;
    }
    // "auto": map useColorbarSource -> BUPT Studio Cam (preferred virtual source)
    return cfg.useColorbarSource ? 0 : 1;
}

QString comboIndexToVideoMode(int idx) {
    if (idx == 0) {
        return QStringLiteral("studio");
    }
    if (idx == 2) {
        return QStringLiteral("colorbar");
    }
    return QStringLiteral("camera");
}
}  // namespace

SettingsPageWidget::SettingsPageWidget(const bupt::AccountConfig& initialConfig,
                                       SipEngine* engine,
                                       QWidget* parent)
    : QWidget(parent), engine_(engine), baseConfig_(initialConfig) {
    auto* root = new QHBoxLayout(this);
    root->setContentsMargins(0, 0, 0, 0);
    root->setSpacing(20);

    root->addWidget(buildAccountCard(), 1);
    root->addWidget(buildNatCard(), 1);

    // Prevent macOS Aqua shadow margin compression on QSS controls
    for (auto* le : findChildren<QLineEdit*>()) {
        le->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
        le->setFixedHeight(34);
    }
    for (auto* sb : findChildren<QSpinBox*>()) {
        sb->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
        sb->setFixedHeight(34);
    }
    for (auto* cb : findChildren<QComboBox*>()) {
        cb->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
        cb->setFixedHeight(34);
    }
    for (auto* chk : findChildren<QCheckBox*>()) {
        chk->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
        chk->setMinimumHeight(24);
    }
    for (auto* btn : findChildren<QPushButton*>()) {
        btn->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    }

    toastTimer_ = new QTimer(this);
    toastTimer_->setSingleShot(true);
    toastTimer_->setInterval(3000);
    connect(toastTimer_, &QTimer::timeout, this, [this]() {
        if (savedToastLabel_) {
            savedToastLabel_->setVisible(false);
        }
    });

    loadConfig(initialConfig);
}

QFrame* SettingsPageWidget::buildAccountCard() {
    auto* card = new QFrame(this);
    card->setProperty("card", true);
    auto* layout = new QVBoxLayout(card);
    layout->setContentsMargins(22, 20, 22, 20);
    layout->setSpacing(14);

    auto* title = new QLabel(QStringLiteral("SIP 账号与媒体配置"), card);
    title->setProperty("role", "cardTitle");
    layout->addWidget(title);

    // 3 Clean Preset Chips
    auto* presetRow = new QHBoxLayout();
    presetRow->setSpacing(8);

    auto* localBtn = new QPushButton(QStringLiteral("本地服务"), card);
    localBtn->setProperty("btnRole", "chip");
    connect(localBtn, &QPushButton::clicked, this, [this]() {
        const QString user = usernameEdit_->text().trimmed().isEmpty()
                                 ? QStringLiteral("3001")
                                 : usernameEdit_->text().trimmed();
        const QString pass = (user == QStringLiteral("3002")) ? QStringLiteral("bupt3002")
                                                              : QStringLiteral("bupt3001");
        auto preset = AccountConfig::localServerPreset(user, pass, localPortSpin_->value());
        preset.videoSourceMode = comboIndexToVideoMode(videoSourceCombo_->currentIndex());
        preset.useColorbarSource = (videoSourceCombo_->currentIndex() != 1);
        preset.useNullAudio = nullAudioCheck_->isChecked();
        loadConfig(preset);
    });

    auto* p2pBtn = new QPushButton(QStringLiteral("P2P 直连"), card);
    p2pBtn->setProperty("btnRole", "chip");
    connect(p2pBtn, &QPushButton::clicked, this, [this]() {
        const QString user = usernameEdit_->text().trimmed().isEmpty()
                                 ? QStringLiteral("3001")
                                 : usernameEdit_->text().trimmed();
        const int port = localPortSpin_->value() > 0 ? localPortSpin_->value() : 5062;
        auto preset = AccountConfig::p2pDirectPreset(user, port);
        preset.videoSourceMode = comboIndexToVideoMode(videoSourceCombo_->currentIndex());
        preset.useColorbarSource = (videoSourceCombo_->currentIndex() != 1);
        preset.useNullAudio = nullAudioCheck_->isChecked();
        loadConfig(preset);
    });

    auto* buptBtn = new QPushButton(QStringLiteral("北邮校内 10.105.240.15"), card);
    buptBtn->setProperty("btnRole", "chip");
    connect(buptBtn, &QPushButton::clicked, this, [this]() {
        const QString user = usernameEdit_->text().trimmed().isEmpty()
                                 ? QStringLiteral("3001")
                                 : usernameEdit_->text().trimmed();
        auto preset = AccountConfig::buptCampusPreset(user, passwordEdit_->text());
        preset.videoSourceMode = comboIndexToVideoMode(videoSourceCombo_->currentIndex());
        preset.useColorbarSource = (videoSourceCombo_->currentIndex() != 1);
        preset.useNullAudio = nullAudioCheck_->isChecked();
        loadConfig(preset);
    });

    presetRow->addWidget(localBtn);
    presetRow->addWidget(p2pBtn);
    presetRow->addWidget(buptBtn);
    presetRow->addStretch(1);
    layout->addLayout(presetRow);

    layout->addWidget(makeDivider(card));

    // Account Form Grid
    auto* form = new QGridLayout();
    form->setHorizontalSpacing(14);
    form->setVerticalSpacing(11);
    form->setColumnStretch(1, 1);

    auto addLbl = [&](int r, const QString& txt) {
        auto* l = new QLabel(txt, card);
        l->setProperty("role", "muted");
        l->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
        form->addWidget(l, r, 0);
    };

    displayNameEdit_ = new QLineEdit(card);
    usernameEdit_ = new QLineEdit(card);
    usernameEdit_->setProperty("mono", true);

    auto* passRow = new QHBoxLayout();
    passRow->setSpacing(6);
    passwordEdit_ = new QLineEdit(card);
    passwordEdit_->setEchoMode(QLineEdit::Password);
    passwordEdit_->setProperty("mono", true);
    auto* showPassBtn = new QPushButton(QStringLiteral("显示"), card);
    showPassBtn->setCheckable(true);
    showPassBtn->setProperty("btnRole", "ghost");
    showPassBtn->setFixedSize(58, 34);
    connect(showPassBtn, &QPushButton::toggled, this, [this, showPassBtn](bool checked) {
        passwordEdit_->setEchoMode(checked ? QLineEdit::Normal : QLineEdit::Password);
        showPassBtn->setText(checked ? QStringLiteral("隐藏") : QStringLiteral("显示"));
    });
    passRow->addWidget(passwordEdit_, 1);
    passRow->addWidget(showPassBtn);

    auto* serverRow = new QHBoxLayout();
    serverRow->setSpacing(8);
    registrarHostEdit_ = new QLineEdit(card);
    registrarHostEdit_->setProperty("mono", true);
    registrarHostEdit_->setPlaceholderText(QStringLiteral("127.0.0.1 或 10.105.240.15"));
    registrarPortSpin_ = new QSpinBox(card);
    registrarPortSpin_->setRange(1, 65535);
    registrarPortSpin_->setValue(5060);
    registrarPortSpin_->setFixedWidth(92);
    serverRow->addWidget(registrarHostEdit_, 1);
    serverRow->addWidget(registrarPortSpin_);

    auto* transportRow = new QHBoxLayout();
    transportRow->setSpacing(8);
    localPortSpin_ = new QSpinBox(card);
    localPortSpin_->setRange(0, 65535);
    localPortSpin_->setSpecialValueText(QStringLiteral("自动 (0)"));
    localPortSpin_->setFixedWidth(118);

    transportCombo_ = new QComboBox(card);
    transportCombo_->addItems({QStringLiteral("UDP (推荐)"), QStringLiteral("TCP")});
    transportRow->addWidget(localPortSpin_);
    transportRow->addWidget(transportCombo_, 1);

    p2pModeCheck_ = new QCheckBox(QStringLiteral("无代理 P2P 直连模式（直接拨打 sip:IP:Port）"), card);
    connect(p2pModeCheck_, &QCheckBox::toggled, this, &SettingsPageWidget::updateP2pFieldStates);

    addLbl(0, QStringLiteral("显示名称"));
    form->addWidget(displayNameEdit_, 0, 1);
    addLbl(1, QStringLiteral("SIP 用户名"));
    form->addWidget(usernameEdit_, 1, 1);
    addLbl(2, QStringLiteral("鉴权密码"));
    form->addLayout(passRow, 2, 1);
    addLbl(3, QStringLiteral("服务器 / 端口"));
    form->addLayout(serverRow, 3, 1);
    addLbl(4, QStringLiteral("本机端口 / 协议"));
    form->addLayout(transportRow, 4, 1);
    form->addWidget(p2pModeCheck_, 5, 1);
    layout->addLayout(form);

    layout->addWidget(makeDivider(card));

    // Media section
    auto* mediaTitle = new QLabel(QStringLiteral("音视频媒体源"), card);
    mediaTitle->setProperty("role", "sectionTitle");
    layout->addWidget(mediaTitle);

    auto* mediaForm = new QGridLayout();
    mediaForm->setHorizontalSpacing(14);
    mediaForm->setVerticalSpacing(10);
    mediaForm->setColumnStretch(1, 1);

    enableVideoCheck_ = new QCheckBox(QStringLiteral("启用视频通话（H.264 / VP8）"), card);
    videoSourceCombo_ = new QComboBox(card);
    videoSourceCombo_->addItems({
        QStringLiteral("BUPT Studio Cam（内置测试画面）"),
        QStringLiteral("真实摄像头（AVFoundation / DirectShow）"),
        QStringLiteral("标准彩条信号（Colorbar）"),
    });
    nullAudioCheck_ = new QCheckBox(QStringLiteral("音频测试模式（Null Audio · 多开防占用）"), card);

    auto* srcLbl = new QLabel(QStringLiteral("视频源"), card);
    srcLbl->setProperty("role", "muted");
    srcLbl->setAlignment(Qt::AlignRight | Qt::AlignVCenter);

    mediaForm->addWidget(enableVideoCheck_, 0, 1);
    mediaForm->addWidget(srcLbl, 1, 0);
    mediaForm->addWidget(videoSourceCombo_, 1, 1);
    mediaForm->addWidget(nullAudioCheck_, 2, 1);
    layout->addLayout(mediaForm);

    layout->addStretch(1);

    // Save & Apply Footer
    auto* footRow = new QHBoxLayout();
    savedToastLabel_ = new QLabel(QStringLiteral("配置已保存并应用"), card);
    savedToastLabel_->setProperty("pill", "online");
    savedToastLabel_->setVisible(false);

    applyBtn_ = new QPushButton(QStringLiteral("保存并应用"), card);
    applyBtn_->setProperty("btnRole", "primary");
    applyBtn_->setFixedHeight(38);
    applyBtn_->setMinimumWidth(132);
    connect(applyBtn_, &QPushButton::clicked, this, [this]() {
        emit configApplied(config());
        savedToastLabel_->setVisible(true);
        toastTimer_->start();
    });

    footRow->addWidget(savedToastLabel_);
    footRow->addStretch(1);
    footRow->addWidget(applyBtn_);
    layout->addLayout(footRow);

    return card;
}

QFrame* SettingsPageWidget::buildNatCard() {
    auto* card = new QFrame(this);
    card->setProperty("card", true);
    auto* layout = new QVBoxLayout(card);
    layout->setContentsMargins(22, 20, 22, 20);
    layout->setSpacing(14);

    auto* title = new QLabel(QStringLiteral("内网穿透 (ICE / STUN / TURN) 与 NAT 探测"), card);
    title->setProperty("role", "cardTitle");
    layout->addWidget(title);

    auto* form = new QGridLayout();
    form->setHorizontalSpacing(14);
    form->setVerticalSpacing(11);
    form->setColumnStretch(1, 1);

    auto addLbl = [&](int r, const QString& txt) {
        auto* l = new QLabel(txt, card);
        l->setProperty("role", "muted");
        l->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
        form->addWidget(l, r, 0);
    };

    enableIceCheck_ = new QCheckBox(QStringLiteral("启用 ICE 候选收集与连通性检查 (RFC 8445)"), card);

    stunServerEdit_ = new QLineEdit(card);
    stunServerEdit_->setProperty("mono", true);
    stunServerEdit_->setPlaceholderText(QStringLiteral("127.0.0.1:3478"));

    enableTurnCheck_ = new QCheckBox(QStringLiteral("启用 TURN 中继转发（对称型 NAT 兜底）"), card);

    turnServerEdit_ = new QLineEdit(card);
    turnServerEdit_->setProperty("mono", true);
    turnServerEdit_->setPlaceholderText(QStringLiteral("127.0.0.1:3478"));

    auto* turnCredRow = new QHBoxLayout();
    turnCredRow->setSpacing(8);
    turnUserEdit_ = new QLineEdit(card);
    turnUserEdit_->setProperty("mono", true);
    turnUserEdit_->setPlaceholderText(QStringLiteral("TURN 账号"));
    turnPassEdit_ = new QLineEdit(card);
    turnPassEdit_->setProperty("mono", true);
    turnPassEdit_->setPlaceholderText(QStringLiteral("TURN 密码"));
    turnCredRow->addWidget(turnUserEdit_, 1);
    turnCredRow->addWidget(turnPassEdit_, 1);

    enableRportCheck_ = new QCheckBox(QStringLiteral("启用 Via rport 对称响应路由 (RFC 3581)"), card);
    contactRewriteCheck_ = new QCheckBox(QStringLiteral("启用 Contact 自动公网地址重写"), card);

    keepAliveSpin_ = new QSpinBox(card);
    keepAliveSpin_->setRange(0, 120);
    keepAliveSpin_->setSuffix(QStringLiteral(" 秒"));
    keepAliveSpin_->setValue(15);
    keepAliveSpin_->setFixedWidth(110);

    form->addWidget(enableIceCheck_, 0, 1);
    addLbl(1, QStringLiteral("STUN 服务器"));
    form->addWidget(stunServerEdit_, 1, 1);
    form->addWidget(enableTurnCheck_, 2, 1);
    addLbl(3, QStringLiteral("TURN 服务器"));
    form->addWidget(turnServerEdit_, 3, 1);
    addLbl(4, QStringLiteral("TURN 账号密码"));
    form->addLayout(turnCredRow, 4, 1);
    form->addWidget(enableRportCheck_, 5, 1);
    form->addWidget(contactRewriteCheck_, 6, 1);
    addLbl(7, QStringLiteral("Keep-Alive 间隔"));
    form->addWidget(keepAliveSpin_, 7, 1, Qt::AlignLeft);
    layout->addLayout(form);

    layout->addWidget(makeDivider(card));

    // STUN Live NAT Probe Card
    natResultCard_ = new QFrame(card);
    natResultCard_->setObjectName(QStringLiteral("NatResultCard"));
    auto* natLayout = new QVBoxLayout(natResultCard_);
    natLayout->setContentsMargins(16, 14, 16, 14);
    natLayout->setSpacing(8);

    auto* natTopRow = new QHBoxLayout();
    auto* natTitle = new QLabel(QStringLiteral("STUN NAT 类型探测诊断"), natResultCard_);
    natTitle->setProperty("role", "sectionTitle");

    natProbeBtn_ = new QPushButton(QStringLiteral("一键探测 NAT 类型"), natResultCard_);
    natProbeBtn_->setProperty("btnRole", "primary");
    natProbeBtn_->setFixedHeight(34);
    connect(natProbeBtn_, &QPushButton::clicked, this, &SettingsPageWidget::triggerNatProbe);

    natTopRow->addWidget(natTitle);
    natTopRow->addStretch(1);
    natTopRow->addWidget(natProbeBtn_);
    natLayout->addLayout(natTopRow);

    auto* badgeRow = new QHBoxLayout();
    badgeRow->setSpacing(10);
    natTypeBadge_ = new QLabel(QStringLiteral("未探测"), natResultCard_);
    natTypeBadge_->setProperty("pill", "offline");

    natMappedAddrLabel_ = new QLabel(QStringLiteral("映射地址: --"), natResultCard_);
    natMappedAddrLabel_->setProperty("mono", true);
    natMappedAddrLabel_->setProperty("role", "muted");

    badgeRow->addWidget(natTypeBadge_);
    badgeRow->addWidget(natMappedAddrLabel_, 1);
    natLayout->addLayout(badgeRow);

    natDetailLabel_ = new QLabel(QStringLiteral("向 STUN 服务器发送 RFC 5389 Binding Request，实时识别 NAT 映射行为。"), natResultCard_);
    natDetailLabel_->setProperty("role", "caption");
    natDetailLabel_->setWordWrap(true);

    natRecommendLabel_ = new QLabel(QStringLiteral("穿透建议: 建议启用 ICE + rport；如遇对称型 NAT，请启用 TURN 中继。"), natResultCard_);
    natRecommendLabel_->setProperty("role", "muted");
    natRecommendLabel_->setWordWrap(true);

    natLayout->addWidget(natDetailLabel_);
    natLayout->addWidget(natRecommendLabel_);
    layout->addWidget(natResultCard_);

    layout->addStretch(1);
    return card;
}

void SettingsPageWidget::loadConfig(const bupt::AccountConfig& cfg) {
    baseConfig_ = cfg;
    displayNameEdit_->setText(cfg.displayName);
    usernameEdit_->setText(cfg.username);
    passwordEdit_->setText(cfg.password);
    registrarHostEdit_->setText(cfg.registrarHost);
    registrarPortSpin_->setValue(cfg.registrarPort > 0 ? cfg.registrarPort : 5060);
    localPortSpin_->setValue(cfg.localUdpPort);
    transportCombo_->setCurrentIndex(cfg.useTcp ? 1 : 0);
    p2pModeCheck_->setChecked(cfg.p2pMode);
    enableVideoCheck_->setChecked(cfg.enableVideo);
    videoSourceCombo_->setCurrentIndex(videoModeToComboIndex(cfg));
    nullAudioCheck_->setChecked(cfg.useNullAudio);

    enableIceCheck_->setChecked(cfg.enableIce);
    stunServerEdit_->setText(cfg.stunServer);
    enableTurnCheck_->setChecked(cfg.enableTurn);
    turnServerEdit_->setText(cfg.turnServer);
    turnUserEdit_->setText(cfg.turnUser);
    turnPassEdit_->setText(cfg.turnPass);
    enableRportCheck_->setChecked(cfg.enableRport);
    contactRewriteCheck_->setChecked(cfg.allowContactRewrite);
    keepAliveSpin_->setValue(cfg.keepAliveSec);

    updateP2pFieldStates();
}

bupt::AccountConfig SettingsPageWidget::config() const {
    AccountConfig cfg = baseConfig_;
    cfg.displayName = displayNameEdit_->text().trimmed();
    cfg.username = usernameEdit_->text().trimmed();
    cfg.password = passwordEdit_->text();
    cfg.registrarHost = registrarHostEdit_->text().trimmed();
    cfg.registrarPort = registrarPortSpin_->value();
    cfg.localUdpPort = localPortSpin_->value();
    cfg.useTcp = (transportCombo_->currentIndex() == 1);
    cfg.p2pMode = p2pModeCheck_->isChecked();
    cfg.enableVideo = enableVideoCheck_->isChecked();
    cfg.videoSourceMode = comboIndexToVideoMode(videoSourceCombo_->currentIndex());
    cfg.useColorbarSource = (videoSourceCombo_->currentIndex() != 1);
    cfg.useNullAudio = nullAudioCheck_->isChecked();

    cfg.enableIce = enableIceCheck_->isChecked();
    cfg.stunServer = stunServerEdit_->text().trimmed();
    cfg.enableTurn = enableTurnCheck_->isChecked();
    cfg.turnServer = turnServerEdit_->text().trimmed();
    cfg.turnUser = turnUserEdit_->text().trimmed();
    cfg.turnPass = turnPassEdit_->text();
    cfg.enableRport = enableRportCheck_->isChecked();
    cfg.allowContactRewrite = contactRewriteCheck_->isChecked();
    cfg.keepAliveSec = keepAliveSpin_->value();
    return cfg;
}

void SettingsPageWidget::triggerNatProbe() {
    natProbeBtn_->setEnabled(false);
    natProbeBtn_->setText(QStringLiteral("探测中..."));
    natTypeBadge_->setText(QStringLiteral("探测中"));
    natTypeBadge_->setProperty("pill", "ringing");
    natTypeBadge_->style()->unpolish(natTypeBadge_);
    natTypeBadge_->style()->polish(natTypeBadge_);
    natDetailLabel_->setText(QStringLiteral("正在向 %1 发送 STUN Binding Request...")
                                 .arg(stunServerEdit_->text().trimmed().isEmpty()
                                          ? QStringLiteral("默认 STUN")
                                          : stunServerEdit_->text().trimmed()));

    emit natProbeRequested(config());
    if (engine_) {
        engine_->runNatDetection();
    }
}

void SettingsPageWidget::updateNatProbeResult(const bupt::NatProbeResult& result) {
    natProbeBtn_->setEnabled(true);
    natProbeBtn_->setText(QStringLiteral("一键探测 NAT 类型"));

    natTypeBadge_->setText(result.natType.isEmpty()
                               ? (result.success ? QStringLiteral("Open / Cone") : QStringLiteral("探测失败"))
                               : result.natType);
    const QString pillType =
        !result.success ? QStringLiteral("danger")
                        : (result.natType.contains(QStringLiteral("Symmetric"), Qt::CaseInsensitive) ||
                                   result.natType.contains(QStringLiteral("对称"))
                               ? QStringLiteral("warn")
                               : QStringLiteral("online"));
    natTypeBadge_->setProperty("pill", pillType);
    natTypeBadge_->style()->unpolish(natTypeBadge_);
    natTypeBadge_->style()->polish(natTypeBadge_);

    natMappedAddrLabel_->setText(QStringLiteral("映射地址: %1")
                                     .arg(result.mappedAddress.isEmpty() ? QStringLiteral("--")
                                                                         : result.mappedAddress));
    natDetailLabel_->setText(result.detail.isEmpty() ? QStringLiteral("STUN 探测完成。") : result.detail);
    natRecommendLabel_->setText(QStringLiteral("穿透建议: %1")
                                    .arg(result.recommendation.isEmpty()
                                             ? QStringLiteral("ICE + STUN 链路正常，可直接建立媒体通道。")
                                             : result.recommendation));
}

void SettingsPageWidget::updateP2pFieldStates() {
    const bool p2p = p2pModeCheck_->isChecked();
    registrarHostEdit_->setEnabled(!p2p);
    registrarPortSpin_->setEnabled(!p2p);
    passwordEdit_->setEnabled(!p2p);
}

// Lightweight standalone dialog wrapper
SettingsDialog::SettingsDialog(const bupt::AccountConfig& initialConfig,
                               SipEngine* engine,
                               QWidget* parent)
    : QDialog(parent) {
    setWindowTitle(QStringLiteral("账号与内网穿透设置"));
    resize(1040, 620);
    auto* layout = new QVBoxLayout(this);
    layout->setContentsMargins(16, 16, 16, 16);
    page_ = new SettingsPageWidget(initialConfig, engine, this);
    connect(page_, &SettingsPageWidget::configApplied, this, [this](const AccountConfig&) { accept(); });
    layout->addWidget(page_, 1);
}

bupt::AccountConfig SettingsDialog::config() const { return page_->config(); }
void SettingsDialog::loadConfig(const bupt::AccountConfig& cfg) { page_->loadConfig(cfg); }
void SettingsDialog::selectTab(int /*index*/) {}
void SettingsDialog::triggerNatProbe() { page_->triggerNatProbe(); }
void SettingsDialog::updateNatProbeResult(const bupt::NatProbeResult& r) { page_->updateNatProbeResult(r); }

}  // namespace bupt
