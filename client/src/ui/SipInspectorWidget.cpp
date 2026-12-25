#include "SipInspectorWidget.h"

#include <QApplication>
#include <QClipboard>
#include <QDateTime>
#include <QFile>
#include <QFileDialog>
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
        updatePalette(true);
    }

    void updatePalette(bool dark) {
        startLineFmt_.setForeground(dark ? QColor(56, 189, 248) : QColor(2, 132, 199));
        startLineFmt_.setFontWeight(QFont::Bold);

        statusOkFmt_.setForeground(dark ? QColor(52, 211, 153) : QColor(5, 150, 105));
        statusOkFmt_.setFontWeight(QFont::Bold);

        statusWarnFmt_.setForeground(dark ? QColor(251, 191, 36) : QColor(217, 119, 6));
        statusWarnFmt_.setFontWeight(QFont::Bold);

        headerNameFmt_.setForeground(dark ? QColor(147, 197, 253) : QColor(37, 99, 235));
        headerNameFmt_.setFontWeight(QFont::Bold);

        uriFmt_.setForeground(dark ? QColor(45, 212, 191) : QColor(13, 148, 136));

        sdpKeyFmt_.setForeground(dark ? QColor(192, 132, 252) : QColor(124, 58, 237));
        sdpKeyFmt_.setFontWeight(QFont::Bold);

        sdpMediaFmt_.setForeground(dark ? QColor(52, 211, 153) : QColor(5, 150, 105));
        sdpMediaFmt_.setFontWeight(QFont::Bold);

        sdpIceFmt_.setForeground(dark ? QColor(251, 191, 36) : QColor(180, 83, 9));

        rehighlight();
    }

