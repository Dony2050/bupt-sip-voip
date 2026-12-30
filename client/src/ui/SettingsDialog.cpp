#include "SettingsDialog.h"

#include <QGridLayout>
#include <QHBoxLayout>
#include <QStyle>
#include <QSignalBlocker>
#include <QNetworkInterface>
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
    return cfg.useColorbarSource ? 0 : 3;
}

QString comboIndexToVideoMode(int idx) {
    if (idx == 0) {
        return QStringLiteral("studio");
    }
    if (idx == 2) {
        return QStringLiteral("colorbar");
    }
    return idx == 3 ? QStringLiteral("auto") : QStringLiteral("camera");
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

    // Changing an identity must not silently forward its saved credentials.
    const auto clearPassword = [this] { passwordEdit_->clear(); rememberCheck_->setChecked(false); };
    const auto serverEdited = [this, clearPassword] {
        // Only the public classroom preset can survive typing the server address.
        const QString user = usernameEdit_->text().trimmed();
        if (lanRole_ == LanRole::None || passwordEdit_->text() != AccountConfig::demoPassword(user))
            clearPassword();
        updateLanHint();
    };
    connect(registrarHostEdit_, &QLineEdit::textEdited, this, serverEdited);
    connect(registrarPortSpin_, &QSpinBox::valueChanged, this, serverEdited);
    connect(stunServerEdit_, &QLineEdit::textEdited, this, &SettingsPageWidget::resetNatProbe);
    connect(usernameEdit_, &QLineEdit::textEdited, this, [this, clearPassword] {
        clearPassword();
        if (usernameEdit_->text().trimmed() == "3004" && lanRole_ == LanRole::Host) {
            lanRole_ = LanRole::Join;
            updateLanHint();
        }
    });
    const auto clearTurn = [this] { turnPassEdit_->clear(); rememberCheck_->setChecked(false); };
    connect(turnServerEdit_, &QLineEdit::textEdited, this, clearTurn);
    connect(turnUserEdit_, &QLineEdit::textEdited, this, clearTurn);
    loadConfig(initialConfig);
}

