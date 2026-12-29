#pragma once

#include <QLocalServer>
#include <QLocalSocket>
#include <QPointer>
#include <QProcess>
#include <QTimer>

namespace bupt {

// Only processes created by this window belong to its local demonstration.
class LocalDualSession final : public QObject {
    Q_OBJECT
public:
    explicit LocalDualSession(QObject* parent);
    ~LocalDualSession() override;

    void startServer();
    void openPeer(const QString& directory, const QString& profile, int port, int testControlPort);
    void stop();
    bool starting() const { return timeout_.isActive(); }
    int port() const { return port_; }
    qint64 peerPid() const { return peer_.processId(); }

signals:
    void ready(int port);
    void failed(const QString& message);

private:
    void stopPeer();
    QProcess server_;
    QProcess peer_;
    QLocalServer owner_;
    QPointer<QLocalSocket> channel_;
    QTimer timeout_;
    int port_ = 0;
    bool stopping_ = false;
    bool draining_ = false;
};

} // namespace bupt
