#include "QosChartWidget.h"

#include <QFrame>
#include <QGridLayout>
#include <QHBoxLayout>
#include <QPainter>
#include <QPainterPath>
#include <QStyle>
#include <QVBoxLayout>
#include <algorithm>
#include <cmath>

namespace bupt {

namespace {
constexpr int kMaxSamples = 90;

QFrame* makeKpiCard(const QString& title, QLabel** valueOut, QWidget* parent) {
    auto* card = new QFrame(parent);
    card->setProperty("card", true);
    auto* layout = new QVBoxLayout(card);
    layout->setContentsMargins(10, 7, 10, 7);
    layout->setSpacing(2);

    auto* lbl = new QLabel(title, card);
    lbl->setProperty("role", "caption");

    auto* val = new QLabel(QStringLiteral("--"), card);
    val->setProperty("mono", true);
    QFont vf = val->font();
    vf.setPointSize(13);
    vf.setBold(true);
    val->setFont(vf);

    layout->addWidget(lbl);
    layout->addWidget(val);
    *valueOut = val;
    return card;
}
}  // namespace

class QosPlotCanvas : public QWidget {
public:
    explicit QosPlotCanvas(QWidget* parent = nullptr) : QWidget(parent) {
        setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);
        setMinimumHeight(260);
    }

    void setData(const QVector<QosSnapshot>* data) {
        data_ = data;
        update();
    }

    void setDarkTheme(bool dark) {
        dark_ = dark;
        update();
    }

protected:
    void paintEvent(QPaintEvent* /*event*/) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing, true);
        p.setRenderHint(QPainter::TextAntialiasing, true);

        const QRectF full = rect().adjusted(2, 2, -2, -2);
        const qreal gap = 12.0;
        const qreal plotH = (full.height() - gap) / 2.0;
        const QRectF topRect(full.left(), full.top(), full.width(), plotH);
        const QRectF botRect(full.left(), full.top() + plotH + gap, full.width(), plotH);

        drawNetworkPlot(p, topRect);
        drawBitratePlot(p, botRect);
    }

