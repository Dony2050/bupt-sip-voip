#include "VideoStageWidget.h"

#include <QFontDatabase>
#include <QMouseEvent>
#include <QPainter>
#include <QPainterPath>
#include <QtMath>
#include <algorithm>

namespace bupt {

VideoStageWidget::VideoStageWidget(QWidget* parent) : QWidget(parent) {
    setObjectName(QStringLiteral("VideoStageWidget"));
    setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);
    setMouseTracking(true);

    durationTimer_ = new QTimer(this);
    durationTimer_->setInterval(1000);
    connect(durationTimer_, &QTimer::timeout, this, [this]() {
        durationSec_ = callDurationSeconds();
        if (recording_) {
            recSec_ = int(recordingClock_.elapsed() / 1000);
        }
        update();
    });

    animTimer_ = new QTimer(this);
    animTimer_->setInterval(85);
    connect(animTimer_, &QTimer::timeout, this, [this]() {
        ++animTick_;
        smoothTx_ = smoothTx_ * 0.65f + txLevel_ * 0.35f;
        smoothRx_ = smoothRx_ * 0.65f + rxLevel_ * 0.35f;
        if (inCall_ || recording_ || smoothTx_ > 0.01f || smoothRx_ > 0.01f) {
            update();
        }
    });
    animTimer_->start();
}

void VideoStageWidget::setRemoteFrame(const QImage& frame) {
    remoteFrame_ = frame;
    if (!frame.isNull()) {
        videoActive_ = true;
    }
    update();
}

void VideoStageWidget::clearRemoteFrame() {
    remoteFrame_ = QImage();
    videoActive_ = false;
    update();
}

void VideoStageWidget::setLocalFrame(const QImage& frame) {
    localFrame_ = frame;
    if (!frame.isNull()) {
        previewActive_ = true;
    }
    update();
}

void VideoStageWidget::clearLocalFrame() {
    localFrame_ = QImage();
    previewActive_ = false;
    update();
}

void VideoStageWidget::setPipVisible(bool visible) {
    if (pipVisible_ == visible) {
        return;
    }
    pipVisible_ = visible;
    emit pipToggled(pipVisible_);
    update();
}

void VideoStageWidget::setPreviewActive(bool active) {
    previewActive_ = active;
    if (!active) {
        localFrame_ = QImage();
    }
    update();
}

void VideoStageWidget::setLocalSourceLabel(const QString& label) {
    localSourceLabel_ = label;
    update();
}

void VideoStageWidget::setHudInfo(const QString& hudText) {
    hudText_ = hudText;
    update();
}

void VideoStageWidget::setCallState(const QString& statusText,
                                    const QString& peerUri,
                                    bool inCall,
                                    bool videoActive,
                                    bool onHold) {
    statusText_ = statusText;
    peerUri_ = peerUri;
    inCall_ = inCall;
    videoActive_ = videoActive;
    onHold_ = onHold;
    if (!inCall) {
        remoteFrame_ = QImage();
        txLevel_ = 0.0f;
        rxLevel_ = 0.0f;
    }
    update();
}

void VideoStageWidget::setLocalEndpointHint(const QString& localUri) {
    localEndpointHint_ = localUri;
    update();
}

void VideoStageWidget::startCallTimer() {
    if (!durationTimer_->isActive()) {
        durationClock_.start();
        durationTimer_->start();
    }
    update();
}

void VideoStageWidget::stopCallTimer() {
    durationSec_ = callDurationSeconds();
    durationClock_.invalidate();
    durationTimer_->stop();
    update();
}

void VideoStageWidget::resetCallTimer() {
    durationTimer_->stop();
    durationClock_.invalidate();
    durationSec_ = 0;
    recSec_ = 0;
    update();
}

void VideoStageWidget::setAudioLevels(float txLevel, float rxLevel) {
    txLevel_ = std::clamp(txLevel, 0.0f, 1.0f);
    rxLevel_ = std::clamp(rxLevel, 0.0f, 1.0f);
}

void VideoStageWidget::setRecording(bool recording) {
    if (recording_ != recording) {
        recording_ = recording;
        if (recording_) {
            recordingClock_.start();
            recSec_ = 0;
        }
    }
    update();
}

