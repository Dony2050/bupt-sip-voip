#include "VideoStageWidget.h"

#include <QMouseEvent>
#include <QPainter>
#include <QPainterPath>
#include <QRadialGradient>
#include <QtMath>
#include <algorithm>

namespace bupt {

VideoStageWidget::VideoStageWidget(QWidget* parent) : QWidget(parent) {
    setObjectName(QStringLiteral("VideoStageWidget"));
    setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);
    setAttribute(Qt::WA_OpaquePaintEvent, false);
    setMouseTracking(true);

    durationTimer_ = new QTimer(this);
    durationTimer_->setInterval(1000);
    connect(durationTimer_, &QTimer::timeout, this, [this]() {
        ++durationSec_;
        update();
    });

    animTimer_ = new QTimer(this);
    animTimer_->setInterval(80);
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
        durationTimer_->start();
    }
    update();
}

void VideoStageWidget::stopCallTimer() {
    durationTimer_->stop();
    update();
}

void VideoStageWidget::resetCallTimer() {
    durationTimer_->stop();
    durationSec_ = 0;
    update();
}

void VideoStageWidget::setAudioLevels(float txLevel, float rxLevel) {
    txLevel_ = std::clamp(txLevel, 0.0f, 1.0f);
    rxLevel_ = std::clamp(rxLevel, 0.0f, 1.0f);
}

void VideoStageWidget::setRecording(bool recording) {
    recording_ = recording;
    update();
}

void VideoStageWidget::setDarkTheme(bool dark) {
    darkTheme_ = dark;
    update();
}

QString VideoStageWidget::formattedDuration() const {
    const int mins = durationSec_ / 60;
    const int secs = durationSec_ % 60;
    return QStringLiteral("%1:%2")
        .arg(mins, 2, 10, QLatin1Char('0'))
        .arg(secs, 2, 10, QLatin1Char('0'));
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

    const QRectF stageRect = rect().adjusted(1, 1, -1, -1);
    QPainterPath clipPath;
    clipPath.addRoundedRect(stageRect, 12.0, 12.0);
    p.save();
    p.setClipPath(clipPath);

    // Stage background: deep slate-obsidian gradient for crisp video contrast
    QLinearGradient bgGrad(stageRect.topLeft(), stageRect.bottomRight());
    bgGrad.setColorAt(0.0, QColor(10, 16, 30));
    bgGrad.setColorAt(0.55, QColor(15, 23, 42));
    bgGrad.setColorAt(1.0, QColor(17, 29, 52));
    p.fillRect(stageRect, bgGrad);

    // Subtle engineering grid pattern on dark stage when no remote video
    const bool hasVideoFrame = !remoteFrame_.isNull();
    if (hasVideoFrame) {
        const QSizeF imgSize = remoteFrame_.size();
        QSizeF scaled = imgSize;
        scaled.scale(stageRect.size(), Qt::KeepAspectRatio);
        const QRectF targetRect(stageRect.center().x() - scaled.width() / 2.0,
                                stageRect.center().y() - scaled.height() / 2.0,
                                scaled.width(),
                                scaled.height());
        p.drawImage(targetRect, remoteFrame_);

        // Subtle vignette at top/bottom for HUD legibility
        QLinearGradient topFade(stageRect.topLeft(), QPointF(stageRect.left(), stageRect.top() + 56));
        topFade.setColorAt(0.0, QColor(0, 0, 0, 125));
        topFade.setColorAt(1.0, QColor(0, 0, 0, 0));
        p.fillRect(QRectF(stageRect.left(), stageRect.top(), stageRect.width(), 56), topFade);
    } else {
        drawPlaceholder(p, stageRect);
    }

    // Top-left HUD pill
    drawHudPill(p, stageRect);

    // Top-right Recording pill (if recording)
    if (recording_) {
        drawRecordingPill(p, stageRect);
    }

    // Bottom-left active call overlay pill when video is showing
    if (hasVideoFrame && inCall_) {
        drawCallOverlayBar(p, stageRect);
    }

    // Bottom-right Local PiP overlay or restore chip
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

    // Outer subtle border
    const QColor borderColor = onHold_
                                   ? QColor(245, 158, 11, 180)
                                   : (inCall_ ? QColor(37, 99, 235, 165)
                                              : (darkTheme_ ? QColor(51, 65, 85) : QColor(148, 163, 184)));
    p.setPen(QPen(borderColor, 1.5));
    p.setBrush(Qt::NoBrush);
    p.drawRoundedRect(stageRect, 12.0, 12.0);
}

