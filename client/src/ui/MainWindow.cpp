#include "MainWindow.h"

#include <QApplication>
#include <QCloseEvent>
#include <QScrollArea>
#include <QScreen>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QFontDatabase>
#include <QFormLayout>
#include <QGridLayout>
#include <iterator>
#include <QHBoxLayout>
#include <QHostAddress>
#include <QJsonDocument>
#include <QJsonArray>
#include <QPainter>
#include <QPainterPath>
#include <QPixmap>
#include <QPointer>
#include <QProcess>
#include <QTcpSocket>
#include <QScrollBar>
#include <QSplitter>
#include <QStyle>
#include <QTimer>
#include <QSignalBlocker>
#include <QUuid>
#include <QClipboard>
#include <QMessageBox>
#include <QVBoxLayout>
#include <algorithm>

namespace bupt {

// ============================================================================
// Crisp Vector Navigation Rail Button (76px left sidebar)
// ============================================================================
class NavRailButton : public QAbstractButton {
public:
    enum IconKind { Call, Dial, Message, Diagnostics, Settings, ThemeMoon, ThemeSun };

    NavRailButton(IconKind kind, const QString& label, QWidget* parent = nullptr)
        : QAbstractButton(parent), kind_(kind), label_(label) {
        setCheckable(kind != ThemeMoon && kind != ThemeSun);
        setCursor(Qt::PointingHandCursor);
        setFixedSize(60, 56);
    }

    void setIconKind(IconKind k, const QString& label) {
        kind_ = k;
        label_ = label;
        update();
    }

    void setHasBadge(bool hasBadge) {
        if (hasBadge_ != hasBadge) {
            hasBadge_ = hasBadge;
            update();
        }
    }

protected:
    void paintEvent(QPaintEvent* /*event*/) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing, true);
        p.setRenderHint(QPainter::TextAntialiasing, true);

        const QRectF r = QRectF(rect()).adjusted(2, 2, -2, -2);
        const bool active = isChecked();
        const bool hovered = underMouse();

        if (active) {
            p.setPen(Qt::NoPen);
            p.setBrush(QColor(37, 99, 235));
            p.drawRoundedRect(r, 10.0, 10.0);
        } else if (hovered) {
            p.setPen(Qt::NoPen);
            p.setBrush(QColor(255, 255, 255, 22));
            p.drawRoundedRect(r, 10.0, 10.0);
        }

        const QColor fg = active ? QColor(255, 255, 255)
                                 : (hovered ? QColor(241, 245, 249) : QColor(148, 163, 184));
        const QPointF ic(r.center().x(), r.top() + 18.0);
        drawGlyph(p, ic, fg);

        if (hasBadge_ && !active) {
            p.setPen(Qt::NoPen);
            p.setBrush(QColor(59, 130, 246));
            p.drawEllipse(QPointF(ic.x() + 10.0, ic.y() - 7.0), 3.6, 3.6);
        }

        QFont f = font();
        f.setPointSize(11);
        f.setWeight(active ? QFont::DemiBold : QFont::Medium);
        p.setFont(f);
        p.setPen(fg);
        p.drawText(QRectF(r.left(), r.bottom() - 20.0, r.width(), 17.0), Qt::AlignCenter, label_);
    }

private:
    void drawGlyph(QPainter& p, const QPointF& c, const QColor& col) const {
        p.setPen(QPen(col, 1.75, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
        p.setBrush(Qt::NoBrush);
        switch (kind_) {
            case Call: {
                p.drawRoundedRect(QRectF(c.x() - 10, c.y() - 6, 13, 12), 2.5, 2.5);
                QPolygonF lens;
                lens << QPointF(c.x() + 4, c.y() - 2.5)
                     << QPointF(c.x() + 10, c.y() - 5.5)
                     << QPointF(c.x() + 10, c.y() + 5.5)
                     << QPointF(c.x() + 4, c.y() + 2.5);
                p.drawPolygon(lens);
                break;
            }
            case Dial: {
                p.setBrush(col);
                p.setPen(Qt::NoPen);
                for (int r = -1; r <= 1; ++r) {
                    for (int k = -1; k <= 1; ++k) {
                        p.drawEllipse(QPointF(c.x() + k * 6.0, c.y() + r * 5.2), 1.8, 1.8);
                    }
                }
                break;
            }
            case Message: {
                p.drawRoundedRect(QRectF(c.x() - 9.5, c.y() - 7, 19, 12.5), 3.5, 3.5);
                p.drawLine(QPointF(c.x() - 4, c.y() + 5.5), QPointF(c.x() - 7, c.y() + 9));
                p.drawLine(QPointF(c.x() - 7, c.y() + 9), QPointF(c.x() + 0.5, c.y() + 5.5));
                break;
            }
            case Diagnostics: {
                QPainterPath wave;
                wave.moveTo(c.x() - 10, c.y() + 1);
                wave.lineTo(c.x() - 5.5, c.y() + 1);
                wave.lineTo(c.x() - 2.5, c.y() - 6.5);
                wave.lineTo(c.x() + 2.0, c.y() + 6.5);
                wave.lineTo(c.x() + 5.5, c.y() - 1.5);
                wave.lineTo(c.x() + 10, c.y() - 1.5);
                p.drawPath(wave);
                break;
            }
            case Settings: {
                // Clean 3 horizontal sliders glyph
                for (int i = -1; i <= 1; ++i) {
                    const qreal y = c.y() + i * 5.5;
                    p.drawLine(QPointF(c.x() - 9, y), QPointF(c.x() + 9, y));
                    const qreal kx = c.x() + (i == 0 ? 3.5 : (i < 0 ? -3.5 : -1.0));
                    p.setBrush(col);
                    p.drawEllipse(QPointF(kx, y), 2.3, 2.3);
                    p.setBrush(Qt::NoBrush);
                }
                break;
            }
            case ThemeMoon: {
                QPainterPath moon;
                moon.addEllipse(QRectF(c.x() - 7, c.y() - 7, 14, 14));
                QPainterPath cut;
                cut.addEllipse(QRectF(c.x() - 2, c.y() - 9, 13, 13));
                p.setBrush(col);
                p.setPen(Qt::NoPen);
                p.drawPath(moon.subtracted(cut));
                break;
            }
            case ThemeSun: {
                p.drawEllipse(c, 4.0, 4.0);
                for (int a = 0; a < 8; ++a) {
                    const qreal rad = a * 3.14159265 / 4.0;
                    p.drawLine(QPointF(c.x() + 6.5 * qCos(rad), c.y() + 6.5 * qSin(rad)),
                               QPointF(c.x() + 9.2 * qCos(rad), c.y() + 9.2 * qSin(rad)));
                }
                break;
            }
        }
    }

    IconKind kind_;
    QString label_;
    bool hasBadge_ = false;
};

// Crisp BUPT emblem in top of Nav Rail
class BuptRailLogo : public QWidget {
public:
    explicit BuptRailLogo(QWidget* parent = nullptr) : QWidget(parent) {
        setFixedSize(40, 40);
        setToolTip(QStringLiteral("BUPT-SipPhone · 北京邮电大学音视频 SIP 通信终端"));
    }

protected:
    void paintEvent(QPaintEvent* /*event*/) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing, true);
        const QRectF r = QRectF(rect()).adjusted(1, 1, -1, -1);

        QLinearGradient grad(r.topLeft(), r.bottomRight());
        grad.setColorAt(0.0, QColor(37, 99, 235));
        grad.setColorAt(1.0, QColor(27, 75, 156));
        p.setPen(Qt::NoPen);
        p.setBrush(grad);
        p.drawRoundedRect(r, 10.0, 10.0);

        p.setPen(QPen(Qt::white, 2.0, Qt::SolidLine, Qt::RoundCap));
        p.setBrush(Qt::NoBrush);
        p.drawArc(QRectF(11, 11, 18, 18), 35 * 16, 110 * 16);
        p.drawArc(QRectF(7, 7, 26, 26), 38 * 16, 104 * 16);
        p.setPen(Qt::NoPen);
        p.setBrush(Qt::white);
        p.drawEllipse(QPointF(20, 25), 3.0, 3.0);
    }
};

// Soft circular initial avatar widget for contacts & conversations
class AvatarCircle : public QWidget {
public:
    AvatarCircle(const QString& initials, const QColor& bg, const QColor& fg, QWidget* parent = nullptr)
        : QWidget(parent), initials_(initials), bg_(bg), fg_(fg) {
        setFixedSize(36, 36);
    }

protected:
    void paintEvent(QPaintEvent* /*event*/) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing, true);
        p.setPen(Qt::NoPen);
        p.setBrush(bg_);
        p.drawEllipse(QRectF(rect()).adjusted(1, 1, -1, -1));

        QFont f = font();
        f.setPointSize(11);
        f.setBold(true);
        p.setFont(f);
        p.setPen(fg_);
        p.drawText(rect(), Qt::AlignCenter, initials_);
    }

private:
    QString initials_;
    QColor bg_;
    QColor fg_;
};

// Compact rounded local preview canvas on Idle Call page
class MiniPreviewWidget : public QWidget {
public:
    explicit MiniPreviewWidget(QWidget* parent = nullptr) : QWidget(parent) {
        setFixedSize(204, 126);
    }

    void setFrame(const QImage& img) {
        frame_ = img;
        update();
    }

    void clearFrame() {
        frame_ = QImage();
        update();
    }

    void setPreviewEnabled(bool en) {
        enabled_ = en;
        if (!en) {
            frame_ = QImage();
        }
        update();
    }

protected:
    void paintEvent(QPaintEvent* /*event*/) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing, true);
        p.setRenderHint(QPainter::SmoothPixmapTransform, true);

        const QRectF r = QRectF(rect()).adjusted(0.5, 0.5, -0.5, -0.5);
        QPainterPath clip;
        clip.addRoundedRect(r, 9.0, 9.0);
        p.save();
        p.setClipPath(clip);
        p.fillRect(r, QColor(17, 27, 44));

        if (enabled_ && !frame_.isNull()) {
            QSizeF scaled = frame_.size();
            scaled.scale(r.size(), Qt::KeepAspectRatioByExpanding);
            const QRectF dst(r.center().x() - scaled.width() / 2.0,
                             r.center().y() - scaled.height() / 2.0,
                             scaled.width(),
                             scaled.height());
            p.drawImage(dst, frame_);
        } else {
            QFont f = font();
            f.setPointSize(11);
            p.setFont(f);
            p.setPen(QColor(148, 163, 184));
            p.drawText(r, Qt::AlignCenter, enabled_ ? QStringLiteral("本地预览准备中...") : QStringLiteral("预览已关闭"));
        }
        p.restore();

        p.setPen(QPen(QColor(203, 213, 225, 110), 1.0));
        p.setBrush(Qt::NoBrush);
        p.drawRoundedRect(r, 9.0, 9.0);
    }

private:
    QImage frame_;
    bool enabled_ = true;
};

// Segmented VU audio level meter for the floating volume drawer
class VuMeterBar : public QWidget {
public:
    explicit VuMeterBar(QWidget* parent = nullptr) : QWidget(parent) {
        setFixedHeight(8);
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
        constexpr int kSegs = 12;
        const qreal gap = 2.0;
        const qreal segW = (r.width() - gap * (kSegs - 1)) / kSegs;
        const int activeSegs = qRound(level_ * kSegs);

        for (int i = 0; i < kSegs; ++i) {
            const QRectF seg(r.left() + i * (segW + gap), r.top(), segW, r.height());
            QColor col;
            if (i < activeSegs) {
                col = (i < 8) ? QColor(5, 150, 105)
                              : (i < 10 ? QColor(217, 119, 6) : QColor(220, 38, 38));
            } else {
                col = dark_ ? QColor(36, 50, 71) : QColor(229, 231, 235);
            }
            p.setPen(Qt::NoPen);
            p.setBrush(col);
            p.drawRoundedRect(seg, 2.0, 2.0);
        }
    }

private:
    float level_ = 0.0f;
    bool dark_ = false;
};