void VideoStageWidget::setDarkTheme(bool dark) {
    darkTheme_ = dark;
    update();
}

QString VideoStageWidget::formattedDuration() const {
    return QStringLiteral("%1:%2")
        .arg(durationSec_ / 60, 2, 10, QLatin1Char('0'))
        .arg(durationSec_ % 60, 2, 10, QLatin1Char('0'));
}

QString VideoStageWidget::formattedRecDuration() const {
    return QStringLiteral("%1:%2")
        .arg(recSec_ / 60, 2, 10, QLatin1Char('0'))
        .arg(recSec_ % 60, 2, 10, QLatin1Char('0'));
}

void VideoStageWidget::mouseReleaseEvent(QMouseEvent* event) {
    if (event->button() == Qt::LeftButton && pipToggleRect_.contains(event->pos())) {
        setPipVisible(!pipVisible_);
        event->accept();
        return;
    }
    QWidget::mouseReleaseEvent(event);
}

void VideoStageWidget::paintEvent(QPaintEvent* /*event*/) {
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing, true);
    p.setRenderHint(QPainter::SmoothPixmapTransform, true);
    p.setRenderHint(QPainter::TextAntialiasing, true);

    const QRectF stageRect = QRectF(rect()).adjusted(0.5, 0.5, -0.5, -0.5);
    QPainterPath clipPath;
    clipPath.addRoundedRect(stageRect, 14.0, 14.0);
    p.save();
    p.setClipPath(clipPath);

    // Calm deep slate stage surface for high video contrast (matches Apple/Zoom video canvas)
    QLinearGradient bgGrad(stageRect.topLeft(), stageRect.bottomRight());
    bgGrad.setColorAt(0.0, QColor(17, 27, 44));
    bgGrad.setColorAt(1.0, QColor(24, 37, 58));
    p.fillRect(stageRect, bgGrad);

    const bool hasVideoFrame = !remoteFrame_.isNull();
    if (hasVideoFrame) {
        QSizeF scaled = remoteFrame_.size();
        scaled.scale(stageRect.size(), Qt::KeepAspectRatio);
        const QRectF targetRect(stageRect.center().x() - scaled.width() / 2.0,
                                stageRect.center().y() - scaled.height() / 2.0,
                                scaled.width(),
                                scaled.height());
        p.drawImage(targetRect, remoteFrame_);

        // Soft top scrim for clean pill legibility
        QLinearGradient topFade(stageRect.topLeft(), QPointF(stageRect.left(), stageRect.top() + 58));
        topFade.setColorAt(0.0, QColor(10, 16, 28, 120));
        topFade.setColorAt(1.0, QColor(10, 16, 28, 0));
        p.fillRect(QRectF(stageRect.left(), stageRect.top(), stageRect.width(), 58), topFade);
    } else {
        drawPlaceholder(p, stageRect);
    }

    drawHudPill(p, stageRect);

    if (recording_) {
        drawRecordingPill(p, stageRect);
    }

    if (hasVideoFrame && inCall_) {
        drawCallOverlayBar(p, stageRect);
    }

    if (previewActive_ || !localFrame_.isNull()) {
        if (pipVisible_) {
            drawPipOverlay(p, stageRect);
        } else {
            drawPipToggleChip(p, stageRect);
        }
    } else {
        pipToggleRect_ = QRect();
    }

    p.restore();

    const QColor borderColor = onHold_
                                   ? QColor(217, 119, 6, 185)
                                   : (darkTheme_ ? QColor(38, 52, 74) : QColor(209, 217, 228));
    p.setPen(QPen(borderColor, 1.0));
    p.setBrush(Qt::NoBrush);
    p.drawRoundedRect(stageRect, 14.0, 14.0);
}

