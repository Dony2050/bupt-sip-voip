#include "core/CallStorage.h"
#include "core/SipEngine.h"
#include "core/SipTypes.h"
#include "core/StudioTestCam.h"
#include "ui/MainWindow.h"

#include <QApplication>
#include <QCommandLineOption>
#include <QCommandLineParser>
#include <QCoreApplication>
#include <QTextStream>
#include <QDir>
#include <QFileInfo>
#include <QLockFile>
#include <QLocalSocket>
#include <QMessageBox>
#include <QTimer>
#include <csignal>
#include <cstring>
#include <memory>

namespace {

#ifdef Q_OS_UNIX
volatile std::sig_atomic_t stopRequested = 0;
void requestStop(int) { stopRequested = 1; }
#endif

bool hasSelfTestFlag(int argc, char* argv[]) {
    for (int i = 1; i < argc; ++i) {
        if (argv[i] && std::strcmp(argv[i], "--self-test") == 0) {
            return true;
        }
    }
    return false;
}

void setupParser(QCommandLineParser& parser) {
    parser.setApplicationDescription(
        QStringLiteral("BUPT-SipPhone · 北邮基于 PJSIP 2.18 的音视频 SIP 通信终端"));
    parser.addHelpOption();
    parser.addVersionOption();

    parser.addOption({QStringLiteral("local-demo"), QStringLiteral("Use a fresh local demo account preset (3001/3002/3003), keeping profile history.")});
    QCommandLineOption ownerOption(QStringLiteral("local-owner"), QStringLiteral("Parent window channel"), QStringLiteral("name"));
    ownerOption.setFlags(QCommandLineOption::HiddenFromHelp);
    parser.addOption(ownerOption);
    parser.addOption({QStringLiteral("profile"),
                      QStringLiteral("Profile name for isolated config/contacts/history."),
                      QStringLiteral("name"), QStringLiteral("default")});
    parser.addOption({QStringLiteral("data-dir"),
                      QStringLiteral("Optional custom storage directory."),
                      QStringLiteral("dir")});
    parser.addOption({QStringLiteral("user"),
                      QStringLiteral("SIP username / extension."),
                      QStringLiteral("username")});
    parser.addOption({QStringLiteral("password"),
                      QStringLiteral("SIP Digest password."),
                      QStringLiteral("password")});
    parser.addOption({QStringLiteral("server"),
                      QStringLiteral("SIP Registrar/Proxy hostname or IP."),
                      QStringLiteral("host")});
    parser.addOption({QStringLiteral("server-port"),
                      QStringLiteral("SIP Registrar/Proxy port (default 5060)."),
                      QStringLiteral("port")});
    parser.addOption({QStringLiteral("port"),
                      QStringLiteral("Local SIP UDP/TCP bind port (0 = auto)."),
                      QStringLiteral("localPort")});
    parser.addOption({QStringLiteral("local-ip"), QStringLiteral("IPv4 address to bind and announce (auto if omitted)."), QStringLiteral("ipv4")});
    parser.addOption({QStringLiteral("tcp"), QStringLiteral("Use SIP over TCP. With --force-relay, also use TCP to the TURN server.")});
    parser.addOption({QStringLiteral("force-relay"), QStringLiteral("Use TURN relay candidates only for ICE testing.")});
    parser.addOption({QStringLiteral("audio-codec"), QStringLiteral("Audio preference: auto | opus | pcmu | pcma."), QStringLiteral("codec")});
    parser.addOption({QStringLiteral("video-codec"), QStringLiteral("Video preference: h264 | vp8."), QStringLiteral("codec")});
    parser.addOption({QStringLiteral("audio-file"), QStringLiteral("Loop a mono PCM16 WAV as the microphone with --null-audio."), QStringLiteral("path")});
    parser.addOption({QStringLiteral("no-video"), QStringLiteral("Disable preview and video calls.")});
    parser.addOption({QStringLiteral("stun"),
                      QStringLiteral("STUN server host:port (e.g. 127.0.0.1:3478)."),
                      QStringLiteral("host:port")});
    parser.addOption({QStringLiteral("turn"),
                      QStringLiteral("TURN server host:port (enables TURN relay)."),
                      QStringLiteral("host:port")});
    parser.addOption({QStringLiteral("turn-user"),
                      QStringLiteral("TURN username (default bupt)."),
                      QStringLiteral("user")});
    parser.addOption({QStringLiteral("turn-pass"),
                      QStringLiteral("TURN password (set again when changing the server)."),
                      QStringLiteral("pass")});
    parser.addOption({QStringLiteral("p2p"),
                      QStringLiteral("Enable serverless P2P direct SIP calling mode.")});
    parser.addOption({QStringLiteral("colorbar"),
                      QStringLiteral("Use the standard color bar generator as video capture source.")});
    parser.addOption({QStringLiteral("studio-cam"),
                      QStringLiteral("Explicitly select BUPT Studio Cam as video capture source.")});
    parser.addOption({QStringLiteral("video-source"),
                      QStringLiteral("Video source mode: auto | studio | camera | colorbar."),
                      QStringLiteral("mode")});
    parser.addOption({QStringLiteral("null-audio"),
                      QStringLiteral("Use PJSIP null sound device (headless / multi-instance safe).")});
    parser.addOption({QStringLiteral("auto-answer"),
                      QStringLiteral("Automatically answer incoming calls.")});
    parser.addOption({QStringLiteral("control-port"),
                      QStringLiteral("Start loopback JSON-line automation TCP server on <port>."),
                      QStringLiteral("port")});
    parser.addOption({QStringLiteral("self-test"),
                      QStringLiteral("Initialize PJSIP engine, list codecs & video devices, and exit cleanly.")});
}

void applyCliOverrides(const QCommandLineParser& parser, bupt::AccountConfig& cfg) {
    if (parser.isSet(QStringLiteral("local-demo"))) {
        const QString user = parser.isSet(QStringLiteral("user")) ? parser.value(QStringLiteral("user")) : QStringLiteral("3001");
        cfg = bupt::AccountConfig::localServerPreset(user, bupt::AccountConfig::demoPassword(user));
    }
    if (parser.isSet(QStringLiteral("p2p"))) {
        const QString user = parser.isSet(QStringLiteral("user")) ? parser.value(QStringLiteral("user"))
                                                                  : cfg.username;
        const int localPort = parser.isSet(QStringLiteral("port"))
                                  ? parser.value(QStringLiteral("port")).toInt()
                                  : (cfg.p2pMode && cfg.username == user ? cfg.localUdpPort
                                                                         : bupt::AccountConfig::defaultP2pPort(user));
        cfg = bupt::AccountConfig::p2pDirectPreset(user, localPort);
    }

    if (parser.isSet(QStringLiteral("server")) && !parser.isSet(QStringLiteral("p2p"))) {
        const auto server = parser.value(QStringLiteral("server")).trimmed();
        if (cfg.p2pMode || cfg.registrarHost.compare(server, Qt::CaseInsensitive) != 0) {
            cfg.password.clear();
            cfg.rememberPasswords = false;
            cfg.stunServer.clear();
            cfg.enableIce = cfg.enableTurn = cfg.forceRelay = false;
            cfg.localAddress.clear();
        }
        cfg.p2pMode = false;
    }
    if (parser.isSet(QStringLiteral("local-ip"))) cfg.localAddress = parser.value(QStringLiteral("local-ip")).trimmed();
    if (parser.isSet(QStringLiteral("audio-codec"))) cfg.audioCodec = parser.value(QStringLiteral("audio-codec")).trimmed().toLower();
    if (parser.isSet(QStringLiteral("video-codec"))) cfg.videoCodec = parser.value(QStringLiteral("video-codec")).trimmed().toLower();
    if (parser.isSet(QStringLiteral("audio-file"))) cfg.audioFile = QFileInfo(parser.value(QStringLiteral("audio-file"))).absoluteFilePath();
    if (parser.isSet(QStringLiteral("tcp"))) cfg.useTcp = true;
    if (parser.isSet(QStringLiteral("force-relay"))) cfg.forceRelay = true;
    if (parser.isSet(QStringLiteral("no-video"))) cfg.enableVideo = false;
    if (parser.isSet(QStringLiteral("profile"))) {
        cfg.profileName = parser.value(QStringLiteral("profile"));
    }
    if ((parser.isSet(QStringLiteral("server-port")) && parser.value(QStringLiteral("server-port")).toInt() != cfg.registrarPort) ||
        (parser.isSet(QStringLiteral("user")) && cfg.username != parser.value(QStringLiteral("user")))) {
        cfg.password.clear();
        cfg.rememberPasswords = false;
    }
    if (parser.isSet(QStringLiteral("user"))) {
        cfg.username = parser.value(QStringLiteral("user"));
        cfg.displayName = QStringLiteral("BUPT 分机 %1").arg(cfg.username);
    }
    if (parser.isSet(QStringLiteral("password"))) {
        cfg.password = parser.value(QStringLiteral("password"));
    }
    if (parser.isSet(QStringLiteral("server"))) {
        cfg.registrarHost = parser.value(QStringLiteral("server"));
    }
    if (parser.isSet(QStringLiteral("server-port"))) {
        cfg.registrarPort = parser.value(QStringLiteral("server-port")).toInt();
    }
    if (parser.isSet(QStringLiteral("port"))) {
        cfg.localUdpPort = parser.value(QStringLiteral("port")).toInt();
    }
    if (parser.isSet(QStringLiteral("stun"))) {
        cfg.stunServer = parser.value(QStringLiteral("stun"));
        cfg.enableIce = !cfg.stunServer.isEmpty();
    }
    if (parser.isSet(QStringLiteral("turn"))) {
        if (cfg.turnServer != parser.value(QStringLiteral("turn"))) {
            cfg.turnPass.clear();
            cfg.rememberPasswords = false;
        }
        cfg.turnServer = parser.value(QStringLiteral("turn"));
        cfg.enableTurn = !cfg.turnServer.isEmpty();
        if (cfg.enableTurn) {
            cfg.enableIce = true;
        }
    }
    if (parser.isSet(QStringLiteral("turn-user"))) {
        if (cfg.turnUser != parser.value(QStringLiteral("turn-user"))) {
            cfg.turnPass.clear();
            cfg.rememberPasswords = false;
        }
        cfg.turnUser = parser.value(QStringLiteral("turn-user"));
    }
    if (parser.isSet(QStringLiteral("turn-pass"))) {
        cfg.turnPass = parser.value(QStringLiteral("turn-pass"));
    }
    if (parser.isSet(QStringLiteral("colorbar"))) {
        cfg.useColorbarSource = true;
        cfg.videoSourceMode = QStringLiteral("colorbar");
    }
    if (parser.isSet(QStringLiteral("studio-cam"))) {
        cfg.useColorbarSource = true;
        cfg.videoSourceMode = QStringLiteral("studio");
    }
    if (parser.isSet(QStringLiteral("video-source"))) {
        const QString mode = parser.value(QStringLiteral("video-source")).trimmed().toLower();
        cfg.videoSourceMode = mode;
        cfg.useColorbarSource = mode == QStringLiteral("studio") || mode == QStringLiteral("colorbar");
    }
    if (parser.isSet(QStringLiteral("null-audio"))) {
        cfg.useNullAudio = true;
    }
}

int runSelfTest(int argc, char* argv[]) {
    QCoreApplication app(argc, argv);
    QCoreApplication::setApplicationName(QStringLiteral("BUPT-SipPhone"));
    QCoreApplication::setApplicationVersion(QStringLiteral(BUPT_VERSION));
    bupt::registerSipMetaTypes();

    QCommandLineParser parser;
    setupParser(parser);
    parser.process(app);

    bupt::AccountConfig cfg = bupt::AccountConfig::p2pDirectPreset(QStringLiteral("selftest"), 0);
    cfg.useNullAudio = true;
    cfg.useColorbarSource = true;
    cfg.videoSourceMode = QStringLiteral("studio");
    cfg.enableVideo = true;
    applyCliOverrides(parser, cfg);

    QTextStream out(stdout);
    out << "=== BUPT-SipPhone Self-Test ===\n";

    bupt::SipEngine engine;
    const bool ok = engine.initialize(cfg);
    out << "Engine initialized: " << (ok ? "PASS" : "FAIL") << "\n";
    if (!ok) {
        out.flush();
        return 1;
    }

    out << "Local SIP URI: " << engine.localSipUri() << "\n";
    out << "Bound SIP Port: " << engine.boundSipPort() << "\n";

    const QStringList audioDevs = engine.listAudioDevices();
    out << "Audio Devices (" << audioDevs.size() << "):\n";
    for (const auto& d : audioDevs) {
        out << "  - " << d << "\n";
    }

    const QStringList videoDevs = engine.listVideoDevices();
    out << "Video Devices (" << videoDevs.size() << "):\n";
    for (const auto& d : videoDevs) {
        out << "  - " << d << "\n";
    }

    const QStringList codecs = engine.listCodecs();
    out << "Codecs (" << codecs.size() << "):\n";
    for (const auto& c : codecs) {
        out << "  - " << c << "\n";
    }

    const int studioFrames = bupt::verifyStudioTestClip();
    out << "Studio Cam JPEG frames decoded: " << studioFrames << "\n";
    engine.shutdown();
    if (studioFrames == 0) {
        out << "FAIL: cannot decode the Studio Cam loop. Check the JPEG plugin and resources.\n";
        return 3;
    }
    out << "Self-Test completed cleanly.\n";
    out.flush();
    return 0;
}

}  // namespace