namespace {
QString loadQssFile(bool dark) {
    const QString resPath =
        dark ? QStringLiteral(":/styles/bupt_theme.qss") : QStringLiteral(":/styles/bupt_light.qss");
    QFile resFile(resPath);
    if (resFile.open(QIODevice::ReadOnly | QIODevice::Text)) {
        return QString::fromUtf8(resFile.readAll());
    }
    const QString fileName =
        dark ? QStringLiteral("bupt_theme.qss") : QStringLiteral("bupt_light.qss");
    const QStringList candidates = {
        QCoreApplication::applicationDirPath() + QStringLiteral("/resources/styles/") + fileName,
        QCoreApplication::applicationDirPath() + QStringLiteral("/../resources/styles/") + fileName,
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
    if (lbl->property("pill").toString() == QString::fromLatin1(pillType)) return;
    lbl->setProperty("pill", QString::fromLatin1(pillType));
    lbl->style()->unpolish(lbl);
    lbl->style()->polish(lbl);
}

QString formatDurationSec(int secs) {
    return QStringLiteral("%1:%2")
        .arg(secs / 60, 2, 10, QLatin1Char('0'))
        .arg(secs % 60, 2, 10, QLatin1Char('0'));
}

QString makeInitials(const QString& text) {
    QString clean = text.trimmed();
    if (clean.startsWith(QStringLiteral("<"))) {
        clean.remove(0, 1);
    }
    if (clean.startsWith(QStringLiteral("sip:"), Qt::CaseInsensitive)) {
        clean = clean.mid(4);
    }
    const int at = clean.indexOf(QLatin1Char('@'));
    if (at > 0) {
        clean = clean.left(at);
    }
    if (clean.isEmpty()) {
        return QStringLiteral("SI");
    }
    if (clean.size() <= 2) {
        return clean.toUpper();
    }
    // If ends with digits like "分机 3002" -> "02"
    QString digits;
    for (QChar ch : clean) {
        if (ch.isDigit()) {
            digits.append(ch);
        }
    }
    if (digits.size() >= 2) {
        return digits.right(2);
    }
    return clean.left(2).toUpper();
}
}  // namespace

// ============================================================================
// MainWindow Implementation
// ============================================================================
MainWindow::MainWindow(const bupt::AccountConfig& initialConfig,
                       std::unique_ptr<bupt::CallStorage> storage,
                       bool autoAnswer,
                       int controlPort,
                       bool externalServer,
                       QWidget* parent)
    : QMainWindow(parent),
      config_(initialConfig),
      storage_(std::move(storage)),
      externalServer_(externalServer),
      autoAnswer_(autoAnswer),
      controlPort_(controlPort) {
    setWindowTitle(QStringLiteral("BUPT-SipPhone · 双机中继版 R3"));
    setMinimumSize(1080, 680);
    const auto available = screen()->availableGeometry().size() - QSize(12, 44);
    const QSize preferred(1220, 780);
    resize(QGuiApplication::platformName() == QStringLiteral("offscreen") ? preferred : preferred.boundedTo(available));

    engine_ = new SipEngine(this);
    localSession_ = new LocalDualSession(this);
    awaitingMode_ = !externalServer_ && activeSceneKey(config_) == "local" &&
                    config_.username == "3001" && config_.password == AccountConfig::demoPassword("3001");
    if (awaitingMode_) {
        // A previous private port may already belong to someone else. Wait for
        // the user's selection before registering or opening any devices.
        auto idle = AccountConfig::localServerPreset();
        idle.copyMediaFrom(config_);
        idle.profileName = config_.profileName;
        idle.localAddress = "127.0.0.1";
        config_ = idle;
    }
    rememberServerEndpoints(config_);

    buildUi();
    connect(localSession_, &LocalDualSession::ready, this, &MainWindow::startLocalPair);
    connect(localSession_, &LocalDualSession::failed, this, [this](const QString& message) {
        refreshLocalState();
        showNotice(message);
    });
    connectEngineSignals();
    applyTheme(false);  // Crisp Light Theme by default!
    selectPage(0);

    refreshContactsList();
    refreshHistoryList();
    ensureDefaultChatTarget();
    refreshConversationsList();
    refreshChatView();
    updatePresetComboFromConfig();
    refreshHeaderBadges();
    refreshSceneGuide(true);
    refreshVideoSourceLabels();
    updateCallControlStates();

    syncDialTargets();

    if (!awaitingMode_) QTimer::singleShot(40, this, [this]() {
        if (engineInitialized_ || localSession_->starting()) return;
        const bool ok = engine_->initialize(config_);
        engineInitialized_ = ok;
        refreshCaptureEndpoint();
        syncDialTargets();
        ensureDefaultChatTarget();
        refreshConversationsList();
        refreshChatView();
        updatePresetComboFromConfig();
        refreshHeaderBadges();
        refreshSceneGuide(true);
        if (ok && config_.enableVideo && config_.usesVirtualSource()) {
            engine_->togglePreview(true);
        }
        syncVideoControls();
        updateCallControlStates();
        if (ok && !config_.p2pMode && config_.password.isEmpty()) {
            selectPage(4);
            showNotice(QStringLiteral("请填写本次登录密码，再点击保存并应用"));
        }
    });

    if (controlPort_ > 0) {
        startControlServer(controlPort_);
    }
}

MainWindow::~MainWindow() {
    stopControlServer();
    if (engine_) {
        engine_->shutdown();
    }
}

void MainWindow::closeEvent(QCloseEvent* event) {
    stopControlServer();
    if (storage_ && engineInitialized_) {
        if (activeCallId_ >= 0) {
            appendFinishedCall(QStringLiteral("本机退出"));
            activeCallId_ = -1;
        }
        storage_->expirePendingMessages();
        saveStorage();
    }
    if (engine_) {
        engine_->shutdown();
    }
    localSession_->stop();
    QMainWindow::closeEvent(event);
}

void MainWindow::buildUi() {
    auto* central = new QWidget(this);
    setCentralWidget(central);

    auto* shell = new QHBoxLayout(central);
    shell->setContentsMargins(0, 0, 0, 0);
    shell->setSpacing(0);

    // Left Slim Navigation Rail (76px)
    shell->addWidget(buildNavRail());

    // Right Column: Top Slim Header (52px) + Spacious 5-Page Stack
    auto* rightCol = new QWidget(central);
    auto* rightLayout = new QVBoxLayout(rightCol);
    rightLayout->setContentsMargins(0, 0, 0, 0);
    rightLayout->setSpacing(0);

    rightLayout->addWidget(buildHeaderBar());

    auto* canvas = new QWidget(rightCol);
    canvas->setObjectName(QStringLiteral("WorkspaceCanvas"));
    auto* canvasLayout = new QVBoxLayout(canvas);
    canvasLayout->setContentsMargins(20, 18, 20, 18);
    canvasLayout->setSpacing(0);

    pageStack_ = new QStackedWidget(canvas);
    pageStack_->addWidget(buildCallPage());          // 0: 音视频通话
    pageStack_->addWidget(buildContactsDialPage());  // 1: 联系人与拨号
    pageStack_->addWidget(buildMessagesPage());      // 2: 即时消息
    pageStack_->addWidget(buildDiagnosticsPage());   // 3: 网络监控与信令诊断
    pageStack_->addWidget(buildSettingsPage());      // 4: 账号与内网穿透设置

    canvasLayout->addWidget(pageStack_, 1);
    rightLayout->addWidget(canvas, 1);

    shell->addWidget(rightCol, 1);
}

QWidget* MainWindow::buildNavRail() {
    auto* rail = new QFrame(this);
    rail->setObjectName(QStringLiteral("NavRail"));
    rail->setFixedWidth(76);

    auto* col = new QVBoxLayout(rail);
    col->setContentsMargins(8, 16, 8, 14);
    col->setSpacing(8);
    col->setAlignment(Qt::AlignHCenter);

    col->addWidget(new BuptRailLogo(rail), 0, Qt::AlignHCenter);
    col->addSpacing(14);

    auto* navGroup = new QButtonGroup(this);
    navGroup->setExclusive(true);

    const struct {
        NavRailButton::IconKind icon;
        const char* label;
    } specs[5] = {
        {NavRailButton::Call, "通话"},
        {NavRailButton::Dial, "拨号"},
        {NavRailButton::Message, "消息"},
        {NavRailButton::Diagnostics, "诊断"},
        {NavRailButton::Settings, "设置"},
    };

    for (int i = 0; i < 5; ++i) {
        auto* btn = new NavRailButton(specs[i].icon, QString::fromUtf8(specs[i].label), rail);
        navButtons_[i] = btn;
        navGroup->addButton(btn, i);
        col->addWidget(btn, 0, Qt::AlignHCenter);
    }

    connect(navGroup, &QButtonGroup::idClicked, this, &MainWindow::selectPage);

    col->addStretch(1);

    themeRailBtn_ = new NavRailButton(NavRailButton::ThemeMoon, QStringLiteral("深色"), rail);
    themeRailBtn_->setToolTip(QStringLiteral("切换浅色 / 深色主题"));
    connect(themeRailBtn_, &QAbstractButton::clicked, this, [this]() { applyTheme(!darkTheme_); });
    col->addWidget(themeRailBtn_, 0, Qt::AlignHCenter);

    auto* verLbl = new QLabel(QStringLiteral("v") + QCoreApplication::applicationVersion(), rail);
    verLbl->setAlignment(Qt::AlignCenter);
    verLbl->setStyleSheet(QStringLiteral("color: #64748B; font-size: 10px;"));
    col->addWidget(verLbl, 0, Qt::AlignHCenter);

    return rail;
}

QWidget* MainWindow::buildHeaderBar() {
    auto* bar = new QFrame(this);
    bar->setObjectName(QStringLiteral("TopHeaderBar"));
    bar->setFixedHeight(52);

    auto* row = new QHBoxLayout(bar);
    row->setContentsMargins(20, 0, 20, 0);
    row->setSpacing(12);

    // Left: Current page title + subtle subtitle
    auto* titleWrap = new QHBoxLayout();
    titleWrap->setSpacing(10);
    pageTitleLabel_ = new QLabel(QStringLiteral("音视频通话"), bar);
    pageTitleLabel_->setObjectName(QStringLiteral("PageTitleLabel"));
    pageSubtitleLabel_ = new QLabel(QStringLiteral("实时双向语音与 H.264 / VP8 视频通信"), bar);
    pageSubtitleLabel_->setObjectName(QStringLiteral("PageSubtitleLabel"));
    titleWrap->addWidget(pageTitleLabel_);
    titleWrap->addWidget(pageSubtitleLabel_);
    pageSubtitleLabel_->setSizePolicy(QSizePolicy::Preferred, QSizePolicy::Preferred);
    row->addLayout(titleWrap);
    captureIndicator_ = new QPushButton(bar);
    captureIndicator_->setProperty("btnRole", "danger");
    captureIndicator_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    captureIndicator_->setFixedHeight(32);
    captureIndicator_->hide();
    row->addWidget(captureIndicator_);
    connect(captureIndicator_, &QPushButton::clicked, this, [this] {
        selectPage(3);
        showCapture_->click();
    });

    row->addStretch(1);

    // Right: Strictly 3 clean items!
    // (1) Registration status dot + URI pill
    regStatusPill_ = new QLabel(QStringLiteral("● 初始化中"), bar);
    regStatusPill_->setProperty("mono", true);
    regStatusPill_->setFixedHeight(32);
    regStatusPill_->setTextInteractionFlags(Qt::TextSelectableByMouse);
    setPillStyle(regStatusPill_, "offline");

    // (2) Compact 4-mode scenario preset selector
    presetCombo_ = new QComboBox(bar);
    presetCombo_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    presetCombo_->setPlaceholderText(QStringLiteral("请选择通话模式"));
    presetCombo_->setFixedHeight(32);
    presetCombo_->setMinimumWidth(214);
    presetCombo_->addItem(QStringLiteral("本地双端 (127.0.0.1)"), QStringLiteral("local"));
    presetCombo_->addItem(QStringLiteral("校内局域网 (%1)").arg(AccountConfig::campusLanHost()), "campus_lan");
    presetCombo_->addItem(QStringLiteral("VPS 穿透 (%1)").arg(AccountConfig::vpsHost()), "vps");
    presetCombo_->addItem(QStringLiteral("自定义局域网…"), "lan");
    presetCombo_->addItem(QStringLiteral("P2P 直连"), QStringLiteral("p2p"));
    presetCombo_->addItem(QStringLiteral("课程服务器 10.105.240.15"), QStringLiteral("bupt"));
    connect(presetCombo_, QOverload<int>::of(&QComboBox::activated),
            this, &MainWindow::onHeaderPresetActivated);

    // (3) Compact Re-register button
    reregisterBtn_ = new QPushButton(QStringLiteral("重新注册"), bar);
    reregisterBtn_->setProperty("btnRole", "ghost");
    reregisterBtn_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    reregisterBtn_->setFixedHeight(32);
    connect(reregisterBtn_, &QPushButton::clicked, this, [this]() {
        if (engine_) {
            engine_->reregister();
        }
    });

    row->addWidget(regStatusPill_);
    row->addWidget(presetCombo_);
    row->addWidget(reregisterBtn_);
    return bar;
}

QWidget* MainWindow::buildCallPage() {
    auto* page = new QWidget(this);
    auto* layout = new QVBoxLayout(page);
    layout->setContentsMargins(0, 0, 0, 0);
    layout->setSpacing(12);

    // Top Floating Incoming Call Toast Banner
    incomingBanner_ = new QFrame(page);
    incomingBanner_->setObjectName(QStringLiteral("IncomingCallBanner"));
    incomingBanner_->setVisible(false);
    auto* incRow = new QHBoxLayout(incomingBanner_);
    incRow->setContentsMargins(16, 10, 16, 10);
    incRow->setSpacing(12);

    incomingTypeLabel_ = new QLabel(QStringLiteral("来电振铃"), incomingBanner_);
    setPillStyle(incomingTypeLabel_, "ringing");

    incomingCallerLabel_ = new QLabel(QStringLiteral("sip:3001@127.0.0.1"), incomingBanner_);
    incomingCallerLabel_->setTextFormat(Qt::PlainText);
    incomingCallerLabel_->setProperty("mono", true);
    QFont icf = incomingCallerLabel_->font();
    icf.setBold(true);
    icf.setPointSize(13);
    incomingCallerLabel_->setFont(icf);

    auto* ansVoiceBtn = new QPushButton(QStringLiteral("语音接听"), incomingBanner_);
    ansVoiceBtn->setProperty("btnRole", "voice");
    ansVoiceBtn->setFixedHeight(34);
    connect(ansVoiceBtn, &QPushButton::clicked, this, [this]() { onAnswerIncoming(false); });

    auto* ansVideoBtn = answerVideoBtn_ = new QPushButton(QStringLiteral("视频接听"), incomingBanner_);
    ansVideoBtn->setProperty("btnRole", "video");
    ansVideoBtn->setFixedHeight(34);
    connect(ansVideoBtn, &QPushButton::clicked, this, [this]() { onAnswerIncoming(true); });

    auto* rejBtn = new QPushButton(QStringLiteral("拒接"), incomingBanner_);
    rejBtn->setProperty("btnRole", "danger");
    rejBtn->setFixedHeight(34);
    connect(rejBtn, &QPushButton::clicked, this, &MainWindow::onRejectIncoming);

    incRow->addWidget(incomingTypeLabel_);
    incRow->addWidget(incomingCallerLabel_, 1);
    incRow->addWidget(ansVoiceBtn);
    incRow->addWidget(ansVideoBtn);
    incRow->addWidget(rejBtn);
    layout->addWidget(incomingBanner_);

    callStageStack_ = new QStackedWidget(page);

    // ---- Sub-page 0: Two-Column Idle Quick-Call + Scene Configuration Guide ----
    auto* idleWrap = new QWidget(callStageStack_);
    auto* idleOuter = new QHBoxLayout(idleWrap);
    idleOuter->setContentsMargins(0, 0, 0, 0);
    idleOuter->setSpacing(18);

    // Left Column: Quick-Call Card + Local Media Preview Card + Extension Allocation Strip
    auto* leftCol = new QVBoxLayout();
    leftCol->setSpacing(14);

    // Quick-Call White Card
    auto* callCard = new QFrame(idleWrap);
    callCard->setProperty("card", true);
    auto* ccLayout = new QVBoxLayout(callCard);
    ccLayout->setContentsMargins(22, 20, 22, 20);
    ccLayout->setSpacing(12);

    auto* cardTop = new QHBoxLayout();
    auto* ccTitle = new QLabel(QStringLiteral("发起音视频通话"), callCard);
    ccTitle->setProperty("role", "cardTitle");
    idleLocalUriLabel_ = new QLabel(QStringLiteral("本机: sip:--"), callCard);
    idleLocalUriLabel_->setProperty("role", "caption");
    idleLocalUriLabel_->setProperty("mono", true);
    idleLocalUriLabel_->setTextInteractionFlags(Qt::TextSelectableByMouse);
    cardTop->addWidget(ccTitle);
    cardTop->addStretch(1);
    cardTop->addWidget(idleLocalUriLabel_);
    auto* copyUri = new QPushButton(QStringLiteral("复制"), callCard);
    copyUri->setProperty("btnRole", "ghost");
    copyUri->setToolTip(QStringLiteral("复制本机实际监听的 SIP URI，供直连对端粘贴"));
    connect(copyUri, &QPushButton::clicked, this, [this] {
        if (!engine_->isInitialized()) return;
        QApplication::clipboard()->setText(engine_->localSipUri());
        showNotice(QStringLiteral("本机 SIP 地址已复制"));
    });
    cardTop->addWidget(copyUri);
    ccLayout->addLayout(cardTop);

    idleUriEdit_ = new QLineEdit(callCard);
    idleUriEdit_->setProperty("mono", true);
    idleUriEdit_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    idleUriEdit_->setFixedHeight(40);
    idleUriEdit_->setClearButtonEnabled(true);
    idleUriEdit_->setPlaceholderText(QStringLiteral("输入分机号或目标 SIP URI，例如 sip:3002@127.0.0.1:5060"));
    connect(idleUriEdit_, &QLineEdit::returnPressed, this, [this]() {
        onStartCall(idleUriEdit_->text(), config_.enableVideo);
    });
    ccLayout->addWidget(idleUriEdit_);

    // Quick-Call Chips (dynamically synced to current scenario)
    auto* chipRow = new QHBoxLayout();
    chipRow->setSpacing(8);
    auto* c3002 = quickExtension_ = new QPushButton(QStringLiteral("分机 3002"), callCard);
    c3002->setProperty("btnRole", "chip");
    connect(c3002, &QPushButton::clicked, this, [this, c3002]() {
        idleUriEdit_->setText(c3002->toolTip());
    });

    auto* cLanComputer = quickLanComputer_ = new QPushButton(QStringLiteral("电脑端 3004"), callCard);
    cLanComputer->setProperty("btnRole", "chip");
    cLanComputer->setVisible(false);
    connect(cLanComputer, &QPushButton::clicked, this, [this, cLanComputer]() {
        idleUriEdit_->setText(cLanComputer->toolTip());
    });

    auto* cIvr = quickIvr_ = new QPushButton(QStringLiteral("测试 IVR 12345"), callCard);
    cIvr->setProperty("btnRole", "chip");
    connect(cIvr, &QPushButton::clicked, this, [this, cIvr]() {
        idleUriEdit_->setText(cIvr->toolTip());
    });

    chipRow->addWidget(c3002);
    chipRow->addWidget(cLanComputer);
    chipRow->addWidget(cIvr);
    chipRow->addStretch(1);
    ccLayout->addLayout(chipRow);

    auto* btnRow = new QHBoxLayout();
    btnRow->setSpacing(12);
    auto* idleVoiceBtn = idleVoiceBtn_ = new QPushButton(QStringLiteral("语音呼叫"), callCard);
    idleVoiceBtn->setProperty("btnRole", "voice");
    idleVoiceBtn->setFixedHeight(40);
    connect(idleVoiceBtn, &QPushButton::clicked, this, [this]() {
        onStartCall(idleUriEdit_->text(), false);
    });

    auto* idleVideoBtn = idleVideoBtn_ = new QPushButton(QStringLiteral("视频呼叫"), callCard);
    idleVideoBtn->setProperty("btnRole", "video");
    idleVideoBtn->setFixedHeight(40);
    connect(idleVideoBtn, &QPushButton::clicked, this, [this]() {
        onStartCall(idleUriEdit_->text(), true);
    });

    btnRow->addWidget(idleVoiceBtn, 1);
    btnRow->addWidget(idleVideoBtn, 1);
    ccLayout->addLayout(btnRow);

    leftCol->addWidget(callCard);

    // Compact Local Preview Card
    auto* previewCard = new QFrame(idleWrap);
    previewCard->setProperty("card", true);
    auto* pcRow = new QHBoxLayout(previewCard);
    pcRow->setContentsMargins(16, 14, 18, 14);
    pcRow->setSpacing(16);

    idlePreviewWidget_ = new MiniPreviewWidget(previewCard);
    pcRow->addWidget(idlePreviewWidget_);

    auto* pInfoCol = new QVBoxLayout();
    pInfoCol->setSpacing(6);
    auto* pTitle = new QLabel(QStringLiteral("本机音视频"), previewCard);
    pTitle->setProperty("role", "sectionTitle");
    idleSourceLabel_ = new QLabel(QStringLiteral("当前视频源: BUPT Studio Cam"), previewCard);
    idleSourceLabel_->setProperty("role", "muted");
    idleAudioLabel_ = new QLabel(previewCard);
    idleAudioLabel_->setProperty("role", "caption");
    idleAudioLabel_->setWordWrap(true);

    auto* pActions = new QHBoxLayout();
    pActions->setSpacing(8);
    idlePreviewToggleBtn_ = new QPushButton(QStringLiteral("关闭预览"), previewCard);
    idlePreviewToggleBtn_->setProperty("btnRole", "ghost");
    idlePreviewToggleBtn_->setCheckable(true);
    idlePreviewToggleBtn_->setChecked(true);
    connect(idlePreviewToggleBtn_, &QPushButton::toggled, this, [this](bool on) {
        if (engine_) engine_->togglePreview(on);
        syncVideoControls();
    });

    auto* switchSrcBtn = idleSourceBtn_ = new QPushButton(QStringLiteral("切换视频源"), previewCard);
    switchSrcBtn->setProperty("btnRole", "ghost");
    connect(switchSrcBtn, &QPushButton::clicked, this, &MainWindow::onCycleVideoSource);

    pActions->addWidget(idlePreviewToggleBtn_);
    pActions->addWidget(switchSrcBtn);
    pActions->addStretch(1);

    pInfoCol->addWidget(pTitle);
    pInfoCol->addWidget(idleSourceLabel_);
    pInfoCol->addWidget(idleAudioLabel_);
    pInfoCol->addStretch(1);
    pInfoCol->addLayout(pActions);
    pcRow->addLayout(pInfoCol, 1);

    leftCol->addWidget(previewCard);

    // Compact Extension Allocation Reference Card
    auto* extCard = demoExtensions_ = new QFrame(idleWrap);
    extCard->setProperty("card", true);
    auto* extLayout = new QVBoxLayout(extCard);
    extLayout->setContentsMargins(18, 14, 18, 14);
    extLayout->setSpacing(8);

    auto* extHead = new QHBoxLayout();
    auto* extTitle = new QLabel(QStringLiteral("演示分机速查"), extCard);
    extTitle->setProperty("role", "sectionTitle");
    auto* extMeta = new QLabel(QStringLiteral("默认端口 SIP 5060 · TURN 3478 · IVR 12345"), extCard);
    extMeta->setProperty("role", "caption");
    extMeta->setProperty("mono", true);
    extHead->addWidget(extTitle);
    extHead->addStretch(1);
    extHead->addWidget(extMeta);
    extLayout->addLayout(extHead);

    auto* extBox = new QFrame(extCard);
    extBox->setObjectName(QStringLiteral("GuideBlock"));
    auto* extGrid = new QGridLayout(extBox);
    extGrid->setContentsMargins(12, 10, 12, 10);
    extGrid->setHorizontalSpacing(22);
    extGrid->setVerticalSpacing(6);

    const struct {
        const char* ext;
        const char* role;
    } extRows[6] = {
        {"3001", "主窗口"},
        {"3002", "副窗口"},
        {"3003", "手机端"},
        {"3004", "电脑端"},
        {"3005", "校内预留"},
        {"3006", "其他设备"},
    };
    for (int i = 0; i < 6; ++i) {
        auto* cell = new QHBoxLayout();
        cell->setSpacing(6);
        auto* numLbl = new QLabel(QString::fromLatin1(extRows[i].ext), extBox);
        numLbl->setProperty("mono", true);
        QFont nf = numLbl->font();
        nf.setBold(true);
        numLbl->setFont(nf);
        auto* roleLbl = new QLabel(QString::fromUtf8(extRows[i].role), extBox);
        roleLbl->setProperty("role", "muted");
        auto* portLbl = new QLabel(QStringLiteral("P2P :%1").arg(AccountConfig::defaultP2pPort(QString::fromLatin1(extRows[i].ext))), extBox);
        portLbl->setProperty("role", "caption");
        portLbl->setProperty("mono", true);
        cell->addWidget(numLbl);
        cell->addWidget(roleLbl);
        cell->addStretch(1);
        cell->addWidget(portLbl);
        extGrid->addLayout(cell, i / 2, i % 2);
    }
    extLayout->addWidget(extBox);

    auto* extNote = new QLabel(QStringLiteral("演示服务器密码为 bupt 加分机号。P2P 直连无需密码，校内账号按课堂分配填写。"), extCard);
    extNote->setProperty("role", "caption");
    extNote->setWordWrap(true);
    extLayout->addWidget(extNote);

    leftCol->addWidget(extCard);
    leftCol->addStretch(1);

    idleOuter->addLayout(leftCol, 50);
    idleOuter->addWidget(buildSceneGuideCard(idleWrap), 50);

    // ---- Sub-page 1: Full-Width Active Call Video Stage + Floating Capsule ----
    auto* activeWrap = new QWidget(callStageStack_);
    auto* activeCol = new QVBoxLayout(activeWrap);
    activeCol->setContentsMargins(0, 0, 0, 0);
    activeCol->setSpacing(10);

    videoStage_ = new VideoStageWidget(activeWrap);
    activeCol->addWidget(videoStage_, 1);

    // Collapsible Compact Inline DTMF Drawer
    dtmfDrawer_ = new QFrame(activeWrap);
    dtmfDrawer_->setObjectName(QStringLiteral("CallPopoverCard"));
    dtmfDrawer_->setVisible(false);
    auto* dtmfRow = new QHBoxLayout(dtmfDrawer_);
    dtmfRow->setContentsMargins(14, 8, 14, 8);
    dtmfRow->setSpacing(6);
    dtmfDrawerLabel_ = new QLabel(QStringLiteral("DTMF"), dtmfDrawer_);
    dtmfDrawerLabel_->setProperty("role", "caption");
    dtmfDrawerLabel_->setProperty("mono", true);
    dtmfRow->addWidget(dtmfDrawerLabel_);
    const QStringList dtmfKeys = {"1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"};
    for (const auto& k : dtmfKeys) {
        auto* kb = new QPushButton(k, dtmfDrawer_);
        kb->setProperty("btnRole", "ghost");
        kb->setFixedSize(34, 30);
        connect(kb, &QPushButton::clicked, this, [this, k]() { onSendDtmf(k); });
        dtmfRow->addWidget(kb);
    }
    activeCol->addWidget(dtmfDrawer_, 0, Qt::AlignHCenter);

    // Collapsible Compact Audio Volume & Dual VU Drawer
    audioDrawer_ = new QFrame(activeWrap);
    audioDrawer_->setObjectName(QStringLiteral("CallPopoverCard"));
    audioDrawer_->setVisible(false);
    audioDrawer_->setMaximumWidth(720);
    auto* audRow = new QHBoxLayout(audioDrawer_);
    audRow->setContentsMargins(16, 9, 16, 9);
    audRow->setSpacing(10);

    txLabel_ = new QLabel(audioDrawer_);
    txLabel_->setProperty("role", "caption");
    txVuBar_ = new VuMeterBar(audioDrawer_);
    micVolSlider_ = new QSlider(Qt::Horizontal, audioDrawer_);
    micVolSlider_->setRange(0, 200);
    micVolSlider_->setValue(100);
    micVolSlider_->setFixedWidth(96);
    micVolValLabel_ = new QLabel(QStringLiteral("100%"), audioDrawer_);
    micVolValLabel_->setProperty("mono", true);
    micVolValLabel_->setProperty("role", "caption");
    micVolValLabel_->setFixedWidth(36);
    connect(micVolSlider_, &QSlider::valueChanged, this, [this](int v) {
        micVolValLabel_->setText(QStringLiteral("%1%").arg(v));
        if (engine_) {
            engine_->setMicVolume(v / 100.0f);
        }
    });

    rxLabel_ = new QLabel(audioDrawer_);
    rxLabel_->setProperty("role", "caption");
    rxVuBar_ = new VuMeterBar(audioDrawer_);
    spkVolSlider_ = new QSlider(Qt::Horizontal, audioDrawer_);
    spkVolSlider_->setRange(0, 200);
    spkVolSlider_->setValue(100);
    spkVolSlider_->setFixedWidth(96);
    spkVolValLabel_ = new QLabel(QStringLiteral("100%"), audioDrawer_);
    spkVolValLabel_->setProperty("mono", true);
    spkVolValLabel_->setProperty("role", "caption");
    spkVolValLabel_->setFixedWidth(36);
    connect(spkVolSlider_, &QSlider::valueChanged, this, [this](int v) {
        spkVolValLabel_->setText(QStringLiteral("%1%").arg(v));
        if (engine_) {
            engine_->setSpeakerVolume(v / 100.0f);
        }
    });

    audRow->addWidget(txLabel_);
    audRow->addWidget(txVuBar_, 1);
    audRow->addWidget(micVolSlider_);
    audRow->addWidget(micVolValLabel_);
    audRow->addSpacing(12);
    audRow->addWidget(rxLabel_);
    audRow->addWidget(rxVuBar_, 1);
    audRow->addWidget(spkVolSlider_);
    audRow->addWidget(spkVolValLabel_);
    activeCol->addWidget(audioDrawer_, 0, Qt::AlignHCenter);

    // Centered Floating Capsule Control Bar (FaceTime / Zoom style)
    auto* capsule = new QFrame(activeWrap);
    capsule->setObjectName(QStringLiteral("CallCapsuleDock"));
    auto* capRow = new QHBoxLayout(capsule);
    capRow->setContentsMargins(14, 8, 14, 8);
    capRow->setSpacing(8);

    micMuteBtn_ = new QPushButton(QStringLiteral("静音"), capsule);
    micMuteBtn_->setProperty("btnRole", "capsule");
    micMuteBtn_->setProperty("controlDanger", true);
    micMuteBtn_->setCheckable(true);
    connect(micMuteBtn_, &QPushButton::toggled, this, &MainWindow::onMicMuteToggled);

    videoToggleBtn_ = new QPushButton(QStringLiteral("视频开"), capsule);
    videoToggleBtn_->setProperty("btnRole", "capsule");
    videoToggleBtn_->setCheckable(true);
    videoToggleBtn_->setChecked(config_.enableVideo);
    connect(videoToggleBtn_, &QPushButton::toggled, this, &MainWindow::onVideoToggleClicked);

    sourceToggleBtn_ = new QPushButton(QStringLiteral("画面源"), capsule);
    sourceToggleBtn_->setProperty("btnRole", "capsule");
    connect(sourceToggleBtn_, &QPushButton::clicked, this, &MainWindow::onCycleVideoSource);

    holdBtn_ = new QPushButton(QStringLiteral("保持"), capsule);
    holdBtn_->setProperty("btnRole", "capsule");
    holdBtn_->setProperty("controlWarn", true);
    holdBtn_->setCheckable(true);
    holdBtn_->setToolTip(QStringLiteral("发送 SIP re-INVITE (a=sendonly) 保持或恢复通话"));
    connect(holdBtn_, &QPushButton::toggled, this, &MainWindow::onHoldToggled);

    recordBtn_ = new QPushButton(QStringLiteral("录音"), capsule);
    recordBtn_->setProperty("btnRole", "capsule");
    recordBtn_->setProperty("controlDanger", true);
    recordBtn_->setCheckable(true);
    connect(recordBtn_, &QPushButton::toggled, this, &MainWindow::onRecordToggled);

    dtmfDrawerBtn_ = new QPushButton(QStringLiteral("DTMF"), capsule);
    dtmfDrawerBtn_->setProperty("btnRole", "capsule");
    dtmfDrawerBtn_->setCheckable(true);
    connect(dtmfDrawerBtn_, &QPushButton::toggled, this, [this](bool on) {
        dtmfDrawer_->setVisible(on);
        if (on) {
            audioDrawerBtn_->setChecked(false);
        }
    });

    audioDrawerBtn_ = new QPushButton(QStringLiteral("音量"), capsule);
    audioDrawerBtn_->setProperty("btnRole", "capsule");
    audioDrawerBtn_->setCheckable(true);
    connect(audioDrawerBtn_, &QPushButton::toggled, this, [this](bool on) {
        audioDrawer_->setVisible(on);
        if (on) {
            dtmfDrawerBtn_->setChecked(false);
        }
    });

    hangupBtn_ = new QPushButton(QStringLiteral("挂断"), capsule);
    hangupBtn_->setProperty("btnRole", "capsuleHangup");
    connect(hangupBtn_, &QPushButton::clicked, this, &MainWindow::onHangupClicked);

    capRow->addWidget(micMuteBtn_);
    capRow->addWidget(videoToggleBtn_);
    capRow->addWidget(sourceToggleBtn_);
    capRow->addWidget(holdBtn_);
    capRow->addWidget(recordBtn_);
    capRow->addWidget(dtmfDrawerBtn_);
    capRow->addWidget(audioDrawerBtn_);
    capRow->addSpacing(4);
    capRow->addWidget(hangupBtn_);

    activeCol->addWidget(capsule, 0, Qt::AlignHCenter);

    callStageStack_->addWidget(idleWrap);    // 0: idle
    callStageStack_->addWidget(activeWrap);  // 1: in-call
    callStageStack_->setCurrentIndex(0);
    layout->addWidget(callStageStack_, 1);

    return page;
}

QWidget* MainWindow::buildSceneGuideCard(QWidget* parent) {
    auto* card = new QFrame(parent);
    card->setProperty("card", true);

    auto* col = new QVBoxLayout(card);
    col->setContentsMargins(20, 18, 20, 16);
    col->setSpacing(10);

    // Header row: title + status badge + copy config button
    auto* headRow = new QHBoxLayout();
    headRow->setSpacing(8);
    auto* titleLbl = new QLabel(QStringLiteral("通话配置"), card);
    titleLbl->setProperty("role", "cardTitle");

    guideActivePill_ = new QLabel(QStringLiteral("当前模式"), card);
    setPillStyle(guideActivePill_, "online");

    auto* copyBtn = guideCopyBtn_ = new QPushButton(QStringLiteral("复制给对方"), card);
    copyBtn->setProperty("btnRole", "ghost");
    copyBtn->setObjectName(QStringLiteral("GuideCopy"));
    connect(copyBtn, &QPushButton::clicked, this, [this]() {
        if (guideCopyText_.isEmpty()) return;
        QApplication::clipboard()->setText(guideCopyText_);
        showNotice(QStringLiteral("已复制接入说明"));
    });

    headRow->addWidget(titleLbl);
    headRow->addWidget(guideActivePill_);
    headRow->addStretch(1);
    headRow->addWidget(copyBtn);
    col->addLayout(headRow);

    // Scene selector (synced with top preset, also freely inspectable)
    auto* segWrap = new QFrame(card);
    segWrap->setObjectName(QStringLiteral("SegmentWrap"));
    auto* segRow = new QGridLayout(segWrap);
    segRow->setContentsMargins(3, 3, 3, 3);
    segRow->setSpacing(2);

    auto* segGroup = new QButtonGroup(this);
    segGroup->setExclusive(true);

    const struct {
        const char* key;
        const char* label;
    } tabs[] = {
        {"local", "本地双端"},
        {"campus_lan", "校内局域网"},
        {"vps", "VPS 穿透"},
        {"lan", "自定义局域网"},
        {"p2p", "P2P 直连"},
        {"bupt", "课程服务器"},
    };
    static_assert(std::size(tabs) == sizeof(guideTabBtns_) / sizeof(guideTabBtns_[0]));
    for (int i = 0; i < int(std::size(tabs)); ++i) {
        auto* btn = new QPushButton(QString::fromUtf8(tabs[i].label), segWrap);
        btn->setProperty("btnRole", "segment");
        btn->setProperty("sceneKey", QString::fromLatin1(tabs[i].key));
        btn->setCheckable(true);
        btn->setChecked(i == 0);
        guideTabBtns_[i] = btn;
        segGroup->addButton(btn, i);
        segRow->addWidget(btn, i / 3, i % 3);
        segRow->setColumnStretch(i % 3, 1);
    }
    connect(segGroup, &QButtonGroup::idClicked, this, [this](int id) {
        if (id < 0 || id >= int(std::size(guideTabBtns_)) || !guideTabBtns_[id]) return;
        guideSelectedKey_ = guideTabBtns_[id]->property("sceneKey").toString();
        refreshSceneGuide(false);
    });
    col->addWidget(segWrap);

    guideSubtitleLabel_ = new QLabel(card);
    guideSubtitleLabel_->setProperty("role", "muted");
    guideSubtitleLabel_->setWordWrap(true);
    col->addWidget(guideSubtitleLabel_);

    // Scrollable container for the structured concrete parameter blocks
    auto* scroll = new QScrollArea(card);
    scroll->setObjectName(QStringLiteral("GuideScrollArea"));
    scroll->setFrameShape(QFrame::NoFrame);
    scroll->setWidgetResizable(true);
    scroll->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);