void VideoStageWidget::drawPlaceholder(QPainter& p, const QRectF& stageRect) {
    // Subtle blueprint dots
    p.setPen(QPen(QColor(51, 65, 85, 70), 1.0));
    const int step = 32;
    for (int x = 24; x < stageRect.width(); x += step) {
        for (int y = 24; y < stageRect.height(); y += step) {
            p.drawPoint(x, y);
        }
    }

    // Radial glow
    const QPointF center = stageRect.center();
    QRadialGradient glow(center, qMin(stageRect.width(), stageRect.height()) * 0.45);
    if (onHold_) {
        glow.setColorAt(0.0, QColor(245, 158, 11, 45));
    } else if (inCall_) {
        glow.setColorAt(0.0, QColor(16, 185, 129, 48));
    } else {
        glow.setColorAt(0.0, QColor(37, 99, 235, 45));
    }
    glow.setColorAt(1.0, QColor(15, 23, 42, 0));
    p.fillRect(stageRect, glow);

    // Centered card
    const qreal cardW = qMin(390.0, stageRect.width() - 48.0);
    const qreal cardH = qMin(250.0, stageRect.height() - 80.0);
    const QRectF cardRect(center.x() - cardW / 2.0, center.y() - cardH / 2.0, cardW, cardH);

    p.setBrush(QColor(22, 32, 51, 215));
    p.setPen(QPen(QColor(51, 65, 85, 190), 1.0));
    p.drawRoundedRect(cardRect, 14.0, 14.0);

    // Status emblem circle
    const QPointF iconCenter(cardRect.center().x(), cardRect.top() + 54.0);
    const qreal outerR = 30.0;
    const QColor accent = onHold_ ? QColor(245, 158, 11)
                                  : (inCall_ ? QColor(16, 185, 129) : QColor(37, 99, 235));

    // Pulsing halo ring during active call
    if (inCall_) {
        const qreal pulse = 0.5 + 0.5 * qSin(animTick_ * 0.25);
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), int(40 + 80 * pulse)), 2.0));
        p.setBrush(Qt::NoBrush);
        p.drawEllipse(iconCenter, outerR + 5.0 + 4.0 * pulse, outerR + 5.0 + 4.0 * pulse);
    }

    p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 42));
    p.setPen(QPen(accent, 2.0));
    p.drawEllipse(iconCenter, outerR, outerR);

    // Vector camera / audio icon inside circle
    p.setPen(QPen(QColor(248, 250, 252), 2.2, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
    p.setBrush(Qt::NoBrush);
    if (videoActive_ || !inCall_) {
        // Sleek video camera silhouette
        const QRectF body(iconCenter.x() - 13, iconCenter.y() - 8, 18, 16);
        p.drawRoundedRect(body, 3.0, 3.0);
        QPolygonF lens;
        lens << QPointF(iconCenter.x() + 6, iconCenter.y() - 3)
             << QPointF(iconCenter.x() + 14, iconCenter.y() - 7)
             << QPointF(iconCenter.x() + 14, iconCenter.y() + 7)
             << QPointF(iconCenter.x() + 6, iconCenter.y() + 3);
        p.drawPolygon(lens);
    } else {
        // Sound wave / microphone emblem for voice call
        p.drawRoundedRect(QRectF(iconCenter.x() - 5, iconCenter.y() - 12, 10, 16), 5.0, 5.0);
        p.drawArc(QRectF(iconCenter.x() - 10, iconCenter.y() - 6, 20, 16), 200 * 16, 140 * 16);
        p.drawLine(QPointF(iconCenter.x(), iconCenter.y() + 10),
                   QPointF(iconCenter.x(), iconCenter.y() + 15));
        p.drawLine(QPointF(iconCenter.x() - 6, iconCenter.y() + 15),
                   QPointF(iconCenter.x() + 6, iconCenter.y() + 15));
    }

    // Status text
    QFont titleFont = font();
    titleFont.setPointSize(14);
    titleFont.setBold(true);
    p.setFont(titleFont);
    p.setPen(QColor(248, 250, 252));
    p.drawText(QRectF(cardRect.left() + 16, cardRect.top() + 94, cardRect.width() - 32, 26),
               Qt::AlignCenter,
               statusText_);

    // Peer URI or local hint pill
    QFont monoFont(QStringLiteral("Menlo"));
    monoFont.setStyleHint(QFont::Monospace);
    monoFont.setPointSize(11);
    p.setFont(monoFont);
    const QString uriDisplay = !peerUri_.isEmpty()
                                   ? peerUri_
                                   : (!localEndpointHint_.isEmpty()
                                          ? QStringLiteral("本机终端 ") + localEndpointHint_
                                          : QStringLiteral("BUPT-SipPhone · PJSIP 2.18"));
    p.setPen(QColor(147, 197, 253));
    p.drawText(QRectF(cardRect.left() + 16, cardRect.top() + 124, cardRect.width() - 32, 22),
               Qt::AlignCenter,
               p.fontMetrics().elidedText(uriDisplay, Qt::ElideMiddle, int(cardRect.width() - 36)));

    // Live Call Duration Timer
    QFont timerFont(QStringLiteral("Menlo"));
    timerFont.setStyleHint(QFont::Monospace);
    timerFont.setPointSize(17);
    timerFont.setBold(true);
    p.setFont(timerFont);
    p.setPen(inCall_ ? (onHold_ ? QColor(251, 191, 36) : QColor(52, 211, 153))
                     : QColor(100, 116, 139));
    p.drawText(QRectF(cardRect.left() + 16, cardRect.top() + 152, cardRect.width() - 32, 28),
               Qt::AlignCenter,
               formattedDuration());

    // Audio Waveform Badge
    const QRectF waveBadge(cardRect.center().x() - 108, cardRect.bottom() - 52, 216, 34);
    p.setBrush(QColor(15, 23, 42, 210));
    p.setPen(QPen(QColor(51, 65, 85, 180), 1.0));
    p.drawRoundedRect(waveBadge, 17.0, 17.0);
    drawAudioWaveform(p, waveBadge.adjusted(14, 7, -14, -7));
}

void VideoStageWidget::drawAudioWaveform(QPainter& p, const QRectF& area) {
    constexpr int kBars = 18;
    const qreal gap = 3.0;
    const qreal barW = (area.width() - gap * (kBars - 1)) / kBars;
    const qreal midY = area.center().y();
    const float energy = std::max(smoothTx_, smoothRx_);

    for (int i = 0; i < kBars; ++i) {
        const qreal norm = qAbs(i - (kBars - 1) / 2.0) / ((kBars - 1) / 2.0);
        const qreal envelope = 1.0 - 0.55 * norm;
        qreal h = 3.0;
        if (inCall_ && !onHold_) {
            const qreal wave = 0.5 + 0.5 * qSin(animTick_ * 0.42 + i * 0.65);
            const qreal amp = std::max(0.22f, energy * 1.25f);
            h = 3.0 + (area.height() - 3.0) * envelope * amp * (0.35 + 0.65 * wave);
        } else if (inCall_ && onHold_) {
            h = 4.0;
        } else {
            const qreal idleWave = 0.5 + 0.5 * qSin(animTick_ * 0.14 + i * 0.5);
            h = 3.0 + 4.0 * envelope * idleWave;
        }
        const QRectF barRect(area.left() + i * (barW + gap), midY - h / 2.0, barW, h);
        QColor c = inCall_ ? (onHold_ ? QColor(245, 158, 11)
                                      : (i % 2 == 0 ? QColor(14, 165, 233) : QColor(16, 185, 129)))
                           : QColor(71, 85, 105);
        p.setPen(Qt::NoPen);
        p.setBrush(c);
        p.drawRoundedRect(barRect, barW / 2.0, barW / 2.0);
    }
}

void VideoStageWidget::drawHudPill(QPainter& p, const QRectF& stageRect) {
    QFont monoFont(QStringLiteral("Menlo"));
    monoFont.setStyleHint(QFont::Monospace);
    monoFont.setPointSize(10);
    monoFont.setBold(true);
    p.setFont(monoFont);

    const QFontMetrics fm(monoFont);
    const QString text = hudText_.isEmpty() ? QStringLiteral("PJSIP 2.18 · Ready") : hudText_;
    const int textW = fm.horizontalAdvance(text);
    const qreal rightMargin = recording_ ? 120.0 : 28.0;
    const qreal pillW = qMin(stageRect.width() - rightMargin, qreal(textW + 34));
    const QRectF pillRect(stageRect.left() + 14.0, stageRect.top() + 14.0, pillW, 28.0);

    p.setBrush(QColor(15, 23, 42, 200));
    p.setPen(QPen(QColor(56, 189, 248, 130), 1.0));
    p.drawRoundedRect(pillRect, 14.0, 14.0);

    // Live indicator dot
    const QColor dotColor = inCall_ ? (onHold_ ? QColor(245, 158, 11) : QColor(16, 185, 129))
                                    : QColor(56, 189, 248);
    p.setPen(Qt::NoPen);
    p.setBrush(dotColor);
    p.drawEllipse(QPointF(pillRect.left() + 13.0, pillRect.center().y()), 4.0, 4.0);

    p.setPen(QColor(226, 232, 240));
    const QRectF textRect = pillRect.adjusted(24.0, 0.0, -10.0, 0.0);
    p.drawText(textRect,
               Qt::AlignVCenter | Qt::AlignLeft,
               fm.elidedText(text, Qt::ElideRight, int(textRect.width())));
}

void VideoStageWidget::drawRecordingPill(QPainter& p, const QRectF& stageRect) {
    const QRectF recRect(stageRect.right() - 102.0, stageRect.top() + 14.0, 88.0, 28.0);
    p.setBrush(QColor(127, 29, 29, 215));
    p.setPen(QPen(QColor(248, 113, 113, 200), 1.0));
    p.drawRoundedRect(recRect, 14.0, 14.0);

    const bool blinkOn = ((animTick_ / 5) % 2) == 0;
    p.setPen(Qt::NoPen);
    p.setBrush(blinkOn ? QColor(239, 68, 68) : QColor(248, 113, 113, 110));
    p.drawEllipse(QPointF(recRect.left() + 15.0, recRect.center().y()), 4.5, 4.5);

    QFont f(QStringLiteral("Menlo"));
    f.setPointSize(11);
    f.setBold(true);
    p.setFont(f);
    p.setPen(QColor(254, 226, 226));
    p.drawText(recRect.adjusted(24.0, 0.0, -8.0, 0.0), Qt::AlignVCenter | Qt::AlignLeft, QStringLiteral("REC WAV"));
}

void VideoStageWidget::drawCallOverlayBar(QPainter& p, const QRectF& stageRect) {
    QFont monoFont(QStringLiteral("Menlo"));
    monoFont.setStyleHint(QFont::Monospace);
    monoFont.setPointSize(10);
    monoFont.setBold(true);
    p.setFont(monoFont);

    const QString label = QStringLiteral("%1  ·  %2%3")
                              .arg(peerUri_.isEmpty() ? QStringLiteral("通话中") : peerUri_,
                                   formattedDuration(),
                                   onHold_ ? QStringLiteral(" [HOLD]") : QString());
    const QFontMetrics fm(monoFont);
    const qreal maxW = qMax(180.0, stageRect.width() - 260.0);
    const qreal pillW = qMin(maxW, qreal(fm.horizontalAdvance(label) + 28));
    const QRectF barRect(stageRect.left() + 14.0, stageRect.bottom() - 42.0, pillW, 28.0);

    p.setBrush(QColor(15, 23, 42, 205));
    p.setPen(QPen(onHold_ ? QColor(245, 158, 11, 180) : QColor(51, 65, 85, 200), 1.0));
    p.drawRoundedRect(barRect, 14.0, 14.0);

    p.setPen(QColor(248, 250, 252));
    p.drawText(barRect.adjusted(12.0, 0.0, -12.0, 0.0),
               Qt::AlignVCenter | Qt::AlignLeft,
               fm.elidedText(label, Qt::ElideMiddle, int(barRect.width() - 24)));
}

void VideoStageWidget::drawPipOverlay(QPainter& p, const QRectF& stageRect) {
    const qreal pipW = std::clamp(stageRect.width() * 0.28, 156.0, 224.0);
    const qreal pipH = pipW * 0.66;
    const QRectF pipRect(stageRect.right() - pipW - 14.0,
                         stageRect.bottom() - pipH - 14.0,
                         pipW,
                         pipH);

    // Subtle drop shadow
    p.setPen(Qt::NoPen);
    p.setBrush(QColor(0, 0, 0, 110));
    p.drawRoundedRect(pipRect.translated(2.0, 3.0), 10.0, 10.0);

    QPainterPath pipClip;
    pipClip.addRoundedRect(pipRect, 9.0, 9.0);
    p.save();
    p.setClipPath(pipClip);

    p.fillRect(pipRect, QColor(12, 18, 32));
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
        p.drawText(pipRect.adjusted(8, 8, -8, -24), Qt::AlignCenter, QStringLiteral("等待本地视频帧..."));
    }

    // Bottom caption strip
    const QRectF captionRect(pipRect.left(), pipRect.bottom() - 24.0, pipRect.width(), 24.0);
    p.fillRect(captionRect, QColor(15, 23, 42, 200));
    QFont capFont = font();
    capFont.setPointSize(10);
    capFont.setBold(true);
    p.setFont(capFont);
    p.setPen(QColor(226, 232, 240));
    p.drawText(captionRect.adjusted(8.0, 0.0, -8.0, 0.0),
               Qt::AlignVCenter | Qt::AlignLeft,
               p.fontMetrics().elidedText(localSourceLabel_, Qt::ElideRight, int(captionRect.width() - 16)));

    // Compact hide button top-right inside PiP
    const QRectF hideBtn(pipRect.right() - 26.0, pipRect.top() + 5.0, 20.0, 20.0);
    pipToggleRect_ = hideBtn.toRect();
    p.setBrush(QColor(15, 23, 42, 190));
    p.setPen(QPen(QColor(148, 163, 184, 150), 1.0));
    p.drawRoundedRect(hideBtn, 6.0, 6.0);
    p.setPen(QPen(QColor(248, 250, 252), 1.6));
    p.drawLine(QPointF(hideBtn.left() + 6, hideBtn.center().y()),
               QPointF(hideBtn.right() - 6, hideBtn.center().y()));

    p.restore();

    // Crisp PiP border
    p.setPen(QPen(QColor(56, 189, 248, 195), 1.6));
    p.setBrush(Qt::NoBrush);
    p.drawRoundedRect(pipRect, 9.0, 9.0);
}

void VideoStageWidget::drawPipToggleChip(QPainter& p, const QRectF& stageRect) {
    const QRectF chipRect(stageRect.right() - 118.0, stageRect.bottom() - 40.0, 104.0, 26.0);
    pipToggleRect_ = chipRect.toRect();
    p.setBrush(QColor(15, 23, 42, 205));
    p.setPen(QPen(QColor(56, 189, 248, 165), 1.0));
    p.drawRoundedRect(chipRect, 13.0, 13.0);

    QFont f = font();
    f.setPointSize(11);
    f.setBold(true);
    p.setFont(f);
    p.setPen(QColor(186, 230, 253));
    p.drawText(chipRect, Qt::AlignCenter, QStringLiteral("显示本地预览"));
}

}  // namespace bupt
