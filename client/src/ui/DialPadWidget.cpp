#include "DialPadWidget.h"

#include <QGridLayout>
#include <QHBoxLayout>
#include <QStyle>
#include <QVBoxLayout>

namespace bupt {

namespace {
struct DialKeySpec {
    const char* digit;
    const char* sub;
};

constexpr DialKeySpec kDialKeys[12] = {
    {"1", " "},    {"2", "ABC"}, {"3", "DEF"},
    {"4", "GHI"},  {"5", "JKL"}, {"6", "MNO"},
    {"7", "PQRS"}, {"8", "TUV"}, {"9", "WXYZ"},
    {"*", "TONE"}, {"0", "+"},   {"#", "SEND"},
};
}  // namespace

DialPadWidget::DialPadWidget(QWidget* parent) : QWidget(parent) {
    auto* outer = new QVBoxLayout(this);
    outer->setContentsMargins(20, 20, 20, 20);
    outer->setSpacing(14);

    auto* title = new QLabel(QStringLiteral("拨号盘"), this);
    title->setProperty("role", "cardTitle");
    outer->addWidget(title);

    // Clean URI input + Backspace
    auto* inputRow = new QHBoxLayout();
    inputRow->setSpacing(8);

    uriEdit_ = new QLineEdit(this);
    uriEdit_->setProperty("mono", true);
    uriEdit_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    uriEdit_->setFixedHeight(38);
    uriEdit_->setClearButtonEnabled(true);
    uriEdit_->setPlaceholderText(QStringLiteral("输入分机号或 sip:3002@127.0.0.1:5060"));
    uriEdit_->setText(ext3002Uri_);
    connect(uriEdit_, &QLineEdit::textChanged, this, &DialPadWidget::targetUriChanged);
    connect(uriEdit_, &QLineEdit::returnPressed, this, [this]() {
        const QString target = targetUri();
        if (!target.isEmpty()) {
            emit videoCallRequested(target);
        }
    });

    backspaceBtn_ = new QPushButton(QStringLiteral("⌫"), this);
    backspaceBtn_->setProperty("btnRole", "ghost");
    backspaceBtn_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    backspaceBtn_->setFixedSize(42, 38);
    backspaceBtn_->setToolTip(QStringLiteral("退格"));
    connect(backspaceBtn_, &QPushButton::clicked, this, &DialPadWidget::handleBackspace);

    inputRow->addWidget(uriEdit_, 1);
    inputRow->addWidget(backspaceBtn_);
    outer->addLayout(inputRow);

    // Quick-target chips
    auto* chipRow = new QHBoxLayout();
    chipRow->setSpacing(8);

    chipExt3002_ = new QPushButton(QStringLiteral("分机 3002"), this);
    chipExt3002_->setProperty("btnRole", "chip");
    chipExt3002_->setToolTip(ext3002Uri_);
    connect(chipExt3002_, &QPushButton::clicked, this, [this]() { setTargetUri(ext3002Uri_); });

    chipIvr_ = new QPushButton(QStringLiteral("测试 IVR 12345"), this);
    chipIvr_->setProperty("btnRole", "chip");
    chipIvr_->setToolTip(ivrUri_);
    connect(chipIvr_, &QPushButton::clicked, this, [this]() { setTargetUri(ivrUri_); });

    chipP2p_ = new QPushButton(QStringLiteral("P2P 5064"), this);
    chipP2p_->setProperty("btnRole", "chip");
    chipP2p_->setToolTip(p2pUri_);
    connect(chipP2p_, &QPushButton::clicked, this, [this]() { setTargetUri(p2pUri_); });

    chipRow->addWidget(chipExt3002_);
    chipRow->addWidget(chipIvr_);
    chipRow->addWidget(chipP2p_);
    chipRow->addStretch(1);
    outer->addLayout(chipRow);

    // Mode hint + DTMF feedback
    modeHintLabel_ = new QLabel(QStringLiteral("点击按键编辑号码，通话中按键发送 DTMF"), this);
    modeHintLabel_->setProperty("role", "caption");
    outer->addWidget(modeHintLabel_);

    dtmfFeedbackLabel_ = new QLabel(this);
    dtmfFeedbackLabel_->setProperty("pill", "p2p");
    dtmfFeedbackLabel_->setProperty("mono", true);
    dtmfFeedbackLabel_->setAlignment(Qt::AlignCenter);
    dtmfFeedbackLabel_->setVisible(false);
    outer->addWidget(dtmfFeedbackLabel_);

    dtmfClearTimer_ = new QTimer(this);
    dtmfClearTimer_->setSingleShot(true);
    dtmfClearTimer_->setInterval(4000);
    connect(dtmfClearTimer_, &QTimer::timeout, this, [this]() {
        recentDtmf_.clear();
        dtmfFeedbackLabel_->setVisible(false);
    });

    // Spacious centered 3x4 keypad
    auto* grid = new QGridLayout();
    grid->setHorizontalSpacing(12);
    grid->setVerticalSpacing(12);

    for (int i = 0; i < 12; ++i) {
        const QString digit = QString::fromLatin1(kDialKeys[i].digit);
        const QString sub = QString::fromLatin1(kDialKeys[i].sub);
        auto* btn = new QPushButton(this);
        btn->setProperty("btnRole", "dialKey");
        btn->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
        btn->setMinimumHeight(60);
        btn->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);

        auto* keyLayout = new QVBoxLayout(btn);
        keyLayout->setContentsMargins(2, 6, 2, 6);
        keyLayout->setSpacing(1);

        auto* digitLbl = new QLabel(digit, btn);
        digitLbl->setAlignment(Qt::AlignCenter);
        digitLbl->setAttribute(Qt::WA_TransparentForMouseEvents);
        QFont df = digitLbl->font();
        df.setPointSize(18);
        df.setBold(true);
        digitLbl->setFont(df);

        auto* subLbl = new QLabel(sub, btn);
        subLbl->setAlignment(Qt::AlignCenter);
        subLbl->setAttribute(Qt::WA_TransparentForMouseEvents);
        subLbl->setProperty("role", "caption");
        QFont sf = subLbl->font();
        sf.setPointSize(9);
        subLbl->setFont(sf);

        keyLayout->addWidget(digitLbl);
        keyLayout->addWidget(subLbl);

        connect(btn, &QPushButton::clicked, this, [this, digit]() { handleKeyPressed(digit); });
        grid->addWidget(btn, i / 3, i % 3);
    }
    outer->addLayout(grid, 1);