protected:
    void highlightBlock(const QString& text) override {
        if (text.isEmpty()) {
            return;
        }

        // SIP Status line: SIP/2.0 200 OK
        if (text.startsWith(QStringLiteral("SIP/2.0 "))) {
            const bool is4xxPlus = text.size() > 8 && (text[8] == QLatin1Char('4') ||
                                                      text[8] == QLatin1Char('5') ||
                                                      text[8] == QLatin1Char('6'));
            const bool is2xx = text.size() > 8 && text[8] == QLatin1Char('2');
            setFormat(0, text.size(), is4xxPlus ? statusWarnFmt_ : (is2xx ? statusOkFmt_ : startLineFmt_));
            return;
        }

        // SIP Request line: INVITE sip:... SIP/2.0
        static const QRegularExpression kReqLineRe(
            QStringLiteral("^(INVITE|REGISTER|ACK|BYE|CANCEL|OPTIONS|MESSAGE|INFO|UPDATE|REFER|SUBSCRIBE|NOTIFY|PRACK)\\s+.*SIP/2\\.0$"));
        if (kReqLineRe.match(text).hasMatch()) {
            setFormat(0, text.size(), startLineFmt_);
            return;
        }

        // SDP lines: single lowercase letter followed by '='
        static const QRegularExpression kSdpLineRe(QStringLiteral("^([a-z])=(.*)$"));
        const auto sdpMatch = kSdpLineRe.match(text);
        if (sdpMatch.hasMatch()) {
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

        // Standard SIP Header: Name: value
        const int colon = text.indexOf(QLatin1Char(':'));
        if (colon > 0 && colon < 36) {
            setFormat(0, colon + 1, headerNameFmt_);
        }

        // Highlight sip:/sips: URIs inside headers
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
    return rec.rawMessage.contains(QStringLiteral("\nv=0")) ||
           rec.rawMessage.contains(QStringLiteral("\r\nv=0"));
}

QPair<QColor, QColor> colorForPacket(const SipPacketRecord& rec, bool dark) {
    const QString m = rec.methodOrStatus.toUpper();
    if (m.startsWith(QStringLiteral("INVITE")) || m.startsWith(QStringLiteral("ACK")) ||
        m.startsWith(QStringLiteral("BYE")) || m.startsWith(QStringLiteral("CANCEL")) ||
        m.startsWith(QStringLiteral("UPDATE"))) {
        return dark ? qMakePair(QColor(147, 197, 253), QColor(30, 58, 138, 65))
                    : qMakePair(QColor(29, 78, 216), QColor(219, 234, 254));
    }
    if (m.startsWith(QStringLiteral("200")) || m.startsWith(QStringLiteral("202"))) {
        return dark ? qMakePair(QColor(52, 211, 153), QColor(6, 78, 59, 65))
                    : qMakePair(QColor(4, 120, 87), QColor(209, 250, 229));
    }
    if (m.startsWith(QStringLiteral("100")) || m.startsWith(QStringLiteral("180")) ||
        m.startsWith(QStringLiteral("183"))) {
        return dark ? qMakePair(QColor(56, 189, 248), QColor(12, 74, 110, 55))
                    : qMakePair(QColor(3, 105, 161), QColor(224, 242, 254));
    }
    if (m.startsWith(QStringLiteral("401")) || m.startsWith(QStringLiteral("407"))) {
        return dark ? qMakePair(QColor(251, 191, 36), QColor(120, 53, 15, 70))
                    : qMakePair(QColor(180, 83, 9), QColor(254, 243, 199));
    }
    if (m.startsWith(QChar('4')) || m.startsWith(QChar('5')) || m.startsWith(QChar('6'))) {
        return dark ? qMakePair(QColor(248, 113, 113), QColor(127, 29, 29, 75))
                    : qMakePair(QColor(185, 28, 28), QColor(254, 226, 226));
    }
    if (m.startsWith(QStringLiteral("MESSAGE"))) {
        return dark ? qMakePair(QColor(192, 132, 252), QColor(88, 28, 135, 65))
                    : qMakePair(QColor(109, 40, 217), QColor(243, 232, 255));
    }
    if (m.startsWith(QStringLiteral("REGISTER"))) {
        return dark ? qMakePair(QColor(45, 212, 191), QColor(19, 78, 74, 55))
                    : qMakePair(QColor(15, 118, 110), QColor(204, 251, 241));
    }
    if (m.startsWith(QStringLiteral("OPTIONS"))) {
        return dark ? qMakePair(QColor(148, 163, 184), QColor(30, 41, 59, 40))
                    : qMakePair(QColor(100, 116, 139), QColor(241, 245, 249));
    }
    return dark ? qMakePair(QColor(226, 232, 240), QColor(15, 23, 42, 0))
                : qMakePair(QColor(30, 41, 59), QColor(255, 255, 255, 0));
}
}  // namespace

