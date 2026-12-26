#include "QosChartWidget.h"

#include <QFontDatabase>
#include <QFrame>
#include <QGridLayout>
#include <QHBoxLayout>
#include <QPainter>
#include <QPainterPath>
#include <QVBoxLayout>
#include <algorithm>
#include <cmath>

namespace bupt {

namespace {
constexpr int kMaxSamples = 90;

QFrame* makeMetricTile(const QString& title,
                       QLabel** valueOut,
                       QLabel** subOut,
                       QWidget* parent) {
    auto* card = new QFrame(parent);
    card->setProperty("card", true);
    auto* layout = new QVBoxLayout(card);
    layout->setContentsMargins(14, 10, 14, 10);
    layout->setSpacing(3);

    auto* lbl = new QLabel(title, card);
    lbl->setProperty("role", "caption");

    auto* val = new QLabel(QStringLiteral("--"), card);
    val->setProperty("mono", true);
    QFont vf = QFontDatabase::systemFont(QFontDatabase::FixedFont);
    vf.setPointSize(16);
    vf.setBold(true);
    val->setFont(vf);

    auto* sub = new QLabel(QStringLiteral("等待媒体流"), card);
    sub->setProperty("role", "caption");
    sub->setWordWrap(false);

    layout->addWidget(lbl);
    layout->addWidget(val);
    layout->addWidget(sub);
    layout->addStretch(1);

    *valueOut = val;
    *subOut = sub;
    return card;
}
}  // namespace

class QosPlotCanvas : public QWidget {
public:
    explicit QosPlotCanvas(QWidget* parent = nullptr) : QWidget(parent) {
        setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);
        setMinimumHeight(200);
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

        const QRectF full = QRectF(rect()).adjusted(0.5, 0.5, -0.5, -0.5);
        const qreal gap = 14.0;
        const qreal halfW = (full.width() - gap) / 2.0;
        const QRectF leftRect(full.left(), full.top(), halfW, full.height());
        const QRectF rightRect(full.left() + halfW + gap, full.top(), halfW, full.height());

        drawNetworkPlot(p, leftRect);
        drawBitratePlot(p, rightRect);
    }

private:
    void drawPlotFrame(QPainter& p,
                       const QRectF& box,
                       const QString& title,
                       const QVector<QPair<QString, QColor>>& legend) {
        const QColor bg = dark_ ? QColor(22, 32, 51) : QColor(255, 255, 255);
        const QColor border = dark_ ? QColor(36, 50, 71) : QColor(229, 231, 235);
        const QColor titleCol = dark_ ? QColor(241, 245, 249) : QColor(17, 24, 39);

        p.setBrush(bg);
        p.setPen(QPen(border, 1.0));
        p.drawRoundedRect(box, 10.0, 10.0);

        QFont tf = font();
        tf.setPointSize(12);
        tf.setBold(true);
        p.setFont(tf);
        p.setPen(titleCol);
        p.drawText(QRectF(box.left() + 14, box.top() + 9, box.width() - 28, 18),
                   Qt::AlignVCenter | Qt::AlignLeft,
                   title);

        // Clean horizontal legend on dedicated row 2 (zero overlap!)
        QFont lf = font();
        lf.setPointSize(10);
        p.setFont(lf);
        const QFontMetrics lfm(lf);
        qreal x = box.left() + 14.0;
        const qreal ly = box.top() + 30.0;
        for (const auto& item : legend) {
            p.setPen(Qt::NoPen);
            p.setBrush(item.second);
            p.drawRoundedRect(QRectF(x, ly + 5.0, 10.0, 4.0), 2.0, 2.0);
            x += 14.0;
            const int tw = lfm.horizontalAdvance(item.first);
            p.setPen(dark_ ? QColor(148, 163, 184) : QColor(75, 85, 99));
            p.drawText(QRectF(x, ly, tw + 4, 15), Qt::AlignVCenter | Qt::AlignLeft, item.first);
            x += tw + 14.0;
        }
    }