private:
    void drawPlotFrame(QPainter& p,
                       const QRectF& box,
                       const QString& title,
                       const QVector<QPair<QString, QColor>>& legend) {
        const QColor bg = dark_ ? QColor(15, 23, 42) : QColor(248, 250, 252);
        const QColor border = dark_ ? QColor(51, 65, 85) : QColor(203, 213, 225);
        const QColor titleCol = dark_ ? QColor(226, 232, 240) : QColor(15, 23, 42);

        p.setBrush(bg);
        p.setPen(QPen(border, 1.0));
        p.drawRoundedRect(box, 10.0, 10.0);

        QFont tf = font();
        tf.setPointSize(11);
        tf.setBold(true);
        p.setFont(tf);
        p.setPen(titleCol);
        p.drawText(QRectF(box.left() + 12, box.top() + 5, box.width() - 24, 17),
                   Qt::AlignVCenter | Qt::AlignLeft,
                   title);

        // Legend cleanly placed on a dedicated sub-header row (zero overlap at any width)
        QFont lf = font();
        lf.setPointSize(9);
        p.setFont(lf);
        const QFontMetrics lfm(lf);
        qreal x = box.right() - 10.0;
        for (int i = legend.size() - 1; i >= 0; --i) {
            const QString& label = legend[i].first;
            const QColor& col = legend[i].second;
            const int tw = lfm.horizontalAdvance(label);
            x -= tw;
            p.setPen(dark_ ? QColor(203, 213, 225) : QColor(51, 65, 85));
            p.drawText(QRectF(x, box.top() + 21, tw + 2, 14), Qt::AlignVCenter | Qt::AlignLeft, label);
            x -= 12.0;
            p.setPen(Qt::NoPen);
            p.setBrush(col);
            p.drawRoundedRect(QRectF(x, box.top() + 26, 9, 4), 2.0, 2.0);
            x -= 8.0;
        }
    }

    void drawGridAndTicks(QPainter& p,
                          const QRectF& plotArea,
                          double maxVal,
                          const QString& unit,
                          bool rightPercentAxis = false,
                          double maxRightPct = 10.0) {
        const QColor gridCol = dark_ ? QColor(30, 41, 59) : QColor(226, 232, 240);
        const QColor tickCol = dark_ ? QColor(148, 163, 184) : QColor(100, 116, 139);

        QFont mono(QStringLiteral("Menlo"));
        mono.setPointSize(9);
        p.setFont(mono);

        constexpr int kLines = 4;
        for (int i = 0; i <= kLines; ++i) {
            const qreal frac = qreal(i) / kLines;
            const qreal y = plotArea.bottom() - frac * plotArea.height();

            p.setPen(QPen(gridCol, 1.0, i == 0 ? Qt::SolidLine : Qt::DashLine));
            p.drawLine(QPointF(plotArea.left(), y), QPointF(plotArea.right(), y));

            const double val = maxVal * frac;
            QString txt = (val >= 100.0 || std::fabs(val - std::round(val)) < 0.05)
                              ? QString::number(std::round(val), 'f', 0)
                              : QString::number(val, 'f', 1);
            if (i == kLines && !unit.isEmpty()) {
                txt += unit;
            }
            p.setPen(tickCol);
            p.drawText(QRectF(plotArea.left() - 44, y - 7, 40, 14), Qt::AlignRight | Qt::AlignVCenter, txt);

            if (rightPercentAxis) {
                const double pVal = maxRightPct * frac;
                const QString pTxt = QStringLiteral("%1%").arg(pVal, 0, 'f', 0);
                p.setPen(QColor(248, 113, 113, 180));
                p.drawText(QRectF(plotArea.right() + 4, y - 7, 30, 14), Qt::AlignLeft | Qt::AlignVCenter, pTxt);
            }
        }
    }

    void drawSeries(QPainter& p,
                    const QRectF& plotArea,
                    const QVector<double>& values,
                    double maxVal,
                    const QColor& color,
                    bool fillArea,
                    Qt::PenStyle style = Qt::SolidLine) {
        if (values.isEmpty() || maxVal <= 0.0) {
            return;
        }
        const int n = values.size();
        const int intervals = std::max(n - 1, 1);

        auto pointAt = [&](int idx) -> QPointF {
            const qreal x = (n == 1) ? plotArea.right()
                                     : plotArea.left() + (qreal(idx) / intervals) * plotArea.width();
            const qreal norm = std::clamp(values[idx] / maxVal, 0.0, 1.0);
            const qreal y = plotArea.bottom() - norm * plotArea.height();
            return QPointF(x, y);
        };

        QPainterPath linePath;
        linePath.moveTo(pointAt(0));
        for (int i = 1; i < n; ++i) {
            const QPointF prev = pointAt(i - 1);
            const QPointF curr = pointAt(i);
            const qreal midX = (prev.x() + curr.x()) * 0.5;
            linePath.cubicTo(QPointF(midX, prev.y()), QPointF(midX, curr.y()), curr);
        }

        if (fillArea && n >= 2) {
            QPainterPath areaPath = linePath;
            areaPath.lineTo(pointAt(n - 1).x(), plotArea.bottom());
            areaPath.lineTo(pointAt(0).x(), plotArea.bottom());
            areaPath.closeSubpath();

            QLinearGradient grad(plotArea.topLeft(), plotArea.bottomLeft());
            grad.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), dark_ ? 64 : 46));
            grad.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 4));
            p.setPen(Qt::NoPen);
            p.setBrush(grad);
            p.drawPath(areaPath);
        }

        p.setBrush(Qt::NoBrush);
        p.setPen(QPen(color, 2.0, style, Qt::RoundCap, Qt::RoundJoin));
        p.drawPath(linePath);

        // Live endpoint dot
        const QPointF lastPt = pointAt(n - 1);
        p.setPen(Qt::NoPen);
        p.setBrush(color);
        p.drawEllipse(lastPt, 3.0, 3.0);
    }

    void drawEmptyHint(QPainter& p, const QRectF& plotArea, const QString& text) {
        QFont f = font();
        f.setPointSize(11);
        p.setFont(f);
        p.setPen(dark_ ? QColor(100, 116, 139) : QColor(148, 163, 184));
        p.drawText(plotArea, Qt::AlignCenter, text);
    }

    void drawNetworkPlot(QPainter& p, const QRectF& box) {
        drawPlotFrame(p,
                      box,
                      QStringLiteral("网络时延 RTT · 抖动 · 丢包"),
                      {{QStringLiteral("RTT"), QColor(56, 189, 248)},
                       {QStringLiteral("Jitter"), QColor(245, 158, 11)},
                       {QStringLiteral("丢包%"), QColor(239, 68, 68)}});

        const QRectF area = box.adjusted(48, 40, -34, -12);
        double maxMs = 40.0;
        double maxLoss = 10.0;

        QVector<double> rttVals, jitterVals, lossVals;
        if (data_ && !data_->isEmpty()) {
            rttVals.reserve(data_->size());
            jitterVals.reserve(data_->size());
            lossVals.reserve(data_->size());
            for (const auto& s : *data_) {
                rttVals.push_back(std::max(0.0, s.rttMs));
                jitterVals.push_back(std::max(0.0, s.jitterMs));
                lossVals.push_back(std::max(0.0, s.lossPercent));
                maxMs = std::max({maxMs, s.rttMs * 1.25, s.jitterMs * 1.25});
                maxLoss = std::max(maxLoss, s.lossPercent * 1.25);
            }
        }
        maxMs = std::ceil(maxMs / 20.0) * 20.0;
        maxLoss = std::ceil(maxLoss / 5.0) * 5.0;

        drawGridAndTicks(p, area, maxMs, QStringLiteral("ms"), true, maxLoss);

        if (!data_ || data_->isEmpty()) {
            drawEmptyHint(p, area, QStringLiteral("通话建立后将每 500ms 实时绘制 RTCP 时延 / 抖动 / 丢包曲线"));
            return;
        }

        drawSeries(p, area, rttVals, maxMs, QColor(56, 189, 248), true);
        drawSeries(p, area, jitterVals, maxMs, QColor(245, 158, 11), false);
        drawSeries(p, area, lossVals, maxLoss, QColor(239, 68, 68), false, Qt::DashLine);
    }

    void drawBitratePlot(QPainter& p, const QRectF& box) {
        drawPlotFrame(p,
                      box,
                      QStringLiteral("实时媒体码率 TX / RX (kbps)"),
                      {{QStringLiteral("视频TX"), QColor(59, 130, 246)},
                       {QStringLiteral("视频RX"), QColor(6, 182, 212)},
                       {QStringLiteral("音频TX"), QColor(16, 185, 129)},
                       {QStringLiteral("音频RX"), QColor(168, 85, 247)}});

        const QRectF area = box.adjusted(48, 40, -14, -12);
        double maxKbps = 120.0;

        QVector<double> vTx, vRx, aTx, aRx;
        if (data_ && !data_->isEmpty()) {
            vTx.reserve(data_->size());
            vRx.reserve(data_->size());
            aTx.reserve(data_->size());
            aRx.reserve(data_->size());
            for (const auto& s : *data_) {
                vTx.push_back(std::max(0.0, s.videoTxKbps));
                vRx.push_back(std::max(0.0, s.videoRxKbps));
                aTx.push_back(std::max(0.0, s.audioTxKbps));
                aRx.push_back(std::max(0.0, s.audioRxKbps));
                maxKbps = std::max({maxKbps,
                                    s.videoTxKbps * 1.2,
                                    s.videoRxKbps * 1.2,
                                    s.audioTxKbps * 1.2,
                                    s.audioRxKbps * 1.2});
            }
        }
        maxKbps = std::ceil(maxKbps / 100.0) * 100.0;

        drawGridAndTicks(p, area, maxKbps, QStringLiteral("k"));

        if (!data_ || data_->isEmpty()) {
            drawEmptyHint(p, area, QStringLiteral("等待音频 / H.264 / VP8 RTP 媒体流数据..."));
            return;
        }

        drawSeries(p, area, vTx, maxKbps, QColor(59, 130, 246), true);
        drawSeries(p, area, vRx, maxKbps, QColor(6, 182, 212), false);
        drawSeries(p, area, aTx, maxKbps, QColor(16, 185, 129), false);
        drawSeries(p, area, aRx, maxKbps, QColor(168, 85, 247), false);
    }

    const QVector<QosSnapshot>* data_ = nullptr;
    bool dark_ = true;
};

