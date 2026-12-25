#include "DialPadWidget.h"

#include <QGridLayout>
#include <QHBoxLayout>
#include <QLineEdit>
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
    auto* root = new QVBoxLayout(this);
    root->setContentsMargins(8, 10, 8, 8);
    root->setSpacing(10);

    // Target URI Input Section
    auto* uriHeader = new QLabel(QStringLiteral("目标 SIP URI / 分机号"), this);
    uriHeader->setProperty("role", "sectionTitle");
    root->addWidget(uriHeader);

    auto* inputRow = new QHBoxLayout();
    inputRow->setSpacing(6);

    uriCombo_ = new QComboBox(this);
    uriCombo_->setEditable(true);
    uriCombo_->setInsertPolicy(QComboBox::NoInsert);
    uriCombo_->addItems({
        ext3002Uri_,
        ivrUri_,
        p2pUri_,
        QStringLiteral("sip:3001@127.0.0.1:5060"),
        QStringLiteral("sip:12345@10.105.240.15:5060"),
    });
    if (auto* le = uriCombo_->lineEdit()) {
        le->setProperty("mono", true);
        le->setPlaceholderText(QStringLiteral("输入 sip:3002@127.0.0.1:5060 或分机号"));
        le->setClearButtonEnabled(true);
        connect(le, &QLineEdit::textChanged, this, &DialPadWidget::targetUriChanged);
        connect(le, &QLineEdit::returnPressed, this, [this]() {
            const QString target = targetUri();
            if (!target.isEmpty()) {
                emit videoCallRequested(target);
            }
        });
    }
    uriCombo_->setCurrentText(ext3002Uri_);

    backspaceBtn_ = new QPushButton(QStringLiteral("⌫"), this);
    backspaceBtn_->setProperty("btnRole", "ghost");
    backspaceBtn_->setFixedWidth(40);
    backspaceBtn_->setToolTip(QStringLiteral("退格删除"));
    connect(backspaceBtn_, &QPushButton::clicked, this, &DialPadWidget::handleBackspace);

    inputRow->addWidget(uriCombo_, 1);
    inputRow->addWidget(backspaceBtn_);
    root->addLayout(inputRow);

    // Quick-target chips
    auto* chipRow = new QHBoxLayout();
    chipRow->setSpacing(6);

    chipExt3002_ = new QPushButton(QStringLiteral("分机 3002"), this);
    chipExt3002_->setProperty("btnRole", "chip");
    chipExt3002_->setToolTip(ext3002Uri_);
    connect(chipExt3002_, &QPushButton::clicked, this, [this]() { setTargetUri(ext3002Uri_); });

    chipIvr_ = new QPushButton(QStringLiteral("测试 IVR 12345"), this);
    chipIvr_->setProperty("btnRole", "chip");
    chipIvr_->setToolTip(ivrUri_);
    connect(chipIvr_, &QPushButton::clicked, this, [this]() { setTargetUri(ivrUri_); });

    chipP2p_ = new QPushButton(QStringLiteral("P2P 直连"), this);
    chipP2p_->setProperty("btnRole", "chip");
    chipP2p_->setToolTip(p2pUri_);
    connect(chipP2p_, &QPushButton::clicked, this, [this]() { setTargetUri(p2pUri_); });

    chipRow->addWidget(chipExt3002_);
    chipRow->addWidget(chipIvr_);
    chipRow->addWidget(chipP2p_);
    root->addLayout(chipRow);

    // Mode hint + DTMF feedback bar
    modeHintLabel_ = new QLabel(QStringLiteral("空闲拨号模式 · 点击按键输入号码或直接编辑 URI"), this);
    modeHintLabel_->setProperty("role", "caption");
    modeHintLabel_->setAlignment(Qt::AlignCenter);
    root->addWidget(modeHintLabel_);

    dtmfFeedbackLabel_ = new QLabel(this);
    dtmfFeedbackLabel_->setProperty("pill", "p2p");
    dtmfFeedbackLabel_->setProperty("mono", true);
    dtmfFeedbackLabel_->setAlignment(Qt::AlignCenter);
    dtmfFeedbackLabel_->setVisible(false);
    root->addWidget(dtmfFeedbackLabel_);

    dtmfClearTimer_ = new QTimer(this);
    dtmfClearTimer_->setSingleShot(true);
    dtmfClearTimer_->setInterval(4000);
    connect(dtmfClearTimer_, &QTimer::timeout, this, [this]() {
        recentDtmf_.clear();
        dtmfFeedbackLabel_->setVisible(false);
    });

    // 3x4 Modern Dialpad
    auto* grid = new QGridLayout();
    grid->setHorizontalSpacing(8);
    grid->setVerticalSpacing(8);

    for (int i = 0; i < 12; ++i) {
        const QString digit = QString::fromLatin1(kDialKeys[i].digit);
        const QString sub = QString::fromLatin1(kDialKeys[i].sub);
        auto* btn = new QPushButton(this);
        btn->setProperty("btnRole", "dialKey");
        btn->setMinimumHeight(52);
        btn->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);

        auto* keyLayout = new QVBoxLayout(btn);
        keyLayout->setContentsMargins(2, 4, 2, 4);
        keyLayout->setSpacing(0);

        auto* digitLbl = new QLabel(digit, btn);
        digitLbl->setAlignment(Qt::AlignCenter);
        digitLbl->setAttribute(Qt::WA_TransparentForMouseEvents);
        QFont df = digitLbl->font();
        df.setPointSize(16);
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
    root->addLayout(grid, 1);

    // Prominent Voice / Video Call Buttons
    auto* callRow = new QHBoxLayout();
    callRow->setSpacing(10);

    voiceCallBtn_ = new QPushButton(QStringLiteral("语音呼叫"), this);
    voiceCallBtn_->setProperty("btnRole", "voice");
    voiceCallBtn_->setMinimumHeight(42);
    connect(voiceCallBtn_, &QPushButton::clicked, this, [this]() {
        const QString target = targetUri();
        if (!target.isEmpty()) {
            emit voiceCallRequested(target);
        }
    });

    videoCallBtn_ = new QPushButton(QStringLiteral("视频呼叫"), this);
    videoCallBtn_->setProperty("btnRole", "video");
    videoCallBtn_->setMinimumHeight(42);
    connect(videoCallBtn_, &QPushButton::clicked, this, [this]() {
        const QString target = targetUri();
        if (!target.isEmpty()) {
            emit videoCallRequested(target);
        }
    });

    callRow->addWidget(voiceCallBtn_, 1);
    callRow->addWidget(videoCallBtn_, 1);
    root->addLayout(callRow);
}