    guideBodyWidget_ = new QWidget(scroll);
    guideBodyWidget_->setObjectName(QStringLiteral("GuideScrollContent"));
    auto* bodyLayout = new QVBoxLayout(guideBodyWidget_);
    bodyLayout->setContentsMargins(0, 0, 2, 0);
    bodyLayout->setSpacing(10);
    scroll->setWidget(guideBodyWidget_);
    connect(segGroup, &QButtonGroup::idClicked, scroll, [scroll] {
        scroll->verticalScrollBar()->setValue(0);
    });
    col->addWidget(scroll, 1);

    auto* div = new QFrame(card);
    div->setProperty("divider", true);
    col->addWidget(div);

    // Keep factory defaults visually separate from active values.
    auto* footRow = new QHBoxLayout();
    footRow->setSpacing(10);
    auto* defaultCol = new QVBoxLayout();
    defaultCol->setSpacing(3);
    auto* defaultsTitle = new QLabel(QStringLiteral("默认配置"), card);
    defaultsTitle->setProperty("role", "sectionTitle");
    defaultCol->addWidget(defaultsTitle);
    guideDefaultsLabel_ = new QLabel(card);
    guideDefaultsLabel_->setProperty("role", "muted");
    guideDefaultsLabel_->setTextInteractionFlags(Qt::TextSelectableByMouse);
    defaultCol->addWidget(guideDefaultsLabel_);
    guideDefaultsLabel_->setWordWrap(true);

    guideActionBtn_ = new QPushButton(QStringLiteral("打开设置"), card);
    guideActionBtn_->setProperty("btnRole", "ghost");
    guideActionBtn_->setFixedHeight(32);
    connect(guideActionBtn_, &QPushButton::clicked, this, [this]() {
        const QString currentActive = activeSceneKey(config_);
        if (!awaitingMode_ && guideSelectedKey_ == currentActive) {
            selectPage(4);
            if (config_.p2pMode) settingsPage_->focusLocalAddress();
        } else {
            activatePresetByKey(guideSelectedKey_);
        }
    });

    footRow->addLayout(defaultCol, 1);
    footRow->addWidget(guideActionBtn_);
    col->addLayout(footRow);

    return card;
}

QWidget* MainWindow::buildContactsDialPage() {
    auto* page = new QWidget(this);
    auto* row = new QHBoxLayout(page);
    row->setContentsMargins(0, 0, 0, 0);
    row->setSpacing(20);

    // Left Card (50%): Search + Segmented Toggle (Contacts / Call History) + Clean Rows
    auto* leftCard = new QFrame(page);
    leftCard->setProperty("card", true);
    auto* leftCol = new QVBoxLayout(leftCard);
    leftCol->setContentsMargins(18, 18, 18, 16);
    leftCol->setSpacing(12);

    auto* topControls = new QHBoxLayout();
    topControls->setSpacing(10);

    auto* segWrap = new QFrame(leftCard);
    segWrap->setObjectName(QStringLiteral("SegmentWrap"));
    auto* segRow = new QHBoxLayout(segWrap);
    segRow->setContentsMargins(3, 3, 3, 3);
    segRow->setSpacing(2);

    auto* segGroup = new QButtonGroup(this);
    segGroup->setExclusive(true);

    segContactsBtn_ = new QPushButton(QStringLiteral("通讯录"), segWrap);
    segContactsBtn_->setProperty("btnRole", "segment");
    segContactsBtn_->setCheckable(true);
    segContactsBtn_->setChecked(true);

    segHistoryBtn_ = new QPushButton(QStringLiteral("通话记录"), segWrap);
    segHistoryBtn_->setProperty("btnRole", "segment");
    segHistoryBtn_->setCheckable(true);

    segGroup->addButton(segContactsBtn_, 0);
    segGroup->addButton(segHistoryBtn_, 1);
    segRow->addWidget(segContactsBtn_);
    segRow->addWidget(segHistoryBtn_);

    contactSearchEdit_ = new QLineEdit(leftCard);
    contactSearchEdit_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    contactSearchEdit_->setFixedHeight(34);
    contactSearchEdit_->setClearButtonEnabled(true);
    contactSearchEdit_->setPlaceholderText(QStringLiteral("搜索姓名或 SIP URI..."));
    connect(contactSearchEdit_, &QLineEdit::textChanged, this, [this]() {
        refreshContactsList();
        refreshHistoryList();
    });

    topControls->addWidget(segWrap);
    topControls->addWidget(contactSearchEdit_, 1);
    leftCol->addLayout(topControls);

    listModeStack_ = new QStackedWidget(leftCard);

    contactsList_ = new QListWidget(listModeStack_);
    contactsList_->setSpacing(4);
    connect(contactsList_, &QListWidget::itemClicked, this, [this](QListWidgetItem* item) {
        if (!item) {
            return;
        }
        const QString uri = item->data(Qt::UserRole).toString();
        dialPad_->setTargetUri(uri);
        idleUriEdit_->setText(uri);
    });
    connect(contactsList_, &QListWidget::itemDoubleClicked, this, [this](QListWidgetItem* item) {
        if (!item) {
            return;
        }
        onStartCall(item->data(Qt::UserRole).toString(), config_.enableVideo);
    });

    historyList_ = new QListWidget(listModeStack_);
    historyList_->setSpacing(4);
    connect(historyList_, &QListWidget::itemDoubleClicked, this, [this](QListWidgetItem* item) {
        if (!item) {
            return;
        }
        onStartCall(item->data(Qt::UserRole).toString(), item->data(Qt::UserRole + 1).toBool());
    });

    listModeStack_->addWidget(contactsList_);
    listModeStack_->addWidget(historyList_);
    leftCol->addWidget(listModeStack_, 1);

    // Bottom clean action row
    auto* botRow = new QHBoxLayout();
    botRow->setSpacing(8);

    addContactBtn_ = new QPushButton(QStringLiteral("+ 添加联系人"), leftCard);
    addContactBtn_->setProperty("btnRole", "ghost");
    connect(addContactBtn_, &QPushButton::clicked, this, &MainWindow::onAddContactClicked);

    delContactBtn_ = new QPushButton(QStringLiteral("删除选中"), leftCard);
    delContactBtn_->setProperty("btnRole", "subtle");
    connect(delContactBtn_, &QPushButton::clicked, this, &MainWindow::onDeleteContactClicked);

    clearHistBtn_ = new QPushButton(QStringLiteral("清空通话记录"), leftCard);
    clearHistBtn_->setProperty("btnRole", "subtle");
    clearHistBtn_->setVisible(false);
    connect(clearHistBtn_, &QPushButton::clicked, this, [this]() {
        if (storage_) {
            storage_->clearCallHistory();
            saveStorage();
        }
        refreshHistoryList();
    });

    connect(segGroup, &QButtonGroup::idClicked, this, [this](int idx) {
        listModeStack_->setCurrentIndex(idx);
        addContactBtn_->setVisible(idx == 0);
        delContactBtn_->setVisible(idx == 0);
        clearHistBtn_->setVisible(idx == 1);
    });

    botRow->addWidget(addContactBtn_);
    botRow->addWidget(delContactBtn_);
    botRow->addWidget(clearHistBtn_);
    botRow->addStretch(1);
    leftCol->addLayout(botRow);

    // Right Card (50%): Spacious Modern DialPad
    auto* rightCard = new QFrame(page);
    rightCard->setProperty("card", true);
    auto* rightCol = new QVBoxLayout(rightCard);
    rightCol->setContentsMargins(0, 0, 0, 0);

    dialPad_ = new DialPadWidget(rightCard);
    connect(dialPad_, &DialPadWidget::voiceCallRequested, this,
            [this](const QString& uri) { onStartCall(uri, false); });
    connect(dialPad_, &DialPadWidget::videoCallRequested, this,
            [this](const QString& uri) { onStartCall(uri, true); });
    connect(dialPad_, &DialPadWidget::dtmfRequested, this, &MainWindow::onSendDtmf);
    rightCol->addWidget(dialPad_);

    row->addWidget(leftCard, 1);
    row->addWidget(rightCard, 1);
    return page;
}

QWidget* MainWindow::buildMessagesPage() {
    auto* page = new QWidget(this);
    auto* row = new QHBoxLayout(page);
    row->setContentsMargins(0, 0, 0, 0);
    row->setSpacing(16);

    // Left Conversation List Card (280px)
    auto* leftCard = new QFrame(page);
    leftCard->setProperty("card", true);
    leftCard->setFixedWidth(280);
    auto* lCol = new QVBoxLayout(leftCard);
    lCol->setContentsMargins(14, 16, 14, 14);
    lCol->setSpacing(10);

    auto* lHead = new QHBoxLayout();
    auto* lTitle = new QLabel(QStringLiteral("会话列表"), leftCard);
    lTitle->setProperty("role", "sectionTitle");
    auto* clearConvBtn = new QPushButton(QStringLiteral("清空会话"), leftCard);
    clearConvBtn->setProperty("btnRole", "subtle");
    clearConvBtn->setToolTip(QStringLiteral("仅清空当前选中联系人的聊天记录，不影响其他会话"));
    connect(clearConvBtn, &QPushButton::clicked, this, [this]() {
        if (storage_) {
            const QString activeKey = extractPeerKey(imTargetEdit_->text());
            if (!activeKey.isEmpty()) {
                storage_->clearChatMessagesForPeer(currentOwnerKey(), activeKey,
                                                   config_.registrarHost, config_.registrarPort);
                saveStorage();
                markPeerRead(activeKey);
            }
        }
        refreshConversationsList();
        refreshChatView();
    });
    lHead->addWidget(lTitle);
    lHead->addStretch(1);
    lHead->addWidget(clearConvBtn);
    lCol->addLayout(lHead);

    convList_ = new QListWidget(leftCard);
    convList_->setSpacing(4);
    connect(convList_, &QListWidget::itemClicked, this, [this](QListWidgetItem* item) {
        if (!item) {
            return;
        }
        const QString uri = item->data(Qt::UserRole).toString();
        selectChatPeer(uri, true);
    });
    lCol->addWidget(convList_, 1);

    // Right Wide Message Thread Card
    auto* rightCard = new QFrame(page);
    rightCard->setProperty("card", true);
    auto* rCol = new QVBoxLayout(rightCard);
    rCol->setContentsMargins(18, 14, 18, 16);
    rCol->setSpacing(12);

    auto* chatHeader = new QHBoxLayout();
    chatHeader->setSpacing(10);
    chatPeerTitleLabel_ = new QLabel(QStringLiteral("会话"), rightCard);
    chatPeerTitleLabel_->setProperty("role", "sectionTitle");

    imTargetEdit_ = new QLineEdit(rightCard);
    imTargetEdit_->setProperty("mono", true);
    imTargetEdit_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    imTargetEdit_->setFixedHeight(32);
    imTargetEdit_->setPlaceholderText(QStringLiteral("接收方 SIP URI，如 sip:3002@127.0.0.1:5060"));
    connect(imTargetEdit_, &QLineEdit::editingFinished, this, [this]() {
        selectChatPeer(imTargetEdit_->text(), currentPage_ == 2);
    });

    auto* imVoiceBtn = new QPushButton(QStringLiteral("语音"), rightCard);
    imVoiceBtn->setProperty("btnRole", "ghost");
    imVoiceBtn->setFixedHeight(32);
    connect(imVoiceBtn, &QPushButton::clicked, this, [this]() {
        onStartCall(imTargetEdit_->text(), false);
    });

    auto* imVideoBtn = new QPushButton(QStringLiteral("视频"), rightCard);
    imVideoBtn->setProperty("btnRole", "ghost");
    imVideoBtn->setFixedHeight(32);
    connect(imVideoBtn, &QPushButton::clicked, this, [this]() {
        onStartCall(imTargetEdit_->text(), true);
    });

    chatHeader->addWidget(chatPeerTitleLabel_);
    chatHeader->addWidget(imTargetEdit_, 1);
    chatHeader->addWidget(imVoiceBtn);
    chatHeader->addWidget(imVideoBtn);
    rCol->addLayout(chatHeader);

    auto* div = new QFrame(rightCard);
    div->setProperty("divider", true);
    rCol->addWidget(div);

    chatView_ = new QTextBrowser(rightCard);
    chatView_->setFrameShape(QFrame::NoFrame);
    chatView_->setOpenExternalLinks(false);
    chatView_->setReadOnly(true);
    rCol->addWidget(chatView_, 1);

    auto* composeRow = new QHBoxLayout();
    composeRow->setSpacing(10);
    imInputEdit_ = new QLineEdit(rightCard);
    connect(imTargetEdit_, &QLineEdit::textChanged, this, [this](const QString& target) {
        const auto peer = extractPeerKey(target);
        if (peer == draftPeer_) return;
        if (!draftPeer_.isEmpty() && !imInputEdit_->text().isEmpty()) drafts_.insert(draftPeer_, imInputEdit_->text());
        else drafts_.remove(draftPeer_);
        draftPeer_ = peer;
        imInputEdit_->setText(drafts_.take(peer));
    });
    imInputEdit_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    imInputEdit_->setFixedHeight(38);
    imInputEdit_->setPlaceholderText(QStringLiteral("输入 SIP MESSAGE 消息内容，按 Enter 发送..."));
    connect(imInputEdit_, &QLineEdit::returnPressed, this, &MainWindow::onSendImClicked);

    imSendBtn_ = new QPushButton(QStringLiteral("发送"), rightCard);
    imSendBtn_->setProperty("btnRole", "primary");
    imSendBtn_->setFixedSize(88, 38);
    connect(imSendBtn_, &QPushButton::clicked, this, &MainWindow::onSendImClicked);

    composeRow->addWidget(imInputEdit_, 1);
    composeRow->addWidget(imSendBtn_);
    rCol->addLayout(composeRow);

    row->addWidget(leftCard);
    row->addWidget(rightCard, 1);
    return page;
}

