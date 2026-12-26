#include "SipInspectorWidget.h"
#include "../core/SipTrace.h"
#include <QSaveFile>
#include <QSignalBlocker>

#include <QApplication>
#include <QClipboard>
#include <QDateTime>
#include <QFile>
#include <QFileDialog>
#include <QFontDatabase>
#include <QFrame>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QMessageBox>
#include <QRegularExpression>
#include <QScrollBar>
#include <QSplitter>
#include <QTextCharFormat>
#include <QTextStream>
#include <QVBoxLayout>

namespace bupt {

class SipSdpSyntaxHighlighter : public QSyntaxHighlighter {
public:
    explicit SipSdpSyntaxHighlighter(QTextDocument* parent) : QSyntaxHighlighter(parent) {
        updatePalette(false);
    }

    void updatePalette(bool dark) {
        startLineFmt_.setForeground(dark ? QColor(96, 165, 250) : QColor(27, 75, 156));
        startLineFmt_.setFontWeight(QFont::Bold);

        statusOkFmt_.setForeground(dark ? QColor(52, 211, 153) : QColor(5, 150, 105));
        statusOkFmt_.setFontWeight(QFont::Bold);

        statusWarnFmt_.setForeground(dark ? QColor(251, 191, 36) : QColor(180, 83, 9));
        statusWarnFmt_.setFontWeight(QFont::Bold);

        headerNameFmt_.setForeground(dark ? QColor(147, 197, 253) : QColor(30, 64, 175));
        headerNameFmt_.setFontWeight(QFont::Bold);

        uriFmt_.setForeground(dark ? QColor(45, 212, 191) : QColor(15, 118, 110));

        sdpKeyFmt_.setForeground(dark ? QColor(192, 132, 252) : QColor(109, 40, 217));
        sdpKeyFmt_.setFontWeight(QFont::Bold);

        sdpMediaFmt_.setForeground(dark ? QColor(52, 211, 153) : QColor(4, 120, 87));
        sdpMediaFmt_.setFontWeight(QFont::Bold);

        sdpIceFmt_.setForeground(dark ? QColor(251, 191, 36) : QColor(180, 83, 9));

        rehighlight();
    }

protected:
    void highlightBlock(const QString& text) override {
        if (text.isEmpty()) {
            return;
        }
        if (text.startsWith(QStringLiteral("SIP/2.0 "))) {
            const bool is4xxPlus = text.size() > 8 && (text[8] == QLatin1Char('4') ||
                                                      text[8] == QLatin1Char('5') ||
                                                      text[8] == QLatin1Char('6'));
            const bool is2xx = text.size() > 8 && text[8] == QLatin1Char('2');
            setFormat(0, text.size(), is4xxPlus ? statusWarnFmt_ : (is2xx ? statusOkFmt_ : startLineFmt_));
            return;
        }

        static const QRegularExpression kReqLineRe(
            QStringLiteral("^(INVITE|REGISTER|ACK|BYE|CANCEL|OPTIONS|MESSAGE|INFO|UPDATE|REFER|SUBSCRIBE|NOTIFY|PRACK)\\s+.*SIP/2\\.0$"));
        if (kReqLineRe.match(text).hasMatch()) {
            setFormat(0, text.size(), startLineFmt_);
            return;
        }

        static const QRegularExpression kSdpLineRe(QStringLiteral("^([a-z])=(.*)$"));
        if (kSdpLineRe.match(text).hasMatch()) {
            setFormat(0, 2, sdpKeyFmt_);
            if (text.startsWith(QStringLiteral("m=")) || text.startsWith(QStringLiteral("c="))) {
                setFormat(2, text.size() - 2, sdpMediaFmt_);
            } else if (text.contains(QStringLiteral("candidate:")) ||
                       text.contains(QStringLiteral("ice-")) ||
                       text.contains(QStringLiteral("sendonly")) ||
                       text.contains(QStringLiteral("inactive")) ||
                       text.contains(QStringLiteral("rtpmap:"))) {
                setFormat(2, text.size() - 2, sdpIceFmt_);
            }
            return;
        }

        const int colon = text.indexOf(QLatin1Char(':'));
        if (colon > 0 && colon < 36) {
            setFormat(0, colon + 1, headerNameFmt_);
        }

        static const QRegularExpression kUriRe(QStringLiteral("sips?:[^\\s>;\"']+"));
        auto it = kUriRe.globalMatch(text);
        while (it.hasNext()) {
            const auto m = it.next();
            setFormat(m.capturedStart(), m.capturedLength(), uriFmt_);
        }
    }

private:
    QTextCharFormat startLineFmt_;
    QTextCharFormat statusOkFmt_;
    QTextCharFormat statusWarnFmt_;
    QTextCharFormat headerNameFmt_;
    QTextCharFormat uriFmt_;
    QTextCharFormat sdpKeyFmt_;
    QTextCharFormat sdpMediaFmt_;
    QTextCharFormat sdpIceFmt_;
};

namespace {
bool hasRealSdpBody(const SipPacketRecord& rec) {
    return rec.hasSdp;
}

// Restrained Wireshark-inspired subtle row tint palette (crisp in both Light and Dark)
QPair<QColor, QColor> colorForPacket(const SipPacketRecord& rec, bool dark) {
    const QString m = rec.methodOrStatus.toUpper();
    if (m.startsWith(QStringLiteral("INVITE")) || m.startsWith(QStringLiteral("ACK")) ||
        m.startsWith(QStringLiteral("BYE")) || m.startsWith(QStringLiteral("CANCEL")) ||
        m.startsWith(QStringLiteral("UPDATE"))) {
        return dark ? qMakePair(QColor(147, 197, 253), QColor(30, 58, 138, 45))
                    : qMakePair(QColor(27, 75, 156), QColor(239, 246, 255));
    }
    if (m.startsWith(QStringLiteral("200")) || m.startsWith(QStringLiteral("202"))) {
        return dark ? qMakePair(QColor(52, 211, 153), QColor(6, 78, 59, 45))
                    : qMakePair(QColor(6, 95, 70), QColor(236, 253, 245));
    }
    if (m.startsWith(QStringLiteral("100")) || m.startsWith(QStringLiteral("180")) ||
        m.startsWith(QStringLiteral("183"))) {
        return dark ? qMakePair(QColor(125, 211, 252), QColor(12, 74, 110, 38))
                    : qMakePair(QColor(3, 105, 161), QColor(240, 249, 255));
    }
    if (m.startsWith(QStringLiteral("401")) || m.startsWith(QStringLiteral("407"))) {
        return dark ? qMakePair(QColor(251, 191, 36), QColor(120, 53, 15, 50))
                    : qMakePair(QColor(146, 64, 14), QColor(255, 251, 235));
    }
    if (m.startsWith(QChar('4')) || m.startsWith(QChar('5')) || m.startsWith(QChar('6'))) {
        return dark ? qMakePair(QColor(248, 113, 113), QColor(127, 29, 29, 50))
                    : qMakePair(QColor(153, 27, 27), QColor(254, 242, 242));
    }
    if (m.startsWith(QStringLiteral("MESSAGE"))) {
        return dark ? qMakePair(QColor(196, 181, 253), QColor(76, 29, 149, 45))
                    : qMakePair(QColor(91, 33, 182), QColor(245, 243, 255));
    }
    if (m.startsWith(QStringLiteral("REGISTER"))) {
        return dark ? qMakePair(QColor(94, 234, 212), QColor(19, 78, 74, 40))
                    : qMakePair(QColor(15, 118, 110), QColor(240, 253, 250));
    }
    if (m.startsWith(QStringLiteral("OPTIONS"))) {
        return dark ? qMakePair(QColor(148, 163, 184), QColor(30, 41, 59, 30))
                    : qMakePair(QColor(107, 114, 128), QColor(249, 250, 251));
    }
    return dark ? qMakePair(QColor(226, 232, 240), QColor(15, 23, 42, 0))
                : qMakePair(QColor(17, 24, 39), QColor(255, 255, 255, 0));
}
}  // namespace

SipInspectorWidget::SipInspectorWidget(QWidget* parent) : QWidget(parent) {
    auto* root = new QVBoxLayout(this);
    root->setContentsMargins(0, 0, 0, 0);
    root->setSpacing(0);

    auto* card = new QFrame(this);
    card->setProperty("card", true);
    auto* cardLayout = new QVBoxLayout(card);
    cardLayout->setContentsMargins(14, 12, 14, 12);
    cardLayout->setSpacing(10);

    // Unified clean top toolbar
    auto* topBar = new QHBoxLayout();
    topBar->setSpacing(10);

    auto* titleLbl = new QLabel(QStringLiteral("SIP / SDP 信令记录"), card);
    titleLbl->setProperty("role", "sectionTitle");

    filterEdit_ = new QLineEdit(card);
    filterEdit_->setObjectName(QStringLiteral("SipFilter"));
    filterEdit_->setProperty("mono", true);
    filterEdit_->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    filterEdit_->setFixedHeight(32);
    filterEdit_->setPlaceholderText(QStringLiteral("方法、状态码、Call-ID 或 SDP"));
    filterEdit_->setClearButtonEnabled(true);
    connect(filterEdit_, &QLineEdit::textChanged, this, [this]() { rebuildTable(); });

    sdpOnlyCheck_ = new QCheckBox(QStringLiteral("仅显示含 SDP"), card);
    connect(sdpOnlyCheck_, &QCheckBox::toggled, this, [this]() { rebuildTable(); });

    focusBtn_ = new QPushButton(QStringLiteral("聚焦会话"), card);
    focusBtn_->setObjectName(QStringLiteral("SipFocus"));
    focusBtn_->setCheckable(true);
    focusBtn_->setEnabled(false);
    focusBtn_->setProperty("btnRole", "ghost");
    focusBtn_->setToolTip(QStringLiteral("按所选行的 Call-ID 筛选，可继续按方法和 SDP 过滤"));
    connect(focusBtn_, &QPushButton::toggled, this, [this](bool on) {
        focusedCall_ = on && selectedStorageIndex_ >= 0 ? packets_[selectedStorageIndex_].callId : QString();
        focusBtn_->setText(on ? QStringLiteral("全部会话") : QStringLiteral("聚焦会话"));
        manualSelection_ = on;
        rebuildTable();
    });

    countLabel_ = new QLabel(QStringLiteral("0 条信令"), card);
    countLabel_->setProperty("pill", "info");
    countLabel_->setProperty("mono", true);

    clearBtn_ = new QPushButton(QStringLiteral("清空"), card);
    clearBtn_->setProperty("btnRole", "ghost");
    connect(clearBtn_, &QPushButton::clicked, this, &SipInspectorWidget::clear);

    exportBtn_ = new QPushButton(QStringLiteral("导出日志"), card);
    exportBtn_->setProperty("btnRole", "ghost");
    connect(exportBtn_, &QPushButton::clicked, this, &SipInspectorWidget::exportLogs);

    mediaBtn_ = new QPushButton(QStringLiteral("媒体路径"), card);
    mediaBtn_->setProperty("btnRole", "ghost");
    mediaBtn_->setToolTip(QStringLiteral("查看本次通话的音频与视频选定路径、PT、SSRC 及分流计数"));
    mediaBtn_->setCheckable(true);
    mediaBtn_->setEnabled(false);
    connect(mediaBtn_, &QPushButton::toggled, this, [this](bool on) {
        detailStack_->setCurrentIndex(on ? 1 : 0);
        mediaBtn_->setText(on ? QStringLiteral("信令详情") : QStringLiteral("媒体路径"));
    });

    topBar->addWidget(titleLbl);
    topBar->addWidget(filterEdit_, 1);
    topBar->addWidget(sdpOnlyCheck_);
    topBar->addWidget(focusBtn_);
    topBar->addWidget(mediaBtn_);
    topBar->addWidget(countLabel_);
    topBar->addWidget(clearBtn_);
    topBar->addWidget(exportBtn_);
    cardLayout->addLayout(topBar);

    // Wide horizontal split: Left (54%) Packet Table | Right (46%) Raw SIP/SDP Inspector
    auto* splitter = new QSplitter(Qt::Horizontal, card);
    splitter->setChildrenCollapsible(false);
    splitter->setHandleWidth(10);

    packetTable_ = new QTableWidget(0, 6, splitter);
    packetTable_->setHorizontalHeaderLabels({
        QStringLiteral("#"),
        QStringLiteral("时间"),
        QStringLiteral("方向"),
        QStringLiteral("协议"),
        QStringLiteral("方法 / 状态"),
        QStringLiteral("摘要"),
    });
    packetTable_->setSelectionBehavior(QAbstractItemView::SelectRows);
    packetTable_->setSelectionMode(QAbstractItemView::SingleSelection);
    packetTable_->setEditTriggers(QAbstractItemView::NoEditTriggers);
    packetTable_->verticalHeader()->setVisible(false);
    packetTable_->verticalHeader()->setDefaultSectionSize(26);
    packetTable_->setShowGrid(false);
    packetTable_->setWordWrap(false);

    auto* hdr = packetTable_->horizontalHeader();
    hdr->setMinimumSectionSize(30);
    hdr->setSectionResizeMode(0, QHeaderView::ResizeToContents);
    hdr->setSectionResizeMode(1, QHeaderView::ResizeToContents);
    hdr->setSectionResizeMode(2, QHeaderView::ResizeToContents);
    hdr->setSectionResizeMode(3, QHeaderView::ResizeToContents);
    hdr->setSectionResizeMode(4, QHeaderView::ResizeToContents);
    hdr->setSectionResizeMode(5, QHeaderView::Stretch);

    connect(packetTable_, &QTableWidget::currentCellChanged, this,
            [this](int currentRow, int, int, int) {
                if (currentRow < 0) {
                    return;
                }
                auto* idItem = packetTable_->item(currentRow, 0);
                if (!idItem) {
                    return;
                }
                showPacketDetails(idItem->data(Qt::UserRole).toInt());
            });

    connect(packetTable_, &QTableWidget::cellClicked, this, [this](int, int) {
        manualSelection_ = true;
        showMedia(false);
    });

    // Right raw SIP/SDP detail viewer
    detailStack_ = new QStackedWidget(splitter);
    auto* detailWrap = new QWidget(detailStack_);
    auto* detailLayout = new QVBoxLayout(detailWrap);
    detailLayout->setContentsMargins(0, 0, 0, 0);
    detailLayout->setSpacing(6);

    auto* detailHeader = new QHBoxLayout();
    detailMetaLabel_ = new QLabel(QStringLiteral("点击左侧信令查看完整 SIP 头部与 SDP 载荷"), detailWrap);
    detailMetaLabel_->setTextFormat(Qt::PlainText);
    detailMetaLabel_->setMinimumWidth(0);
    detailMetaLabel_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    detailMetaLabel_->setProperty("role", "caption");
    detailMetaLabel_->setProperty("mono", true);

    copyBtn_ = new QPushButton(QStringLiteral("复制脱敏文本"), detailWrap);
    copyBtn_->setProperty("btnRole", "ghost");
    connect(copyBtn_, &QPushButton::clicked, this, &SipInspectorWidget::copySelectedRaw);

    detailHeader->addWidget(detailMetaLabel_, 1);
    detailHeader->addWidget(copyBtn_);
    detailLayout->addLayout(detailHeader);
    transactionLabel_ = new QLabel(detailWrap);
    transactionLabel_->setObjectName(QStringLiteral("TransactionInfo"));
    transactionLabel_->setProperty("role", "caption");
    transactionLabel_->setTextFormat(Qt::PlainText);
    transactionLabel_->setTextInteractionFlags(Qt::TextSelectableByMouse);
    transactionLabel_->setWordWrap(true);
    transactionLabel_->setText(QStringLiteral("鉴权、密钥与消息正文已隐藏。仅显示应用层信令。"));
    detailLayout->addWidget(transactionLabel_);

    detailText_ = new QPlainTextEdit(detailWrap);
    detailText_->setObjectName(QStringLiteral("RawSipText"));
    detailText_->setReadOnly(true);
    detailText_->setProperty("mono", true);
    detailText_->setLineWrapMode(QPlainTextEdit::NoWrap);
    QFont mf = QFontDatabase::systemFont(QFontDatabase::FixedFont);
    mf.setPointSize(11);
    detailText_->setFont(mf);
    detailText_->setPlaceholderText(QStringLiteral("选择一条信令，查看脱敏的 SIP 头部和 SDP 内容。"));

    highlighter_ = new SipSdpSyntaxHighlighter(detailText_->document());
    detailLayout->addWidget(detailText_, 1);

    splitter->addWidget(packetTable_);
    detailStack_->addWidget(detailWrap);
    auto* mediaPane = new QWidget(detailStack_);
    auto* mediaLayout = new QVBoxLayout(mediaPane);
    mediaLayout->setContentsMargins(0, 0, 0, 0);
    mediaLayout->setSpacing(6);
    auto* mediaHeader = new QHBoxLayout();
    mediaTitle_ = new QLabel(mediaPane);
    mediaTitle_->setProperty("role", "sectionTitle");
    mediaTitle_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    mediaTitle_->setToolTip(QStringLiteral("每 500 毫秒采样。协商方向与本机实际发送状态分列。流重建后包计数可能重置。"));
    auto* findCall = new QPushButton(QStringLiteral("定位信令"), mediaPane);
    findCall->setProperty("btnRole", "ghost");
    connect(findCall, &QPushButton::clicked, this, [this] {
        if (!focusMediaCall()) mediaTitle_->setText(QStringLiteral("未保留对应信令"));
    });
    auto* copyMedia = new QPushButton(QStringLiteral("复制明细"), mediaPane);
    copyMedia->setProperty("btnRole", "ghost");
    connect(copyMedia, &QPushButton::clicked, this, [this] {
        QApplication::clipboard()->setText(mediaTitle_->text() + QLatin1Char('\n') + mediaText_->toPlainText());
    });
    mediaHeader->addWidget(mediaTitle_, 1);
    mediaHeader->addWidget(findCall);
    mediaHeader->addWidget(copyMedia);
    mediaLayout->addLayout(mediaHeader);
    mediaText_ = new QPlainTextEdit(mediaPane);
    mediaText_->setObjectName(QStringLiteral("MediaDetails"));
    mediaText_->setReadOnly(true);
    mediaText_->setProperty("mono", true);
    mediaText_->setFont(mf);
    mediaLayout->addWidget(mediaText_, 1);
    detailStack_->addWidget(mediaPane);
    splitter->addWidget(detailStack_);
    splitter->setStretchFactor(0, 54);
    splitter->setStretchFactor(1, 46);
    cardLayout->addWidget(splitter, 1);

    root->addWidget(card);
}

void SipInspectorWidget::updateMedia(const QosSnapshot& stats, bool videoSending, int remoteFrames) {
    if (stats.callId.isEmpty() || (!stats.audio.hasStats && !stats.video.hasStats)) return;
    mediaCall_ = stats.callId;
    mediaBtn_->setEnabled(true);
    mediaTitle_->setText(QStringLiteral("实时 · ") +
                         QDateTime::fromMSecsSinceEpoch(stats.timestampMs).toString(QStringLiteral("HH:mm:ss")));
    const int scroll = mediaText_->verticalScrollBar()->value();
    mediaText_->setPlainText(mediaSummary(stats, videoSending, remoteFrames));
    mediaText_->verticalScrollBar()->setValue(scroll);
}

void SipInspectorWidget::resetMedia() {
    mediaBtn_->setChecked(false);
    mediaBtn_->setEnabled(false);
    mediaCall_.clear();
    mediaText_->clear();
    mediaTitle_->clear();
}

void SipInspectorWidget::finishMedia() {
    if (!mediaCall_.isEmpty()) mediaTitle_->setText(QStringLiteral("已结束 · 末次采样"));
}

bool SipInspectorWidget::showMedia(bool visible) {
    if (visible && !mediaBtn_->isEnabled()) return false;
    mediaBtn_->setChecked(visible);
    return true;
}

bool SipInspectorWidget::focusMediaCall() {
    if (mediaCall_.isEmpty()) return false;
    // Prefer the most recent answer so its paired request time is visible.
    int match = -1;
    for (int i = packets_.size() - 1; i >= 0; --i) {
        const auto& packet = packets_.at(i);
        if (packet.callId != mediaCall_) continue;
        if (match < 0) match = i;
        if (packet.response && packet.hasSdp && packet.cseq.endsWith(QStringLiteral(" INVITE"))) {
            match = i;
            break;
        }
    }
    if (match < 0) return false;
    const QSignalBlocker search(filterEdit_), sdp(sdpOnlyCheck_), toggle(focusBtn_);
    filterEdit_->clear();
    sdpOnlyCheck_->setChecked(false);
    focusedCall_ = mediaCall_;
    focusBtn_->setChecked(true);
    focusBtn_->setText(QStringLiteral("全部会话"));
    selectedStorageIndex_ = match;
    manualSelection_ = true;
    rebuildTable();
    showMedia(false);
    return true;
}

void SipInspectorWidget::appendPacket(const bupt::SipPacketRecord& record) {
    // Bound both retained text and QTableWidget allocations. Batch eviction
    // avoids rebuilding the table for every subsequent incoming packet.
    if (packets_.size() >= 1000) {
        packets_.remove(0, 100);
        selectedStorageIndex_ = std::max(-1, selectedStorageIndex_ - 100);
        rebuildTable();
    }
    const int storageIdx = packets_.size();
    packets_.push_back(record);


    if (matchesFilter(record)) {
        auto* sb = packetTable_->verticalScrollBar();
        const bool wasAtBottom = !sb || sb->value() >= sb->maximum() - 4;
        addRowForPacket(record, storageIdx);
        if (wasAtBottom) {
            packetTable_->scrollToBottom();
        }
        const bool isRealSdp = hasRealSdpBody(record);
        const bool selectedHasRealSdp =
            (selectedStorageIndex_ >= 0 && selectedStorageIndex_ < packets_.size())
                ? hasRealSdpBody(packets_[selectedStorageIndex_])
                : false;
        const bool isInviteWithSdp =
            isRealSdp && record.methodOrStatus.startsWith(QStringLiteral("INVITE"), Qt::CaseInsensitive);
        if (selectedStorageIndex_ < 0 || (!manualSelection_ && ((!selectedHasRealSdp && isRealSdp) || isInviteWithSdp))) {
            const int row = packetTable_->rowCount() - 1;
            packetTable_->selectRow(row);
            showPacketDetails(storageIdx);
        }
    }
    countLabel_->setText(QStringLiteral("%1 / %2").arg(packetTable_->rowCount()).arg(packets_.size()));
}

void SipInspectorWidget::clear() {
    packets_.clear();
    manualSelection_ = false;
    focusedCall_.clear();
    const QSignalBlocker block(focusBtn_);
    focusBtn_->setChecked(false);
    focusBtn_->setEnabled(false);
    focusBtn_->setText(QStringLiteral("聚焦会话"));
    filterEdit_->clear();
    sdpOnlyCheck_->setChecked(false);
    transactionLabel_->clear();
    copyBtn_->setEnabled(false);
    selectedStorageIndex_ = -1;
    packetTable_->setRowCount(0);
    detailText_->clear();
    detailMetaLabel_->setText(QStringLiteral("已清空 · 等待新的 SIP / SDP 报文"));
    countLabel_->setText(QStringLiteral("0 条信令"));
}

void SipInspectorWidget::setDarkTheme(bool dark) {
    darkTheme_ = dark;
    if (highlighter_) {
        highlighter_->updatePalette(dark);
    }
    rebuildTable();
}

bool SipInspectorWidget::matchesFilter(const bupt::SipPacketRecord& record) const {
    if (!focusedCall_.isEmpty() && record.callId != focusedCall_) return false;
    if (sdpOnlyCheck_->isChecked() && !hasRealSdpBody(record)) {
        return false;
    }
    const QString q = filterEdit_->text().trimmed();
    if (q.isEmpty()) {
        return true;
    }
    return record.methodOrStatus.contains(q, Qt::CaseInsensitive) ||
           record.summary.contains(q, Qt::CaseInsensitive) ||
           record.protocol.contains(q, Qt::CaseInsensitive) ||
           record.srcAddr.contains(q, Qt::CaseInsensitive) ||
           record.dstAddr.contains(q, Qt::CaseInsensitive) ||
           record.rawMessage.contains(q, Qt::CaseInsensitive);
}

void SipInspectorWidget::addRowForPacket(const bupt::SipPacketRecord& record, int storageIndex) {
    const int row = packetTable_->rowCount();
    packetTable_->insertRow(row);

    const auto colors = colorForPacket(record, darkTheme_);
    const bool realSdp = hasRealSdpBody(record);
    const QString methodDisplay =
        realSdp ? (record.methodOrStatus + QStringLiteral(" [SDP]")) : record.methodOrStatus;
    const QString dirDisplay = record.outgoing ? QStringLiteral("TX →") : QStringLiteral("RX ←");

    const QStringList cols = {
        QString::number(record.id > 0 ? record.id : (storageIndex + 1)),
        record.timestamp,
        dirDisplay,
        record.protocol.isEmpty() ? QStringLiteral("UDP") : record.protocol,
        methodDisplay,
        record.cseq.isEmpty() ? record.summary : record.cseq + QStringLiteral(" · ") + record.summary,
    };

    QFont mono = QFontDatabase::systemFont(QFontDatabase::FixedFont);
    mono.setPointSize(11);

    for (int c = 0; c < cols.size(); ++c) {
        auto* item = new QTableWidgetItem(cols[c]);
        item->setFont(mono);
        item->setForeground(colors.first);
        if (colors.second.alpha() > 0) {
            item->setBackground(colors.second);
        }
        if (c == 0) {
            item->setData(Qt::UserRole, storageIndex);
            item->setTextAlignment(Qt::AlignCenter);
        } else if (c == 2 || c == 3) {
            item->setTextAlignment(Qt::AlignCenter);
        }
        if (c == 4) {
            QFont bf = mono;
            bf.setBold(true);
            item->setFont(bf);
        }
        item->setToolTip(record.summary);
        packetTable_->setItem(row, c, item);
    }
}

void SipInspectorWidget::rebuildTable() {
    const auto previous = selectedStorageIndex_;
    selectedStorageIndex_ = -1;
    packetTable_->setRowCount(0);
    int selectedRow = -1;
    for (int i = 0; i < packets_.size(); ++i) {
        if (matchesFilter(packets_[i])) {
            addRowForPacket(packets_[i], i);
            if (i == previous) selectedRow = packetTable_->rowCount() - 1;
        }
    }
    countLabel_->setText(QStringLiteral("%1 / %2").arg(packetTable_->rowCount()).arg(packets_.size()));
    if (packetTable_->rowCount()) {
        if (selectedRow < 0) selectedRow = 0;
        packetTable_->selectRow(selectedRow);
        showPacketDetails(packetTable_->item(selectedRow, 0)->data(Qt::UserRole).toInt());
    } else {
        detailText_->clear();
        detailMetaLabel_->setText(QStringLiteral("没有匹配的信令"));
        transactionLabel_->clear();
        copyBtn_->setEnabled(false);
        focusBtn_->setEnabled(!focusedCall_.isEmpty());
    }
}

void SipInspectorWidget::showPacketDetails(int storageIndex) {
    if (storageIndex < 0 || storageIndex >= packets_.size()) {
        return;
    }
    selectedStorageIndex_ = storageIndex;
    const auto& rec = packets_[storageIndex];
    const QString dir = rec.outgoing ? QStringLiteral("TX") : QStringLiteral("RX");
    const QString endpoints = (!rec.srcAddr.isEmpty() || !rec.dstAddr.isEmpty())
                                  ? QStringLiteral("%1 → %2").arg(rec.srcAddr, rec.dstAddr)
                                  : QStringLiteral("SIP Transport");
    detailMetaLabel_->setText(QStringLiteral("#%1 [%2 %3] %4 · %5")
                                  .arg(rec.id > 0 ? rec.id : (storageIndex + 1))
                                  .arg(dir, rec.protocol, endpoints, rec.methodOrStatus));
    focusBtn_->setEnabled(!rec.callId.isEmpty() || !focusedCall_.isEmpty());
    copyBtn_->setEnabled(true);
    QStringList notes;
    if (!rec.cseq.isEmpty()) notes << QStringLiteral("CSeq ") + rec.cseq;
    const auto timing = requestTiming(packets_, storageIndex);
    if (!timing.isEmpty()) notes << timing;
    if (!rec.mediaSummary.isEmpty()) notes << rec.mediaSummary;
    if (rec.candidateCount) notes << QStringLiteral("候选 %1").arg(rec.candidateCount);
    transactionLabel_->setText(notes.join(QStringLiteral(" · ")));
    transactionLabel_->setToolTip(QStringLiteral("Call-ID  %1\nVia branch  %2\n耗时为同一事务本端首个可见请求至响应的间隔。").arg(rec.callId, rec.branch));
    detailMetaLabel_->setToolTip(detailMetaLabel_->text());
    detailText_->setPlainText(rec.rawMessage);
}

void SipInspectorWidget::exportLogs() {
    if (!packetTable_->rowCount()) {
        QMessageBox::information(this, QStringLiteral("导出 SIP 信令日志"),
                                 QStringLiteral("当前尚无捕获到的 SIP 报文可导出。"));
        return;
    }
    const QString defaultName =
        QStringLiteral("bupt_sip_capture_%1.log")
            .arg(QDateTime::currentDateTime().toString(QStringLiteral("yyyyMMdd_HHmmss")));
    const QString path = QFileDialog::getSaveFileName(
        this, QStringLiteral("导出已过滤的 SIP / SDP 脱敏日志"), defaultName,
        QStringLiteral("Log Files (*.log *.txt);;All Files (*)"));
    if (path.isEmpty()) {
        return;
    }

    if (!writeTrace(path)) {
        QMessageBox::warning(this, QStringLiteral("导出失败"), QStringLiteral("无法完整写入信令日志"));
    }
}

bool SipInspectorWidget::writeTrace(const QString& path) const {
    if (!packetTable_->rowCount()) return false;
    QSaveFile f(path);
    if (!f.open(QIODevice::WriteOnly | QIODevice::Text)) return false;
    f.setPermissions(QFileDevice::ReadOwner | QFileDevice::WriteOwner);
    QTextStream out(&f);
    out << "SIP application trace | filtered & redacted | Content-Length refers to original body | not a PCAP\n";
    for (const auto& rec : packets_) {
        if (!matchesFilter(rec)) {
            continue;
        }
        out << "====================================================================\n";
        out << "#" << rec.id << " [" << rec.timestamp << "] "
            << (rec.outgoing ? "TX" : "RX") << " " << rec.protocol
            << " " << rec.srcAddr << " -> " << rec.dstAddr
            << " | " << rec.methodOrStatus << "\n";
        out << "--------------------------------------------------------------------\n";
        out << rec.rawMessage << "\n\n";
    }
    out.flush();
    return out.status() == QTextStream::Ok && f.commit();
}

void SipInspectorWidget::copySelectedRaw() {
    if (selectedStorageIndex_ >= 0 && selectedStorageIndex_ < packets_.size()) {
        QApplication::clipboard()->setText(packets_[selectedStorageIndex_].rawMessage);
    }
}

}  // namespace bupt
