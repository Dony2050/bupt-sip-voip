#pragma once

#include "SipTypes.h"

#include <memory>

namespace bupt {

// Only the listening SIP socket and, for outbound TCP, the specified peer.
// Neither the GUI nor the test controls accept a device or a filter expression.
struct SipEndpoint {
    QString ip;
    int port = 0;
    bool tcp = false;
    QString server;
    int serverPort = 0;
    QString user;
    bool direct = false;

    bool ready() const;
    bool loopback() const;
    QString interfaceName() const;
    QString filter() const;
};

class SipCapture {
public:
    SipCapture();
    ~SipCapture();

    void start(const SipEndpoint& endpoint);
    void poll();
    void beforeDial(const QString& uri);
    void stop();
    void appendSignal(SipPacketRecord row);
    bool save(const QString& path) const;

    bool active() const { return active_; }
    bool onWire() const { return network_; }
    int frameCount() const { return frames_; }
    QString notice() const { return notice_; }
    const QList<SipPacketRecord>& packets() const { return packets_; }
    static SipPacketRecord decodeUdp(const QByteArray& frame, int link, const SipEndpoint& local);

private:
    struct Device;
    std::unique_ptr<Device> device_;
    void consumeUdp(const QByteArray& bytes, qint64 us);
    void finish(const QString& reason);
    void frame(const QByteArray& bytes, qint64 microseconds, const QString& comment = {});

    SipEndpoint endpoint_;
    QList<SipPacketRecord> packets_;
    QByteArray data_;
    QString notice_;
    int frames_ = 0;
    bool network_ = false;
    bool active_ = false;
    qint64 started_ = 0;
};
}  // namespace bupt
