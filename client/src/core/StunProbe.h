#pragma once

#include "SipTypes.h"

#include <QHostAddress>
#include <QObject>
#include <QUdpSocket>

namespace bupt {

// One short-lived UDP socket per observation. This never changes the SIP
// transport, the ICE checklist or the active account.
class StunProbe final : public QObject {
    Q_OBJECT
public:
    explicit StunProbe(QObject* parent);
    void start(const QString& server);

signals:
    void finished(const bupt::NatProbeResult& result);

private:
    void receive();
    void finish(const QString& detail, const QString& mapped = {});

    QUdpSocket socket_;
    QHostAddress address_;
    quint16 port_ = 0;
    QByteArray request_;
    QString server_;
    bool done_ = false;
};

}  // namespace bupt