int main(int argc, char* argv[]) {
    if (hasSelfTestFlag(argc, argv)) {
        return runSelfTest(argc, argv);
    }

    QApplication app(argc, argv);
    QApplication::setApplicationName(QStringLiteral("BUPT-SipPhone"));
    QApplication::setApplicationVersion(QStringLiteral(BUPT_VERSION));
    QApplication::setOrganizationName(QStringLiteral("BUPT"));
    bupt::registerSipMetaTypes();

    QCommandLineParser parser;
    setupParser(parser);
    parser.process(app);

    const QString profile = parser.value(QStringLiteral("profile"));
    const QString dataDir = parser.value(QStringLiteral("data-dir"));

    auto storage = std::make_unique<bupt::CallStorage>(profile, dataDir);
    const auto fail = [&parser](const QString& reason) {
        QTextStream(stderr) << reason << Qt::endl;
        if (!parser.isSet(QStringLiteral("control-port"))) QMessageBox::warning(nullptr, QStringLiteral("BUPT-SipPhone"), reason);
        return 2;
    };
    for (const auto& key : {QStringLiteral("port"), QStringLiteral("server-port"), QStringLiteral("control-port")}) {
        if (!parser.isSet(key)) continue;
        bool ok = false;
        const auto number = parser.value(key).toInt(&ok);
        if (!ok || number < (key == QStringLiteral("port") ? 0 : 1) || number > 65535)
            return fail(QStringLiteral("无效的端口参数 --%1").arg(key));
    }
    if (!QDir().mkpath(storage->dataDirectory())) return fail(QStringLiteral("无法创建配置目录"));
    QLockFile lock(storage->storageFilePath() + QStringLiteral(".lock"));
    if (!lock.tryLock()) return fail(QStringLiteral("配置被占用或无法写入，请为第二个窗口指定不同的 --profile"));
    if (!storage->load() && QFileInfo::exists(storage->storageFilePath())) {
        return fail(QStringLiteral("配置文件无法读取或格式不兼容，已保留原文件。请检查 %1").arg(storage->storageFilePath()));
    }

    bupt::AccountConfig cfg = storage->accountConfig();
    applyCliOverrides(parser, cfg);
    storage->setAccountConfig(cfg);

    const bool autoAnswer = parser.isSet(QStringLiteral("auto-answer"));
    const int controlPort = parser.isSet(QStringLiteral("control-port"))
                                ? parser.value(QStringLiteral("control-port")).toInt()
                                : 0;

    const bool external = parser.isSet("local-demo") || parser.isSet("server") ||
                          parser.isSet("server-port") || parser.isSet("password");
    bupt::MainWindow window(cfg, std::move(storage), autoAnswer, controlPort, external);
    QLocalSocket owner;
    if (parser.isSet("local-owner")) {
        owner.connectToServer(parser.value("local-owner"));
        if (!owner.waitForConnected(3000)) return 3;
        QObject::connect(&owner, &QLocalSocket::disconnected, &window, &QWidget::close);
        QObject::connect(&owner, &QLocalSocket::readyRead, &window, [&] {
            while (owner.canReadLine()) {
                if (owner.readLine().trimmed() != "show") continue;
                if (window.isMinimized()) window.showNormal();
                window.raise();
                window.activateWindow();
            }
        });
    }
    window.show();

#ifdef Q_OS_UNIX
    // Keep async signal handling limited to a flag. QSaveFile, WAV finalization
    // and PJSUA shutdown must run on the GUI thread via the normal close path.
    std::signal(SIGTERM, requestStop);
    std::signal(SIGINT, requestStop);
    QTimer signalTimer;
    QObject::connect(&signalTimer, &QTimer::timeout, &window, [&window] {
        if (stopRequested) window.close();
    });
    signalTimer.start(150);
#endif
    return app.exec();
}