    void drawGridAndTicks(QPainter& p,
                          const QRectF& plotArea,
                          double maxVal,
                          const QString& unit,
                          bool rightPercentAxis = false,
                          double maxRightPct = 10.0) {
        const QColor gridCol = dark_ ? QColor(36, 50, 71) : QColor(241, 245, 249);
        const QColor axisCol = dark_ ? QColor(51, 65, 85) : QColor(229, 231, 235);
        const QColor tickCol = dark_ ? QColor(148, 163, 184) : QColor(107, 114, 128);

        QFont mono = QFontDatabase::systemFont(QFontDatabase::FixedFont);
        mono.setPointSize(9);
        p.setFont(mono);

        constexpr int kLines = 4;
        for (int i = 0; i <= kLines; ++i) {
            const qreal frac = qreal(i) / kLines;
            const qreal y = plotArea.bottom() - frac * plotArea.height();

            p.setPen(QPen(i == 0 ? axisCol : gridCol, 1.0, i == 0 ? Qt::SolidLine : Qt::DashLine));
            p.drawLine(QPointF(plotArea.left(), y), QPointF(plotArea.right(), y));

            const double val = maxVal * frac;
            QString txt = (val >= 100.0 || std::fabs(val - std::round(val)) < 0.05)
                              ? QString::number(std::round(val), 'f', 0)
                              : QString::number(val, 'f', 1);
            if (i == kLines && !unit.isEmpty()) {
                txt += unit;
            }
            p.setPen(tickCol);
            p.drawText(QRectF(plotArea.left() - 46, y - 7, 42, 14), Qt::AlignRight | Qt::AlignVCenter, txt);

            if (rightPercentAxis) {
                const double pVal = maxRightPct * frac;
                const QString pTxt = QStringLiteral("%1%").arg(pVal, 0, 'f', 0);
                p.setPen(QColor(220, 38, 38, 180));
                p.drawText(QRectF(plotArea.right() + 5, y - 7, 30, 14), Qt::AlignLeft | Qt::AlignVCenter, pTxt);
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
        bool gap = false;
        for (int i = 0; i < n; ++i) {
            if (values[i] < 0.0) {
                gap = true;
                continue;
            }
            if (i == 0 || values[i - 1] < 0.0) {
                linePath.moveTo(pointAt(i));
                continue;
            }
            const QPointF prev = pointAt(i - 1);
            const QPointF curr = pointAt(i);
            const qreal midX = (prev.x() + curr.x()) * 0.5;
            linePath.cubicTo(QPointF(midX, prev.y()), QPointF(midX, curr.y()), curr);
        }

        if (fillArea && !gap && n >= 2) {
            QPainterPath areaPath = linePath;
            areaPath.lineTo(pointAt(n - 1).x(), plotArea.bottom());
            areaPath.lineTo(pointAt(0).x(), plotArea.bottom());
            areaPath.closeSubpath();

            QLinearGradient grad(plotArea.topLeft(), plotArea.bottomLeft());
            grad.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), dark_ ? 48 : 34));
            grad.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 2));
            p.setPen(Qt::NoPen);
            p.setBrush(grad);
            p.drawPath(areaPath);
        }

        p.setBrush(Qt::NoBrush);
        p.setPen(QPen(color, 2.0, style, Qt::RoundCap, Qt::RoundJoin));
        p.drawPath(linePath);

        p.setPen(Qt::NoPen);
        p.setBrush(color);
        if (values.back() >= 0.0) p.drawEllipse(pointAt(n - 1), 3.0, 3.0);
    }

    void drawEmptyHint(QPainter& p, const QRectF& plotArea, const QString& text) {
        QFont f = font();
        f.setPointSize(11);
        p.setFont(f);
        p.setPen(dark_ ? QColor(100, 116, 139) : QColor(156, 163, 175));
        p.drawText(plotArea, Qt::AlignCenter, text);
    }

    void drawNetworkPlot(QPainter& p, const QRectF& box) {
        const QColor cRtt = dark_ ? QColor(59, 130, 246) : QColor(27, 75, 156);
        const QColor cJit = QColor(217, 119, 6);
        const QColor cLoss = QColor(220, 38, 38);

        drawPlotFrame(p,
                      box,
                      QStringLiteral("网络时延 RTT · 抖动 · 丢包率"),
                      {{QStringLiteral("RTT (ms)"), cRtt},
                       {QStringLiteral("Jitter (ms)"), cJit},
                       {QStringLiteral("丢包 (%)"), cLoss}});

        const QRectF area = box.adjusted(50, 52, -36, -14);
        double maxMs = 20.0;
        double maxLoss = 10.0;

        QVector<double> rttVals, jitterVals, lossVals;
        if (data_ && !data_->isEmpty()) {
            rttVals.reserve(data_->size());
            jitterVals.reserve(data_->size());
            lossVals.reserve(data_->size());
            for (const auto& s : *data_) {
                rttVals.push_back(s.hasRtt ? s.rttMs : -1.0);
                jitterVals.push_back(s.hasJitter ? s.jitterMs : -1.0);
                lossVals.push_back((s.rxPackets || s.rxLost) ? s.lossPercent : -1.0);
                maxMs = std::max({maxMs, s.rttMs * 1.25, s.jitterMs * 1.25});
                maxLoss = std::max(maxLoss, s.lossPercent * 1.25);
            }
        }
        maxMs = std::ceil(maxMs / 10.0) * 10.0;
        maxLoss = std::ceil(maxLoss / 5.0) * 5.0;

        drawGridAndTicks(p, area, maxMs, QStringLiteral("ms"), true, maxLoss);

        if (!data_ || data_->isEmpty()) {
            drawEmptyHint(p, area, QStringLiteral("通话建立后将每 500ms 采集 RTCP 时延 / 抖动"));
            return;
        }

        drawSeries(p, area, rttVals, maxMs, cRtt, true);
        drawSeries(p, area, jitterVals, maxMs, cJit, false);
        drawSeries(p, area, lossVals, maxLoss, cLoss, false, Qt::DashLine);
    }

    void drawBitratePlot(QPainter& p, const QRectF& box) {
        const QColor cVtx = dark_ ? QColor(59, 130, 246) : QColor(27, 75, 156);
        const QColor cVrx = QColor(15, 118, 110);
        const QColor cAtx = QColor(5, 150, 105);
        const QColor cArx = QColor(107, 114, 128);

        drawPlotFrame(p,
                      box,
                      QStringLiteral("音视频实时码率 TX / RX (kbps)"),
                      {{QStringLiteral("视频 TX"), cVtx},
                       {QStringLiteral("视频 RX"), cVrx},
                       {QStringLiteral("音频 TX"), cAtx},
                       {QStringLiteral("音频 RX"), cArx}});

        const QRectF area = box.adjusted(50, 52, -16, -14);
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
            drawEmptyHint(p, area, QStringLiteral("等待音频 / H.264 / VP8 媒体流统计..."));
            return;
        }

        drawSeries(p, area, vTx, maxKbps, cVtx, true);
        drawSeries(p, area, vRx, maxKbps, cVrx, false);
        drawSeries(p, area, aTx, maxKbps, cAtx, false);
        drawSeries(p, area, aRx, maxKbps, cArx, false, Qt::DashLine);
    }

    const QVector<QosSnapshot>* data_ = nullptr;
    bool dark_ = false;
};

