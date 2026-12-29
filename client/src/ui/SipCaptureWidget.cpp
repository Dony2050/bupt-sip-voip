#include "SipCaptureWidget.h"
#include "SipLesson.h"
#include "SipSdpSyntaxHighlighter.h"
#include "SipTrace.h"

#include <QDateTime>
#include <QFileDialog>
#include <QHBoxLayout>
#include <QLabel>
#include <QListWidget>
#include <QMessageBox>
#include <QPainter>
#include <QPushButton>
#include <QStackedWidget>
#include <QStandardPaths>
#include <QStyledItemDelegate>
#include <QPlainTextEdit>
#include <QTextBlock>
#include <QScrollBar>
#include <QTimer>

namespace bupt {
namespace {
enum { OutgoingRole = Qt::UserRole, TimeRole, TitleRole, MethodRole, NumberRole };

class ArrowDelegate final : public QStyledItemDelegate {
public:
    using QStyledItemDelegate::QStyledItemDelegate;
    QSize sizeHint(const QStyleOptionViewItem&, const QModelIndex&) const override { return {200, 57}; }
    void paint(QPainter* p, const QStyleOptionViewItem& opt, const QModelIndex& i) const override {
        const bool outgoing = i.data(OutgoingRole).toBool();
        const bool dark = parent()->property("dark").toBool();
        const bool selected = opt.state & QStyle::State_Selected;
        const QColor blue = dark ? QColor("#91BDFF") : QColor("#1E55AC");
        const QColor teal = dark ? QColor("#66DECB") : QColor("#087366");
        const QColor tone = outgoing ? blue : teal;
        const QColor muted = dark ? QColor("#B0C1D8") : QColor("#55647B");
        const QColor text = dark ? QColor("#EBF1FA") : QColor("#162941");
        p->save();
        p->setRenderHint(QPainter::Antialiasing);
        const auto r = opt.rect;
        if (selected || (opt.state & QStyle::State_MouseOver)) {
            const auto fill = dark ? QColor("#203858") : QColor("#EAF2FF");
            p->setPen(Qt::NoPen);
            p->setBrush(fill);
            p->drawRoundedRect(r.adjusted(0, 1, -1, -1), 7, 7);
            if (selected) p->fillRect(r.left(), r.top()+8, 3, r.height()-16, blue);
        }
        const int x1 = r.left() + 114, x2 = r.right() - 48, y = r.top()+31;
        p->setPen(QPen(dark ? QColor("#485C77") : QColor("#C6D5E8"), 1, Qt::DashLine));
        for (const int x : {x1, x2}) p->drawLine(x, r.top(), x, r.bottom()+1);
        QFont f = opt.font;
        auto draw = [&](QRect rect, const QString& str, int px, bool bold, QColor color, int align) {
            f.setPixelSize(px);
            f.setBold(bold);
            p->setFont(f);
            p->setPen(color);
            p->drawText(rect, align | Qt::AlignVCenter, p->fontMetrics().elidedText(str, Qt::ElideRight, rect.width()));
        };
        draw({r.left()+11,r.top()+7,94,19}, "#" + i.data(NumberRole).toString(), 12, true, muted, Qt::AlignLeft);
        draw({r.left()+11,r.top()+27,98,18}, i.data(TimeRole).toString(), 11, false, muted, Qt::AlignLeft);
        draw({x1+3,r.top()+4,x2-x1-6,23}, i.data(MethodRole).toString(), 14, true, text, Qt::AlignHCenter);
        draw({x1+3,y+2,x2-x1-6,21}, i.data(TitleRole).toString(), 12, false, tone, Qt::AlignHCenter);
        const int a = outgoing ? x1 : x2, b = outgoing ? x2 : x1;
        p->setPen(QPen(tone, 1.6));
        p->setBrush(tone);
        p->drawLine(a,y,b,y);
        p->drawEllipse(QPoint(a,y), 2, 2);
        const int base = b + (outgoing ? -7 : 7);
        p->drawPolygon(QPolygon({QPoint(b,y), QPoint(base,y-4), QPoint(base,y+4)}));
        p->restore();
    }
};

QPushButton* button(const QString& title, const char* role = "ghost") {
    auto* b = new QPushButton(title);
    b->setProperty("btnRole", role);
    b->setAttribute(Qt::WA_LayoutUsesWidgetRect, true);
    b->setFixedHeight(34);
    return b;
}
QLabel* label(const QString& text, const char* role = "muted") {
    auto* l = new QLabel(text);
    l->setTextFormat(Qt::PlainText);
    l->setProperty("role", role);
    return l;
}
void restyle(QWidget* w, const char* key, const char* value) {
    if (w->property(key).toString() == value) return;
    w->setProperty(key, value);
    w->style()->unpolish(w);
    w->style()->polish(w);
}
}  // namespace

SipCaptureWidget::SipCaptureWidget(QWidget* parent) : QWidget(parent) {
    auto* root = new QVBoxLayout(this);
    root->setContentsMargins(0,0,0,0);
    root->setSpacing(12);
    auto card = [this]() {
        auto* box = new QFrame(this);
        box->setProperty("card", true);
        auto* layout = new QVBoxLayout(box);
        layout->setContentsMargins(16,13,16,13);
        layout->setSpacing(8);
        return layout;
    };
    auto* controls = card();
    auto* tools = new QHBoxLayout;
    source_ = label({}, "sectionTitle");
    source_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    count_ = label({});
    run_ = button("开始抓包", "primary");
    run_->setObjectName("CaptureStart");
    save_ = button("导出 pcapng");
    save_->setObjectName("CaptureSave");
    tools->addWidget(source_, 1);
    tools->addWidget(count_);
    tools->addSpacing(6);
    tools->addWidget(run_);
    tools->addWidget(save_);
    controls->addLayout(tools);
    hint_ = label({});
    hint_->setWordWrap(true);
    controls->addWidget(hint_);
    root->addWidget(controls->parentWidget());

    auto* body = new QHBoxLayout;
    body->setSpacing(12);
    auto* diagram = card();
    auto* head = new QHBoxLayout;
    head->addWidget(label("SIP 呼叫时序", "cardTitle"));
    head->addStretch();
    filter_ = button("只看此会话");
    filter_->setCheckable(true);
    head->addWidget(filter_);
    diagram->addLayout(head);
    pages_ = new QStackedWidget;
    empty_ = label({});
    empty_->setAlignment(Qt::AlignCenter);
    empty_->setWordWrap(true);
    pages_->addWidget(empty_);
    auto* chart = new QWidget;
    auto* chartBox = new QVBoxLayout(chart);
    chartBox->setContentsMargins(0,0,0,0);
    auto* names = new QHBoxLayout;
    names->setSpacing(0);
    auto* time = label("时间");
    time->setFixedWidth(56);
    names->addWidget(time);
    local_ = label({}, "sectionTitle");
    local_->setAlignment(Qt::AlignCenter);
    local_->setFixedWidth(116);
    names->addWidget(local_);
    names->addStretch();
    remote_ = label({}, "sectionTitle");
    remote_->setAlignment(Qt::AlignCenter);
    remote_->setFixedWidth(106);
    names->addWidget(remote_);
    chartBox->addLayout(names);
    rows_ = new QListWidget;
    rows_->setObjectName("CaptureArrows");
    rows_->setStyleSheet("QListWidget#CaptureArrows { border: none; background: transparent; padding: 0; }"
                         "QListWidget#CaptureArrows::item { padding: 0; margin: 0; border: none; }");
    rows_->setItemDelegate(new ArrowDelegate(rows_));
    rows_->setMouseTracking(true);
    rows_->setVerticalScrollMode(QAbstractItemView::ScrollPerPixel);
    rows_->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
    chartBox->addWidget(rows_);
    pages_->addWidget(chart);
    diagram->addWidget(pages_, 1);
    body->addWidget(diagram->parentWidget(), 11);
    auto* right = card();
    auto* tabs = new QHBoxLayout;
    title_ = label({}, "cardTitle");
    title_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    tabs->addWidget(title_, 1);
    sdp_ = button("定位 SDP");
    sdp_->setCheckable(true);
    tabs->addWidget(sdp_);
    right->addLayout(tabs);
    meaning_ = label({}, "sectionTitle");
    key_ = label({});
    for (auto* line : {meaning_, key_}) {
        line->setWordWrap(true);
        right->addWidget(line);
    }
    auto* meta = new QHBoxLayout;
    meta->addWidget(label("报文原文 · 已脱敏", "caption"));
    path_ = label({}, "caption");
    path_->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
    path_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    meta->addWidget(path_,1);
    right->addLayout(meta);
    raw_ = new QPlainTextEdit;
    raw_->setObjectName("CaptureRawSip");
    raw_->setReadOnly(true);
    raw_->setProperty("mono", true);
    raw_->setStyleSheet("QPlainTextEdit { font-family: Menlo, Consolas, monospace; font-size: 12px; padding: 7px; }");
    raw_->setPlaceholderText("选中一条信令，在这里对照 SIP 头字段和 SDP。");
    raw_->setToolTip("认证、聊天正文和密钥已隐藏。Content-Length 为原始正文长度。");
    syntax_ = new SipSdpSyntaxHighlighter(raw_->document());
    right->addWidget(raw_,1);
    body->addWidget(right->parentWidget(), 12);
    root->addLayout(body, 1);
    timer_ = new QTimer(this);
    timer_->setInterval(40);
    connect(timer_, &QTimer::timeout, this, [this] {
        const auto before = capture_.frameCount();
        capture_.poll();
        if (capture_.frameCount() != before || !capture_.active()) refresh();
    });
    connect(run_, &QPushButton::clicked, this, [this] {
        if (capture_.active()) { stop(); return; }
        if (capture_.frameCount() && !saved_ &&
            QMessageBox::question(this, "开始新抓包", "本次记录尚未导出。清空记录并开始下一次抓包？",
                                  QMessageBox::Yes | QMessageBox::No, QMessageBox::No) != QMessageBox::Yes) return;
        start();
    });
    connect(save_, &QPushButton::clicked, this, &SipCaptureWidget::exportFile);
    connect(filter_, &QPushButton::toggled, this, &SipCaptureWidget::focus);
    connect(sdp_, &QPushButton::toggled, this, [this](bool on) {
        sdp_->setText(on ? "返回首行" : "定位 SDP");
        auto cursor = raw_->textCursor();
        cursor.movePosition(QTextCursor::Start);
        if (on) {
            const int pos = raw_->toPlainText().indexOf("\n\nv=0");
            if (pos >= 0) cursor.setPosition(pos + 2);
        }
        raw_->setTextCursor(cursor);
        if (on) raw_->centerCursor();
        else raw_->verticalScrollBar()->setValue(0);
    });
    connect(rows_, &QListWidget::currentRowChanged, this, [this]{ showSelected(); });
    connect(rows_, &QListWidget::itemPressed, this, [this]{ manual_ = true; });
    refresh();
}

void SipCaptureWidget::setDarkTheme(bool dark) {
    syntax_->updatePalette(dark);
    rows_->setProperty("dark", dark);
    rows_->viewport()->update();
    showSelected();
}
void SipCaptureWidget::setEndpoint(const SipEndpoint& ep) {
    if (capture_.active() && (ep.ip != endpoint_.ip || ep.port != endpoint_.port ||
        ep.tcp != endpoint_.tcp || ep.direct != endpoint_.direct || ep.server != endpoint_.server ||
        ep.serverPort != endpoint_.serverPort || ep.user != endpoint_.user)) stop();
    endpoint_ = ep;
    device_ = ep.ready() ? ep.interfaceName() : QString();
    refreshStatus();
}
void SipCaptureWidget::start() {
    if (capture_.active() || !endpoint_.ready()) return;
    filter_->setChecked(false);
    sdp_->setChecked(false);
    captured_ = endpoint_;
    capture_.start(endpoint_);
    rendered_ = 0;
    rows_->clear();
    manual_ = saved_ = false;
    local_->setText("本机 " + captured_.user.left(9));
    remote_->setText(captured_.direct ? "对端" : "服务器 / 对端");
    timer_->start();
    refresh();
    emit activityChanged(true);
}
void SipCaptureWidget::stop() {
    if (capture_.active()) capture_.stop();
    refresh();
}
void SipCaptureWidget::appendSignal(const SipPacketRecord& p) {
    if (!capture_.active()) return;
    const auto n = capture_.packets().size();
    capture_.appendSignal(p);
    if (n != capture_.packets().size()) refresh();
}

void SipCaptureWidget::refresh() {
    if (!capture_.active() && timer_->isActive()) {
        timer_->stop();
        emit activityChanged(false);
    }
    while (rendered_ < capture_.packets().size()) addPacket(rendered_++);
    pages_->setCurrentIndex(rendered_ ? 1 : 0);
    refreshStatus();
    if (!rendered_) showSelected();
}
void SipCaptureWidget::refreshStatus() {
    const bool live = capture_.active();
    const bool wire = capture_.onWire();
    const bool recorded = capture_.frameCount() > 0 || rendered_;
    const bool ready = endpoint_.ready();
    run_->setEnabled(ready || live);
    run_->setText(live ? (wire ? "停止抓包" : "停止记录") : "开始抓包");
    restyle(run_, "btnRole", live ? "danger" : "primary");
    save_->setEnabled(!live && capture_.frameCount());
    save_->setText(!wire && (live || recorded) ? "导出信令副本" : "导出 pcapng");
    const auto addr = QStringLiteral("%1 · %2:%3 · %4").arg(device_, endpoint_.ip)
                          .arg(endpoint_.port).arg(endpoint_.tcp ? "TCP" : "UDP");
    source_->setText(!ready ? "请先在右上角选择通话模式" : "自动选卡    " + addr);
    source_->setToolTip(source_->text());
    const auto state = live ? (wire ? "抓包中" : "信令副本") : wire ? "已停止" : "信令副本";
    count_->setText(!live && !recorded ? (ready ? "就绪" : "等待配置") :
        QStringLiteral("%1 · %2 %3").arg(state).arg(capture_.frameCount()).arg(wire ? "帧" : "条"));
    restyle(count_, "pill", live ? "online" : "info");
    if (!capture_.notice().isEmpty()) hint_->setText(capture_.notice());
    else if (!live && recorded && captured_.tcp)
        hint_->setText("已停止 TCP 抓包。左侧是重组后的 SIP 消息，编号与网络帧不同。原始帧未脱敏。");
    else if (!live && recorded)
        hint_->setText(QStringLiteral("本次记录 %1:%2　·　点箭头看报文。导出包含全部会话，原始帧未脱敏。")
                       .arg(captured_.ip).arg(captured_.port));
    else if (live && endpoint_.tcp)
        hint_->setText("TCP 抓包中。时序使用客户端重组后的 SIP 消息，一条消息可能跨多个网络帧。");
    else if (live)
        hint_->setText("回「通话」拨号、接听、挂断，再点顶部「抓包中」返回。编号对应 Wireshark 帧号。");
    else hint_->setText("只抓本机 SIP 信令，不录音视频。原始抓包可能包含认证和聊天内容，请仅用于获准的实验。");
    empty_->setText(live ? (endpoint_.direct ? "正在等候 SIP 消息\n\n回「通话」发起呼叫，或等对方拨入。" :
        "正在等候 SIP 消息\n\n点右上角「重新注册」，或回「通话」拨号。") :
        recorded ? "这次没有收到完整的 SIP 消息。" : "开始抓包后在「通话」页拨号，挂断后回这里。\n\n箭头指向接收方。");
}

void SipCaptureWidget::addPacket(int index) {
    const auto& p = capture_.packets()[index];
    const auto lesson = explainSip(p, capture_.packets());
    auto* item = new QListWidgetItem;
    const auto method = p.methodOrStatus + (p.response ? " · " + lesson.method : QString()) +
                        (p.hasSdp ? "  + SDP" : QString());
    item->setData(OutgoingRole, p.outgoing);
    item->setData(MethodRole, method);
    item->setData(NumberRole, p.id);
    item->setData(TitleRole, lesson.title);
    item->setData(TimeRole, p.timestamp);
    item->setData(Qt::AccessibleTextRole, p.timestamp + (p.outgoing ? " 发出 " : " 收到 ") + method + " " + lesson.title);
    rows_->addItem(item);
    item->setHidden(!callId_.isEmpty() && p.callId != callId_);
    if (!manual_ && !item->isHidden()) {
        rows_->setCurrentItem(item);
        rows_->scrollToBottom();
    }
}
void SipCaptureWidget::focus(bool enabled) {
    callId_.clear();
    if (enabled && rows_->currentItem()) callId_ = capture_.packets()[rows_->currentRow()].callId;
    filter_->setText(enabled ? "全部会话" : "只看此会话");
    for (int i = 0; i < rows_->count(); ++i)
        rows_->item(i)->setHidden(!callId_.isEmpty() && capture_.packets()[i].callId != callId_);
    if (rows_->currentItem()) rows_->scrollToItem(rows_->currentItem());
}
bool SipCaptureWidget::selectPacket(int index) {
    if (index < 0 || index >= rows_->count()) return false;
    manual_ = true;
    rows_->setCurrentRow(index);
    return true;
}
QString SipCaptureWidget::explanation() const {
    return title_->text() + "\n" + meaning_->text() + "\n" + key_->text();
}

void SipCaptureWidget::showSelected() {
    const int row = rows_->currentRow();
    const bool valid = row >= 0 && row < capture_.packets().size();
    filter_->setEnabled(valid && !capture_.packets()[row].callId.isEmpty());
    sdp_->setChecked(false);
    sdp_->setVisible(valid && capture_.packets()[row].hasSdp);
    if (!valid) {
        title_->setText("报文解读");
        meaning_->setText("点击左侧箭头，查看这一步的作用。");
        key_->setText("INVITE 发起呼叫　·　ACK 确认应答　·　BYE 挂断");
        path_->clear();
        raw_->clear();
        return;
    }
    const auto& p = capture_.packets()[row];
    const auto lesson = explainSip(p, capture_.packets());
    title_->setText(QStringLiteral("#%1   %2  ·  %3").arg(p.id).arg(p.methodOrStatus.left(30),lesson.title));
    meaning_->setText(lesson.meaning);
    key_->setText(lesson.key);
    const auto path = QStringLiteral("%1  %2 → %3").arg(p.protocol,p.srcAddr,p.dstAddr);
    path_->setText(path);
    path_->setToolTip(path + "\n" + requestTiming(capture_.packets(),row));
    raw_->setPlainText(p.rawMessage);
    raw_->verticalScrollBar()->setValue(0);
}

void SipCaptureWidget::exportFile() {
    const auto path = QStandardPaths::writableLocation(QStandardPaths::DownloadLocation) +
        (capture_.onWire() ? "/SIP-" : "/SIP-redacted-PDU-") +
        QDateTime::currentDateTime().toString("yyyyMMdd-HHmmss") + ".pcapng";
    auto name = QFileDialog::getSaveFileName(this, capture_.onWire() ?
        "保存原始抓包（含未脱敏内容）" : "保存脱敏 SIP 副本（无网络帧）", path, "Wireshark (*.pcapng)");
    if (name.isEmpty()) return;
    if (!name.endsWith(".pcapng", Qt::CaseInsensitive)) name += ".pcapng";
    if (!capture_.save(name)) {
        QMessageBox::warning(this, "未能保存", "请检查文件夹权限和可用空间，记录仍在，可重新导出。");
        return;
    }
    saved_ = true;
    hint_->setText("已保存，可用 Wireshark 打开。  " + name);
}
}  // namespace bupt