SipInspectorWidget::SipInspectorWidget(QWidget* parent) : QWidget(parent) {
    auto* root = new QVBoxLayout(this);
    root->setContentsMargins(6, 8, 6, 6);
    root->setSpacing(6);

    // Filter Toolbar Row 1
    auto* topBar = new QHBoxLayout();
    topBar->setSpacing(6);

    filterEdit_ = new QLineEdit(this);
    filterEdit_->setProperty("mono", true);
    filterEdit_->setPlaceholderText(QStringLiteral("过滤: INVITE / REGISTER / 200 / MESSAGE ..."));
    filterEdit_->setClearButtonEnabled(true);
    connect(filterEdit_, &QLineEdit::textChanged, this, [this]() { rebuildTable(); });

    topBar->addWidget(filterEdit_, 1);
    root->addLayout(topBar);

    // Toolbar Row 2
    auto* toolBar = new QHBoxLayout();
    toolBar->setSpacing(6);

    sdpOnlyCheck_ = new QCheckBox(QStringLiteral("仅显示含 SDP"), this);
    connect(sdpOnlyCheck_, &QCheckBox::toggled, this, [this]() { rebuildTable(); });

    countLabel_ = new QLabel(QStringLiteral("0 条"), this);
    countLabel_->setProperty("pill", "info");
    countLabel_->setProperty("mono", true);

    clearBtn_ = new QPushButton(QStringLiteral("清空"), this);
    clearBtn_->setProperty("btnRole", "ghost");
    connect(clearBtn_, &QPushButton::clicked, this, &SipInspectorWidget::clear);

    exportBtn_ = new QPushButton(QStringLiteral("导出日志"), this);
    exportBtn_->setProperty("btnRole", "ghost");
    connect(exportBtn_, &QPushButton::clicked, this, &SipInspectorWidget::exportLogs);

    toolBar->addWidget(sdpOnlyCheck_);
    toolBar->addStretch(1);
    toolBar->addWidget(countLabel_);
    toolBar->addWidget(clearBtn_);
    toolBar->addWidget(exportBtn_);
    root->addLayout(toolBar);

    // Splitter: Packet Table (top) + Raw SIP/SDP Viewer (bottom)
    auto* splitter = new QSplitter(Qt::Vertical, this);
    splitter->setChildrenCollapsible(false);

    packetTable_ = new QTableWidget(0, 6, splitter);
    packetTable_->setHorizontalHeaderLabels({
        QStringLiteral("序号"),
        QStringLiteral("时间"),
        QStringLiteral("方向"),
        QStringLiteral("协议"),
        QStringLiteral("方法/状态"),
        QStringLiteral("摘要"),
    });
    packetTable_->setSelectionBehavior(QAbstractItemView::SelectRows);
    packetTable_->setSelectionMode(QAbstractItemView::SingleSelection);
    packetTable_->setEditTriggers(QAbstractItemView::NoEditTriggers);
    packetTable_->verticalHeader()->setVisible(false);
    packetTable_->verticalHeader()->setDefaultSectionSize(24);
    packetTable_->setShowGrid(false);
    packetTable_->setWordWrap(false);

    auto* hdr = packetTable_->horizontalHeader();
    hdr->setMinimumSectionSize(24);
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

    // Bottom detail panel
    auto* detailWrap = new QWidget(splitter);
    auto* detailLayout = new QVBoxLayout(detailWrap);
    detailLayout->setContentsMargins(0, 4, 0, 0);
    detailLayout->setSpacing(4);

    auto* detailHeader = new QHBoxLayout();
    detailMetaLabel_ = new QLabel(QStringLiteral("点击上方信令行查看完整 SIP Headers + SDP 载荷"), detailWrap);
    detailMetaLabel_->setProperty("role", "caption");
    detailMetaLabel_->setProperty("mono", true);

    copyBtn_ = new QPushButton(QStringLiteral("复制报文"), detailWrap);
    copyBtn_->setProperty("btnRole", "ghost");
    connect(copyBtn_, &QPushButton::clicked, this, &SipInspectorWidget::copySelectedRaw);

    detailHeader->addWidget(detailMetaLabel_, 1);
    detailHeader->addWidget(copyBtn_);
    detailLayout->addLayout(detailHeader);

    detailText_ = new QPlainTextEdit(detailWrap);
    detailText_->setReadOnly(true);
    detailText_->setProperty("mono", true);
    detailText_->setLineWrapMode(QPlainTextEdit::NoWrap);
    QFont mf(QStringLiteral("Menlo"));
    mf.setStyleHint(QFont::Monospace);
    mf.setPointSize(11);
    detailText_->setFont(mf);
    detailText_->setPlaceholderText(QStringLiteral("实时捕获的原始 SIP / SDP 信令报文将在此高亮展示..."));

    highlighter_ = new SipSdpSyntaxHighlighter(detailText_->document());
    detailLayout->addWidget(detailText_, 1);

    splitter->addWidget(packetTable_);
    splitter->addWidget(detailWrap);
    splitter->setStretchFactor(0, 5);
    splitter->setStretchFactor(1, 5);
    root->addWidget(splitter, 1);
}

void SipInspectorWidget::appendPacket(const bupt::SipPacketRecord& record) {
    const int storageIdx = packets_.size();
    packets_.push_back(record);
    countLabel_->setText(QStringLiteral("%1 条").arg(packets_.size()));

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
        if (selectedStorageIndex_ < 0 || (!selectedHasRealSdp && isRealSdp) || isInviteWithSdp) {
            const int row = packetTable_->rowCount() - 1;
            packetTable_->selectRow(row);
            showPacketDetails(storageIdx);
        }
    }
}