QFrame* SettingsPageWidget::buildAccountCard() {
    auto* card = new QFrame(this);
    card->setProperty("card", true);
    auto* layout = new QVBoxLayout(card);
    layout->setContentsMargins(22, 20, 22, 20);
    layout->setSpacing(8);

    auto* title = new QLabel(QStringLiteral("SIP 账号与媒体配置"), card);
    title->setProperty("role", "cardTitle");
    layout->addWidget(title);

    // A LAN registrar and a computer joining it need distinct defaults.
    auto* presetRow = new QHBoxLayout();
    presetRow->setSpacing(8);

    const auto activeDemoPort = [this]() {
        const int p = registrarPortSpin_->value();
        const QString host = registrarHostEdit_->text().trimmed();
        return (p > 0 && host != QStringLiteral("10.105.240.15") && host != AccountConfig::vpsHost()) ? p : 5060;
    };
    const auto activeTurnPort = [this]() {
        const QString t = turnServerEdit_->text().trimmed();
        const int colon = t.lastIndexOf(':');
        if (colon > 0) {
            bool ok = false;
            const int p = t.mid(colon + 1).toInt(&ok);
            if (ok && p > 0 && p <= 65535) return p;
        }
        return 3478;
    };

    auto* localBtn = new QPushButton(QStringLiteral("本地双端"), card);
    localBtn->setProperty("btnRole", "chip");
    localBtn->setToolTip(QStringLiteral("单机双开回环 127.0.0.1"));
    connect(localBtn, &QPushButton::clicked, this, [this, activeDemoPort, activeTurnPort]() {
        const QString user = usernameEdit_->text().trimmed().isEmpty()
                                 ? QStringLiteral("3001")
                                 : usernameEdit_->text().trimmed();
        const QString pass = AccountConfig::demoPassword(user);
        auto preset = AccountConfig::localServerPreset(user, pass, 0, activeDemoPort(), activeTurnPort());
        preset.localAddress = QStringLiteral("127.0.0.1");
        loadServerPreset(preset);
    });

    auto* lanBtn = new QPushButton(QStringLiteral("主机 3001"), card);
    lanBtn->setProperty("btnRole", "chip");
    lanBtn->setObjectName("lanHost");
    lanBtn->setToolTip(QStringLiteral("局域网 · 这台电脑已启动 SIP 服务，使用本机局域网 IP"));
    connect(lanBtn, &QPushButton::clicked, this, [this] { prepareLan(true); });
    auto* joinBtn = new QPushButton(QStringLiteral("加入 3004"), card);
    joinBtn->setProperty("btnRole", "chip");
    joinBtn->setObjectName("lanJoin");
    joinBtn->setToolTip(QStringLiteral("局域网 · 加入另一台电脑，填写对方提供的服务器地址"));
    connect(joinBtn, &QPushButton::clicked, this, [this] { prepareLan(false); });

    auto* p2pBtn = new QPushButton(QStringLiteral("P2P 直连"), card);
    p2pBtn->setProperty("btnRole", "chip");
    p2pBtn->setToolTip(QStringLiteral("无服务器直连，按分机自动错开 3001(5062)–3006(5072) 端口"));
    connect(p2pBtn, &QPushButton::clicked, this, [this]() {
        const QString user = usernameEdit_->text().trimmed().isEmpty()
                                 ? QStringLiteral("3001")
                                 : usernameEdit_->text().trimmed();
        if (p2pModeCheck_->isChecked()) {
            focusLocalAddress();
            return;
        }
        auto preset = AccountConfig::p2pDirectPreset(user, AccountConfig::defaultP2pPort(user));
        loadServerPreset(preset);
    });

    auto* buptBtn = new QPushButton(QStringLiteral("北邮校内"), card);
    buptBtn->setProperty("btnRole", "chip");
    buptBtn->setToolTip(QStringLiteral("北邮校内呼叫中心 10.105.240.15:5060（默认占位分机 3005）"));
    connect(buptBtn, &QPushButton::clicked, this, [this]() {
        const QString cur = usernameEdit_->text().trimmed();
        const bool isLocalDemoExt = cur.isEmpty() || cur == QStringLiteral("3001") ||
                                    cur == QStringLiteral("3002") || cur == QStringLiteral("3003") ||
                                    cur == QStringLiteral("3004") || cur == QStringLiteral("3006");
        auto preset = AccountConfig::buptCampusPreset(isLocalDemoExt ? QStringLiteral("3005") : cur);
        loadServerPreset(preset);
    });

    presetRow->addWidget(localBtn);
    presetRow->addWidget(lanBtn);
    presetRow->addWidget(joinBtn);
    presetRow->addWidget(p2pBtn);
    presetRow->addWidget(buptBtn);
    presetRow->addStretch(1);
    layout->addLayout(presetRow);
    lanHint_ = new QLabel(card);
    lanHint_->setWordWrap(true);
    lanHint_->setProperty("role", "muted");
    layout->addWidget(lanHint_);

    layout->addWidget(makeDivider(card));

    // Account Form Grid
    auto* form = new QGridLayout();
    form->setHorizontalSpacing(14);
    form->setVerticalSpacing(9);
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
    auto* showPassBtn = showPassBtn_ = new QPushButton(QStringLiteral("显示"), card);
    showPassBtn->setCheckable(true);
    showPassBtn->setProperty("btnRole", "ghost");
    showPassBtn->setFixedSize(58, 34);
    connect(showPassBtn, &QPushButton::toggled, this, [this, showPassBtn](bool checked) {
        passwordEdit_->setEchoMode(checked ? QLineEdit::Normal : QLineEdit::Password);
        showPassBtn->setText(checked ? QStringLiteral("隐藏") : QStringLiteral("显示"));
    });
    passRow->addWidget(passwordEdit_, 1);
    passRow->addWidget(showPassBtn);
    rememberCheck_ = new QCheckBox(QStringLiteral("记住密码"), card);
    rememberCheck_->setToolTip(QStringLiteral("勾选后将 SIP 和 TURN 密码以明文保存在本机配置中。公共演示密码除外。"));
    passRow->addWidget(rememberCheck_);

    auto* serverRow = new QHBoxLayout();
    serverRow->setSpacing(8);
    registrarHostEdit_ = new QLineEdit(card);
    registrarHostEdit_->setObjectName("registrarHost");
    registrarHostEdit_->setProperty("mono", true);
    registrarHostEdit_->setPlaceholderText(QStringLiteral("127.0.0.1 或 10.105.240.15"));
    registrarPortSpin_ = new QSpinBox(card);
    registrarPortSpin_->setObjectName("registrarPort");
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
    localPortSpin_->setFixedWidth(98);

    transportCombo_ = new QComboBox(card);
    transportCombo_->addItems({QStringLiteral("UDP"), QStringLiteral("TCP")});
    localAddressCombo_ = new QComboBox(card);
    localAddressCombo_->setEditable(true);
    localAddressCombo_->setInsertPolicy(QComboBox::NoInsert);
    refreshLocalAddresses();
    localAddressCombo_->lineEdit()->setPlaceholderText(QStringLiteral("自动选网卡"));
    localAddressCombo_->setToolTip(QStringLiteral("留空自动选本机 IPv4。单机直连选 127.0.0.1，跨机选择双方可达网卡"));
    transportRow->addWidget(localAddressCombo_, 3);
    transportRow->addWidget(localPortSpin_);
    transportRow->addWidget(transportCombo_, 2);

    p2pModeCheck_ = new QCheckBox(QStringLiteral("P2P 直连（免注册，拨对方的完整 SIP 地址）"), card);
    connect(transportCombo_, &QComboBox::currentIndexChanged, this, &SettingsPageWidget::updateP2pFieldStates);
    connect(p2pModeCheck_, &QCheckBox::toggled, this, &SettingsPageWidget::updateP2pFieldStates);
    connect(p2pModeCheck_, &QCheckBox::clicked, this, &SettingsPageWidget::presetEdited);

    addLbl(0, QStringLiteral("显示名称"));
    form->addWidget(displayNameEdit_, 0, 1);
    addLbl(1, QStringLiteral("SIP 用户名"));
    form->addWidget(usernameEdit_, 1, 1);
    addLbl(2, QStringLiteral("鉴权密码"));
    form->addLayout(passRow, 2, 1);
    addLbl(3, QStringLiteral("服务器 / 端口"));
    form->addLayout(serverRow, 3, 1);
    addLbl(4, QStringLiteral("本机 IP / 端口"));
    form->addLayout(transportRow, 4, 1);
    form->addWidget(p2pModeCheck_, 5, 1);
    layout->addLayout(form);

    layout->addWidget(makeDivider(card));

    // Media section
    auto* mediaTitle = new QLabel(QStringLiteral("音视频与编码"), card);
    mediaTitle->setProperty("role", "sectionTitle");
    layout->addWidget(mediaTitle);

    auto* mediaForm = new QGridLayout();
    mediaForm->setHorizontalSpacing(14);
    mediaForm->setVerticalSpacing(7);
    mediaForm->setColumnStretch(1, 1);

    enableVideoCheck_ = new QCheckBox(QStringLiteral("启用视频通话（H.264 / VP8）"), card);
    videoSourceCombo_ = new QComboBox(card);
    videoSourceCombo_->addItems({
        QStringLiteral("BUPT Studio Cam（内置测试画面）"),
        QStringLiteral("真实摄像头（不可用时使用测试画面）"),
        QStringLiteral("标准彩条信号（Colorbar）"),
        QStringLiteral("自动选择（优先真实摄像头）"),
    });
    nullAudioCheck_ = new QCheckBox(QStringLiteral("空声卡（关闭麦克风和本机播放）"), card);

    auto* srcLbl = new QLabel(QStringLiteral("视频源"), card);
    srcLbl->setProperty("role", "muted");
    srcLbl->setAlignment(Qt::AlignRight | Qt::AlignVCenter);

    mediaForm->addWidget(enableVideoCheck_, 0, 1);
    mediaForm->addWidget(srcLbl, 1, 0);
    mediaForm->addWidget(videoSourceCombo_, 1, 1);
    auto* codecLabel = new QLabel(QStringLiteral("首选编码"), card);
    codecLabel->setProperty("role", "muted");
    codecLabel->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
    audioCodecCombo_ = new QComboBox(card);
    audioCodecCombo_->addItem(QStringLiteral("音频自动"), QStringLiteral("auto"));
    audioCodecCombo_->addItem(QStringLiteral("Opus"), QStringLiteral("opus"));
    audioCodecCombo_->addItem(QStringLiteral("G.711 μ-law"), QStringLiteral("pcmu"));
    audioCodecCombo_->addItem(QStringLiteral("G.711 A-law"), QStringLiteral("pcma"));
    videoCodecCombo_ = new QComboBox(card);
    videoCodecCombo_->addItem(QStringLiteral("H.264"), QStringLiteral("h264"));
    videoCodecCombo_->addItem(QStringLiteral("VP8"), QStringLiteral("vp8"));
    auto* codecs = new QHBoxLayout();
    codecs->setSpacing(8);
    for (auto* box : {audioCodecCombo_, videoCodecCombo_}) {
        box->setToolTip(QStringLiteral("调整优先级，保留其他可用编码。最终协商结果见诊断页。"));
        codecs->addWidget(box, 1);
    }
    connect(enableVideoCheck_, &QCheckBox::toggled, videoCodecCombo_, &QWidget::setEnabled);
    connect(enableVideoCheck_, &QCheckBox::toggled, videoSourceCombo_, &QWidget::setEnabled);
    mediaForm->addWidget(codecLabel, 2, 0);
    mediaForm->addLayout(codecs, 2, 1);
    mediaForm->addWidget(nullAudioCheck_, 3, 1);
    layout->addLayout(mediaForm);
    auto* mediaHint = new QLabel(QStringLiteral("优先使用所选编码。通话时，请在诊断页查看实际编码和媒体路径。"), card);
    mediaHint->setWordWrap(true);
    mediaHint->setProperty("role", "muted");
    layout->addWidget(mediaHint);

    layout->addStretch(1);

    // Save & Apply Footer
    auto* footRow = new QHBoxLayout();
    savedToastLabel_ = new QLabel(QStringLiteral("配置已保存并应用"), card);
    savedToastLabel_->setProperty("pill", "online");
    savedToastLabel_->setWordWrap(true);
    savedToastLabel_->setVisible(false);

    applyBtn_ = new QPushButton(QStringLiteral("保存并应用"), card);
    applyBtn_->setObjectName("applySettings");
    applyBtn_->setProperty("btnRole", "primary");
    applyBtn_->setFixedHeight(38);
    applyBtn_->setMinimumWidth(132);
    connect(applyBtn_, &QPushButton::clicked, this, [this]() {
        const auto draft = config();
        if (!draft.p2pMode && lanRole_ != LanRole::None) {
            const QString host = draft.registrarHost;
            if (isLoopbackHost(host) || host == "0.0.0.0" ||
                (lanRole_ == LanRole::Join && SipEngine::isOwnIpv4(host))) {
                showApplyResult(false, lanRole_ == LanRole::Join ? QStringLiteral("请填主机的局域网 IP")
                                                                : QStringLiteral("请填本机局域网 IP"));
                registrarHostEdit_->setFocus();
                registrarHostEdit_->selectAll();
                return;
            }
        }
        emit configApplied(draft);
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
    layout->setSpacing(11);

    auto* title = new QLabel(QStringLiteral("内网穿透 (ICE / STUN / TURN) 与映射探测"), card);
    title->setProperty("role", "cardTitle");
    layout->addWidget(title);

    auto* form = new QGridLayout();
    form->setHorizontalSpacing(14);
    form->setVerticalSpacing(9);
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

    enableTurnCheck_ = new QCheckBox(QStringLiteral("启用 TURN"), card);
    relayOnlyCheck_ = new QCheckBox(QStringLiteral("仅用中继（实验）"), card);
    relayOnlyCheck_->setToolTip(QStringLiteral("移除本地与反射候选。中继不可用时呼叫可能失败。"));
    connect(enableTurnCheck_, &QCheckBox::toggled, this, [this](bool on) {
        if (on) enableIceCheck_->setChecked(true);
        if (!on) relayOnlyCheck_->setChecked(false);
        relayOnlyCheck_->setEnabled(on);
    });
    connect(enableIceCheck_, &QCheckBox::toggled, this, [this](bool on) {
        if (!on) enableTurnCheck_->setChecked(false);
    });

    turnServerEdit_ = new QLineEdit(card);
    turnServerEdit_->setProperty("mono", true);
    turnServerEdit_->setPlaceholderText(QStringLiteral("127.0.0.1:3478"));

    auto* turnCredRow = new QHBoxLayout();
    turnCredRow->setSpacing(8);
    turnUserEdit_ = new QLineEdit(card);
    turnUserEdit_->setProperty("mono", true);
    turnUserEdit_->setPlaceholderText(QStringLiteral("TURN 账号"));
    turnPassEdit_ = new QLineEdit(card);
    turnPassEdit_->setEchoMode(QLineEdit::Password);
    turnPassEdit_->setProperty("mono", true);
    turnPassEdit_->setPlaceholderText(QStringLiteral("TURN 密码"));
    turnCredRow->addWidget(turnUserEdit_, 1);
    turnCredRow->addWidget(turnPassEdit_, 1);

    enableRportCheck_ = new QCheckBox(QStringLiteral("启用 Via rport 对称响应路由 (RFC 3581)"), card);
    contactRewriteCheck_ = new QCheckBox(QStringLiteral("根据注册响应更新 Contact 地址"), card);

    keepAliveSpin_ = new QSpinBox(card);
    keepAliveSpin_->setRange(0, 120);
    keepAliveSpin_->setSuffix(QStringLiteral(" 秒"));
    keepAliveSpin_->setValue(15);
    keepAliveSpin_->setFixedWidth(110);

    form->addWidget(enableIceCheck_, 0, 1);
    addLbl(1, QStringLiteral("STUN 服务器"));
    form->addWidget(stunServerEdit_, 1, 1);
    auto* relayOptions = new QHBoxLayout;
    relayOptions->setSpacing(18);
    const auto showTransport = [this]() {
        const bool tcp = transportCombo_->currentIndex() == 1 && relayOnlyCheck_->isChecked();
        enableTurnCheck_->setText(tcp ? QStringLiteral("启用 TURN（TCP）") : QStringLiteral("启用 TURN（UDP）"));
    };
    connect(transportCombo_, &QComboBox::currentIndexChanged, this, showTransport);
    connect(relayOnlyCheck_, &QCheckBox::toggled, this, showTransport);
    showTransport();
    relayOptions->addWidget(enableTurnCheck_);
    relayOptions->addWidget(relayOnlyCheck_);
    relayOptions->addStretch(1);
    form->addLayout(relayOptions, 2, 1);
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
    auto* natTitle = new QLabel(QStringLiteral("STUN 地址映射"), natResultCard_);
    natTitle->setProperty("role", "sectionTitle");

    natProbeBtn_ = new QPushButton(QStringLiteral("探测映射"), natResultCard_);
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

void SettingsPageWidget::loadServerPreset(AccountConfig preset) {
    preset.copyMediaFrom(config());
    preset.profileName = baseConfig_.profileName;
    loadConfig(preset);
    emit presetEdited();
}

void SettingsPageWidget::prepareLan(bool host, const QString& previousServer, int previousPort) {
    const auto draft = config();
    const bool existing = (activeSceneKey(draft) == "lan" || draft.isCampusLan()) && draft.registrarHost != "0.0.0.0" &&
                          SipEngine::isOwnIpv4(draft.registrarHost) == host;
    QString server = existing ? draft.registrarHost : host ? SipEngine::detectLanIpv4() : previousServer;
    if (isLoopbackHost(server) || (!host && SipEngine::isOwnIpv4(server))) server.clear();
    const QString user = host ? QStringLiteral("3001") : QStringLiteral("3004");
    auto preset = AccountConfig::lanServerPreset(server, user, AccountConfig::demoPassword(user),
                                                  existing ? draft.registrarPort : previousPort);
    // A blank join form must not inherit the loopback fallback or the local pair's private port.
    preset.registrarHost = server;
    if (server.isEmpty()) preset.turnServer.clear();
    loadServerPreset(preset);
    lanRole_ = host ? LanRole::Host : LanRole::Join;
    updateLanHint();
    registrarHostEdit_->setFocus();
    registrarHostEdit_->selectAll();
    emit presetEdited();
}

void SettingsPageWidget::updateLanHint() {
    const bool joining = lanRole_ == LanRole::Join;
    registrarHostEdit_->setPlaceholderText(joining ? QStringLiteral("填主机提供的服务器 IP")
                                                  : QStringLiteral("SIP 服务器 IPv4 或域名"));
    lanHint_->setVisible(hasLanDraft());
    if (lanRole_ == LanRole::None) return;
    const auto server = registrarHostEdit_->text().trimmed();
    if (joining && !server.isEmpty() && (SipEngine::isOwnIpv4(server) || isLoopbackHost(server))) {
        lanHint_->setText(QStringLiteral("这是本机地址。请填运行 SIP 服务的那台电脑的 IP。"));
    } else {
        lanHint_->setText(joining ? QStringLiteral("局域网 · 服务器填主机 IP，本机 IP 留空。开服务的电脑选「主机 3001」。")
                                  : QStringLiteral("局域网 · 先在本机启动 SIP 服务。把服务器地址和端口发给另一台电脑。"));
    }
}

void SettingsPageWidget::resetNatProbe() {
    natProbeBtn_->setEnabled(true);
    natProbeBtn_->setText(QStringLiteral("探测映射"));
    natTypeBadge_->setText(QStringLiteral("未探测"));
    natTypeBadge_->setProperty("pill", "offline");
    natMappedAddrLabel_->setText(QStringLiteral("映射地址  —"));
    natDetailLabel_->setText(QStringLiteral("向编辑框中的 STUN 服务器发送 Binding 请求，无需先保存。"));
    natRecommendLabel_->setText(QStringLiteral("仅反映本次 UDP 映射。实际媒体路径请在通话诊断页查看。"));
    natTypeBadge_->style()->unpolish(natTypeBadge_);
    natTypeBadge_->style()->polish(natTypeBadge_);
}

void SettingsPageWidget::loadConfig(const bupt::AccountConfig& cfg) {
    const QSignalBlocker loadingPort(registrarPortSpin_);
    lanRole_ = LanRole::None;
    if (activeSceneKey(cfg) == "lan" || cfg.isCampusLan()) {
        if (cfg.username == "3004") lanRole_ = LanRole::Join;
        else if (cfg.username == "3001" && SipEngine::isOwnIpv4(cfg.registrarHost)) lanRole_ = LanRole::Host;
    }
    baseConfig_ = cfg;
    displayNameEdit_->setText(cfg.displayName);
    usernameEdit_->setText(cfg.username);
    showPassBtn_->setChecked(false);
    passwordEdit_->setText(cfg.password);
    rememberCheck_->setChecked(cfg.rememberPasswords);
    localAddressCombo_->setCurrentText(cfg.localAddress);
    resetNatProbe();
    registrarHostEdit_->setText(cfg.registrarHost);
    registrarPortSpin_->setValue(cfg.registrarPort > 0 ? cfg.registrarPort : 5060);
    localPortSpin_->setValue(cfg.localUdpPort);
    transportCombo_->setCurrentIndex(cfg.useTcp ? 1 : 0);
    p2pModeCheck_->setChecked(cfg.p2pMode);
    enableVideoCheck_->setChecked(cfg.enableVideo);
    videoSourceCombo_->setEnabled(cfg.enableVideo);
    videoCodecCombo_->setEnabled(cfg.enableVideo);
    audioCodecCombo_->setCurrentIndex(qMax(0, audioCodecCombo_->findData(cfg.audioCodec)));
    videoCodecCombo_->setCurrentIndex(qMax(0, videoCodecCombo_->findData(cfg.videoCodec)));
    videoSourceCombo_->setCurrentIndex(videoModeToComboIndex(cfg));
    nullAudioCheck_->setChecked(cfg.useNullAudio);

    enableIceCheck_->setChecked(cfg.enableIce);
    stunServerEdit_->setText(cfg.stunServer);
    enableTurnCheck_->setChecked(cfg.enableTurn);
    relayOnlyCheck_->setChecked(cfg.forceRelay);
    relayOnlyCheck_->setEnabled(cfg.enableTurn);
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
    cfg.rememberPasswords = rememberCheck_->isChecked();
    cfg.password = p2pModeCheck_->isChecked() ? QString() : passwordEdit_->text();
    cfg.localAddress = localAddressCombo_->currentText().trimmed();
    cfg.registrarHost = registrarHostEdit_->text().trimmed();
    cfg.registrarPort = registrarPortSpin_->value();
    cfg.localUdpPort = localPortSpin_->value();
    cfg.useTcp = (transportCombo_->currentIndex() == 1);
    cfg.p2pMode = p2pModeCheck_->isChecked();
    cfg.enableVideo = enableVideoCheck_->isChecked();
    cfg.audioCodec = audioCodecCombo_->currentData().toString();
    cfg.videoCodec = videoCodecCombo_->currentData().toString();
    cfg.videoSourceMode = comboIndexToVideoMode(videoSourceCombo_->currentIndex());
    cfg.useColorbarSource = (videoSourceCombo_->currentIndex() == 0 || videoSourceCombo_->currentIndex() == 2);
    cfg.useNullAudio = nullAudioCheck_->isChecked();
    if (!cfg.useNullAudio) cfg.audioFile.clear();

    cfg.enableIce = enableIceCheck_->isChecked();
    cfg.stunServer = stunServerEdit_->text().trimmed();
    cfg.enableTurn = enableTurnCheck_->isChecked();
    cfg.forceRelay = cfg.enableTurn && relayOnlyCheck_->isChecked();
    cfg.turnServer = turnServerEdit_->text().trimmed();
    if (lanRole_ != LanRole::None && !cfg.enableTurn && !cfg.registrarHost.isEmpty() &&
        cfg.turnServer.isEmpty()) cfg.turnServer = cfg.registrarHost + QStringLiteral(":3478");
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
                                          ? QStringLiteral("未填写地址")
                                          : stunServerEdit_->text().trimmed()));

    emit natProbeRequested(config());
    if (engine_) {
        engine_->runNatDetection(stunServerEdit_->text());
    }
}

void SettingsPageWidget::updateNatProbeResult(const bupt::NatProbeResult& result) {
    // Editing the server or switching a preset invalidates this observation.
    if (natProbeBtn_->isEnabled()) return;
    natProbeBtn_->setEnabled(true);
    natProbeBtn_->setText(QStringLiteral("探测映射"));

    natTypeBadge_->setText(result.natType.isEmpty()
                               ? (result.success ? QStringLiteral("Binding 成功") : QStringLiteral("探测失败"))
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
                                             ? QStringLiteral("请在通话中检查实际选定的候选对。")
                                             : result.recommendation));
}