QString DialPadWidget::targetUri() const {
    return uriCombo_->currentText().trimmed();
}

void DialPadWidget::setTargetUri(const QString& uri) {
    uriCombo_->setCurrentText(uri.trimmed());
}

void DialPadWidget::setInCall(bool inCall) {
    inCall_ = inCall;
    if (inCall_) {
        modeHintLabel_->setText(QStringLiteral("通话中 · 按下拨号键实时发送 RFC 2833 DTMF"));
        modeHintLabel_->setProperty("pill", "online");
    } else {
        modeHintLabel_->setText(QStringLiteral("空闲拨号模式 · 点击按键输入号码或直接编辑 URI"));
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
    dtmfFeedbackLabel_->setText(QStringLiteral("RFC 2833 DTMF 已发送: %1").arg(recentDtmf_));
    dtmfFeedbackLabel_->setVisible(true);
    dtmfClearTimer_->start();
}

void DialPadWidget::setServerContext(const QString& serverHost,
                                     int serverPort,
                                     const QString& p2pTargetUri) {
    const QString host = serverHost.isEmpty() ? QStringLiteral("127.0.0.1") : serverHost;
    const int port = serverPort > 0 ? serverPort : 5060;
    ext3002Uri_ = QStringLiteral("sip:3002@%1:%2").arg(host).arg(port);
    ivrUri_ = QStringLiteral("sip:12345@%1:%2").arg(host).arg(port);
    if (!p2pTargetUri.isEmpty()) {
        p2pUri_ = p2pTargetUri;
    }
    chipExt3002_->setToolTip(ext3002Uri_);
    chipIvr_->setToolTip(ivrUri_);
    chipP2p_->setToolTip(p2pUri_);
}

void DialPadWidget::handleKeyPressed(const QString& digit) {
    if (inCall_) {
        showDtmfFeedback(digit);
        emit dtmfRequested(digit);
    } else {
        appendDigitToTarget(digit);
    }
}

void DialPadWidget::handleBackspace() {
    QString current = uriCombo_->currentText();
    if (!current.isEmpty()) {
        current.chop(1);
        uriCombo_->setCurrentText(current);
    }
}

void DialPadWidget::appendDigitToTarget(const QString& digit) {
    QString current = uriCombo_->currentText();
    if (current.startsWith(QStringLiteral("sip:"), Qt::CaseInsensitive) && current.contains(QLatin1Char('@'))) {
        // Insert into user part before '@' when editing a full SIP URI
        const int atIdx = current.indexOf(QLatin1Char('@'));
        current.insert(atIdx, digit);
        uriCombo_->setCurrentText(current);
    } else {
        uriCombo_->setCurrentText(current + digit);
    }
}

}  // namespace bupt