void SipInspectorWidget::clear() {
    packets_.clear();
    selectedStorageIndex_ = -1;
    packetTable_->setRowCount(0);
    detailText_->clear();
    detailMetaLabel_->setText(QStringLiteral("已清空 · 等待新的 SIP / SDP 信令报文"));
    countLabel_->setText(QStringLiteral("0 条"));
}

void SipInspectorWidget::setDarkTheme(bool dark) {
    darkTheme_ = dark;
    if (highlighter_) {
        highlighter_->updatePalette(dark);
    }
    rebuildTable();
}

bool SipInspectorWidget::matchesFilter(const bupt::SipPacketRecord& record) const {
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
    const QString dirDisplay = record.outgoing ? QStringLiteral("TX→") : QStringLiteral("RX←");
    const QString shortTime = record.timestamp.size() >= 8 ? record.timestamp.left(8) : record.timestamp;

    const QStringList cols = {
        QString::number(record.id > 0 ? record.id : (storageIndex + 1)),
        shortTime,
        dirDisplay,
        record.protocol.isEmpty() ? QStringLiteral("UDP") : record.protocol,
        methodDisplay,
        record.summary,
    };

    QFont mono(QStringLiteral("Menlo"));
    mono.setStyleHint(QFont::Monospace);
    mono.setPointSize(10);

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
    packetTable_->setRowCount(0);
    for (int i = 0; i < packets_.size(); ++i) {
        if (matchesFilter(packets_[i])) {
            addRowForPacket(packets_[i], i);
        }
    }
    if (packetTable_->rowCount() > 0) {
        packetTable_->scrollToBottom();
    }
}

void SipInspectorWidget::showPacketDetails(int storageIndex) {
    if (storageIndex < 0 || storageIndex >= packets_.size()) {
        return;
    }
    selectedStorageIndex_ = storageIndex;
    const auto& rec = packets_[storageIndex];
    const QString dir = rec.outgoing ? QStringLiteral("TX 发送") : QStringLiteral("RX 接收");
    const QString endpoints = (!rec.srcAddr.isEmpty() || !rec.dstAddr.isEmpty())
                                  ? QStringLiteral("%1 → %2").arg(rec.srcAddr, rec.dstAddr)
                                  : QStringLiteral("SIP Transport");
    detailMetaLabel_->setText(QStringLiteral("#%1 [%2 %3] %4  |  %5")
                                  .arg(rec.id > 0 ? rec.id : (storageIndex + 1))
                                  .arg(dir, rec.protocol, endpoints, rec.methodOrStatus));
    detailText_->setPlainText(rec.rawMessage);
}

void SipInspectorWidget::exportLogs() {
    if (packets_.isEmpty()) {
        QMessageBox::information(this, QStringLiteral("导出 SIP 信令日志"),
                                 QStringLiteral("当前尚无捕获到的 SIP 报文可导出。"));
        return;
    }
    const QString defaultName =
        QStringLiteral("bupt_sip_capture_%1.log")
            .arg(QDateTime::currentDateTime().toString(QStringLiteral("yyyyMMdd_HHmmss")));
    const QString path = QFileDialog::getSaveFileName(
        this, QStringLiteral("导出 SIP / SDP 信令抓包日志"), defaultName,
        QStringLiteral("Log Files (*.log *.txt);;All Files (*)"));
    if (path.isEmpty()) {
        return;
    }

    QFile f(path);
    if (!f.open(QIODevice::WriteOnly | QIODevice::Text)) {
        QMessageBox::warning(this, QStringLiteral("导出失败"),
                             QStringLiteral("无法写入文件: %1").arg(path));
        return;
    }

    QTextStream out(&f);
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
    f.close();
}

void SipInspectorWidget::copySelectedRaw() {
    if (selectedStorageIndex_ >= 0 && selectedStorageIndex_ < packets_.size()) {
        QApplication::clipboard()->setText(packets_[selectedStorageIndex_].rawMessage);
    }
}

}  // namespace bupt