QWidget* MainWindow::buildDiagnosticsPage() {
    auto* page = new QWidget(this);
    auto* layout = new QVBoxLayout(page);
    layout->setContentsMargins(0,0,0,0);
    layout->setSpacing(10);
    auto* tabs = new QFrame(page);
    tabs->setObjectName("SegmentWrap");
    auto* nav = new QHBoxLayout(tabs);
    nav->setContentsMargins(3,3,3,3);
    nav->setSpacing(2);
    auto* stack = new QStackedWidget(page);
    auto* group = new QButtonGroup(tabs);
    showOverview_ = new QPushButton("通话质量与信令", tabs);
    showCapture_ = new QPushButton("网络抓包", tabs);
    for (auto* tab : {showOverview_, showCapture_}) {
        tab->setCheckable(true);
        tab->setProperty("btnRole", "segment");
        tab->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
        group->addButton(tab, tab == showCapture_ ? 1 : 0);
        nav->addWidget(tab);
    }
    showOverview_->setChecked(true);
    layout->addWidget(tabs, 0, Qt::AlignLeft);
    layout->addWidget(stack, 1);
    auto* overview = new QWidget;
    auto* col = new QVBoxLayout(overview);
    col->setContentsMargins(0,0,0,0);
    col->setSpacing(12);
    qosChart_ = new QosChartWidget(overview);
    sipInspector_ = new SipInspectorWidget(overview);
    col->addWidget(qosChart_, 38);
    col->addWidget(sipInspector_, 62);
    sipCapture_ = new SipCaptureWidget(stack);
    stack->addWidget(overview);
    stack->addWidget(sipCapture_);
    connect(group, &QButtonGroup::idClicked, this, [this, stack](int id) {
        if (id == 1) refreshCaptureEndpoint();
        stack->setCurrentIndex(id);
    });
    connect(sipCapture_, &SipCaptureWidget::activityChanged, this, [this](bool on) {
        captureIndicator_->setText(sipCapture_->capture().onWire() ? "● 抓包中" : "● 记录信令中");
        captureIndicator_->setVisible(on);
        pageSubtitleLabel_->setVisible(!on);
    });
    return page;
}

void MainWindow::refreshCaptureEndpoint() {
    SipEndpoint ep;
    if (engine_->isInitialized()) {
        const auto cfg = engine_->activeConfig();
        ep.ip = engine_->boundSipAddress();
        ep.port = engine_->boundSipPort();
        ep.user = cfg.username;
        ep.tcp = cfg.useTcp;
        ep.direct = cfg.p2pMode;
        if (!ep.direct) {
            ep.server = cfg.registrarHost;
            ep.serverPort = cfg.registrarPort;
        }
    }
    sipCapture_->setEndpoint(ep);
}

QWidget* MainWindow::buildSettingsPage() {
    settingsPage_ = new SettingsPageWidget(config_, engine_, this);
    connect(settingsPage_, &SettingsPageWidget::configApplied, this, &MainWindow::applyNewConfig);
    connect(settingsPage_, &SettingsPageWidget::presetEdited, this, [this] {
        if (awaitingMode_) {
            updatePresetComboFromConfig();
            refreshHeaderBadges();
        }
    });
    auto* scroll = new QScrollArea(this);
    scroll->setFrameShape(QFrame::NoFrame);
    scroll->setWidgetResizable(true);
    scroll->setWidget(settingsPage_);
    settingsPage_->setAutoFillBackground(false);
    scroll->viewport()->setAutoFillBackground(false);
    return scroll;
}

void MainWindow::connectEngineSignals() {
    connect(engine_, &SipEngine::engineReady, this, &MainWindow::onEngineReady);
    registrationTimer_ = new QTimer(this);
    registrationTimer_->setInterval(500);
    connect(registrationTimer_, &QTimer::timeout, this, [this] {
        if (!engineInitialized_ || config_.p2pMode) return;
        if (engine_->registrationPending() || engine_->isRegistered() || engine_->registrationExpired())
            refreshHeaderBadges();
    });
    registrationTimer_->start();
    connect(engine_, &SipEngine::registrationStarted, this, [this](bool renew) {
        unregistering_ = !renew;
        if (!engine_->registrationExpired()) {
            lastRegStatusCode_ = 0;
            lastRegReason_.clear();
        }
        refreshHeaderBadges();
    });
    connect(engine_, &SipEngine::registrationStateChanged, this, &MainWindow::onRegistrationStateChanged);
    connect(engine_, &SipEngine::networkRebindNeeded, this, [this] {
        if (!config_.isVps() || !config_.localAddress.isEmpty() || localSession_->starting() ||
            activeCallId_ >= 0 || incomingCallId_ >= 0 || engine_->currentCallId() != -1) return;
        const bool preview = engine_->isPreviewActive();
        sipCapture_->stop();
        const bool ok = engine_->applyAccountConfig(config_);
        registered_ = engine_->isRegistered();
        if (preview && ok) engine_->togglePreview(true);
        refreshCaptureEndpoint();
        refreshHeaderBadges();
        updateCallControlStates();
        if (ok) showNotice(QStringLiteral("检测到网络切换，已重新绑定网卡并发起注册"));
    }, Qt::QueuedConnection);
    connect(engine_, &SipEngine::incomingCall, this, &MainWindow::onIncomingCall);
    connect(engine_, &SipEngine::callStateChanged, this, &MainWindow::onCallStateChanged);
    connect(engine_, &SipEngine::callMediaStateChanged, this, &MainWindow::onCallMediaStateChanged);
    connect(engine_, &SipEngine::instantMessageReceived, this, &MainWindow::onInstantMessageReceived);
    connect(engine_, &SipEngine::instantMessageStatus, this, &MainWindow::onInstantMessageStatus);
    connect(engine_, &SipEngine::sipPacketCaptured, this, &MainWindow::onSipPacketCaptured);
    connect(engine_, &SipEngine::qosUpdated, this, &MainWindow::onQosUpdated);
    connect(engine_, &SipEngine::audioLevelUpdated, this, &MainWindow::onAudioLevelUpdated);
    connect(engine_, &SipEngine::natProbeFinished, this, &MainWindow::onNatProbeFinished);
    connect(engine_, &SipEngine::logMessage, this, [this](const QString& level, const QString& message) {
        if (level == QStringLiteral("WARN") || level == QStringLiteral("ERROR")) {
            lastError_ = message;
            showNotice(message);
        }
    });
    connect(engine_, &SipEngine::videoOffered, this, [this] {
        showNotice(QStringLiteral("对方开启视频，本机仅接收。点击底部视频按钮可向对方发送画面"));
    });
    connect(engine_, &SipEngine::dtmfReceived, this, [this](int cid, const QString& digit, const QString& transport) {
        if (cid != activeCallId_) return;
        receivedDtmf_ = (receivedDtmf_ + digit).right(32);
        dtmfTransport_ = transport;
        dtmfDrawerLabel_->setText(QStringLiteral("收到 %1").arg(digit));
        showNotice(QStringLiteral("收到按键 %1 · %2").arg(digit, transport));
    });
    connect(engine_, &SipEngine::remoteVideoFrame, this, [this](const QImage& frame) {
        if (!frame.isNull()) {
            ++remoteFrames_;
            remoteSize_ = frame.size();
        }
        videoStage_->setRemoteFrame(frame);
    });
    connect(engine_, &SipEngine::localVideoFrame, this, [this](const QImage& frame) {
        if (!frame.isNull()) ++localFrames_;
        if (videoStage_) {
            videoStage_->setLocalFrame(frame);
        }
        if (idlePreviewWidget_) {
            idlePreviewWidget_->setFrame(frame);
        }
    });
}

void MainWindow::selectPage(int index) {
    if (index < 0 || index >= 5 || !pageStack_) {
        return;
    }
    currentPage_ = index;
    if (awaitingMode_) {
        updatePresetComboFromConfig();
        refreshHeaderBadges();
    }
    pageStack_->setCurrentIndex(index);
    if (navButtons_[index]) {
        navButtons_[index]->setChecked(true);
    }
    if (index == 3) refreshCaptureEndpoint();
    if (index == 2) {
        ensureDefaultChatTarget();
        const QString activeKey = extractPeerKey(imTargetEdit_ ? imTargetEdit_->text() : QString());
        if (!activeKey.isEmpty()) {
            markPeerRead(activeKey);
        }
        refreshConversationsList();
        refreshChatView();
    }

    static const char* kTitles[5] = {
        "音视频通话",
        "联系人与拨号",
        "即时消息",
        "网络监控与信令诊断",
        "账号与内网穿透设置",
    };
    static const char* kSubs[5] = {
        "实时双向语音与 H.264 / VP8 视频通信",
        "通讯录管理、历史记录与 RFC 2833 拨号盘",
        "基于 RFC 3428 SIP MESSAGE 的点对点消息",
        "通话质量、SIP 时序与网络抓包",
        "服务器预设、视频采集源与 ICE / STUN / TURN 配置",
    };
    if (pageTitleLabel_) {
        pageTitleLabel_->setText(QString::fromUtf8(kTitles[index]));
    }
    if (pageSubtitleLabel_) {
        pageSubtitleLabel_->setText(QString::fromUtf8(kSubs[index]));
    }
}

void MainWindow::applyTheme(bool dark) {
    darkTheme_ = dark;
    const QString qss = loadQssFile(dark);
    if (!qss.isEmpty()) {
        qApp->setStyleSheet(qss);
    }
    if (themeRailBtn_) {
        themeRailBtn_->setIconKind(dark ? NavRailButton::ThemeSun : NavRailButton::ThemeMoon,
                                   dark ? QStringLiteral("浅色") : QStringLiteral("深色"));
    }
    if (videoStage_) {
        videoStage_->setDarkTheme(dark);
    }
    if (qosChart_) {
        qosChart_->setDarkTheme(dark);
    }
    sipCapture_->setDarkTheme(dark);
    if (sipInspector_) {
        sipInspector_->setDarkTheme(dark);
    }
    if (txVuBar_) {
        txVuBar_->setDarkTheme(dark);
    }
    if (rxVuBar_) {
        rxVuBar_->setDarkTheme(dark);
    }
    refreshContactsList();
    refreshHistoryList();
    ensureDefaultChatTarget();
    refreshConversationsList();
    refreshChatView();
}

void MainWindow::onEngineReady(bool ok, const QString& message) {
    engineInitialized_ = ok;
    refreshCaptureEndpoint();
    if (!ok) {
        lastError_ = message;
        showNotice(message);
        regStatusPill_->setText(QStringLiteral("● 引擎异常"));
        setPillStyle(regStatusPill_, "danger");
        videoStage_->setCallState(QStringLiteral("PJSIP 初始化异常: %1").arg(message),
                                  QString(), false, false, false);
    } else {
        refreshHeaderBadges();
        refreshSceneGuide(false);
    }
}

QString MainWindow::registrationHint(int statusCode) const {
    const QString server = QStringLiteral("%1:%2").arg(config_.registrarHost).arg(config_.registrarPort);
    if (statusCode == 401 || statusCode == 403 || statusCode == 407)
        return QStringLiteral("认证失败，请核对分机 %1 的密码").arg(config_.username);
    if (statusCode == 404)
        return QStringLiteral("请确认 %1 上有分机 %2").arg(server, config_.username);
    if (statusCode == 408) {
        if (config_.isVps())
            return QStringLiteral("分机 %1 未收到 %2 的 SIP 注册确认").arg(config_.username, server);
        if (config_.username == "3004" && (activeSceneKey(config_) == "lan" || config_.isCampusLan()) &&
            SipEngine::isOwnIpv4(config_.registrarHost))
            return QStringLiteral("服务器填成了本机地址。请点「加入 3004」，填主机 IP");
        return QStringLiteral("%1 未响应，请核对主机 IP、端口和 SIP 服务").arg(server);
    }
    if (statusCode == 0)
        return QStringLiteral("无法连接 %1，请核对服务器地址和网络").arg(server);
    return QStringLiteral("注册失败（%1），请检查 %2 的服务和账号").arg(statusCode).arg(server);
}

void MainWindow::onRegistrationStateChanged(bool registered, int statusCode, const QString& reason) {
    unregistering_ = false;
    registered_ = registered;
    lastRegStatusCode_ = statusCode;
    lastRegReason_ = reason;
    if (!registered && !engine_->activeConfig().p2pMode && (statusCode == 0 || statusCode >= 300)) {
        lastError_ = engine_->registrationExpired() && (reason.contains("已断开") || reason.contains("有效期") ||
                                                      reason.contains("要求重新注册") || reason.contains("网络地址"))
                         ? reason : registrationHint(statusCode);
        if (config_.isVps() && (statusCode == 408 || statusCode == 0))
            lastError_ += QStringLiteral("，正在自动重连");
        showNotice(lastError_);
        if (currentPage_ == 4) settingsPage_->showApplyResult(false, lastError_);
    } else if (registered && statusCode == 408) {
        if (currentPage_ == 4)
            settingsPage_->showApplyResult(false, QStringLiteral("续注册未收到确认，正在重试。上次注册仍在有效期内"));
    } else if (registered && currentPage_ == 4) {
        settingsPage_->showApplyResult(true, QStringLiteral("分机 %1 已注册").arg(config_.username));
    }
    refreshHeaderBadges();
}

void MainWindow::onIncomingCall(int callId, const QString& remoteUri, bool hasVideo) {
    resetCallStats();
    answerVideoBtn_->setVisible(hasVideo && config_.enableVideo);
    incomingCallId_ = callId;
    activeCallId_ = callId;
    activePeerUri_ = remoteUri;
    activeCallDirection_ = QStringLiteral("呼入");
    activeCallIsVideo_ = hasVideo;
    activeCallConnected_ = false;

    incomingCallerLabel_->setText(remoteUri);
    incomingTypeLabel_->setText(hasVideo ? QStringLiteral("视频来电振铃") : QStringLiteral("语音来电振铃"));
    incomingBanner_->setVisible(true);
    selectPage(0);

    videoStage_->setCallState(hasVideo ? QStringLiteral("收到视频来电") : QStringLiteral("收到语音来电"),
                              remoteUri, true, hasVideo, false);
    updateCallControlStates();

    if (autoAnswer_) {
        const bool answerWithVideo = hasVideo && config_.enableVideo;
        QTimer::singleShot(350, this, [this, callId, generation = callGeneration_, answerWithVideo]() {
            if (incomingCallId_ == callId && generation == callGeneration_) {
                onAnswerIncoming(answerWithVideo);
            }
        });
    }
}

void MainWindow::appendFinishedCall(const QString& status) {
    if (!storage_ || activePeerUri_.isEmpty()) return;
    CallHistoryItem item;
    item.timestamp = QDateTime::currentDateTime().toString(QStringLiteral("MM-dd HH:mm:ss"));
    item.peerUri = activePeerUri_;
    item.direction = (!activeCallConnected_ && activeCallDirection_ == QStringLiteral("呼入"))
                         ? QStringLiteral("未接") : activeCallDirection_;
    item.isVideo = activeCallIsVideo_;
    item.durationSec = videoStage_->callDurationSeconds();
    item.status = status;
    storage_->addCallHistory(item);
}

void MainWindow::onCallStateChanged(int callId,
                                    const QString& stateText,
                                    int sipStatusCode,
                                    const QString& remoteUri,
                                    bool active,
                                    bool disconnected) {
    if (activeCallId_ >= 0 && callId != activeCallId_) return;
    lastCallStatus_ = sipStatusCode;
    callStateText_ = stateText;
    // remote_info may only carry From/To. Keep the dialled request URI
    // or the validated inbound reply address, including its listening port.
    if (activePeerUri_.isEmpty()) activePeerUri_ = cleanSipUri(remoteUri);

    if (disconnected) {
        if (config_.isVps() && !activeCallConnected_ && activeCallDirection_ == QStringLiteral("呼出")) {
            if (sipStatusCode == 408)
                showNotice(QStringLiteral("呼叫超时，未收到对方的接听确认。请检查对方是否在线"));
            else if (sipStatusCode == 480)
                showNotice(QStringLiteral("呼叫未能建立，请检查对方注册状态和本机 TURN 中继连接"));
        }
        sipInspector_->finishMedia();
        appendFinishedCall(sipStatusCode > 0 ? QStringLiteral("%1 (%2)").arg(stateText).arg(sipStatusCode)
                                             : stateText);
        saveStorage();
        refreshHistoryList();

        if (callId == activeCallId_ || activeCallId_ < 0) {
            activeCallId_ = -1;
        }
        if (callId == incomingCallId_) {
            incomingCallId_ = -1;
        }
        if (!activeCallConnected_ && sipStatusCode >= 300) {
            showNotice(QStringLiteral("呼叫未接通 · SIP %1").arg(sipStatusCode));
        }
        activeCallConnected_ = false;
        localHold_ = remoteHold_ = false;
        inCall_ = false;
        callAudioActive_ = false;
        callVideoActive_ = false;
        callOnHold_ = false;
        incomingBanner_->setVisible(false);
        callStageStack_->setCurrentIndex(0);
        dtmfDrawer_->setVisible(false);
        audioDrawer_->setVisible(false);
        dtmfDrawerBtn_->setChecked(false);
        audioDrawerBtn_->setChecked(false);
        videoStage_->stopCallTimer();
        videoStage_->resetCallTimer();
        videoStage_->clearRemoteFrame();
        videoStage_->setRecording(false);
        recordingPath_.clear();
        videoStage_->setHudInfo(QStringLiteral("等待媒体"));
        dialPad_->setInCall(false);

        holdBtn_->blockSignals(true);
        holdBtn_->setChecked(false);
        holdBtn_->blockSignals(false);
        recordBtn_->blockSignals(true);
        recordBtn_->setChecked(false);
        recordBtn_->setText(QStringLiteral("录音"));
        recordBtn_->blockSignals(false);
        txVuBar_->setLevel(0.0f);
        rxVuBar_->setLevel(0.0f);
    } else {
        activeCallId_ = callId;
        inCall_ = true;
        callStageStack_->setCurrentIndex(1);
        if (active) {
            activeCallConnected_ = true;
            incomingCallId_ = -1;
            incomingBanner_->setVisible(false);
            videoStage_->startCallTimer();
        }
        dialPad_->setInCall(active);
        const QString displayState =
            callOnHold_ ? QStringLiteral("通话已保持 (Hold)")
                        : (active ? (callVideoActive_ ? QStringLiteral("视频通话中")
                                                      : QStringLiteral("语音通话中"))
                                  : QStringLiteral("%1 (%2)").arg(stateText).arg(sipStatusCode));
        videoStage_->setCallState(displayState, activePeerUri_, true, callVideoActive_, callOnHold_);
    }

    updateCallControlStates();
}

void MainWindow::onCallMediaStateChanged(int callId, bool audioActive, bool videoActive, bool localHold, bool remoteHold) {
    if (activeCallId_ >= 0 && callId != activeCallId_) {
        return;
    }
    callAudioActive_ = audioActive;
    callVideoActive_ = videoActive;
    localHold_ = localHold;
    remoteHold_ = remoteHold;
    const bool onHold = localHold || remoteHold;
    callOnHold_ = onHold;
    if (videoActive) {
        activeCallIsVideo_ = true;
    }

    holdBtn_->blockSignals(true);
    holdBtn_->setChecked(localHold);
    holdBtn_->blockSignals(false);

    if (inCall_) {
        const QString st = onHold ? (localHold ? QStringLiteral("本机已保持") : QStringLiteral("对方已保持"))
                                  : (videoActive ? QStringLiteral("视频通话中")
                                                 : QStringLiteral("语音通话中"));
        videoStage_->setCallState(st, activePeerUri_, true, videoActive, onHold);
    }
    updateCallControlStates();
}

void MainWindow::onInstantMessageReceived(const QString& fromUri,
                                          const QString& text,
                                          const QString& timestamp) {
    const QString senderUri = fromUri;
    const QString ownerKey = currentOwnerKey();
    const QString senderKey = extractPeerKey(senderUri);

    ChatMessageItem msg;
    msg.timestamp = timestamp.isEmpty()
                        ? QDateTime::currentDateTime().toString(QStringLiteral("HH:mm:ss"))
                        : timestamp;
    msg.ownerKey = ownerKey;
    msg.peerUri = senderUri;
    msg.outgoing = false;
    msg.text = text;
    msg.delivered = true;
    msg.deliveryState = 1;

    if (storage_) {
        storage_->addChatMessage(msg);
        saveStorage();
    }

    QString activeKey = extractPeerKey(imTargetEdit_ ? imTargetEdit_->text() : QString());
    if (activeKey.isEmpty() && !senderUri.isEmpty()) {
        imTargetEdit_->setText(senderUri);
        chatPeerTitleLabel_->setText(peerDisplayName(senderUri));
        activeKey = senderKey;
    }

    const bool viewingSenderNow = (currentPage_ == 2) && !senderKey.isEmpty() && (activeKey == senderKey);
    if (!viewingSenderNow && !senderKey.isEmpty()) {
        unreadByPeer_[senderKey] = unreadByPeer_.value(senderKey, 0) + 1;
        updateMessagesNavBadge();
    }

    refreshConversationsList();
    refreshChatView();
}

void MainWindow::onInstantMessageStatus(quintptr pendingId, const QString&, bool ok, const QString& reason) {
    if (storage_ && storage_->updateOutgoingMessageStatus(currentOwnerKey(), pendingId, ok, reason)) {
        saveStorage();
        refreshChatView();
        refreshConversationsList();
    }
}

