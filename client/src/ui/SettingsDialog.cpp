#include "SettingsDialog.h"

#include <QGridLayout>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QStyle>
#include <QTabBar>
#include <QVBoxLayout>

namespace bupt {

SettingsDialog::SettingsDialog(const bupt::AccountConfig& initialConfig,
                               SipEngine* engine,
                               QWidget* parent)
    : QDialog(parent), engine_(engine), baseConfig_(initialConfig) {
    setWindowTitle(QStringLiteral("系统设置 · 账号 / 媒体源 / NAT 穿透 (ICE · STUN · TURN)"));
    setMinimumSize(700, 620);
    resize(740, 650);

    auto* root = new QVBoxLayout(this);
    root->setContentsMargins(14, 14, 14, 14);
    root->setSpacing(12);

    tabs_ = new QTabWidget(this);
    tabs_->setDocumentMode(false);
    tabs_->tabBar()->setElideMode(Qt::ElideNone);
    tabs_->tabBar()->setUsesScrollButtons(false);
    tabs_->tabBar()->setExpanding(false);
    tabs_->addTab(buildAccountTab(), QStringLiteral("账号与服务器"));
    tabs_->addTab(buildNatTab(), QStringLiteral("内网穿透 (ICE / STUN / TURN)"));
    root->addWidget(tabs_, 1);

    // Dialog action footer
    auto* btnRow = new QHBoxLayout();
    btnRow->addStretch(1);

    auto* cancelBtn = new QPushButton(QStringLiteral("取消"), this);
    cancelBtn->setProperty("btnRole", "ghost");
    connect(cancelBtn, &QPushButton::clicked, this, &QDialog::reject);

    auto* applyBtn = new QPushButton(QStringLiteral("保存并应用配置"), this);
    applyBtn->setProperty("btnRole", "primary");
    applyBtn->setMinimumWidth(140);
    connect(applyBtn, &QPushButton::clicked, this, &QDialog::accept);

    btnRow->addWidget(cancelBtn);
    btnRow->addWidget(applyBtn);
    root->addLayout(btnRow);

    if (engine_) {
        connect(engine_, &SipEngine::natProbeFinished, this, &SettingsDialog::updateNatProbeResult);
    }

    // Use exact widget rect for layout on macOS so QSS-styled controls never lose spacing to Aqua shadow margins
    for (auto* le : findChildren<QLineEdit*>()) {
        le->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
        le->setMinimumHeight(32);
    }
    for (auto* sb : findChildren<QSpinBox*>()) {
        sb->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
        sb->setMinimumHeight(32);
    }
    for (auto* cb : findChildren<QComboBox*>()) {
        cb->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
        cb->setMinimumHeight(32);
    }
    for (auto* chk : findChildren<QCheckBox*>()) {
        chk->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
        chk->setMinimumHeight(24);
    }
    for (auto* btn : findChildren<QPushButton*>()) {
        btn->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    }

    loadConfig(initialConfig);
}

QWidget* SettingsDialog::buildAccountTab() {
    auto* page = new QWidget(this);
    auto* layout = new QVBoxLayout(page);
    layout->setContentsMargins(10, 10, 10, 10);
    layout->setSpacing(12);

    // 3 One-click Presets
    auto* presetGroup = new QGroupBox(QStringLiteral("一键场景预设"), page);
    auto* presetRow = new QHBoxLayout(presetGroup);
    presetRow->setSpacing(8);

    auto* localBtn = new QPushButton(QStringLiteral("本地 SIP 呼叫中心"), presetGroup);
    localBtn->setProperty("btnRole", "chip");
    connect(localBtn, &QPushButton::clicked, this, [this]() {
        const QString user = usernameEdit_->text().trimmed().isEmpty()
                                 ? QStringLiteral("3001")
                                 : usernameEdit_->text().trimmed();
        const QString pass = (user == QStringLiteral("3002")) ? QStringLiteral("bupt3002")
                                                              : QStringLiteral("bupt3001");
        auto preset = AccountConfig::localServerPreset(user, pass, localPortSpin_->value());
        preset.useColorbarSource = (videoSourceCombo_->currentIndex() == 1);
        preset.useNullAudio = nullAudioCheck_->isChecked();
        loadConfig(preset);
    });

    auto* p2pBtn = new QPushButton(QStringLiteral("无代理 P2P 直连模式"), presetGroup);
    p2pBtn->setProperty("btnRole", "chip");
    connect(p2pBtn, &QPushButton::clicked, this, [this]() {
        const QString user = usernameEdit_->text().trimmed().isEmpty()
                                 ? QStringLiteral("3001")
                                 : usernameEdit_->text().trimmed();
        const int port = localPortSpin_->value() > 0 ? localPortSpin_->value() : 5062;
        auto preset = AccountConfig::p2pDirectPreset(user, port);
        preset.useColorbarSource = (videoSourceCombo_->currentIndex() == 1);
        preset.useNullAudio = nullAudioCheck_->isChecked();
        loadConfig(preset);
    });

    auto* buptBtn = new QPushButton(QStringLiteral("北邮校内 Freeiris2 (10.105.240.15)"), presetGroup);
    buptBtn->setProperty("btnRole", "chip");
    connect(buptBtn, &QPushButton::clicked, this, [this]() {
        const QString user = usernameEdit_->text().trimmed().isEmpty()
                                 ? QStringLiteral("3001")
                                 : usernameEdit_->text().trimmed();
        auto preset = AccountConfig::buptCampusPreset(user, passwordEdit_->text());
        preset.useColorbarSource = (videoSourceCombo_->currentIndex() == 1);
        preset.useNullAudio = nullAudioCheck_->isChecked();
        loadConfig(preset);
    });

    presetRow->addWidget(localBtn);
    presetRow->addWidget(p2pBtn);
    presetRow->addWidget(buptBtn);
    layout->addWidget(presetGroup);

    // SIP Account Form
    auto* sipGroup = new QGroupBox(QStringLiteral("SIP 账号与传输配置"), page);
    auto* form = new QGridLayout(sipGroup);
    form->setContentsMargins(14, 18, 14, 14);
    form->setHorizontalSpacing(14);
    form->setVerticalSpacing(11);
    form->setColumnStretch(1, 1);

    auto addRow = [&](int r, const QString& label, QWidget* field) {
        if (!label.isEmpty()) {
            auto* l = new QLabel(label, sipGroup);
            l->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
            form->addWidget(l, r, 0);
        }
        form->addWidget(field, r, 1);
    };
    auto addLayoutRow = [&](int r, const QString& label, QLayout* fieldLayout) {
        if (!label.isEmpty()) {
            auto* l = new QLabel(label, sipGroup);
            l->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
            form->addWidget(l, r, 0);
        }
        form->addLayout(fieldLayout, r, 1);
    };

    displayNameEdit_ = new QLineEdit(sipGroup);
    usernameEdit_ = new QLineEdit(sipGroup);
    usernameEdit_->setProperty("mono", true);

    auto* passWrap = new QHBoxLayout();
    passWrap->setSpacing(6);
    passwordEdit_ = new QLineEdit(sipGroup);
    passwordEdit_->setEchoMode(QLineEdit::Password);
    passwordEdit_->setProperty("mono", true);
    auto* showPassBtn = new QPushButton(QStringLiteral("显示"), sipGroup);
    showPassBtn->setCheckable(true);
    showPassBtn->setProperty("btnRole", "ghost");
    showPassBtn->setFixedWidth(64);
    connect(showPassBtn, &QPushButton::toggled, this, [this, showPassBtn](bool checked) {
        passwordEdit_->setEchoMode(checked ? QLineEdit::Normal : QLineEdit::Password);
        showPassBtn->setText(checked ? QStringLiteral("隐藏") : QStringLiteral("显示"));
    });
    passWrap->addWidget(passwordEdit_, 1);
    passWrap->addWidget(showPassBtn);

    auto* serverRow = new QHBoxLayout();
    serverRow->setSpacing(8);
    registrarHostEdit_ = new QLineEdit(sipGroup);
    registrarHostEdit_->setProperty("mono", true);
    registrarHostEdit_->setPlaceholderText(QStringLiteral("127.0.0.1 或 10.105.240.15"));
    registrarPortSpin_ = new QSpinBox(sipGroup);
    registrarPortSpin_->setRange(1, 65535);
    registrarPortSpin_->setValue(5060);
    registrarPortSpin_->setPrefix(QStringLiteral(": "));
    registrarPortSpin_->setFixedWidth(100);
    serverRow->addWidget(registrarHostEdit_, 1);
    serverRow->addWidget(registrarPortSpin_);

    auto* transportRow = new QHBoxLayout();
    transportRow->setSpacing(8);
    localPortSpin_ = new QSpinBox(sipGroup);
    localPortSpin_->setRange(0, 65535);
    localPortSpin_->setSpecialValueText(QStringLiteral("自动分配 (0)"));
    localPortSpin_->setMinimumWidth(140);

    transportCombo_ = new QComboBox(sipGroup);
    transportCombo_->addItems({QStringLiteral("UDP (默认推荐)"), QStringLiteral("TCP")});
    transportRow->addWidget(localPortSpin_);
    transportRow->addWidget(transportCombo_, 1);

    p2pModeCheck_ = new QCheckBox(QStringLiteral("无代理 P2P 直连模式（不发送 REGISTER，直接拨打 sip:IP:Port）"), sipGroup);
    connect(p2pModeCheck_, &QCheckBox::toggled, this, &SettingsDialog::updateP2pFieldStates);

    addRow(0, QStringLiteral("显示名称:"), displayNameEdit_);
    addRow(1, QStringLiteral("SIP 分机号 / 账号:"), usernameEdit_);
    addLayoutRow(2, QStringLiteral("鉴权密码:"), passWrap);
    addLayoutRow(3, QStringLiteral("注册服务器 / 端口:"), serverRow);
    addLayoutRow(4, QStringLiteral("本地端口 / 协议:"), transportRow);
    addRow(5, QString(), p2pModeCheck_);
    layout->addWidget(sipGroup);

    // Media & Video Source
    auto* mediaGroup = new QGroupBox(QStringLiteral("音视频媒体源设置"), page);
    auto* mediaForm = new QGridLayout(mediaGroup);
    mediaForm->setContentsMargins(14, 18, 14, 14);
    mediaForm->setHorizontalSpacing(14);
    mediaForm->setVerticalSpacing(11);
    mediaForm->setColumnStretch(1, 1);

    enableVideoCheck_ = new QCheckBox(QStringLiteral("启用视频通话（自动协商 H.264 / VP8，支持本地预览）"), mediaGroup);

    videoSourceCombo_ = new QComboBox(mediaGroup);
    videoSourceCombo_->addItems({
        QStringLiteral("真实摄像头 (AVFoundation / DirectShow)"),
        QStringLiteral("内置彩条测试源 (Colorbar Generator · 适合双端/无摄像头演示)"),
    });

    nullAudioCheck_ = new QCheckBox(QStringLiteral("使用虚拟音频设备 (Null Audio · 同机多开防声卡独占)"), mediaGroup);

    auto addMediaRow = [&](int r, const QString& label, QWidget* field) {
        auto* l = new QLabel(label, mediaGroup);
        l->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
        mediaForm->addWidget(l, r, 0);
        mediaForm->addWidget(field, r, 1);
    };
    addMediaRow(0, QStringLiteral("视频能力:"), enableVideoCheck_);
    addMediaRow(1, QStringLiteral("视频采集源:"), videoSourceCombo_);
    addMediaRow(2, QStringLiteral("音频设备:"), nullAudioCheck_);
    layout->addWidget(mediaGroup);

    layout->addStretch(1);
    return page;
}

QWidget* SettingsDialog::buildNatTab() {
    auto* page = new QWidget(this);
    auto* layout = new QVBoxLayout(page);
    layout->setContentsMargins(10, 10, 10, 10);
    layout->setSpacing(10);

    // ICE / STUN / TURN
    auto* iceGroup = new QGroupBox(QStringLiteral("媒体层穿透：ICE / STUN / TURN (RFC 8445 / 5389 / 5766)"), page);
    auto* iceForm = new QGridLayout(iceGroup);
    iceForm->setContentsMargins(14, 18, 14, 14);
    iceForm->setHorizontalSpacing(14);
    iceForm->setVerticalSpacing(11);
    iceForm->setColumnStretch(1, 1);

    enableIceCheck_ = new QCheckBox(QStringLiteral("启用 ICE 候选地址收集与连通性检查 (Host / Srflx / Relay)"), iceGroup);

    stunServerEdit_ = new QLineEdit(iceGroup);
    stunServerEdit_->setProperty("mono", true);
    stunServerEdit_->setPlaceholderText(QStringLiteral("127.0.0.1:3478 或 stun.l.google.com:19302"));

    enableTurnCheck_ = new QCheckBox(QStringLiteral("启用 TURN 中继服务器（对称型 NAT 兜底转发）"), iceGroup);

    turnServerEdit_ = new QLineEdit(iceGroup);
    turnServerEdit_->setProperty("mono", true);
    turnServerEdit_->setPlaceholderText(QStringLiteral("127.0.0.1:3478"));

    auto* turnCredRow = new QHBoxLayout();
    turnCredRow->setSpacing(8);
    turnUserEdit_ = new QLineEdit(iceGroup);
    turnUserEdit_->setProperty("mono", true);
    turnUserEdit_->setPlaceholderText(QStringLiteral("TURN 用户名 (bupt)"));
    turnPassEdit_ = new QLineEdit(iceGroup);
    turnPassEdit_->setProperty("mono", true);
    turnPassEdit_->setPlaceholderText(QStringLiteral("TURN 密码"));
    turnCredRow->addWidget(turnUserEdit_, 1);
    turnCredRow->addWidget(turnPassEdit_, 1);

    auto addIceLbl = [&](int r, const QString& text) {
        auto* l = new QLabel(text, iceGroup);
        l->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
        iceForm->addWidget(l, r, 0);
    };
    iceForm->addWidget(enableIceCheck_, 0, 1);
    addIceLbl(1, QStringLiteral("STUN 服务器:"));
    iceForm->addWidget(stunServerEdit_, 1, 1);
    iceForm->addWidget(enableTurnCheck_, 2, 1);
    addIceLbl(3, QStringLiteral("TURN 服务器:"));
    iceForm->addWidget(turnServerEdit_, 3, 1);
    addIceLbl(4, QStringLiteral("TURN 凭据:"));
    iceForm->addLayout(turnCredRow, 4, 1);
    layout->addWidget(iceGroup);

    // SIP Signaling NAT options
    auto* sipNatGroup = new QGroupBox(QStringLiteral("信令层 NAT 穿透与保活机制"), page);
    auto* sipNatForm = new QGridLayout(sipNatGroup);
    sipNatForm->setContentsMargins(14, 18, 14, 14);
    sipNatForm->setHorizontalSpacing(14);
    sipNatForm->setVerticalSpacing(10);
    sipNatForm->setColumnStretch(1, 1);

    enableRportCheck_ = new QCheckBox(QStringLiteral("启用 Via rport 对称响应路由 (RFC 3581)"), sipNatGroup);
    contactRewriteCheck_ = new QCheckBox(QStringLiteral("启用 Contact 自动公网地址重写 (allow_contact_rewrite)"), sipNatGroup);

    keepAliveSpin_ = new QSpinBox(sipNatGroup);
    keepAliveSpin_->setRange(0, 120);
    keepAliveSpin_->setSuffix(QStringLiteral(" 秒"));
    keepAliveSpin_->setValue(15);
    keepAliveSpin_->setFixedWidth(120);

    sipNatForm->addWidget(enableRportCheck_, 0, 1);
    sipNatForm->addWidget(contactRewriteCheck_, 1, 1);
    auto* kaLbl = new QLabel(QStringLiteral("UDP Keep-Alive 间隔:"), sipNatGroup);
    kaLbl->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
    sipNatForm->addWidget(kaLbl, 2, 0);
    sipNatForm->addWidget(keepAliveSpin_, 2, 1, Qt::AlignLeft);
    layout->addWidget(sipNatGroup);

    // STUN Live NAT Detection Card
    natResultCard_ = new QFrame(page);
    natResultCard_->setObjectName(QStringLiteral("NatResultCard"));
    auto* natLayout = new QVBoxLayout(natResultCard_);
    natLayout->setContentsMargins(12, 10, 12, 10);
    natLayout->setSpacing(6);

    auto* natTopRow = new QHBoxLayout();
    auto* natTitle = new QLabel(QStringLiteral("实时 STUN NAT 类型探测诊断"), natResultCard_);
    natTitle->setProperty("role", "sectionTitle");

    natProbeBtn_ = new QPushButton(QStringLiteral("一键探测 NAT 类型 (STUN)"), natResultCard_);
    natProbeBtn_->setProperty("btnRole", "primary");
    connect(natProbeBtn_, &QPushButton::clicked, this, &SettingsDialog::triggerNatProbe);

    natTopRow->addWidget(natTitle);
    natTopRow->addStretch(1);
    natTopRow->addWidget(natProbeBtn_);
    natLayout->addLayout(natTopRow);

    auto* resRow = new QHBoxLayout();
    resRow->setSpacing(8);
    natTypeBadge_ = new QLabel(QStringLiteral("未探测"), natResultCard_);
    natTypeBadge_->setProperty("pill", "offline");

    natMappedAddrLabel_ = new QLabel(QStringLiteral("映射地址: --"), natResultCard_);
    natMappedAddrLabel_->setProperty("mono", true);
    natMappedAddrLabel_->setProperty("role", "muted");

    resRow->addWidget(natTypeBadge_);
    resRow->addWidget(natMappedAddrLabel_, 1);
    natLayout->addLayout(resRow);

    natDetailLabel_ = new QLabel(QStringLiteral("点击上方按钮向 STUN 服务器发送 Binding Request，自动识别 NAT 映射行为。"), natResultCard_);
    natDetailLabel_->setProperty("role", "caption");
    natDetailLabel_->setWordWrap(true);

    natRecommendLabel_ = new QLabel(QStringLiteral("穿透策略建议: 建议开启 ICE + rport；若检测到对称型 NAT，请勾选 TURN 中继。"), natResultCard_);
    natRecommendLabel_->setWordWrap(true);
    natRecommendLabel_->setStyleSheet(QStringLiteral("color: #38BDF8; font-size: 12px;"));

    natLayout->addWidget(natDetailLabel_);
    natLayout->addWidget(natRecommendLabel_);
    layout->addWidget(natResultCard_);

    layout->addStretch(1);
    return page;
}

void SettingsDialog::loadConfig(const bupt::AccountConfig& cfg) {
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
    videoSourceCombo_->setCurrentIndex(cfg.useColorbarSource ? 1 : 0);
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

bupt::AccountConfig SettingsDialog::config() const {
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
    cfg.useColorbarSource = (videoSourceCombo_->currentIndex() == 1);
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

void SettingsDialog::selectTab(int index) {
    if (tabs_ && index >= 0 && index < tabs_->count()) {
        tabs_->setCurrentIndex(index);
    }
}

void SettingsDialog::triggerNatProbe() {
    natProbeBtn_->setEnabled(false);
    natProbeBtn_->setText(QStringLiteral("正在向 STUN 服务器探测..."));
    natTypeBadge_->setText(QStringLiteral("探测中..."));
    natTypeBadge_->setProperty("pill", "ringing");
    natTypeBadge_->style()->unpolish(natTypeBadge_);
    natTypeBadge_->style()->polish(natTypeBadge_);
    natDetailLabel_->setText(QStringLiteral("正在通过 %1 执行 STUN NAT 映射与过滤行为检测...")
                                 .arg(stunServerEdit_->text().trimmed().isEmpty()
                                          ? QStringLiteral("默认 STUN")
                                          : stunServerEdit_->text().trimmed()));

    emit natProbeRequested(config());
    if (engine_) {
        engine_->runNatDetection();
    }
}

void SettingsDialog::updateNatProbeResult(const bupt::NatProbeResult& result) {
    natProbeBtn_->setEnabled(true);
    natProbeBtn_->setText(QStringLiteral("一键探测 NAT 类型 (STUN)"));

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

    natMappedAddrLabel_->setText(QStringLiteral("公网映射地址: %1")
                                     .arg(result.mappedAddress.isEmpty() ? QStringLiteral("--")
                                                                         : result.mappedAddress));
    natDetailLabel_->setText(result.detail.isEmpty() ? QStringLiteral("STUN 探测完成。") : result.detail);
    natRecommendLabel_->setText(QStringLiteral("穿透策略建议: %1")
                                    .arg(result.recommendation.isEmpty()
                                             ? QStringLiteral("已就绪，可正常使用 ICE + STUN 建立 P2P 媒体流。")
                                             : result.recommendation));
}

void SettingsDialog::updateP2pFieldStates() {
    const bool p2p = p2pModeCheck_->isChecked();
    registrarHostEdit_->setEnabled(!p2p);
    registrarPortSpin_->setEnabled(!p2p);
    passwordEdit_->setEnabled(!p2p);
}

}  // namespace bupt
