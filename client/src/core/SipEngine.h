#pragma once

#include "SipTypes.h"

#include <QImage>
#include <QObject>
#include <QString>
#include <QStringList>

#include <memory>

namespace bupt {

class SipEngine : public QObject {
    Q_OBJECT

public:
    explicit SipEngine(QObject* parent = nullptr);
    ~SipEngine() override;

    static QString detectLanIpv4(const QString& targetHost = QString());
    static bool isOwnIpv4(const QString& address);

    Q_INVOKABLE bool initialize(const bupt::AccountConfig& cfg);
    Q_INVOKABLE void shutdown();
    Q_INVOKABLE bool applyAccountConfig(const bupt::AccountConfig& cfg);

    Q_INVOKABLE void reregister();
    Q_INVOKABLE void unregister();

    Q_INVOKABLE int makeCall(const QString& dstUri, bool withVideo);
    Q_INVOKABLE bool answerCall(int callId, bool withVideo);
    Q_INVOKABLE void hangupCall(int callId);
    Q_INVOKABLE void hangupAll();

    Q_INVOKABLE bool setCallHold(int callId, bool hold);
    Q_INVOKABLE void setMicMuted(bool muted);
    Q_INVOKABLE void setSpeakerVolume(float gain);  // 0.0 to 2.0
    Q_INVOKABLE void setMicVolume(float gain);      // 0.0 to 2.0

    Q_INVOKABLE bool setVideoSending(int callId, bool enabled);
    Q_INVOKABLE void togglePreview(bool enabled);
    Q_INVOKABLE void setUseColorbarVideo(bool useColorbar);
    Q_INVOKABLE bool setVideoSourceMode(const QString& mode);  // "auto" | "studio" | "camera" | "colorbar"
    AudioRoute audioRoute() const;

    Q_INVOKABLE bool sendDtmf(int callId, const QString& digits);
    Q_INVOKABLE bool sendInstantMessage(const QString& dstUri, const QString& text, quintptr pendingId);

    Q_INVOKABLE bool startCallRecording(int callId, const QString& wavPath);
    Q_INVOKABLE void stopCallRecording();

    Q_INVOKABLE void runNatDetection(const QString& server);

    Q_INVOKABLE QStringList listAudioDevices() const;
    Q_INVOKABLE QStringList listVideoDevices() const;
    Q_INVOKABLE QStringList listCodecs() const;

    Q_INVOKABLE QString localSipUri() const;
    Q_INVOKABLE int currentCallId() const;
    Q_INVOKABLE int boundSipPort() const;
    QString boundSipAddress() const;

    Q_INVOKABLE bool isInitialized() const;
    Q_INVOKABLE bool isRegistered() const;
    bool registrationPending() const;
    int registrationSecondsLeft() const;
    int registrationWaitSeconds() const;
    bool registrationExpired() const;
    bool registrationChallenged() const;
    bool videoUpgradePending() const;
    Q_INVOKABLE bool isMicMuted() const;
    Q_INVOKABLE bool isRecording() const;
    Q_INVOKABLE bool isVideoSending() const;
    Q_INVOKABLE QString videoSourceName() const;
    Q_INVOKABLE bool isPreviewActive() const;
    Q_INVOKABLE bupt::AccountConfig activeConfig() const;

signals:
    void engineReady(bool ok, const QString& message);
    void registrationStateChanged(bool registered, int statusCode, const QString& reason);
    void registrationStarted(bool renew);
    void networkRebindNeeded();
    void incomingCall(int callId, const QString& remoteUri, bool hasVideo);
    void callStateChanged(int callId,
                          const QString& stateText,
                          int sipStatusCode,
                          const QString& remoteUri,
                          bool active,
                          bool disconnected);
    void callMediaStateChanged(int callId, bool audioActive, bool videoActive, bool localHold, bool remoteHold);
    void videoOffered();
    void dtmfReceived(int callId, const QString& digit, const QString& transport);
    void instantMessageReceived(const QString& fromUri, const QString& text, const QString& timestamp);
    void instantMessageStatus(quintptr pendingId, const QString& toUri, bool ok, const QString& reason);
    void sipPacketCaptured(const bupt::SipPacketRecord& record);
    void qosUpdated(const bupt::QosSnapshot& stats);
    void audioLevelUpdated(float txLevel, float rxLevel);
    void natProbeFinished(const bupt::NatProbeResult& result);
    void remoteVideoFrame(const QImage& frame);
    void localVideoFrame(const QImage& frame);
    void logMessage(const QString& level, const QString& message);

private:
    void requestRegistration(bool renew);
    struct Impl;
    std::unique_ptr<Impl> m_impl;
};

}  // namespace bupt