QosChartWidget::QosChartWidget(QWidget* parent) : QWidget(parent) {
    auto* root = new QVBoxLayout(this);
    root->setContentsMargins(6, 8, 6, 6);
    root->setSpacing(8);

    // Top 4 KPI Cards (2x2 grid so compact 410px right panel never clips!)
    auto* kpiGrid = new QGridLayout();
    kpiGrid->setHorizontalSpacing(8);
    kpiGrid->setVerticalSpacing(8);
    kpiGrid->addWidget(makeKpiCard(QStringLiteral("往返时延 RTT"), &rttValueLabel_, this), 0, 0);
    kpiGrid->addWidget(makeKpiCard(QStringLiteral("网络抖动 Jitter"), &jitterValueLabel_, this), 0, 1);
    kpiGrid->addWidget(makeKpiCard(QStringLiteral("RTP 丢包率"), &lossValueLabel_, this), 1, 0);
    kpiGrid->addWidget(makeKpiCard(QStringLiteral("视频 / 音频码率"), &bitrateValueLabel_, this), 1, 1);
    root->addLayout(kpiGrid);

    // Dual-plot real-time QPainter canvas
    canvas_ = new QosPlotCanvas(this);
    canvas_->setData(&history_);
    root->addWidget(canvas_, 1);

    // Active codec & ICE summary footer
    auto* footer = new QFrame(this);
    footer->setProperty("card", true);
    auto* footLayout = new QVBoxLayout(footer);
    footLayout->setContentsMargins(10, 7, 10, 7);
    footLayout->setSpacing(3);

    codecSummaryLabel_ = new QLabel(QStringLiteral("编解码器: 等待媒体协商 (PCMU / Opus / H.264 / VP8)"), footer);
    codecSummaryLabel_->setProperty("mono", true);
    codecSummaryLabel_->setProperty("role", "caption");
    codecSummaryLabel_->setWordWrap(true);

    iceSummaryLabel_ = new QLabel(QStringLiteral("传输路径 / ICE: 待机中"), footer);
    iceSummaryLabel_->setProperty("mono", true);
    iceSummaryLabel_->setProperty("role", "caption");
    iceSummaryLabel_->setWordWrap(true);

    footLayout->addWidget(codecSummaryLabel_);
    footLayout->addWidget(iceSummaryLabel_);
    root->addWidget(footer);
}