void MainWindow::onSipPacketCaptured(const bupt::SipPacketRecord& record) {
    if (sipInspector_) {
        sipInspector_->appendPacket(record);
        sipCapture_->appendSignal(record);
    }
}

void MainWindow::onQosUpdated(const bupt::QosSnapshot& stats) {
    lastStats_ = stats;
    sipInspector_->updateMedia(stats, engine_->isVideoSending(), remoteFrames_);
    syncVideoControls();
    if (qosChart_) {
        qosChart_->pushSnapshot(stats);
    }
    if (videoStage_) {
        QStringList parts;
        if (!stats.video.codec.isEmpty()) {
            parts << stats.video.codec;
            if (!remoteSize_.isEmpty()) parts << QStringLiteral("%1×%2").arg(remoteSize_.width()).arg(remoteSize_.height());
            if (remoteFrames_) parts << QStringLiteral("已解码 %1 帧").arg(remoteFrames_);
        } else if (!stats.audio.codec.isEmpty()) {
            parts << stats.audio.codec;
        }
        if (stats.hasRtt) parts << QStringLiteral("RTT %1ms").arg(stats.rttMs, 0, 'f', 1);
        if (stats.iceActive) {
            parts << QStringLiteral("ICE");
        } else if (config_.p2pMode) {
            parts << QStringLiteral("P2P");
        }
        if (activeCallConnected_ && !callOnHold_ && !callAudioActive_) {
            parts.prepend(QStringLiteral("音频桥未接通"));
        } else {
            switch (engine_->audioRoute()) {
            case AudioRoute::WaveFile: parts << QStringLiteral("WAV 输入 · 不外放"); break;
            case AudioRoute::ClockOnly: parts.prepend(QStringLiteral("空声卡 · 本机无声")); break;
            case AudioRoute::NoDevice: parts.prepend(QStringLiteral("设备不可用 · 本机无声")); break;
            default: break;
            }
        }
        if (stats.noIncomingMedia() && activeCallConnected_ && !callOnHold_)
            parts = QStringList{QStringLiteral("暂未收到媒体，请检查对端或网络")};
        videoStage_->setHudInfo(parts.join(QStringLiteral(" · ")));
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
    if (settingsPage_) {
        settingsPage_->updateNatProbeResult(result);
    }
}

void MainWindow::onHeaderPresetActivated(int comboIdx) {
    const QString key = presetCombo_->itemData(comboIdx).toString();
    activatePresetByKey(key);
}

AccountConfig MainWindow::computerPreset(bool vps) const {
    // Saved roles win even when A leaves campus or B opens local dual.
    const auto fallback = config_.username == "3004" || !SipEngine::isOwnIpv4(AccountConfig::campusLanHost())
                              ? QStringLiteral("3004") : QStringLiteral("3001");
    return storage_->computerPreset(vps, fallback);
}

void MainWindow::activatePresetByKey(const QString& key) {
    if (localSession_->starting() || activeCallId_ >= 0 || incomingCallId_ >= 0 || engine_->currentCallId() >= 0) {
        updatePresetComboFromConfig();
        return;
    }
    if (key == "campus_lan" || key == "vps") {
        const auto next = computerPreset(key == "vps");
        if (next.isVps() && (next.password.isEmpty() || next.turnPass.isEmpty())) {
            updatePresetComboFromConfig();
            settingsPage_->loadConfig(next);
            selectPage(4);
            showNotice(QStringLiteral("本机尚未保存分机 %1 的 VPS 凭据。请填写 SIP 和 TURN 密码并勾选「记住密码」").arg(next.username));
            return;
        }
        if (applyNewConfig(next)) selectPage(0);
        return;
    }
    if (key == "local" && !externalServer_) {
        if (localSession_->port()) {
            startLocalPair(localSession_->port());
        } else {
            localSession_->startServer();
            refreshLocalState();
        }
        return;
    }
    AccountConfig nextCfg;
    const QString user = config_.username.isEmpty() ? QStringLiteral("3001") : config_.username;
    const QString pass = AccountConfig::demoPassword(user);

    if (key == QStringLiteral("p2p")) {
        // Re-selecting the current mode must preserve the chosen interface,
        // transport and actual port (including a system-assigned port).
        if (config_.p2pMode && engine_->isInitialized()) {
            refreshSceneGuide(true);
            return;
        }
        nextCfg = config_.p2pMode ? config_ : AccountConfig::p2pDirectPreset(user, AccountConfig::defaultP2pPort(user));
        nextCfg.profileName = config_.profileName;
        nextCfg.copyMediaFrom(config_);
        if (applyNewConfig(nextCfg)) {
            showNotice(QStringLiteral("P2P 已监听 %1，请与对方交换 SIP 地址").arg(engine_->localSipUri()));
        }
        return;
    } else if (key == QStringLiteral("lan")) {
        // The detected interface belongs to this computer, not necessarily
        // the registrar. Do not register or tear down the live account on preview.
        updatePresetComboFromConfig();
        selectPage(4);
        if (activeSceneKey(config_) != "lan" ||
            (!registered_ && user == "3004" && SipEngine::isOwnIpv4(config_.registrarHost))) {
            settingsPage_->prepareLan(false, customLanHost_ ? rememberedLanHost_ : QString(),
                                      customLanHost_ ? rememberedLocalPort_ : 5060);
        }
        return;
    } else if (key == QStringLiteral("bupt")) {
        const bool isLocalDemoExt = (user == QStringLiteral("3001") || user == QStringLiteral("3002") ||
                                     user == QStringLiteral("3003") || user == QStringLiteral("3004") ||
                                     user == QStringLiteral("3006"));
        nextCfg = AccountConfig::buptCampusPreset(isLocalDemoExt ? QStringLiteral("3005") : user);
    } else {
        nextCfg = AccountConfig::localServerPreset(user, pass, 0, rememberedLocalPort_, rememberedTurnPort_);
        nextCfg.localAddress = QStringLiteral("127.0.0.1");
    }
    nextCfg.profileName = config_.profileName;
    nextCfg.copyMediaFrom(config_);
    if (key == QStringLiteral("bupt") || (!nextCfg.p2pMode && pass.isEmpty())) {
        updatePresetComboFromConfig();
        settingsPage_->loadConfig(nextCfg);
        selectPage(4);
        showNotice(QStringLiteral("请填写该服务器的分机和密码，保存后才会切换"));
        return;
    }
    if (applyNewConfig(nextCfg) && key == "local" && user == "3001" && !controlPort_) {
        // Explicit classroom scripts already own the proxy and normally 3002.
        localSession_->openPeer(storage_->dataDirectory(), "3002", nextCfg.registrarPort, 0);
    }
}

void MainWindow::onStartCall(const QString& rawUri, bool withVideo) {
    if (awaitingMode_ || localSession_->starting()) {
        showNotice(localSession_->starting() ? QStringLiteral("正在启动本地双端，请稍候")
                                             : QStringLiteral("请先在右上角选择通话模式"));
        return;
    }
    if (!engine_ || activeCallId_ >= 0 || engine_->currentCallId() >= 0) {
        showNotice(QStringLiteral("请先结束当前通话"));
        return;
    }
    const QString uri = normalizeSipUri(rawUri);
    if (uri.isEmpty() || isSelfPeerUri(uri)) {
        showNotice(QStringLiteral("请填写对方 SIP 地址。直连请包含 IP 和端口"));
        return;
    }
    sipCapture_->beforeDial(uri);
    const int cid = engine_->makeCall(uri, withVideo);
    if (cid >= 0) {
        resetCallStats();
        activePeerUri_ = uri;
        activeCallDirection_ = QStringLiteral("呼出");
        activeCallIsVideo_ = withVideo;
        activeCallConnected_ = false;
        selectChatPeer(uri, false);
        activeCallId_ = cid;
        inCall_ = true;
        selectPage(0);
        callStageStack_->setCurrentIndex(1);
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
    withVideo = withVideo && activeCallIsVideo_ && config_.enableVideo;
    if (!engine_->answerCall(incomingCallId_, withVideo)) return;
    activeCallIsVideo_ = withVideo;
    incomingBanner_->setVisible(false);
    callStageStack_->setCurrentIndex(1);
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
    const QSignalBlocker block(holdBtn_);
    holdBtn_->setChecked(localHold_);
}

void MainWindow::onMicMuteToggled(bool checked) {
    if (engine_) {
        engine_->setMicMuted(checked);
    }
    micMuteBtn_->setText(checked ? QStringLiteral("已静音") : QStringLiteral("静音"));
}

void MainWindow::onVideoToggleClicked(bool checked) {
    if (engine_ && activeCallConnected_ && engine_->setVideoSending(activeCallId_, checked)) {
        engine_->togglePreview(checked);
        if (checked && engine_->videoUpgradePending())
            showNotice(engine_->isRegistered() || !config_.isVps()
                           ? QStringLiteral("正在建立视频通道，语音继续。再次点击可取消")
                           : QStringLiteral("正在恢复注册，成功后将自动开启视频"));
    }
    syncVideoControls();
}

void MainWindow::onCycleVideoSource() {
    const QString cur = config_.videoSourceMode.trimmed().toLower();
    QString next;
    if (cur == QStringLiteral("studio") || (cur == QStringLiteral("auto") && config_.useColorbarSource)) {
        next = QStringLiteral("camera");
    } else if (cur == QStringLiteral("camera") || cur == QStringLiteral("auto")) {
        next = QStringLiteral("colorbar");
    } else {
        next = QStringLiteral("studio");
    }
    if (!engine_ || !engine_->setVideoSourceMode(next)) return;
    config_.videoSourceMode = next;
    config_.useColorbarSource = (next != QStringLiteral("camera"));
    syncVideoControls();
    if (settingsPage_) {
        settingsPage_->loadConfig(config_);
    }
    if (storage_) {
        storage_->setAccountConfig(config_);
        saveStorage();
    }
}

void MainWindow::onRecordToggled(bool checked) {
    changeRecording(checked, checked ? defaultRecordingPath() : QString());
}

bool MainWindow::changeRecording(bool enabled, const QString& path) {
    bool accepted = false;
    if (enabled) {
        accepted = activeCallConnected_ && callAudioActive_ && activeCallId_ >= 0 &&
                   engine_->startCallRecording(activeCallId_, path);
        if (accepted) recordingPath_ = path;
    } else {
        engine_->stopCallRecording();
        accepted = !engine_->isRecording();
        if (accepted && !recordingPath_.isEmpty()) {
            const QFileInfo file(recordingPath_);
            showNotice(file.size() > 44 ? QStringLiteral("录音已写入 %1").arg(QDir::toNativeSeparators(file.absoluteFilePath()))
                                        : QStringLiteral("未检测到有效录音，请检查媒体和保存目录"));
            recordingPath_.clear();
        }
    }
    const bool recording = engine_->isRecording();
    videoStage_->setRecording(recording);
    const QSignalBlocker block(recordBtn_);
    recordBtn_->setChecked(recording);
    recordBtn_->setText(recording ? QStringLiteral("停止录音") : QStringLiteral("录音"));
    // A recording may be stopped during hold but cannot restart until resume.
    recordBtn_->setEnabled(activeCallConnected_ && (callAudioActive_ || recording));
    return accepted;
}

void MainWindow::onSendDtmf(const QString& digits) {
    if (!engine_ || activeCallId_ < 0 || digits.isEmpty()) {
        return;
    }
    if (engine_->sendDtmf(activeCallId_, digits)) {
        if (dialPad_) {
            dialPad_->showDtmfFeedback(digits);
        }
        if (dtmfDrawerLabel_) {
            dtmfDrawerLabel_->setText(QStringLiteral("已发送 DTMF: %1").arg(digits));
        }
    }
}

void MainWindow::onSendImClicked() {
    if (sendInstantMessageTo(imTargetEdit_->text(), imInputEdit_->text())) {
        imInputEdit_->clear();
    }
}

bool MainWindow::sendInstantMessageTo(const QString& rawUri, const QString& rawText) {
    if (awaitingMode_ || localSession_->starting()) {
        showNotice(localSession_->starting() ? QStringLiteral("正在启动本地双端，请稍候")
                                             : QStringLiteral("请先在右上角选择通话模式"));
        return false;
    }
    const QString text = rawText.trimmed();
    const QString target = normalizeSipUri(rawUri);
    if (text.isEmpty() || target.isEmpty() || !engine_) {
        return false;
    }
    if (text.toUtf8().size() > 3072) {
        showNotice(QStringLiteral("单条消息最多 3072 个 UTF-8 字节，请拆分发送"));
        return false;
    }
    const quintptr token = nextMessageId_++;
    sipCapture_->beforeDial(target);
    const bool ok = engine_->sendInstantMessage(target, text, token);
    ChatMessageItem item;
    item.pendingId = ok ? token : 0;
    item.timestamp = QDateTime::currentDateTime().toString(QStringLiteral("HH:mm:ss"));
    item.ownerKey = currentOwnerKey();
    item.peerUri = target;
    item.outgoing = true;
    item.text = text;
    item.delivered = false;
    item.deliveryState = ok ? 0 : 2;
    item.statusReason = ok ? QString() : QStringLiteral("发送失败");
    if (storage_) {
        storage_->addChatMessage(item);
        saveStorage();
    }
    if (imTargetEdit_) {
        imTargetEdit_->setText(target);
    }
    chatPeerTitleLabel_->setText(peerDisplayName(target));
    markPeerRead(extractPeerKey(target));
    refreshConversationsList();
    refreshChatView();
    return ok;
}

void MainWindow::onAddContactClicked() {
    QDialog dlg(this);
    dlg.setWindowTitle(QStringLiteral("添加联系人"));
    dlg.setMinimumWidth(400);
    auto* root = new QVBoxLayout(&dlg);
    root->setContentsMargins(20, 18, 20, 18);
    root->setSpacing(14);
    auto* form = new QFormLayout();
    form->setVerticalSpacing(10);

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
    cancelBtn->setProperty("btnRole", "ghost");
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
            saveStorage();
            refreshContactsList();
            refreshConversationsList();
        }
    }
}

void MainWindow::onDeleteContactClicked() {
    auto* item = contactsList_->currentItem();
    if (!item || !storage_) {
        return;
    }
    const int storageIdx = item->data(Qt::UserRole + 2).toInt();
    if (storage_->removeContactAt(storageIdx)) {
        saveStorage();
        refreshContactsList();
        refreshConversationsList();
    }
}

void MainWindow::refreshContactsList() {
    if (!contactsList_ || !storage_) {
        return;
    }
    contactsList_->clear();
    const QString query = contactSearchEdit_ ? contactSearchEdit_->text().trimmed() : QString();
    const auto contacts = storage_->contacts();

    const QColor avBg = darkTheme_ ? QColor(30, 58, 138, 130) : QColor(238, 243, 251);
    const QColor avFg = darkTheme_ ? QColor(147, 197, 253) : QColor(27, 75, 156);

    for (int i = 0; i < contacts.size(); ++i) {
        const auto& c = contacts[i];
        if (!query.isEmpty() && !c.name.contains(query, Qt::CaseInsensitive) &&
            !c.sipUri.contains(query, Qt::CaseInsensitive) &&
            !c.group.contains(query, Qt::CaseInsensitive)) {
            continue;
        }
        auto* item = new QListWidgetItem(contactsList_);
        item->setData(Qt::UserRole, c.sipUri);
        item->setData(Qt::UserRole + 2, i);
        item->setSizeHint(QSize(0, 56));

        auto* rowW = new QWidget(contactsList_);
        auto* h = new QHBoxLayout(rowW);
        h->setContentsMargins(10, 6, 10, 6);
        h->setSpacing(10);

        h->addWidget(new AvatarCircle(makeInitials(c.name), avBg, avFg, rowW));

        auto* info = new QVBoxLayout();
        info->setSpacing(1);
        auto* nameLbl = new QLabel(c.name, rowW);
        QFont nf = nameLbl->font();
        nf.setBold(true);
        nameLbl->setFont(nf);
        auto* uriLbl = new QLabel(c.sipUri, rowW);
        uriLbl->setProperty("mono", true);
        uriLbl->setProperty("role", "caption");
        info->addWidget(nameLbl);
        info->addWidget(uriLbl);
        h->addLayout(info, 1);

        auto* vBtn = new QPushButton(QStringLiteral("语音"), rowW);
        vBtn->setProperty("btnRole", "subtle");
        vBtn->setFixedHeight(28);
        connect(vBtn, &QPushButton::clicked, this, [this, uri = c.sipUri]() { onStartCall(uri, false); });

        auto* vidBtn = new QPushButton(QStringLiteral("视频"), rowW);
        vidBtn->setProperty("btnRole", "chip");
        vidBtn->setFixedHeight(28);
        connect(vidBtn, &QPushButton::clicked, this, [this, uri = c.sipUri]() { onStartCall(uri, true); });

        h->addWidget(vBtn);
        h->addWidget(vidBtn);

        contactsList_->addItem(item);
        contactsList_->setItemWidget(item, rowW);
    }
}

void MainWindow::refreshHistoryList() {
    if (!historyList_ || !storage_) {
        return;
    }
    historyList_->clear();
    const QString query = contactSearchEdit_ ? contactSearchEdit_->text().trimmed() : QString();
    const auto list = storage_->callHistory();

    for (const auto& h : list) {
        if (!query.isEmpty() && !h.peerUri.contains(query, Qt::CaseInsensitive)) {
            continue;
        }
        auto* item = new QListWidgetItem(historyList_);
        item->setData(Qt::UserRole, h.peerUri);
        item->setData(Qt::UserRole + 1, h.isVideo);
        item->setSizeHint(QSize(0, 56));

        auto* rowW = new QWidget(historyList_);
        auto* lay = new QHBoxLayout(rowW);
        lay->setContentsMargins(10, 6, 10, 6);
        lay->setSpacing(10);

        const QString badgeTxt = (h.direction == QStringLiteral("呼出"))
                                     ? QStringLiteral("呼出")
                                     : (h.direction == QStringLiteral("呼入") ? QStringLiteral("呼入")
                                                                              : QStringLiteral("未接"));
        auto* dirPill = new QLabel(badgeTxt, rowW);
        setPillStyle(dirPill, h.direction == QStringLiteral("未接") ? "danger"
                                                                     : (h.direction == QStringLiteral("呼入") ? "online" : "info"));

        auto* info = new QVBoxLayout();
        info->setSpacing(1);
        auto* peerLbl = new QLabel(h.peerUri, rowW);
        peerLbl->setProperty("mono", true);
        auto* metaLbl = new QLabel(QStringLiteral("%1 · 时长 %2 · %3")
                                       .arg(h.isVideo ? QStringLiteral("视频通话") : QStringLiteral("语音通话"),
                                            formatDurationSec(h.durationSec),
                                            h.timestamp),
                                   rowW);
        metaLbl->setProperty("role", "caption");
        info->addWidget(peerLbl);
        info->addWidget(metaLbl);

        auto* redialBtn = new QPushButton(QStringLiteral("回拨"), rowW);
        redialBtn->setProperty("btnRole", "ghost");
        redialBtn->setFixedHeight(28);
        connect(redialBtn, &QPushButton::clicked, this,
                [this, uri = h.peerUri, isVid = h.isVideo]() { onStartCall(uri, isVid); });

        lay->addWidget(dirPill);
        lay->addLayout(info, 1);
        lay->addWidget(redialBtn);

        historyList_->addItem(item);
        historyList_->setItemWidget(item, rowW);
    }
}