void SettingsPageWidget::showApplyResult(bool success, const QString& text) {
    savedToastLabel_->setText(text);
    savedToastLabel_->setProperty("pill", success ? "online" : "danger");
    savedToastLabel_->style()->unpolish(savedToastLabel_);
    savedToastLabel_->style()->polish(savedToastLabel_);
    savedToastLabel_->show();
    toastTimer_->start();
}

void SettingsPageWidget::refreshLocalAddresses() {
    // A network may have appeared since the settings page was constructed.
    const QString current = localAddressCombo_->currentText();
    localAddressCombo_->clear();
    localAddressCombo_->addItem(QString());
    for (const auto& ip : QNetworkInterface::allAddresses()) {
        if (ip.protocol() == QAbstractSocket::IPv4Protocol) localAddressCombo_->addItem(ip.toString());
    }
    localAddressCombo_->setCurrentText(current);
}

void SettingsPageWidget::focusLocalAddress() {
    refreshLocalAddresses();
    localAddressCombo_->setFocus();
    localAddressCombo_->showPopup();
}

void SettingsPageWidget::updateP2pFieldStates() {
    updateLanHint();
    const bool p2p = p2pModeCheck_->isChecked();
    registrarHostEdit_->setEnabled(!p2p);
    registrarPortSpin_->setEnabled(!p2p);
    passwordEdit_->setEnabled(!p2p);
    showPassBtn_->setEnabled(!p2p);
    if (contactRewriteCheck_) contactRewriteCheck_->setEnabled(!p2p);
    if (keepAliveSpin_) keepAliveSpin_->setEnabled(!p2p && transportCombo_->currentIndex() == 0);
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