void QosChartWidget::pushSnapshot(const bupt::QosSnapshot& snapshot) {
    history_.push_back(snapshot);
    if (history_.size() > kMaxSamples) {
        history_.pop_front();
    }
    refreshSummary(snapshot);
    canvas_->update();
}

void QosChartWidget::clear() {
    history_.clear();
    rttValueLabel_->setText(QStringLiteral("--"));
    jitterValueLabel_->setText(QStringLiteral("--"));
    lossValueLabel_->setText(QStringLiteral("--"));
    bitrateValueLabel_->setText(QStringLiteral("--"));
    codecSummaryLabel_->setText(QStringLiteral("编解码器: 等待媒体协商 (PCMU / Opus / H.264 / VP8)"));
    iceSummaryLabel_->setText(QStringLiteral("传输路径 / ICE: 待机中"));
    canvas_->update();
}

void QosChartWidget::setDarkTheme(bool dark) {
    darkTheme_ = dark;
    canvas_->setDarkTheme(dark);
}

void QosChartWidget::refreshSummary(const bupt::QosSnapshot& s) {
    rttValueLabel_->setText(QStringLiteral("%1 ms").arg(s.rttMs, 0, 'f', 1));
    const QString rttColor = s.rttMs > 200.0 ? QStringLiteral("#EF4444")
                                             : (s.rttMs > 80.0 ? QStringLiteral("#F59E0B")
                                                               : QStringLiteral("#38BDF8"));
    rttValueLabel_->setStyleSheet(QStringLiteral("color: %1;").arg(rttColor));

    jitterValueLabel_->setText(QStringLiteral("%1 ms").arg(s.jitterMs, 0, 'f', 1));
    jitterValueLabel_->setStyleSheet(QStringLiteral("color: %1;")
                                         .arg(s.jitterMs > 30.0 ? QStringLiteral("#F59E0B")
                                                                : QStringLiteral("#10B981")));

    lossValueLabel_->setText(QStringLiteral("%1 %").arg(s.lossPercent, 0, 'f', 2));
    lossValueLabel_->setStyleSheet(QStringLiteral("color: %1;")
                                       .arg(s.lossPercent > 2.0 ? QStringLiteral("#EF4444")
                                                                : (s.lossPercent > 0.2 ? QStringLiteral("#F59E0B")
                                                                                       : QStringLiteral("#10B981"))));

    const double totalVideo = std::max(s.videoTxKbps, s.videoRxKbps);
    const double totalAudio = std::max(s.audioTxKbps, s.audioRxKbps);
    bitrateValueLabel_->setText(QStringLiteral("%1 / %2 kbps")
                                    .arg(totalVideo, 0, 'f', 0)
                                    .arg(totalAudio, 0, 'f', 0));
    bitrateValueLabel_->setStyleSheet(QStringLiteral("color: #60A5FA;"));

    const QString aCodec = s.audioCodec.isEmpty() ? QStringLiteral("N/A") : s.audioCodec;
    QString vPart = QStringLiteral("无视频");
    if (!s.videoCodec.isEmpty()) {
        vPart = QStringLiteral("%1 %2 @ %3fps")
                    .arg(s.videoCodec,
                         s.videoResolution.isEmpty() ? QStringLiteral("640x480") : s.videoResolution)
                    .arg(s.videoFps, 0, 'f', 1);
    }
    codecSummaryLabel_->setText(QStringLiteral("音频: %1  |  视频: %2").arg(aCodec, vPart));

    const QString iceStr = s.iceActive
                               ? (s.icePairInfo.isEmpty() ? QStringLiteral("ICE Active") : s.icePairInfo)
                               : (s.icePairInfo.isEmpty() ? QStringLiteral("直连 UDP RTP") : s.icePairInfo);
    iceSummaryLabel_->setText(QStringLiteral("数据包 TX %1 / RX %2 (丢包 %3)  |  %4")
                                  .arg(s.txPackets)
                                  .arg(s.rxPackets)
                                  .arg(s.rxLost)
                                  .arg(iceStr));
}

}  // namespace bupt