    // Prominent Voice & Video Call Buttons
    auto* callRow = new QHBoxLayout();
    callRow->setSpacing(12);

    voiceCallBtn_ = new QPushButton(QStringLiteral("语音呼叫"), this);
    voiceCallBtn_->setProperty("btnRole", "voice");
    voiceCallBtn_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    voiceCallBtn_->setFixedHeight(42);
    connect(voiceCallBtn_, &QPushButton::clicked, this, [this]() {
        const QString target = targetUri();
        if (!target.isEmpty()) {
            emit voiceCallRequested(target);
        }
    });

    videoCallBtn_ = new QPushButton(QStringLiteral("视频呼叫"), this);
    videoCallBtn_->setProperty("btnRole", "video");
    videoCallBtn_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    videoCallBtn_->setFixedHeight(42);
    connect(videoCallBtn_, &QPushButton::clicked, this, [this]() {
        const QString target = targetUri();
        if (!target.isEmpty()) {
            emit videoCallRequested(target);
        }
    });

    callRow->addWidget(voiceCallBtn_, 1);
    callRow->addWidget(videoCallBtn_, 1);
    outer->addLayout(callRow);
}

QString DialPadWidget::targetUri() const {
    return uriEdit_->text().trimmed();
}

void DialPadWidget::setTargetUri(const QString& uri) {
    uriEdit_->setText(uri.trimmed());
}

void DialPadWidget::setInCall(bool inCall) {
    inCall_ = inCall;
    if (inCall_) {
        modeHintLabel_->setText(QStringLiteral("通话中 · 按键将实时发送 DTMF 信号"));
        modeHintLabel_->setProperty("pill", "online");
    } else {
        modeHintLabel_->setText(QStringLiteral("点击按键编辑号码，通话中按键发送 DTMF"));
        modeHintLabel_->setProperty("pill", QVariant());
        recentDtmf_.clear();
        dtmfFeedbackLabel_->setVisible(false);
    }
    modeHintLabel_->style()->unpolish(modeHintLabel_);
    modeHintLabel_->style()->polish(modeHintLabel_);
}

void DialPadWidget::showDtmfFeedback(const QString& digits) {
    recentDtmf_.append(digits);
    if (recentDtmf_.size() > 16) {
        recentDtmf_ = recentDtmf_.right(16);
    }
    dtmfFeedbackLabel_->setText(QStringLiteral("已发送 DTMF: %1").arg(recentDtmf_));
    dtmfFeedbackLabel_->setVisible(true);
    dtmfClearTimer_->start();
}

void DialPadWidget::setCallAvailability(bool idle, bool video) {
    voiceCallBtn_->setEnabled(idle);
    videoCallBtn_->setEnabled(idle && video);
}

void DialPadWidget::setServerContext(const QString& extensionUri, const QString& ivrUri, const QString& directUri) {
    ext3002Uri_ = extensionUri;
    ivrUri_ = ivrUri;
    p2pUri_ = directUri;
    chipExt3002_->setVisible(!extensionUri.isEmpty());
    chipIvr_->setVisible(!ivrUri.isEmpty());
    chipP2p_->setVisible(!directUri.isEmpty());
    chipExt3002_->setText(QStringLiteral("分机 ") + extensionUri.section('@', 0, 0).mid(4));
    chipP2p_->setText(QStringLiteral("单机直连 ") + directUri.section(':', -1));
    chipExt3002_->setToolTip(ext3002Uri_);
    chipIvr_->setToolTip(ivrUri_);
    chipP2p_->setToolTip(p2pUri_);
}

void DialPadWidget::handleKeyPressed(const QString& digit) {
    if (inCall_) {
        emit dtmfRequested(digit);
    } else {
        appendDigitToTarget(digit);
    }
}

void DialPadWidget::handleBackspace() {
    QString current = uriEdit_->text();
    if (!current.isEmpty()) {
        current.chop(1);
        uriEdit_->setText(current);
    }
}

void DialPadWidget::appendDigitToTarget(const QString& digit) {
    QString current = uriEdit_->text();
    if (current.startsWith(QStringLiteral("sip:"), Qt::CaseInsensitive) &&
        current.contains(QLatin1Char('@'))) {
        const int atIdx = current.indexOf(QLatin1Char('@'));
        current.insert(atIdx, digit);
        uriEdit_->setText(current);
    } else {
        uriEdit_->setText(current + digit);
    }
}

}  // namespace bupt