QosChartWidget::QosChartWidget(QWidget* parent) : QWidget(parent) {
    auto* root = new QHBoxLayout(this);
    root->setContentsMargins(0, 0, 0, 0);
    root->setSpacing(14);

    // Left 2x2 crisp KPI metric tiles (fixed generous width 310px)
    auto* kpiWrap = new QWidget(this);
    kpiWrap->setFixedWidth(310);
    auto* kpiGrid = new QGridLayout(kpiWrap);
    kpiGrid->setContentsMargins(0, 0, 0, 0);
    kpiGrid->setHorizontalSpacing(10);
    kpiGrid->setVerticalSpacing(10);

    kpiGrid->addWidget(makeMetricTile(QStringLiteral("往返时延 RTT"), &rttValueLabel_, &rttSubLabel_, kpiWrap), 0, 0);
    kpiGrid->addWidget(makeMetricTile(QStringLiteral("网络抖动 Jitter"), &jitterValueLabel_, &jitterSubLabel_, kpiWrap), 0, 1);
    kpiGrid->addWidget(makeMetricTile(QStringLiteral("RTP 丢包率"), &lossValueLabel_, &lossSubLabel_, kpiWrap), 1, 0);
    kpiGrid->addWidget(makeMetricTile(QStringLiteral("编解码 / ICE"), &codecValueLabel_, &iceSubLabel_, kpiWrap), 1, 1);
    root->addWidget(kpiWrap);

    // Right side-by-side dual chart canvas
    canvas_ = new QosPlotCanvas(this);
    canvas_->setData(&history_);
    root->addWidget(canvas_, 1);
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
    rttSubLabel_->setText(QStringLiteral("RTCP SR/RR"));
    jitterValueLabel_->setText(QStringLiteral("--"));
    jitterSubLabel_->setText(QStringLiteral("RFC 3550"));
    lossValueLabel_->setText(QStringLiteral("--"));
    lossSubLabel_->setText(QStringLiteral("TX 0 / RX 0"));
    codecValueLabel_->setText(QStringLiteral("--"));
    iceSubLabel_->setText(QStringLiteral("等待媒体协商"));
    iceSubLabel_->setToolTip({});
    codecValueLabel_->setToolTip({});
    canvas_->update();
}

