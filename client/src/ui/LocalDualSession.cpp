#include "LocalDualSession.h"

#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>
#include <QLockFile>
#include <QUuid>
#ifdef Q_OS_WIN
#include <qt_windows.h>
#endif

namespace bupt {

LocalDualSession::LocalDualSession(QObject* parent) : QObject(parent) {
    timeout_.setSingleShot(true);
    connect(&timeout_, &QTimer::timeout, this, [this] {
        stop();
        emit failed(QStringLiteral("本地服务启动超时，请重新选择「本地双端」"));
    });
    server_.setStandardErrorFile(QProcess::nullDevice());
#ifdef Q_OS_WIN
    server_.setCreateProcessArgumentsModifier([](QProcess::CreateProcessArguments* args) {
        args->flags |= CREATE_NO_WINDOW;
    });
#endif
    connect(&server_, &QProcess::readyReadStandardOutput, this, [this] {
        while (server_.canReadLine()) {
            const QByteArray line = server_.readLine().trimmed();
            if (draining_ || !starting() || !line.startsWith("READY ")) continue;
            const auto bound = line.mid(6).toUShort();
            if (!bound) continue;
            timeout_.stop();
            port_ = bound;
            emit ready(port_);
        }
    });
    connect(&server_, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error != QProcess::FailedToStart || stopping_) return;
        timeout_.stop();
        emit failed(QStringLiteral("无法启动本地服务，请检查发行包是否完整解压"));
    });
    connect(&server_, &QProcess::finished, this, [this] {
        if (stopping_) return;
        if (draining_) {
            // This exit was requested by a mode switch. A second selection
            // may already be waiting for the previous helper to release its port.
            draining_ = false;
            if (starting()) {
                QTimer::singleShot(0, this, [this] {
                    if (!starting() || server_.state() != QProcess::NotRunning) return;
                    timeout_.stop();
                    startServer();
                });
            }
            return;
        }
        timeout_.stop();
        port_ = 0;
        stopPeer();
        emit failed(QStringLiteral("本地服务已退出，请重新选择「本地双端」"));
    });

    // A private parent/child connection doubles as a lifetime signal. If the
    // parent disappears, the child receives EOF and closes its own SIP stack.
    owner_.setSocketOptions(QLocalServer::UserAccessOption);
    connect(&owner_, &QLocalServer::newConnection, this, [this] {
        channel_ = owner_.nextPendingConnection();
        owner_.close();
        if (channel_) connect(channel_, &QLocalSocket::disconnected, channel_, &QObject::deleteLater);
    });
    connect(&peer_, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart && !stopping_) {
            owner_.close();
            emit failed(QStringLiteral("无法打开 3002 窗口，请重新选择「本地双端」"));
        }
    });
    connect(&peer_, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
        owner_.close();
        if (!stopping_ && (code != 0 || status != QProcess::NormalExit))
            emit failed(QStringLiteral("3002 窗口异常退出，请重新选择「本地双端」"));
    });
}

LocalDualSession::~LocalDualSession() {
    stop();
}

void LocalDualSession::startServer() {
    if (starting() || port_) return;
    // Keep the request pending while an old process finishes. A cold Windows
    // helper can take over 45 s on an ARM VM. READY still opens 3002 immediately.
#ifdef Q_OS_WIN
    timeout_.start(120000);
#else
    timeout_.start(20000);
#endif
    if (draining_) return;
    QDir bin(QCoreApplication::applicationDirPath());
#ifdef Q_OS_WIN
    const auto program = bin.filePath(QStringLiteral("helpers/BUPT-LocalSIP.exe"));
#else
    const auto program = bin.filePath(QStringLiteral("../Helpers/BUPT-LocalSIP"));
#endif
    if (QFileInfo::exists(program)) {
        server_.start(program);
    } else if (QFileInfo::exists(bin.filePath(QStringLiteral("dev-sip/local_service.py")))) {
        // CMake build tree only. Packaged builds carry their own interpreter.
#ifdef Q_OS_WIN
        const auto python = QStringLiteral("python");
#else
        const auto python = QStringLiteral("python3");
#endif
        server_.start(python, {bin.filePath(QStringLiteral("dev-sip/local_service.py"))});
    } else {
        timeout_.stop();
        emit failed(QStringLiteral("未找到本地服务，请完整解压新版发行包"));
    }
}

void LocalDualSession::openPeer(const QString& directory, const QString& profile, int port, int testControlPort) {
    if (peer_.state() != QProcess::NotRunning) {
        if (channel_) channel_->write("show\n");
        return;
    }
    // The explicit classroom scripts may already own a 3002 profile.
    QLockFile probe(QDir(directory).filePath(profile + QStringLiteral(".json.lock")));
    if (!probe.tryLock()) {
        emit failed(probe.error() == QLockFile::LockFailedError
            ? QStringLiteral("3002 窗口已打开，请切换到该窗口")
            : QStringLiteral("无法写入 3002 的配置目录"));
        return;
    }
    probe.unlock();
    owner_.close();
    const QString name = QStringLiteral("bupt-dual-") + QUuid::createUuid().toString(QUuid::Id128);
    if (!owner_.listen(name)) {
        emit failed(QStringLiteral("无法建立本机窗口连接，请重新选择「本地双端」"));
        return;
    }
    QStringList args = { "--data-dir", directory, "--profile", profile, "--local-owner", name,
                         "--local-demo", "--user", "3002", "--local-ip", "127.0.0.1",
                         "--server-port", QString::number(port), "--password", "bupt3002", "--port", "0", "--studio-cam", "--null-audio" };
    if (testControlPort > 0) args << "--control-port" << QString::number(testControlPort);
    peer_.setStandardOutputFile(QProcess::nullDevice());
    peer_.setStandardErrorFile(QProcess::nullDevice());
    peer_.start(QCoreApplication::applicationFilePath(), args);
}

void LocalDualSession::stopPeer() {
    owner_.close();
    if (channel_) {
        channel_->disconnectFromServer();
        channel_ = nullptr;
    }
    if (peer_.state() != QProcess::NotRunning && !peer_.waitForFinished(2000)) {
        peer_.terminate();
        if (!peer_.waitForFinished(1500)) {
            peer_.kill();
            peer_.waitForFinished(1000);
        }
    }
}

void LocalDualSession::stop() {
    timeout_.stop();
    stopping_ = true;
    stopPeer();
    if (server_.state() != QProcess::NotRunning) {
        server_.closeWriteChannel();
        if (!server_.waitForFinished(2500)) {
            server_.terminate();
            server_.waitForFinished(1000);
        }
    }
    draining_ = server_.state() != QProcess::NotRunning;
    port_ = 0;
    stopping_ = false;
}

} // namespace bupt