void MainWindow::refreshConversationsList() {
    if (!convList_ || !storage_) {
        return;
    }
    convList_->blockSignals(true);
    convList_->clear();

    // Gather unique conversation peers ONLY for the currently logged-in account
    struct ConvEntry {
        QString key;
        QString uri;
        QString name;
        QString preview;
        QString time;
        int unread = 0;
    };
    QList<ConvEntry> entries;
    auto findIdx = [&](const QString& key) -> int {
        for (int i = 0; i < entries.size(); ++i) {
            if (entries[i].key == key) {
                return i;
            }
        }
        return -1;
    };

    const QString ownerKey = currentOwnerKey();
    const auto msgs = storage_->chatMessagesForAccount(ownerKey);
    for (int i = msgs.size() - 1; i >= 0; --i) {
        const auto& m = msgs[i];
        const QString key = extractPeerKey(m.peerUri);
        if (key.isEmpty() || findIdx(key) >= 0) {
            continue;
        }
        const QString previewText = m.outgoing ? (QStringLiteral("我: ") + m.text) : m.text;
        QString display = peerDisplayName(m.peerUri);
        if (isSelfPeerUri(m.peerUri)) {
            display += QStringLiteral(" (本机)");
        }
        entries.push_back({key, m.peerUri, display, previewText, m.timestamp, unreadByPeer_.value(key, 0)});
    }
    for (const auto& c : storage_->contacts()) {
        if (isSelfPeerUri(c.sipUri)) {
            continue;  // Never seed self into conversation list by default
        }
        const QString key = extractPeerKey(c.sipUri);
        if (key.isEmpty() || findIdx(key) >= 0) {
            continue;
        }
        entries.push_back({key, c.sipUri, c.name, c.sipUri, QString(), unreadByPeer_.value(key, 0)});
    }

    const QColor avBg = darkTheme_ ? QColor(30, 58, 138, 130) : QColor(238, 243, 251);
    const QColor avFg = darkTheme_ ? QColor(147, 197, 253) : QColor(27, 75, 156);
    const QString activeKey = extractPeerKey(imTargetEdit_ ? imTargetEdit_->text() : QString());

    for (const auto& e : entries) {
        auto* item = new QListWidgetItem(convList_);
        item->setData(Qt::UserRole, e.uri);
        item->setData(Qt::UserRole + 1, e.key);
        item->setSizeHint(QSize(0, 58));

        auto* rowW = new QWidget(convList_);
        auto* h = new QHBoxLayout(rowW);
        h->setContentsMargins(8, 6, 8, 6);
        h->setSpacing(10);

        h->addWidget(new AvatarCircle(makeInitials(e.name), avBg, avFg, rowW));

        auto* col = new QVBoxLayout();
        col->setSpacing(2);
        auto* top = new QHBoxLayout();
        auto* nLbl = new QLabel(e.name, rowW);
        QFont nf = nLbl->font();
        nf.setBold(true);
        nLbl->setFont(nf);
        auto* tLbl = new QLabel(e.time, rowW);
        tLbl->setProperty("role", "caption");
        top->addWidget(nLbl, 1);
        top->addWidget(tLbl);

        auto* bottom = new QHBoxLayout();
        bottom->setSpacing(6);
        auto* prevLbl = new QLabel(e.preview, rowW);
        prevLbl->setProperty("role", "caption");
        prevLbl->setMaximumWidth(e.unread > 0 ? 148 : 180);
        bottom->addWidget(prevLbl, 1);

        if (e.unread > 0) {
            auto* badge = new QLabel(e.unread > 99 ? QStringLiteral("99+") : QString::number(e.unread), rowW);
            badge->setAlignment(Qt::AlignCenter);
            badge->setMinimumWidth(18);
            badge->setFixedHeight(18);
            badge->setStyleSheet(QStringLiteral(
                "background:#DC2626;color:#FFFFFF;border-radius:9px;"
                "padding:0 5px;font-size:10px;font-weight:700;"));
            bottom->addWidget(badge);
        }

        col->addLayout(top);
        col->addLayout(bottom);
        h->addLayout(col, 1);

        convList_->addItem(item);
        convList_->setItemWidget(item, rowW);
        if (e.key == activeKey) {
            convList_->setCurrentItem(item);
        }
    }
    convList_->blockSignals(false);
}

