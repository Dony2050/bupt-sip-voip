#pragma once

#include <QImage>
#include <QRect>
#include <QString>
#include <QTimer>
#include <QElapsedTimer>
#include <QWidget>

namespace bupt {

class VideoStageWidget : public QWidget {
    Q_OBJECT
public:
    explicit VideoStageWidget(QWidget* parent = nullptr);

    void setRemoteFrame(const QImage& frame);
    void clearRemoteFrame();

    void setLocalFrame(const QImage& frame);
    void clearLocalFrame();

    void setPipVisible(bool visible);
    bool isPipVisible() const { return pipVisible_; }

    void setPreviewActive(bool active);
    void setLocalSourceLabel(const QString& label);
    void setHudInfo(const QString& hudText);

    void setCallState(const QString& statusText,
                      const QString& peerUri,
                      bool inCall,
                      bool videoActive,
                      bool onHold);
    void setLocalEndpointHint(const QString& localUri);

    void startCallTimer();
    void stopCallTimer();
    void resetCallTimer();
    int callDurationSeconds() const { return durationClock_.isValid() ? int(durationClock_.elapsed() / 1000) : durationSec_; }

    void setAudioLevels(float txLevel, float rxLevel);
    void setRecording(bool recording);
    void setDarkTheme(bool dark);

signals:
    void pipToggled(bool visible);

protected:
    void paintEvent(QPaintEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;
    QSize sizeHint() const override { return QSize(860, 520); }
    QSize minimumSizeHint() const override { return QSize(480, 320); }

private:
    QString formattedDuration() const;
    QString formattedRecDuration() const;
    void drawPlaceholder(QPainter& p, const QRectF& stageRect);
    void drawAudioWaveform(QPainter& p, const QRectF& area);
    void drawHudPill(QPainter& p, const QRectF& stageRect);
    void drawRecordingPill(QPainter& p, const QRectF& stageRect);
    void drawCallOverlayBar(QPainter& p, const QRectF& stageRect);
    void drawPipOverlay(QPainter& p, const QRectF& stageRect);
    void drawPipToggleChip(QPainter& p, const QRectF& stageRect);

    QImage remoteFrame_;
    QImage localFrame_;

    bool pipVisible_ = true;
    bool previewActive_ = false;
    bool inCall_ = false;
    bool videoActive_ = false;
    bool onHold_ = false;
    bool recording_ = false;
    bool darkTheme_ = false;

    QString statusText_ = QStringLiteral("通话连接中...");
    QString peerUri_;
    QString localEndpointHint_;
    QString localSourceLabel_ = QStringLiteral("本地预览 · Studio Cam");
    QString hudText_ = QStringLiteral("H.264 / VP8 · 就绪");

    QTimer* durationTimer_ = nullptr;
    QTimer* animTimer_ = nullptr;
    QElapsedTimer durationClock_;
    QElapsedTimer recordingClock_;
    int durationSec_ = 0;
    int recSec_ = 0;
    int animTick_ = 0;

    float txLevel_ = 0.0f;
    float rxLevel_ = 0.0f;
    float smoothTx_ = 0.0f;
    float smoothRx_ = 0.0f;

    QRect pipToggleRect_;
};

}  // namespace bupt