void VideoStageWidget::drawPlaceholder(QPainter& p, const QRectF& stageRect) {
    const QPointF center = stageRect.center();

    // Clean minimal centered avatar & status (no heavy nested boxes or neon glows)
    const QPointF iconCenter(center.x(), center.y() - 56.0);
    const qreal r = 34.0;
    const QColor accent = onHold_ ? QColor(217, 119, 6)
                                  : (inCall_ ? QColor(16, 185, 129) : QColor(59, 130, 246));

    p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 36));
    p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 170), 1.6));
    p.drawEllipse(iconCenter, r, r);

    // Clean monochrome headset/mic or camera glyph
    p.setPen(QPen(QColor(241, 245, 249), 2.0, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
    p.setBrush(Qt::NoBrush);
    if (videoActive_) {
        p.drawRoundedRect(QRectF(iconCenter.x() - 13, iconCenter.y() - 8, 17, 16), 3.0, 3.0);
        QPolygonF lens;
        lens << QPointF(iconCenter.x() + 5, iconCenter.y() - 3)
             << QPointF(iconCenter.x() + 13, iconCenter.y() - 7)
             << QPointF(iconCenter.x() + 13, iconCenter.y() + 7)
             << QPointF(iconCenter.x() + 5, iconCenter.y() + 3);
        p.drawPolygon(lens);
    } else {
        p.drawRoundedRect(QRectF(iconCenter.x() - 5, iconCenter.y() - 12, 10, 16), 5.0, 5.0);
        p.drawArc(QRectF(iconCenter.x() - 10, iconCenter.y() - 6, 20, 16), 200 * 16, 140 * 16);
        p.drawLine(QPointF(iconCenter.x(), iconCenter.y() + 10),
                   QPointF(iconCenter.x(), iconCenter.y() + 15));
        p.drawLine(QPointF(iconCenter.x() - 6, iconCenter.y() + 15),
                   QPointF(iconCenter.x() + 6, iconCenter.y() + 15));
    }

    // Status headline
    QFont titleFont = font();
    titleFont.setPointSize(15);
    titleFont.setBold(true);
    p.setFont(titleFont);
    p.setPen(QColor(248, 250, 252));
    p.drawText(QRectF(stageRect.left() + 32, iconCenter.y() + 48, stageRect.width() - 64, 28),
               Qt::AlignCenter,
               statusText_);

    // Peer URI
    QFont mono = QFontDatabase::systemFont(QFontDatabase::FixedFont);
    mono.setPointSize(12);
    p.setFont(mono);
    p.setPen(QColor(148, 163, 184));
    const QString uriText = peerUri_.isEmpty() ? localEndpointHint_ : peerUri_;
    p.drawText(QRectF(stageRect.left() + 32, iconCenter.y() + 78, stageRect.width() - 64, 22),
               Qt::AlignCenter,
               uriText);

    // Call duration timer
    QFont timerFont = mono;
    timerFont.setPointSize(18);
    timerFont.setBold(true);
    p.setFont(timerFont);
    p.setPen(onHold_ ? QColor(251, 191, 36) : QColor(226, 232, 240));
    p.drawText(QRectF(stageRect.left() + 32, iconCenter.y() + 108, stageRect.width() - 64, 28),
               Qt::AlignCenter,
               formattedDuration());

    // Subtle waveform
    const QRectF waveArea(center.x() - 90.0, iconCenter.y() + 148.0, 180.0, 22.0);
    drawAudioWaveform(p, waveArea);
}

void VideoStageWidget::drawAudioWaveform(QPainter& p, const QRectF& area) {
    constexpr int kBars = 15;
    const qreal gap = 4.0;
    const qreal barW = (area.width() - gap * (kBars - 1)) / kBars;
    const qreal midY = area.center().y();
    const float energy = std::max(smoothTx_, smoothRx_);

    for (int i = 0; i < kBars; ++i) {
        const qreal norm = qAbs(i - (kBars - 1) / 2.0) / ((kBars - 1) / 2.0);
        const qreal env = 1.0 - 0.55 * norm;
        qreal h = 3.0;
        if (inCall_ && !onHold_) {
            const qreal wave = 0.5 + 0.5 * qSin(animTick_ * 0.4 + i * 0.65);
            const qreal amp = std::max(0.24f, energy * 1.25f);
            h = 3.0 + (area.height() - 3.0) * env * amp * (0.35 + 0.65 * wave);
        } else {
            h = 4.0;
        }
        const QRectF barRect(area.left() + i * (barW + gap), midY - h / 2.0, barW, h);
        p.setPen(Qt::NoPen);
        p.setBrush(onHold_ ? QColor(217, 119, 6, 180) : QColor(148, 163, 184, 200));
        p.drawRoundedRect(barRect, barW / 2.0, barW / 2.0);
    }
}

void VideoStageWidget::drawHudPill(QPainter& p, const QRectF& stageRect) {
    QFont mono = QFontDatabase::systemFont(QFontDatabase::FixedFont);
    mono.setPointSize(11);
    mono.setBold(true);
    p.setFont(mono);

    const QFontMetrics fm(mono);
    const QString text = hudText_.isEmpty() ? QStringLiteral("H.264 / VP8 · 就绪") : hudText_;
    const qreal rightPad = recording_ ? 132.0 : 28.0;
    const qreal pillW = qMin(stageRect.width() - rightPad, qreal(fm.horizontalAdvance(text) + 52));
    const QRectF pillRect(stageRect.left() + 14.0, stageRect.top() + 14.0, pillW, 28.0);

    p.setBrush(QColor(15, 23, 42, 185));
    p.setPen(QPen(QColor(255, 255, 255, 36), 1.0));
    p.drawRoundedRect(pillRect, 14.0, 14.0);

    const QColor dotCol = onHold_ ? QColor(245, 158, 11)
                                  : (inCall_ ? QColor(16, 185, 129) : QColor(148, 163, 184));
    p.setPen(Qt::NoPen);
    p.setBrush(dotCol);
    p.drawEllipse(QPointF(pillRect.left() + 13.0, pillRect.center().y()), 3.8, 3.8);

    p.setPen(QColor(241, 245, 249));
    const QRectF tr = pillRect.adjusted(24.0, 0.0, -10.0, 0.0);
    p.drawText(tr, Qt::AlignVCenter | Qt::AlignLeft, fm.elidedText(text, Qt::ElideRight, int(tr.width())));
}

void VideoStageWidget::drawRecordingPill(QPainter& p, const QRectF& stageRect) {
    QFont mono = QFontDatabase::systemFont(QFontDatabase::FixedFont);
    mono.setPointSize(11);
    mono.setBold(true);
    p.setFont(mono);

    const QString txt = QStringLiteral("REC ") + formattedRecDuration();
    const qreal w = 98.0;
    const QRectF recRect(stageRect.right() - w - 14.0, stageRect.top() + 14.0, w, 28.0);
    p.setBrush(QColor(153, 27, 27, 215));
    p.setPen(QPen(QColor(248, 113, 113, 165), 1.0));
    p.drawRoundedRect(recRect, 14.0, 14.0);

    const bool pulse = ((animTick_ / 5) % 2) == 0;
    p.setPen(Qt::NoPen);
    p.setBrush(pulse ? QColor(239, 68, 68) : QColor(252, 165, 165, 130));
    p.drawEllipse(QPointF(recRect.left() + 14.0, recRect.center().y()), 4.0, 4.0);

    p.setPen(QColor(254, 242, 242));
    p.drawText(recRect.adjusted(24.0, 0.0, -8.0, 0.0), Qt::AlignVCenter | Qt::AlignLeft, txt);
}

void VideoStageWidget::drawCallOverlayBar(QPainter& p, const QRectF& stageRect) {
    QFont mono = QFontDatabase::systemFont(QFontDatabase::FixedFont);
    mono.setPointSize(11);
    mono.setBold(true);
    p.setFont(mono);

    const QString label = QStringLiteral("%1  ·  %2%3")
                              .arg(peerUri_.isEmpty() ? QStringLiteral("通话中") : peerUri_,
                                   formattedDuration(),
                                   onHold_ ? QStringLiteral("  [已保持]") : QString());
    const QFontMetrics fm(mono);
    const qreal maxW = qMax(180.0, stageRect.width() - 260.0);
    const qreal pillW = qMin(maxW, qreal(fm.horizontalAdvance(label) + 26));
    const QRectF barRect(stageRect.left() + 14.0, stageRect.bottom() - 42.0, pillW, 28.0);

    p.setBrush(QColor(15, 23, 42, 185));
    p.setPen(QPen(onHold_ ? QColor(245, 158, 11, 180) : QColor(255, 255, 255, 36), 1.0));
    p.drawRoundedRect(barRect, 14.0, 14.0);

    p.setPen(QColor(248, 250, 252));
    p.drawText(barRect.adjusted(12.0, 0.0, -12.0, 0.0),
               Qt::AlignVCenter | Qt::AlignLeft,
               fm.elidedText(label, Qt::ElideMiddle, int(barRect.width() - 24)));
}

void VideoStageWidget::drawPipOverlay(QPainter& p, const QRectF& stageRect) {
    const qreal pipW = std::clamp(stageRect.width() * 0.24, 188.0, 224.0);
    const qreal pipH = pipW * 0.63;
    const QRectF pipRect(stageRect.right() - pipW - 14.0,
                         stageRect.bottom() - pipH - 14.0,
                         pipW,
                         pipH);

    // Subtle elevation shadow
    p.setPen(Qt::NoPen);
    p.setBrush(QColor(0, 0, 0, 95));
    p.drawRoundedRect(pipRect.translated(0.0, 3.0), 10.0, 10.0);

    QPainterPath pipClip;
    pipClip.addRoundedRect(pipRect, 10.0, 10.0);
    p.save();
    p.setClipPath(pipClip);

    p.fillRect(pipRect, QColor(15, 23, 42));
    if (!localFrame_.isNull()) {
        QSizeF scaled = localFrame_.size();
        scaled.scale(pipRect.size(), Qt::KeepAspectRatioByExpanding);
        const QRectF dst(pipRect.center().x() - scaled.width() / 2.0,
                         pipRect.center().y() - scaled.height() / 2.0,
                         scaled.width(),
                         scaled.height());
        p.drawImage(dst, localFrame_);
    } else {
        QFont f = font();
        f.setPointSize(11);
        p.setFont(f);
        p.setPen(QColor(148, 163, 184));
        p.drawText(pipRect.adjusted(8, 8, -8, -24), Qt::AlignCenter, QStringLiteral("等待本地视频..."));
    }

    const QRectF captionRect(pipRect.left(), pipRect.bottom() - 22.0, pipRect.width(), 22.0);
    p.fillRect(captionRect, QColor(15, 23, 42, 180));
    QFont capFont = font();
    capFont.setPointSize(10);
    capFont.setBold(true);
    p.setFont(capFont);
    p.setPen(QColor(241, 245, 249));
    p.drawText(captionRect.adjusted(8.0, 0.0, -8.0, 0.0),
               Qt::AlignVCenter | Qt::AlignLeft,
               p.fontMetrics().elidedText(localSourceLabel_, Qt::ElideRight, int(captionRect.width() - 16)));

    const QRectF hideBtn(pipRect.right() - 25.0, pipRect.top() + 5.0, 20.0, 20.0);
    pipToggleRect_ = hideBtn.toRect();
    p.setBrush(QColor(15, 23, 42, 175));
    p.setPen(QPen(QColor(255, 255, 255, 55), 1.0));
    p.drawRoundedRect(hideBtn, 6.0, 6.0);
    p.setPen(QPen(QColor(248, 250, 252), 1.5));
    p.drawLine(QPointF(hideBtn.left() + 6, hideBtn.center().y()),
               QPointF(hideBtn.right() - 6, hideBtn.center().y()));

    p.restore();

    p.setPen(QPen(QColor(255, 255, 255, 90), 1.2));
    p.setBrush(Qt::NoBrush);
    p.drawRoundedRect(pipRect, 10.0, 10.0);
}

void VideoStageWidget::drawPipToggleChip(QPainter& p, const QRectF& stageRect) {
    const QRectF chipRect(stageRect.right() - 114.0, stageRect.bottom() - 40.0, 100.0, 26.0);
    pipToggleRect_ = chipRect.toRect();
    p.setBrush(QColor(15, 23, 42, 190));
    p.setPen(QPen(QColor(255, 255, 255, 55), 1.0));
    p.drawRoundedRect(chipRect, 13.0, 13.0);

    QFont f = font();
    f.setPointSize(11);
    f.setBold(true);
    p.setFont(f);
    p.setPen(QColor(241, 245, 249));
    p.drawText(chipRect, Qt::AlignCenter, QStringLiteral("显示本地预览"));
}

}  // namespace bupt