void MainWindow::refreshChatView() {
    if (!chatView_) {
        return;
    }
    const QString textCol = darkTheme_ ? QStringLiteral("#F1F5F9") : QStringLiteral("#111827");
    const QString mutedCol = darkTheme_ ? QStringLiteral("#94A3B8") : QStringLiteral("#6B7280");
    const QString failCol = darkTheme_ ? QStringLiteral("#F87171") : QStringLiteral("#DC2626");
    const QString inBg = darkTheme_ ? QStringLiteral("#1F2D45") : QStringLiteral("#EDF2F7");
    const QString outBg = darkTheme_ ? QStringLiteral("#2563EB") : QStringLiteral("#1B4B9C");

    const QString rawTarget = imTargetEdit_ ? imTargetEdit_->text() : QString();
    const QString activeUri = normalizeSipUri(rawTarget);
    const QString activeKey = extractPeerKey(activeUri);
    QString peerTitle = peerDisplayName(activeUri);
    if (!activeUri.isEmpty() && isSelfPeerUri(activeUri)) {
        peerTitle += QStringLiteral(" (本机)");
    }
    if (chatPeerTitleLabel_ && !peerTitle.isEmpty()) {
        chatPeerTitleLabel_->setText(peerTitle);
    }

    QString html = QStringLiteral(
                       "<html><body style='font-family:PingFang SC,Microsoft YaHei UI,sans-serif;"
                       "font-size:13px;color:%1;margin:8px;'>")
                       .arg(textCol);

    const auto msgs = (storage_ && !activeKey.isEmpty())
                          ? storage_->chatMessagesForPeer(currentOwnerKey(), activeKey,
                                                          config_.registrarHost, config_.registrarPort)
                          : QList<ChatMessageItem>{};
    if (msgs.isEmpty()) {
        const QString whoEsc = (peerTitle.isEmpty() ? QStringLiteral("该联系人") : peerTitle).toHtmlEscaped();
        html += QStringLiteral(
                    "<div style='text-align:center;color:%1;margin-top:64px;'>"
                    "与 %2 暂无消息记录 · 可在下方输入内容发送 RFC 3428 SIP MESSAGE</div>")
                    .arg(mutedCol, whoEsc);
    } else {
        for (const auto& m : msgs) {
            const QString escaped =
                m.text.toHtmlEscaped().replace(QLatin1Char('\n'), QStringLiteral("<br/>"));
            if (m.outgoing) {
                QString statusHtml;
                if (m.deliveryState == 1) {
                    statusHtml = QStringLiteral("已确认 (2xx)");
                } else if (m.deliveryState == 3) {
                    statusHtml = QStringLiteral("结果未知");
                } else if (m.deliveryState == 2) {
                    const QString reasonEsc = m.statusReason.trimmed().isEmpty()
                                                  ? QStringLiteral("发送失败")
                                                  : QStringLiteral("发送失败 (%1)").arg(m.statusReason.toHtmlEscaped());
                    statusHtml = QStringLiteral("<span style='color:%1;'>%2</span>").arg(failCol, reasonEsc);
                } else {
                    statusHtml = QStringLiteral("发送中");
                }
                html += QStringLiteral(
                            "<table width='100%' cellspacing='0' cellpadding='4'><tr>"
                            "<td width='18%'></td>"
                            "<td align='right'>"
                            "<div style='font-size:11px;color:%1;margin-bottom:4px;'>我 · %2 · %3</div>"
                            "<table cellspacing='0' cellpadding='9'><tr>"
                            "<td style='background-color:%4;color:#FFFFFF;'>%5</td>"
                            "</tr></table>"
                            "</td></tr></table>")
                            .arg(mutedCol, m.timestamp.toHtmlEscaped(), statusHtml, outBg, escaped);
            } else {
                const QString senderLabel = peerDisplayName(m.peerUri).toHtmlEscaped();
                html += QStringLiteral(
                            "<table width='100%' cellspacing='0' cellpadding='4'><tr>"
                            "<td align='left'>"
                            "<div style='font-size:11px;color:%1;margin-bottom:4px;'>%2 · %3</div>"
                            "<table cellspacing='0' cellpadding='9'><tr>"
                            "<td style='background-color:%4;color:%5;'>%6</td>"
                            "</tr></table>"
                            "</td><td width='18%'></td></tr></table>")
                            .arg(mutedCol, senderLabel, m.timestamp.toHtmlEscaped(), inBg, textCol, escaped);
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
    const QString localUri = engine_ ? engine_->localSipUri() : QString();
    const int port = engine_ ? engine_->boundSipPort() : config_.localUdpPort;

    const bool pending = engine_ && engine_->registrationPending();
    if (localSession_->starting()) {
        regStatusPill_->setText(QStringLiteral("● 正在启动本地双端"));
        setPillStyle(regStatusPill_, "ringing");
    } else if (awaitingMode_) {
        regStatusPill_->setText(currentPage_ == 4 && settingsPage_->hasLanDraft()
                                    ? QStringLiteral("● 待保存") : QStringLiteral("● 待选择模式"));
        setPillStyle(regStatusPill_, "offline");
    } else if (!engineInitialized_ && !lastError_.isEmpty()) {
        regStatusPill_->setText(QStringLiteral("● 引擎异常"));
        setPillStyle(regStatusPill_, "danger");
    } else if (config_.p2pMode && engineInitialized_) {
        regStatusPill_->setText(QStringLiteral("● P2P 直连 · %1:%2").arg(config_.username).arg(port));
        setPillStyle(regStatusPill_, "p2p");
    } else if (engine_->registrationExpired() && !unregistering_) {
        const QString why = lastRegReason_.contains("已断开") ? QStringLiteral("TCP 断开") :
                            lastRegReason_.contains("网络地址") ? QStringLiteral("网络已变更") :
                            lastRegStatusCode_ == 403 ? QStringLiteral("注册失效") : QStringLiteral("注册已过期");
        const QString step = pending ? (engine_->registrationChallenged() ? QStringLiteral("等鉴权确认") : QStringLiteral("重新注册中")) +
                                       QStringLiteral(" %1s").arg(engine_->registrationWaitSeconds())
                                    : config_.isVps() && (lastRegStatusCode_ == 408 || !lastRegStatusCode_)
                                         ? QStringLiteral("自动重连") : QStringLiteral("请重新注册");
        regStatusPill_->setText(QStringLiteral("● %1 · %2").arg(why, step));
        setPillStyle(regStatusPill_, "danger");
    } else if (pending) {
        const int seconds = engine_->registrationWaitSeconds();
        const bool renewal = engine_->isRegistered();
        QString state = unregistering_ ? QStringLiteral("注销中") :
                        renewal ? QStringLiteral("续注册中") : QStringLiteral("注册中");
        if (seconds >= 4 && !unregistering_) {
            state = engine_->registrationChallenged() ? QStringLiteral("等待服务器鉴权确认")
                                                      : QStringLiteral("等待服务器回复注册");
        }
        regStatusPill_->setText(QStringLiteral("● %1 %2s · %3").arg(state).arg(seconds)
            .arg(renewal ? QStringLiteral("剩 %1s").arg(engine_->registrationSecondsLeft()) : config_.username));
        setPillStyle(regStatusPill_, "ringing");
    } else if (engine_->isRegistered() && lastRegStatusCode_ == 408) {
        regStatusPill_->setText(QStringLiteral("● 续注册超时 · 剩 %1s · 重试中").arg(engine_->registrationSecondsLeft()));
        setPillStyle(regStatusPill_, "ringing");
    } else if (engine_->isRegistered()) {
        const QString hostText = config_.isVps() ? QStringLiteral("VPS") :
                                 config_.registrarPort > 0 && config_.registrarPort != 5060
                                     ? QStringLiteral("%1:%2").arg(config_.registrarHost).arg(config_.registrarPort)
                                     : config_.registrarHost;
        regStatusPill_->setText(QStringLiteral("● 已注册 %1@%2 · %3s").arg(config_.username, hostText)
                                .arg(engine_->registrationSecondsLeft()));
        setPillStyle(regStatusPill_, "online");
    } else if (engineInitialized_ && config_.password.isEmpty()) {
        regStatusPill_->setText(QStringLiteral("● 待填密码 · %1").arg(config_.username));
        setPillStyle(regStatusPill_, "offline");
    } else if (lastRegStatusCode_ >= 300 || (!lastRegStatusCode_ && !lastRegReason_.isEmpty())) {
        regStatusPill_->setText(lastRegStatusCode_ == 408 ? QStringLiteral("● 注册超时 (408)") :
                                lastRegStatusCode_ ? QStringLiteral("● 注册失败 (%1)").arg(lastRegStatusCode_)
                                                   : QStringLiteral("● 注册连接失败"));
        setPillStyle(regStatusPill_, "danger");
    } else if (engineInitialized_) {
        regStatusPill_->setText(QStringLiteral("● 未注册 · %1").arg(config_.username));
        setPillStyle(regStatusPill_, "offline");
    } else {
        regStatusPill_->setText(QStringLiteral("● 初始化中"));
        setPillStyle(regStatusPill_, "ringing");
    }

    const QString uriText = localUri.isEmpty() ? QStringLiteral("尚未监听") : localUri;
    QString hint = lastRegReason_;
    if (pending) {
        hint = unregistering_ ? QStringLiteral("已发送注销请求，等待确认") :
               engine_->registrationChallenged() ? QStringLiteral("已收到鉴权请求，等待服务器确认分机和有效期") :
               QStringLiteral("已发起 SIP REGISTER，等待服务器响应");
        if (config_.isVps() && !unregistering_)
            hint += QStringLiteral("。无响应约 18 秒后自动重试，请勿重复点击");
    } else if (engine_->isRegistered()) {
        hint = QStringLiteral("注册剩余 %1 秒。客户端会提前续注册").arg(engine_->registrationSecondsLeft());
    }
    regStatusPill_->setToolTip(QStringLiteral("本机 %1\nSIP %2:%3 · %4\n%5")
        .arg(uriText, config_.registrarHost).arg(config_.registrarPort)
        .arg(config_.useTcp ? QStringLiteral("TCP") : QStringLiteral("UDP"), hint));
    if (idleLocalUriLabel_) {
        idleLocalUriLabel_->setText(QStringLiteral("本机: %1").arg(uriText));
    }
    if (videoStage_) {
        videoStage_->setLocalEndpointHint(uriText);
    }
    if (reregisterBtn_) {
        reregisterBtn_->setEnabled(engineInitialized_ && !config_.p2pMode && !config_.password.isEmpty() &&
                                   !pending && !localSession_->starting());
    }
}

QString MainWindow::currentSourceDisplayName() const {
    if (!config_.enableVideo) return QStringLiteral("视频未启用");
    if (engine_ && engine_->isInitialized()) {
        if (!engine_->isPreviewActive()) return QStringLiteral("预览已关闭");
        const auto realName = engine_->videoSourceName();
        if (!realName.isEmpty()) return realName;
    }
    const QString m = config_.videoSourceMode.trimmed().toLower();
    if (m == QStringLiteral("studio") || (m == QStringLiteral("auto") && config_.useColorbarSource)) {
        return QStringLiteral("BUPT Studio Cam");
    }
    if (m == QStringLiteral("colorbar")) {
        return QStringLiteral("Colorbar 彩条");
    }
    return QStringLiteral("真实摄像头");
}

void MainWindow::refreshVideoSourceLabels() {
    const QString name = currentSourceDisplayName();
    if (videoStage_) {
        videoStage_->setLocalSourceLabel(QStringLiteral("本地 · %1").arg(name));
    }
    if (idleSourceLabel_) {
        idleSourceLabel_->setText(QStringLiteral("当前视频源: %1").arg(name));
    }
    if (sourceToggleBtn_) {
        if (!engine_->isPreviewActive()) {
            sourceToggleBtn_->setText(QStringLiteral("切换源"));
            return;
        }
        const QString shortTag = (name.contains(QStringLiteral("Studio")))
                                     ? QStringLiteral("Studio")
                                     : (name.contains(QStringLiteral("彩条"))
                                            ? QStringLiteral("彩条")
                                            : QStringLiteral("摄像头"));
        sourceToggleBtn_->setText(QStringLiteral("源: %1").arg(shortTag));
    }
}

void MainWindow::showNotice(const QString& message) {
    if (!notice_) {
        notice_ = new QLabel(this);
        notice_->setTextFormat(Qt::PlainText);
        notice_->setAttribute(Qt::WA_TransparentForMouseEvents);
        notice_->setStyleSheet(QStringLiteral("background:#253650;color:white;border-radius:7px;padding:9px 16px;"));
        noticeTimer_ = new QTimer(this);
        noticeTimer_->setSingleShot(true);
        connect(noticeTimer_, &QTimer::timeout, notice_, &QWidget::hide);
    }
    notice_->setText(notice_->fontMetrics().elidedText(message.simplified(), Qt::ElideRight, width() - 150));
    notice_->adjustSize();
    notice_->move((width() - notice_->width()) / 2, 56);
    notice_->raise();
    notice_->show();
    noticeTimer_->start(3600);
}

bool MainWindow::saveStorage() {
    if (!storage_ || !engineInitialized_) return false;
    if (storage_->save()) return true;
    showNotice(QStringLiteral("无法保存本机配置或记录，请检查文件权限和磁盘空间"));
    return false;
}

void MainWindow::resetCallStats() {
    ++callGeneration_;
    if (notice_) notice_->hide();
    lastStats_ = {};
    remoteFrames_ = 0;
    remoteSize_ = {};
    lastCallStatus_ = 0;
    receivedDtmf_.clear();
    dtmfTransport_.clear();
    dtmfDrawerLabel_->setText(QStringLiteral("DTMF"));
    qosChart_->clear();
    sipInspector_->resetMedia();
}

void MainWindow::syncDialTargets() {
    demoExtensions_->setVisible(!config_.isVps());
    if (awaitingMode_) {
        idleUriEdit_->clear();
        idleUriEdit_->setPlaceholderText(QStringLiteral("请先在右上角选择通话模式"));
        quickExtension_->hide();
        quickLanComputer_->hide();
        quickIvr_->hide();
        dialPad_->setServerContext({}, {}, false);
        dialPad_->setTargetUri({});
        return;
    }
    const QString mode = activeSceneKey(config_);
    const bool paired = config_.isCampusLan() || config_.isVps();
    const bool isLan = paired || mode == "lan";
    const bool isB = config_.username == QStringLiteral("3002");
    const QString peer = isLan
                             ? (config_.username == QStringLiteral("3003") ? QStringLiteral("3001") : QStringLiteral("3003"))
                             : (isB ? QStringLiteral("3001") : QStringLiteral("3002"));
    const QString lanComputer = (config_.username == QStringLiteral("3004"))
                                ? QStringLiteral("3001")
                                : QStringLiteral("3004");
    const bool demo = !config_.p2pMode && config_.registrarHost != QStringLiteral("10.105.240.15");
    const QString ext = demo ? dialUri(peer, config_) : QString();
    const QString computerUri = isLan ? dialUri(lanComputer, config_) : QString();
    const QString ivr = config_.p2pMode || config_.isVps() ? QString() : dialUri(QStringLiteral("12345"), config_);
    quickExtension_->setText(isLan ? (peer == QStringLiteral("3003") ? QStringLiteral("手机 3003") : QStringLiteral("主机 3001"))
                                   : (QStringLiteral("分机 ") + peer));
    quickExtension_->setVisible(demo && !config_.isVps());
    quickExtension_->setToolTip(ext);
    if (quickLanComputer_) {
        quickLanComputer_->setText(lanComputer == QStringLiteral("3004") ? QStringLiteral("电脑端 3004") : QStringLiteral("主机 3001"));
        quickLanComputer_->setVisible(isLan && !computerUri.isEmpty());
        quickLanComputer_->setToolTip(computerUri);
    }
    quickIvr_->setVisible(!ivr.isEmpty());
    quickIvr_->setToolTip(ivr);
    idleUriEdit_->setPlaceholderText(config_.p2pMode ? QStringLiteral("粘贴对方复制的完整 SIP 地址")
                                                     : QStringLiteral("请输入分机号或完整 SIP URI"));
    // A local binding tells us nothing about the other endpoint.
    const bool computerPair = paired || (isLan && demo && config_.enableIce && config_.enableTurn &&
                                         config_.forceRelay && AccountConfig::isComputerUser(config_.username));
    const QString target = computerPair ? computerUri : (demo ? ext : ivr);
    idleUriEdit_->setText(target);
    dialPad_->setServerContext(computerPair ? computerUri : ext, ivr, config_.p2pMode);
    dialPad_->setTargetUri(target);
}

void MainWindow::syncVideoControls() {
    const bool preview = engine_ && engine_->isPreviewActive();
    const QSignalBlocker previewBlock(idlePreviewToggleBtn_);
    idlePreviewToggleBtn_->setChecked(preview);
    idlePreviewToggleBtn_->setText(preview ? QStringLiteral("关闭预览") : QStringLiteral("开启预览"));
    videoStage_->setPreviewActive(preview);
    idlePreviewWidget_->setPreviewEnabled(preview);
    localVideoSending_ = activeCallConnected_ && engine_ && engine_->isVideoSending();
    const QSignalBlocker sendingBlock(videoToggleBtn_);
    const bool waiting = engine_ && engine_->videoUpgradePending();
    videoToggleBtn_->setChecked(localVideoSending_ || waiting);
    videoToggleBtn_->setText(waiting ? QStringLiteral("开启中…") :
                             localVideoSending_ ? QStringLiteral("视频开") : QStringLiteral("视频关"));
    videoToggleBtn_->setToolTip(waiting ? QStringLiteral("正在协商视频，点击取消。语音保持接通")
                                         : QStringLiteral("开启或关闭本机视频"));
    refreshVideoSourceLabels();
}

void MainWindow::refreshAudioRoute() {
    const auto route = engine_->audioRoute();
    const bool device = route == AudioRoute::System;
    const bool file = route == AudioRoute::WaveFile;
    const bool input = device || file;
    QString detail;
    switch (route) {
    case AudioRoute::System:
        detail = QStringLiteral("系统默认录音与播放设备。接通后请戴耳机确认双方声音。");
        break;
    case AudioRoute::ClockOnly:
        detail = QStringLiteral("空声卡只提供时钟，本机不采集也不播放声音。");
        break;
    case AudioRoute::WaveFile:
        detail = QStringLiteral("循环发送 WAV 测试音，不使用麦克风和扬声器。");
        break;
    case AudioRoute::NoDevice:
        detail = QStringLiteral("缺少录音或播放设备，已切到空声卡。接入后请重新应用设置。");
        break;
    default: detail = QStringLiteral("音频未就绪"); break;
    }
    idleAudioLabel_->setText(detail);
    audioDrawerBtn_->setToolTip(detail);
    micMuteBtn_->setToolTip(detail);
    micMuteBtn_->setEnabled(input);
    micMuteBtn_->setText(input ? (engine_->isMicMuted() ? QStringLiteral("已静音") : QStringLiteral("静音"))
                               : QStringLiteral("无输入"));
    txLabel_->setText(file ? QStringLiteral("WAV TX") :
                      (device ? QStringLiteral("麦克风 TX") : QStringLiteral("无输入")));
    rxLabel_->setText(device ? QStringLiteral("扬声器 RX") : QStringLiteral("接收 RX · 不外放"));
    micVolSlider_->setEnabled(input);
    spkVolSlider_->setEnabled(device);
    micVolSlider_->setVisible(input);
    micVolValLabel_->setVisible(input);
    spkVolSlider_->setVisible(device);
    spkVolValLabel_->setVisible(device);
    audioDrawerBtn_->setText(input ? QStringLiteral("音量") : QStringLiteral("电平"));
}

void MainWindow::updateCallControlStates() {
    refreshAudioRoute();
    const bool idle = activeCallId_ < 0 && incomingCallId_ < 0;
    const bool confirmed = !idle && activeCallConnected_;
    holdBtn_->setEnabled(confirmed && (!remoteHold_ || localHold_));
    recordBtn_->setEnabled(confirmed && (callAudioActive_ || engine_->isRecording()));
    hangupBtn_->setEnabled(!idle);
    dtmfDrawerBtn_->setEnabled(confirmed && callAudioActive_ && !callOnHold_);
    videoToggleBtn_->setEnabled(confirmed && !callOnHold_ && config_.enableVideo);
    sourceToggleBtn_->setEnabled(confirmed && config_.enableVideo && !callOnHold_);
    idlePreviewToggleBtn_->setEnabled(engineInitialized_ && config_.enableVideo);
    idleSourceBtn_->setEnabled(engineInitialized_ && config_.enableVideo);
    idleVoiceBtn_->setEnabled(idle && engineInitialized_);
    idleVideoBtn_->setEnabled(idle && engineInitialized_ && config_.enableVideo);
    presetCombo_->setEnabled(idle && !localSession_->starting());
    if (guideActionBtn_) {
        const bool isCurrent = (guideSelectedKey_ == activeSceneKey(config_));
        guideActionBtn_->setEnabled(!localSession_->starting() && (isCurrent || idle));
    }
    dialPad_->setCallAvailability(idle && engineInitialized_, config_.enableVideo);
    syncVideoControls();
}

void MainWindow::rememberServerEndpoints(const bupt::AccountConfig& cfg) {
    if (cfg.registrarHost == AccountConfig::vpsHost() || cfg.isCampusLan()) return;
    const QString host = cfg.registrarHost.trimmed();
    const bool isLoopback = host.isEmpty() || QHostAddress(host).isLoopback() ||
                            host.compare(QStringLiteral("localhost"), Qt::CaseInsensitive) == 0;
    if (!cfg.p2pMode && host != QStringLiteral("10.105.240.15") &&
        !(isLoopback && cfg.registrarPort == localSession_->port())) {
        if (cfg.registrarPort > 0 && cfg.registrarPort <= 65535) {
            rememberedLocalPort_ = cfg.registrarPort;
        }
        if (!isLoopback) {
            rememberedLanHost_ = host;
            customLanHost_ = !SipEngine::isOwnIpv4(host);
        }
    }
    const QString turn = cfg.turnServer.trimmed();
    const int colon = turn.lastIndexOf(':');
    if (colon > 0) {
        bool ok = false;
        const int port = turn.mid(colon + 1).toInt(&ok);
        if (ok && port > 0 && port <= 65535) {
            rememberedTurnPort_ = port;
        }
    }
}

QString MainWindow::resolveLanPresetHost() const {
    if (customLanHost_ && !rememberedLanHost_.isEmpty()) {
        return rememberedLanHost_;
    }
    const QString detected = SipEngine::detectLanIpv4();
    if (!detected.isEmpty() && !QHostAddress(detected).isLoopback()) {
        return detected;
    }
    return rememberedLanHost_;
}

void MainWindow::refreshLocalState() {
    updatePresetComboFromConfig();
    refreshHeaderBadges();
    refreshSceneGuide(true);
    updateCallControlStates();
}

void MainWindow::startLocalPair(int port) {
    const bool current = !awaitingMode_ && activeSceneKey(config_) == "local" &&
                         config_.registrarPort == port && config_.username == "3001" && engine_->isRegistered();
    if (!current) {
        auto next = AccountConfig::localServerPreset("3001", AccountConfig::demoPassword("3001"), 0, port);
        next.localAddress = "127.0.0.1";
        next.copyMediaFrom(config_);
        if (!applyNewConfig(next)) {
            localSession_->stop();
            refreshLocalState();
            showNotice(QStringLiteral("未能启动 3001，请检查设置并重试"));
            return;
        }
    }
    selectPage(0);
    refreshLocalState();
    const auto profile = QFileInfo(storage_->storageFilePath()).completeBaseName() + "-dual-3002";
    localSession_->openPeer(storage_->dataDirectory(), profile, port, testPeerPort_);
}

void MainWindow::updatePresetComboFromConfig() {
    presetCombo_->blockSignals(true);
    const int lanIdx = presetCombo_->findData(QStringLiteral("lan"));
    if (lanIdx >= 0) {
        const bool hasLan = activeSceneKey(config_) == "lan";
        const auto lanHost = config_.registrarHost;
        presetCombo_->setItemText(lanIdx, hasLan ? QStringLiteral("自定义 (%1)").arg(lanHost)
                                                 : QStringLiteral("自定义局域网…"));
    }
    const int idx = presetCombo_->findData(activeSceneKey(config_));
    if (idx >= 0) {
        const int draft = currentPage_ == 4 && settingsPage_->hasLanDraft() ? lanIdx : -1;
        presetCombo_->setCurrentIndex(localSession_->starting() ? presetCombo_->findData("local") : (awaitingMode_ ? draft : idx));
    }
    presetCombo_->blockSignals(false);
}

void MainWindow::refreshSceneGuide(bool syncToActive) {
    if (!guideBodyWidget_) {
        return;
    }
    const QString currentMode = activeSceneKey(config_);
    if (syncToActive) {
        guideSelectedKey_ = currentMode;
    }

    for (auto* btn : guideTabBtns_) {
        if (!btn) continue;
        const QSignalBlocker block(btn);
        btn->setChecked(btn->property("sceneKey").toString() == guideSelectedKey_);
    }

    const QString localUri = (engine_ && engine_->isInitialized()) ? engine_->localSipUri() : QString();
    const int boundPort = (engine_ && engine_->isInitialized()) ? engine_->boundSipPort() : config_.localUdpPort;
    const bool pairPreview = guideSelectedKey_ != currentMode &&
                             (guideSelectedKey_ == "campus_lan" || guideSelectedKey_ == "vps");
    const auto guideConfig = pairPreview ? computerPreset(guideSelectedKey_ == "vps") : config_;
    const SceneGuide guide = buildSceneGuide(guideSelectedKey_, guideConfig, resolveLanPresetHost(),
                                             localUri, boundPort, rememberedLocalPort_);
    guideCopyText_ = awaitingMode_ ? QString() : guide.copyText;
    guideCopyBtn_->setText(guide.key == "local" ? QStringLiteral("复制配置") : QStringLiteral("复制给对方"));
    guideCopyBtn_->setEnabled(!guideCopyText_.isEmpty());
    guideCopyBtn_->setToolTip(guideCopyText_.isEmpty()
        ? QStringLiteral("请先切换到此模式并确认可用地址")
        : QStringLiteral("复制对方需要填写的参数和拨号方法"));

    const bool isCurrent = !awaitingMode_ && (guide.key == currentMode);
    if (guideActivePill_) {
        const bool unbound = isCurrent && config_.p2pMode && localUri.isEmpty();
        guideActivePill_->setText(!isCurrent ? QStringLiteral("预览 · 未切换")
                                           : unbound ? QStringLiteral("尚未监听") : QStringLiteral("当前模式"));
        setPillStyle(guideActivePill_, !isCurrent ? "info" : unbound ? "offline" : "p2p");
    }
    if (guideSubtitleLabel_) {
        guideSubtitleLabel_->setText(guide.subtitle);
    }
    if (guideDefaultsLabel_) {
        guideDefaultsLabel_->setText(guide.defaults);
    }
    if (guideActionBtn_) {
        if (isCurrent) {
            guideActionBtn_->setText(config_.p2pMode ? QStringLiteral("切换网卡") : QStringLiteral("打开设置"));
            guideActionBtn_->setProperty("btnRole", "ghost");
        } else if (guide.key == QStringLiteral("bupt")) {
            guideActionBtn_->setText(QStringLiteral("去设置填校内账号"));
            guideActionBtn_->setProperty("btnRole", "chip");
        } else {
            guideActionBtn_->setText(guide.key == "local" ? QStringLiteral("启动本地双端") : QStringLiteral("切换到此模式"));
            guideActionBtn_->setProperty("btnRole", "chip");
        }
        guideActionBtn_->style()->unpolish(guideActionBtn_);
        guideActionBtn_->style()->polish(guideActionBtn_);
        const bool idle = activeCallId_ < 0 && incomingCallId_ < 0;
        guideActionBtn_->setEnabled(!localSession_->starting() && (isCurrent || idle));
    }

    auto* bodyLayout = qobject_cast<QVBoxLayout*>(guideBodyWidget_->layout());
    if (!bodyLayout) {
        return;
    }
    while (QLayoutItem* item = bodyLayout->takeAt(0)) {
        if (QWidget* w = item->widget()) {
            w->deleteLater();
        }
        delete item;
    }

    auto addStep = [](QVBoxLayout* layout, QFrame* frame, int step, const QString& heading) {
        auto* row = new QHBoxLayout();
        row->setSpacing(8);
        auto* number = new QLabel(QString::number(step), frame);
        number->setObjectName(QStringLiteral("GuideNumber"));
        number->setFixedSize(21, 21);
        number->setAlignment(Qt::AlignCenter);
        auto* title = new QLabel(heading, frame);
        title->setTextFormat(Qt::PlainText);
        title->setProperty("role", "sectionTitle");
        title->setWordWrap(true);
        row->addWidget(number, 0, Qt::AlignTop);
        row->addWidget(title, 1);
        layout->addLayout(row);
    };
    int step = 0;
    for (const auto& sec : guide.sections) {
        auto* block = new QFrame(guideBodyWidget_);
        block->setObjectName(QStringLiteral("GuideBlock"));
        auto* bLay = new QVBoxLayout(block);
        bLay->setContentsMargins(14, 12, 14, 12);
        bLay->setSpacing(8);

        addStep(bLay, block, ++step, sec.heading);

        auto* grid = new QGridLayout();
        grid->setHorizontalSpacing(10);
        grid->setVerticalSpacing(7);
        grid->setColumnStretch(1, 1);

        for (int r = 0; r < sec.rows.size(); ++r) {
            const auto& rowData = sec.rows[r];
            auto* kLbl = new QLabel(rowData.label, block);
            kLbl->setProperty("role", "muted");
            kLbl->setMinimumWidth(90);
            kLbl->setAlignment(Qt::AlignLeft | Qt::AlignTop);

            auto* vLbl = new QLabel(rowData.value, block);
            vLbl->setTextFormat(Qt::PlainText);
            if (rowData.mono) {
                vLbl->setProperty("mono", true);
            }
            vLbl->setWordWrap(true);
            vLbl->setTextInteractionFlags(Qt::TextSelectableByMouse);
            vLbl->setAlignment(Qt::AlignLeft | Qt::AlignTop);

            grid->addWidget(kLbl, r, 0);
            grid->addWidget(vLbl, r, 1);
        }
        bLay->addLayout(grid);

        if (!sec.note.isEmpty()) {
            auto* noteLbl = new QLabel(sec.note, block);
            noteLbl->setProperty("role", "muted");
            noteLbl->setWordWrap(true);
            bLay->addWidget(noteLbl);
        }

        bodyLayout->addWidget(block);
    }
    auto* dial = new QFrame(guideBodyWidget_);
    dial->setObjectName(QStringLiteral("GuideDial"));
    auto* dialLayout = new QVBoxLayout(dial);
    dialLayout->setContentsMargins(14, 12, 14, 12);
    addStep(dialLayout, dial, ++step, guide.dialTip);
    bodyLayout->addWidget(dial);
    bodyLayout->addStretch(1);
}

QString MainWindow::currentOwnerKey() const {
    return canonicalAccountKey(config_);
}

bool MainWindow::isSelfPeerUri(const QString& uri) const {
    const QString key = extractPeerKey(uri);
    if (key.isEmpty()) {
        return false;
    }
    if (!config_.p2pMode) {
        const QString regHost = config_.registrarHost.trimmed().isEmpty()
                                    ? QStringLiteral("127.0.0.1")
                                    : config_.registrarHost.trimmed();
        const int regPort = config_.registrarPort > 0 ? config_.registrarPort : 5060;
        const QString selfUri = QStringLiteral("sip:%1@%2:%3").arg(config_.username, regHost).arg(regPort);
        if (key == extractPeerKey(selfUri)) {
            return true;
        }
    }
    if (engine_ && engine_->isInitialized()) {
        const QString localUri = engine_->localSipUri();
        if (!localUri.isEmpty() && key == extractPeerKey(localUri)) {
            return true;
        }
    }
    return false;
}

void MainWindow::ensureDefaultChatTarget() {
    if (!imTargetEdit_) {
        return;
    }
    const QString cur = imTargetEdit_->text().trimmed();
    if (!cur.isEmpty() && !isSelfPeerUri(cur)) {
        chatPeerTitleLabel_->setText(peerDisplayName(cur));
        return;
    }

    QString chosenUri;
    if (storage_) {
        const auto msgs = storage_->chatMessagesForAccount(currentOwnerKey());
        for (int i = msgs.size() - 1; i >= 0; --i) {
            if (!msgs[i].peerUri.isEmpty() && !isSelfPeerUri(msgs[i].peerUri)) {
                chosenUri = msgs[i].peerUri;
                break;
            }
        }
        if (chosenUri.isEmpty() && (config_.isCampusLan() || config_.isVps())) {
            chosenUri = dialUri(config_.username == "3001" ? "3004" : "3001", config_);
        }
        if (chosenUri.isEmpty() && !config_.p2pMode) {
            for (const auto& c : storage_->contacts()) {
                if (!c.sipUri.isEmpty() && !isSelfPeerUri(c.sipUri)) {
                    chosenUri = c.sipUri;
                    break;
                }
            }
        }
    }
    if (chosenUri.isEmpty() && !config_.p2pMode && config_.registrarHost != QStringLiteral("10.105.240.15")) {
        const QString fallbackUser = (config_.username.trimmed() == QStringLiteral("3002"))
                                         ? QStringLiteral("3001")
                                         : QStringLiteral("3002");
        const QString host = config_.registrarHost.trimmed().isEmpty()
                                 ? QStringLiteral("127.0.0.1")
                                 : config_.registrarHost.trimmed();
        const int port = config_.registrarPort > 0 ? config_.registrarPort : 5060;
        chosenUri = QStringLiteral("sip:%1@%2:%3").arg(fallbackUser, host).arg(port);
    }

    imTargetEdit_->setText(chosenUri);
    if (chatPeerTitleLabel_) {
        chatPeerTitleLabel_->setText(peerDisplayName(chosenUri));
    }
}

void MainWindow::selectChatPeer(const QString& rawUri, bool markRead) {
    const QString cleaned = normalizeSipUri(rawUri);
    if (cleaned.isEmpty()) {
        return;
    }
    if (imTargetEdit_) {
        imTargetEdit_->setText(cleaned);
    }
    if (chatPeerTitleLabel_) {
        QString title = peerDisplayName(cleaned);
        if (isSelfPeerUri(cleaned)) {
            title += QStringLiteral(" (本机)");
        }
        chatPeerTitleLabel_->setText(title);
    }
    if (markRead) {
        markPeerRead(extractPeerKey(cleaned));
    }
    refreshConversationsList();
    refreshChatView();
}

void MainWindow::markPeerRead(const QString& peerKey) {
    if (peerKey.isEmpty()) {
        return;
    }
    unreadByPeer_.remove(peerKey);
    updateMessagesNavBadge();
}

void MainWindow::updateMessagesNavBadge() {
    if (navButtons_[2]) {
        navButtons_[2]->setHasBadge(!unreadByPeer_.isEmpty());
    }
}

QString MainWindow::normalizeSipUri(const QString& raw) const {
    return dialUri(raw, config_);
}

QString MainWindow::extractPeerKey(const QString& uri) const {
    return canonicalPeerKey(uri, config_.p2pMode ? QString() : config_.registrarHost, config_.registrarPort);
}

QString MainWindow::peerDisplayName(const QString& uri) const {
    const QString key = extractPeerKey(uri);
    if (storage_ && !key.isEmpty()) {
        for (const auto& c : storage_->contacts()) {
            if (extractPeerKey(c.sipUri) == key) {
                return c.name;
            }
        }
    }
    if (key.isEmpty()) {
        return uri;
    }
    const int at = key.indexOf(QLatin1Char('@'));
    const QString userPart = (at > 0) ? key.left(at) : key;
    return QStringLiteral("分机 ") + userPart;
}

QString MainWindow::defaultRecordingPath() const {
    const QString baseDir = storage_ ? storage_->dataDirectory()
                                     : (QDir::homePath() + QStringLiteral("/.bupt_sipphone"));
    QDir recDir(baseDir + QStringLiteral("/recordings"));
    recDir.mkpath(QStringLiteral("."));
    QString user = config_.username;
    user.replace(QRegularExpression(QStringLiteral("[^A-Za-z0-9_-]")), QStringLiteral("_"));
    return recDir.filePath(QStringLiteral("call_%1_%2_%3.wav")
        .arg(user, QDateTime::currentDateTime().toString(QStringLiteral("yyyyMMdd_HHmmss_zzz")),
             QUuid::createUuid().toString(QUuid::Id128).left(8)));
}

bool MainWindow::applyNewConfig(const bupt::AccountConfig& cfg) {
    if (!engine_ || activeCallId_ >= 0 || incomingCallId_ >= 0 || engine_->currentCallId() >= 0) {
        updatePresetComboFromConfig();
        settingsPage_->showApplyResult(false, QStringLiteral("请先结束当前通话"));
        showNotice(QStringLiteral("通话期间不能更换账号或重启引擎"));
        return false;
    }
    const auto old = config_;
    auto next = cfg;
    next.profileName = storage_->profileName();
    if (!next.p2pMode && next.registrarHost.trimmed().isEmpty()) {
        settingsPage_->showApplyResult(false, QStringLiteral("请填写 SIP 服务器地址"));
        return false;
    }
    if (!next.p2pMode && engine_->registrationPending() &&
        next.registrarHost == old.registrarHost && next.registrarPort == old.registrarPort &&
        next.username == old.username && next.password == old.password && next.useTcp == old.useTcp &&
        next.localAddress == old.localAddress && next.localUdpPort == old.localUdpPort) {
        settingsPage_->showApplyResult(false, QStringLiteral("正在注册，请等待响应或修改服务器地址"));
        return false;
    }
    if (!next.p2pMode && next.password.isEmpty()) {
        settingsPage_->showApplyResult(false, QStringLiteral("请填写登录密码"));
        updatePresetComboFromConfig();
        return false;
    }
    lastError_.clear();
    sipCapture_->stop();
    const bool ok = engine_->applyAccountConfig(next);
    engineInitialized_ = engine_->isInitialized();
    registered_ = engine_->isRegistered();
    lastRegStatusCode_ = 0;
    lastRegReason_.clear();
    bool saved = false;
    if (ok) {
        config_ = next;
        storage_->expirePendingMessages();
        storage_->setAccountConfig(config_);
        saved = saveStorage();
        if (!saved) {
            config_ = old;
            storage_->setAccountConfig(old);
            engine_->applyAccountConfig(old);
            engineInitialized_ = engine_->isInitialized();
        }
    }
    refreshCaptureEndpoint();
    if (ok && saved) {
        awaitingMode_ = false;
        if (activeSceneKey(config_) != "local" ||
            (localSession_->port() && config_.registrarPort != localSession_->port()))
            localSession_->stop();
        rememberServerEndpoints(config_);
        settingsPage_->loadConfig(config_);
        sipInspector_->clear();
        lastNatResult_ = {};
        resetCallStats();
        activePeerUri_.clear();
        if (canonicalAccountKey(config_) != canonicalAccountKey(old)) {
            unreadByPeer_.clear();
            updateMessagesNavBadge();
            drafts_.clear();
            draftPeer_.clear();
            imInputEdit_->clear();
            imTargetEdit_->clear();
            contactSearchEdit_->clear();
        }
        syncDialTargets();
        refreshContactsList();
        refreshHistoryList();
        ensureDefaultChatTarget();
        refreshConversationsList();
        refreshChatView();
    }
    const QString savedTip = config_.p2pMode ? QStringLiteral("已保存，返回通话页复制本机 SIP 地址")
                                              : QStringLiteral("已保存，正在注册 %1").arg(config_.username);
    settingsPage_->showApplyResult(ok && saved, ok && saved ? savedTip : QStringLiteral("应用失败，请检查配置"));
    updatePresetComboFromConfig();
    if (engineInitialized_ && config_.enableVideo && config_.usesVirtualSource()) engine_->togglePreview(true);
    refreshHeaderBadges();
    refreshSceneGuide(ok && saved);
    updateCallControlStates();
    return ok && saved;
}

// ============================================================================
// Local Loopback JSON-Line Automation Server (--control-port)
// ============================================================================
void MainWindow::startControlServer(int port) {
    controlServer_ = new QTcpServer(this);
    connect(controlServer_, &QTcpServer::newConnection, this, &MainWindow::onControlNewConnection);
    if (!controlServer_->listen(QHostAddress::LocalHost, static_cast<quint16>(port))) {
        qCritical("Loopback control port %d unavailable", port);
        QTimer::singleShot(0, this, [] { QCoreApplication::exit(3); });
    }
}

void MainWindow::stopControlServer() {
    if (!controlServer_) {
        return;
    }
    // close() stops listening but leaves accepted connections alive. Do not
    // dispatch more UI actions while the engine and the window are torn down.
    auto* server = controlServer_;
    controlServer_ = nullptr;
    server->close();
    server->disconnect(this);
    for (auto* socket : server->findChildren<QTcpSocket*>()) {
        socket->disconnect(this);
        socket->disconnectFromHost();
    }
    server->deleteLater();  // also owned by the window if the event loop has ended
}

void MainWindow::onControlNewConnection() {
    constexpr qint64 maxLineBytes = 65536;
    while (controlServer_ && controlServer_->hasPendingConnections()) {
        auto* sock = controlServer_->nextPendingConnection();
        // Each socket already owns a bounded receive buffer. Its lifetime
        // includes fragmented lines and doesn't depend on MainWindow members.
        sock->setReadBufferSize(maxLineBytes);
        connect(sock, &QTcpSocket::disconnected, sock, &QObject::deleteLater);
        connect(sock, &QTcpSocket::readyRead, this, [this, peer = QPointer<QTcpSocket>(sock)] {
            while (peer && controlServer_ && peer->state() == QAbstractSocket::ConnectedState) {
                if (!peer->canReadLine()) {
                    if (peer->bytesAvailable() >= maxLineBytes) {
                        peer->disconnectFromHost();
                    }
                    return;
                }
                const QByteArray line = peer->readLine().trimmed();
                if (line.isEmpty()) {
                    continue;
                }
                const QJsonDocument doc = QJsonDocument::fromJson(line);
                const QJsonObject response = doc.isObject()
                    ? handleControlCommand(doc.object())
                    : QJsonObject{{"ok", false}, {"error", "invalid_json"}};
                if (!peer || !controlServer_ || peer->state() != QAbstractSocket::ConnectedState) {
                    return;
                }
                peer->write(QJsonDocument(response).toJson(QJsonDocument::Compact) + "\n");
                peer->flush();
            }
        });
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
        res["registrationPending"] = engine_->registrationPending();
        res["registerEnabled"] = reregisterBtn_->isEnabled();
        res["registrationLabel"] = regStatusPill_->text();
        res["registrationSecondsLeft"] = engine_->registrationSecondsLeft();
        res["registrationExpired"] = engine_->registrationExpired();
        res["registrationWaitSeconds"] = engine_->registrationWaitSeconds();
        res["registrationChallenged"] = engine_->registrationChallenged();
        res["videoUpgradePending"] = engine_->videoUpgradePending();
        res[QStringLiteral("regStatusCode")] = lastRegStatusCode_;
        res[QStringLiteral("regReason")] = lastRegReason_;
        res[QStringLiteral("p2pMode")] = config_.p2pMode;
        res[QStringLiteral("localUri")] = engine_ ? engine_->localSipUri() : QString();
        res[QStringLiteral("boundPort")] = engine_ ? engine_->boundSipPort() : 0;
        res[QStringLiteral("currentPage")] = currentPage_;
        res[QStringLiteral("currentCallId")] = engine_ ? engine_->currentCallId() : activeCallId_;
        res[QStringLiteral("incomingCallId")] = incomingCallId_;
        res[QStringLiteral("inCall")] = inCall_;
        res[QStringLiteral("callState")] = callStateText_;
        res[QStringLiteral("audioActive")] = callAudioActive_;
        res["recordChecked"] = recordBtn_->isChecked();
        res["recordEnabled"] = recordBtn_->isEnabled();
        res["audioRoute"] = audioRouteId(engine_->audioRoute());
        res["inputControl"] = micVolSlider_->isEnabled() && micMuteBtn_->isEnabled();
        res["playbackControl"] = spkVolSlider_->isEnabled();
        res[QStringLiteral("videoActive")] = callVideoActive_;
        res[QStringLiteral("onHold")] = callOnHold_;
        res["confirmed"] = activeCallConnected_;
        res["localHold"] = localHold_;
        res["remoteHold"] = remoteHold_;
        res["lastCallCode"] = lastCallStatus_;
        res["lastError"] = lastError_;
        res["remoteFrames"] = remoteFrames_;
        res["remoteWidth"] = remoteSize_.width();
        res["remoteHeight"] = remoteSize_.height();
        res["localFrames"] = localFrames_;
        res["audioTx"] = qint64(lastStats_.audio.txPackets);
        res["audioRx"] = qint64(lastStats_.audio.rxPackets);
        res["videoTx"] = qint64(lastStats_.video.txPackets);
        res["videoRx"] = qint64(lastStats_.video.rxPackets);
        res["audioLost"] = qint64(lastStats_.audio.rxLost);
        res["videoLost"] = qint64(lastStats_.video.rxLost);
        res["noIncomingMedia"] = lastStats_.noIncomingMedia() && activeCallConnected_ && !callOnHold_;
        res["callId"] = lastStats_.callId;
        res["txAudioPT"] = lastStats_.audio.txPt;
        res["txVideoPT"] = lastStats_.video.txPt;
        res["audioSSRC"] = qint64(lastStats_.audio.localSsrc);
        res["videoSSRC"] = qint64(lastStats_.video.localSsrc);
        res["audioCodec"] = lastStats_.audio.codec;
        res["videoCodec"] = lastStats_.video.codec;
        res["turnOverTcp"] = config_.useTurnTcp();
        res["idleTarget"] = idleUriEdit_->text();
        res["iceAudio"] = lastStats_.audio.path;
        res["iceVideo"] = lastStats_.video.path;
        res["iceActive"] = lastStats_.iceActive;
        res["videoSending"] = engine_->isVideoSending();
        res["preview"] = engine_->isPreviewActive();
        res["source"] = engine_->videoSourceName();
        res["dtmf"] = receivedDtmf_;
        res["dtmfMethod"] = dtmfTransport_;
        res["owner"] = currentOwnerKey();
        res["peer"] = activePeerUri_;
        res["dialTarget"] = idleUriEdit_->text();
        const auto history = storage_->callHistory();
        res["historyCount"] = int(history.size());
        res["lastHistoryPeer"] = history.isEmpty() ? QString() : history.first().peerUri;
        res["natOk"] = lastNatResult_.success;
        res["natDetail"] = lastNatResult_.detail;
        int delivered = 0, received = 0, failed = 0;
        for (const auto& msg : storage_->chatMessages()) {
            if (!msg.outgoing) ++received;
            else if (msg.deliveryState == 1) ++delivered;
            else if (msg.deliveryState == 2) ++failed;
        }
        res["delivered"] = delivered;
        res["received"] = received;
        res["failed"] = failed;
        res[QStringLiteral("micMuted")] = engine_ ? engine_->isMicMuted() : false;
        res[QStringLiteral("recording")] = engine_ ? engine_->isRecording() : false;
        res[QStringLiteral("packetCount")] = sipInspector_ ? sipInspector_->packetCount() : 0;
        res[QStringLiteral("qosSampleCount")] = qosChart_ ? qosChart_->sampleCount() : 0;
        const QString ownerKey = currentOwnerKey();
        const QString activeChatKey = extractPeerKey(imTargetEdit_ ? imTargetEdit_->text() : QString());
        res[QStringLiteral("chatCount")] = storage_ ? storage_->chatMessagesForAccount(ownerKey).size() : 0;
        res[QStringLiteral("visibleChatCount")] =
            (storage_ && !activeChatKey.isEmpty())
                ? storage_->chatMessagesForPeer(ownerKey, activeChatKey, config_.registrarHost, config_.registrarPort).size()
                : 0;
        res[QStringLiteral("activeChatPeer")] = activeChatKey;
        res[QStringLiteral("unreadPeers")] = unreadByPeer_.size();
        res[QStringLiteral("lastNatType")] = lastNatResult_.natType;
        res[QStringLiteral("lastNatMapped")] = lastNatResult_.mappedAddress;
        res[QStringLiteral("darkTheme")] = darkTheme_;
        res["activeScene"] = awaitingMode_ ? QString() : activeSceneKey(config_);
        res["presetLabel"] = presetCombo_->currentText();
        res["localServerPort"] = localSession_->port();
        res["companionPid"] = localSession_->peerPid();
        res["presetEnabled"] = presetCombo_->isEnabled();
        res[QStringLiteral("guideScene")] = guideSelectedKey_;
        return res;
    }

    if (cmd == "activate_scene") {
        // Exercise exactly the same activation as the header, including same-item reselection.
        const int idx = presetCombo_->findData(obj.value("scene").toString());
        const int peerPort = obj.value("peerControlPort").toInt();
        res["ok"] = idx >= 0 && presetCombo_->isEnabled() && peerPort >= 0 && peerPort <= 65535;
        if (res["ok"].toBool()) {
            testPeerPort_ = peerPort;
            presetCombo_->setCurrentIndex(idx);
            onHeaderPresetActivated(idx);
        }
        return res;
    }

    // Opt-in smoke test for the actual form, including edits, validation and Save.
    if (cmd == "lan_form" && qEnvironmentVariableIsSet("BUPT_LAN_TEST") && currentPage_ == 4) {
        const auto role = obj.value("role").toString();
        if (role == "host" || role == "join")
            settingsPage_->findChild<QPushButton*>(role == "host" ? "lanHost" : "lanJoin")->click();
        if (obj.contains("server")) {
            auto* address = settingsPage_->findChild<QLineEdit*>("registrarHost");
            address->selectAll();
            address->insert(obj.value("server").toString());
        }
        if (obj.contains("serverPort"))
            settingsPage_->findChild<QSpinBox*>("registrarPort")->setValue(obj.value("serverPort").toInt());
        if (obj.value("apply").toBool()) settingsPage_->findChild<QPushButton*>("applySettings")->click();
        const auto draft = settingsPage_->config();
        res["user"] = draft.username;
        res["server"] = draft.registrarHost;
        res["port"] = draft.registrarPort;
        res["localPort"] = draft.localUdpPort;
        res["localAddress"] = draft.localAddress;
        res["tcp"] = draft.useTcp;
        res["ok"] = true;
        return res;
    }

    if (cmd == QStringLiteral("select_guide")) {
        const QString key = obj.value(QStringLiteral("scene")).toString(QStringLiteral("local"));
        if (presetCombo_->findData(key) >= 0) {
            guideSelectedKey_ = key;
            refreshSceneGuide(false);
            res[QStringLiteral("ok")] = true;
            res[QStringLiteral("guideScene")] = guideSelectedKey_;
        } else {
            res[QStringLiteral("ok")] = false;
        }
        return res;
    }

    if (cmd == QStringLiteral("audio_drawer")) {
        audioDrawerBtn_->setChecked(obj.value("on").toBool(true));
        res["ok"] = audioDrawer_->isVisible() == obj.value("on").toBool(true);
        return res;
    }

    // The opt-in test runner can exercise only this client's selected SIP
    // interface and a fixed file in its private profile. No general capture API.
    if (cmd == "capture" && qEnvironmentVariable("BUPT_CAPTURE_TEST") == "1") {
        const auto action = obj.value("action").toString();
        const auto& capture = sipCapture_->capture();
        selectPage(3);
        showCapture_->click();
        bool ok = true;
        if (action == "start") {
            sipCapture_->start();
            ok = capture.active();
        } else if (action == "stop") {
            sipCapture_->stop();
        } else if (action == "save") {
            const auto file = QDir(storage_->dataDirectory()).filePath("sip-test.pcapng");
            ok = !QFileInfo::exists(file) && capture.save(file);
            res["file"] = file;
        } else if (action == "select") {
            ok = sipCapture_->selectPacket(obj.value("row").toInt(-1));
            res["lesson"] = sipCapture_->explanation();
        }
        res["active"] = capture.active();
        res["wire"] = capture.onWire();
        res["frames"] = capture.frameCount();
        res["notice"] = capture.notice();
        QJsonArray items;
        for (const auto& p : capture.packets().mid(0, 128))
            items.append(QString::number(p.id) + " " + p.methodOrStatus + " / " + p.cseq);
        res["messages"] = items;
        res["ok"] = ok;
        return res;
    }

    if (cmd == QStringLiteral("inspect")) {
        showOverview_->click();
        const QString view = obj.value("view").toString();
        res["ok"] = view == "call" ? sipInspector_->focusMediaCall() :
                    view == "media" ? sipInspector_->showMedia(true) : sipInspector_->showMedia(false);
        res["visible"] = sipInspector_->visibleCount();
        res["retained"] = sipInspector_->packetCount();
        return res;
    }

    if (cmd == QStringLiteral("select_page")) {
        const int idx = obj.value(QStringLiteral("index")).toInt(0);
        if (idx >= 0 && idx < 5) {
            selectPage(idx);
            res[QStringLiteral("ok")] = true;
            res[QStringLiteral("currentPage")] = currentPage_;
        } else {
            res[QStringLiteral("ok")] = false;
        }
        return res;
    }

    // Backward-compatible mapping for older select_tab scripts
    if (cmd == QStringLiteral("select_tab")) {
        const int tab = obj.value(QStringLiteral("index")).toInt(0);
        const int mappedPage = (tab == 0) ? 1 : (tab == 1 ? 2 : 3);
        selectPage(mappedPage);
        res[QStringLiteral("ok")] = true;
        res[QStringLiteral("currentPage")] = currentPage_;
        return res;
    }

    if (cmd == QStringLiteral("open_settings")) {
        selectPage(4);
        res[QStringLiteral("ok")] = true;
        return res;
    }

    if (cmd == QStringLiteral("close_settings")) {
        selectPage(0);
        res[QStringLiteral("ok")] = true;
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
        const bool demoPreset = preset == QStringLiteral("local") || preset == QStringLiteral("lan");
        const QString pass = obj.value(QStringLiteral("password")).toString(
            demoPreset ? AccountConfig::demoPassword(user) : QString());
        const int port = obj.value(QStringLiteral("port")).toInt(config_.localUdpPort);
        AccountConfig nextCfg;
        if (preset == QStringLiteral("p2p")) {
            nextCfg = AccountConfig::p2pDirectPreset(user, port);
        } else if (preset == QStringLiteral("lan")) {
            const QString server = obj.value(QStringLiteral("server")).toString(resolveLanPresetHost());
            nextCfg = AccountConfig::lanServerPreset(server, user, pass,
                                                     obj.value(QStringLiteral("serverPort")).toInt(rememberedLocalPort_),
                                                     obj.value(QStringLiteral("turnPort")).toInt(rememberedTurnPort_));
            nextCfg.localUdpPort = port;
        } else if (preset == QStringLiteral("bupt")) {
            nextCfg = AccountConfig::buptCampusPreset(user, pass);
        } else {
            nextCfg = AccountConfig::localServerPreset(user, pass, port);
        }
        nextCfg.localAddress = obj.value("localIp").toString();
        nextCfg.registrarPort = obj.value("serverPort").toInt(nextCfg.registrarPort);
        nextCfg.copyMediaFrom(config_);
        nextCfg.enableVideo = obj.value("enableVideo").toBool(config_.enableVideo);
        nextCfg.useTcp = obj.value("tcp").toBool(config_.useTcp);
        nextCfg.profileName = config_.profileName;
        res[QStringLiteral("ok")] = applyNewConfig(nextCfg);
        return res;
    }

    if (cmd == QStringLiteral("call")) {
        const QString uri = obj.value(QStringLiteral("uri")).toString();
        const bool video = obj.value(QStringLiteral("video")).toBool(true);
        if (activeCallId_ >= 0 || engine_->currentCallId() >= 0) {
            res["ok"] = false;
            res["error"] = "busy";
            return res;
        }
        dialPad_->setTargetUri(uri);
        idleUriEdit_->setText(uri);
        onStartCall(uri, video);
        res[QStringLiteral("ok")] = (activeCallId_ >= 0);
        res[QStringLiteral("callId")] = activeCallId_;
        return res;
    }

    if (cmd == QStringLiteral("answer")) {
        const bool video = obj.value(QStringLiteral("video")).toBool(true);
        if (incomingCallId_ >= 0) {
            onAnswerIncoming(video);
            res[QStringLiteral("ok")] = incomingCallId_ < 0;
        } else {
            res[QStringLiteral("ok")] = false;
            res[QStringLiteral("error")] = QStringLiteral("no_incoming_call");
        }
        return res;
    }

    if (cmd == QStringLiteral("reject")) {
        res["ok"] = incomingCallId_ >= 0;
        onRejectIncoming();
        return res;
    }

    if (cmd == QStringLiteral("hold")) {
        const bool on = obj.value("on").toBool(true);
        res["ok"] = activeCallConnected_ && (on == localHold_ || engine_->setCallHold(activeCallId_, on));
        return res;
    }

    if (cmd == QStringLiteral("mute")) {
        const bool on = obj.value("on").toBool(true);
        if (!micMuteBtn_->isEnabled()) {
            res["ok"] = false;
            return res;
        }
        micMuteBtn_->setChecked(on);
        res["ok"] = engine_->isMicMuted() == on;
        return res;
    }

    if (cmd == QStringLiteral("video")) {
        const bool on = obj.value("on").toBool(true);
        const bool accepted = videoToggleBtn_->isEnabled() && engine_->setVideoSending(activeCallId_, on);
        if (accepted) engine_->togglePreview(on);
        syncVideoControls();
        res["ok"] = accepted;
        return res;
    }

    if (cmd == QStringLiteral("source")) {
        const bool ok = engine_->setVideoSourceMode(obj.value("mode").toString());
        if (ok) {
            config_ = engine_->activeConfig();
            storage_->setAccountConfig(config_);
            settingsPage_->loadConfig(config_);
        }
        syncVideoControls();
        res["ok"] = ok;
        return res;
    }

    if (cmd == QStringLiteral("hangup")) {
        res["ok"] = activeCallId_ >= 0;
        onHangupClicked();
        return res;
    }

    if (cmd == QStringLiteral("dtmf")) {
        const QString digits = obj.value(QStringLiteral("digits")).toString();
        const int cid = (activeCallId_ >= 0) ? activeCallId_ : (engine_ ? engine_->currentCallId() : -1);
        const bool ok = (engine_ && activeCallConnected_ && callAudioActive_ && cid >= 0 && !digits.isEmpty()) ? engine_->sendDtmf(cid, digits) : false;
        if (ok && dialPad_) {
            dialPad_->showDtmfFeedback(digits);
        }
        res[QStringLiteral("ok")] = ok;
        return res;
    }

    if (cmd == QStringLiteral("select_chat")) {
        const QString uri = obj.value(QStringLiteral("uri")).toString();
        selectChatPeer(uri, true);
        res[QStringLiteral("ok")] = !uri.trimmed().isEmpty();
        res[QStringLiteral("activeChatPeer")] = extractPeerKey(imTargetEdit_->text());
        res[QStringLiteral("visibleChatCount")] =
            storage_ ? storage_->chatMessagesForPeer(currentOwnerKey(), extractPeerKey(imTargetEdit_->text()),
                                                     config_.registrarHost, config_.registrarPort)
                           .size()
                     : 0;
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
        const QString target = on && path.isEmpty() ? defaultRecordingPath() : path;
        res["ok"] = changeRecording(on, target);
        if (on) res["path"] = target;
        return res;
    }

    if (cmd == QStringLiteral("nat_probe")) {
        lastNatResult_ = {};
        if (obj.contains("server")) {
            engine_->runNatDetection(obj.value("server").toString());
        } else if (settingsPage_) {
            settingsPage_->triggerNatProbe();
        } else if (engine_) {
            engine_->runNatDetection(config_.stunServer);
        }
        res[QStringLiteral("ok")] = true;
        return res;
    }

    if (cmd == QStringLiteral("theme")) {
        const bool dark = obj.value(QStringLiteral("dark")).toBool(false);
        applyTheme(dark);
        res[QStringLiteral("ok")] = true;
        return res;
    }

    if (cmd == QStringLiteral("screenshot")) {
        const QString path = obj.value(QStringLiteral("path")).toString();
        const QString target = obj.value(QStringLiteral("target")).toString(QStringLiteral("main"));
        if (target == QStringLiteral("settings")) {
            selectPage(4);
        }
        if (path.isEmpty()) {
            res[QStringLiteral("ok")] = false;
            res[QStringLiteral("error")] = QStringLiteral("invalid_path");
            return res;
        }
        QFileInfo fi(path);
        QDir().mkpath(fi.absolutePath());
        repaint();
        const QPixmap pm = grab();
        const bool saved = pm.save(path, "PNG");
        res[QStringLiteral("ok")] = saved;
        res[QStringLiteral("path")] = path;
        res[QStringLiteral("width")] = pm.width();
        res[QStringLiteral("height")] = pm.height();
        return res;
    }

    if (cmd == QStringLiteral("quit")) {
        res[QStringLiteral("ok")] = true;
        QTimer::singleShot(80, this, &QWidget::close);
        return res;
    }

    res[QStringLiteral("ok")] = false;
    res[QStringLiteral("error")] = QStringLiteral("unknown_cmd");
    return res;
}

}  // namespace bupt