void QosChartWidget::setDarkTheme(bool dark) {
    darkTheme_ = dark;
    canvas_->setDarkTheme(dark);
    if (!history_.isEmpty()) {
        refreshSummary(history_.last());
    }
}

void QosChartWidget::refreshSummary(const bupt::QosSnapshot& s) {
    const QString primaryCol = darkTheme_ ? QStringLiteral("#60A5FA") : QStringLiteral("#1B4B9C");

    rttValueLabel_->setText(s.hasRtt ? QStringLiteral("%1 ms").arg(s.rttMs, 0, 'f', 1) : QStringLiteral("—"));
    rttValueLabel_->setStyleSheet(QStringLiteral("color: %1;")
                                      .arg(s.rttMs > 200.0 ? QStringLiteral("#DC2626")
                                                           : (s.rttMs > 80.0 ? QStringLiteral("#D97706")
                                                                             : primaryCol)));
    rttSubLabel_->setText(s.hasRtt ? QStringLiteral("最近一次 RTCP 样本") : QStringLiteral("等待 RTCP 回报"));
    jitterValueLabel_->setText(s.hasJitter ? QStringLiteral("%1 ms").arg(s.jitterMs, 0, 'f', 1) : QStringLiteral("—"));
    jitterValueLabel_->setStyleSheet(QStringLiteral("color: %1;")
                                         .arg(s.jitterMs > 30.0 ? QStringLiteral("#D97706")
                                                                : QStringLiteral("#059669")));
    jitterSubLabel_->setText(s.hasJitter ? QStringLiteral("接收端 · 优先音频") : QStringLiteral("等待 RTP 样本"));
    lossValueLabel_->setText((s.rxPackets || s.rxLost) ? QStringLiteral("%1%").arg(s.lossPercent, 0, 'f', 2) : QStringLiteral("—"));
    lossValueLabel_->setStyleSheet(QStringLiteral("color: %1;")
                                       .arg(s.lossPercent > 2.0 ? QStringLiteral("#DC2626")
                                                                : (s.lossPercent > 0.2 ? QStringLiteral("#D97706")
                                                                                       : QStringLiteral("#059669"))));
    lossSubLabel_->setText(QStringLiteral("TX %1 / RX %2").arg(s.txPackets).arg(s.rxPackets));

    const QString codecMain = !s.videoCodec.isEmpty()
                                  ? QStringLiteral("%1").arg(s.videoCodec)
                                  : (s.audioCodec.isEmpty() ? QStringLiteral("--") : s.audioCodec);
    codecValueLabel_->setText(codecMain);
    codecValueLabel_->setStyleSheet(QStringLiteral("color: %1;").arg(primaryCol));

    const auto summary = [](const QString& path) {
        if (path.contains(QStringLiteral("relay"), Qt::CaseInsensitive)) return QStringLiteral("中继");
        if (path.contains(QStringLiteral("srflx"), Qt::CaseInsensitive)) return QStringLiteral("反射");
        if (path.contains(QStringLiteral("prflx"), Qt::CaseInsensitive)) return QStringLiteral("对端反射");
        if (path.contains(QStringLiteral("host"), Qt::CaseInsensitive)) return QStringLiteral("主机");
        if (path.startsWith(QStringLiteral("RTP"))) return QStringLiteral("RTP");
        return QStringLiteral("协商中");
    };
    QStringList paths;
    if (!s.audioIcePair.isEmpty()) paths << QStringLiteral("音·") + summary(s.audioIcePair);
    if (!s.videoIcePair.isEmpty()) paths << QStringLiteral("视·") + summary(s.videoIcePair);
    iceSubLabel_->setText(paths.isEmpty() ? QStringLiteral("等待媒体协商") : paths.join(QStringLiteral("  ")));
    const auto detail = QStringLiteral("音频 %1  TX %2 / RX %3\n视频 %4  TX %5 / RX %6\n%7")
        .arg(s.audioCodec).arg(s.audioTxPackets).arg(s.audioRxPackets)
        .arg(s.videoCodec).arg(s.videoTxPackets).arg(s.videoRxPackets).arg(s.icePairInfo);
    iceSubLabel_->setToolTip(detail);
    codecValueLabel_->setToolTip(detail);
}

}  // namespace bupt
