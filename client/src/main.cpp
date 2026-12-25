#include "core/CallStorage.h"
#include "core/SipEngine.h"
#include "core/SipTypes.h"
#include "ui/MainWindow.h"

#include <QApplication>
#include <QCommandLineOption>
#include <QCommandLineParser>
#include <QCoreApplication>
#include <QTextStream>
#include <cstring>
#include <memory>

namespace {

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
                      QStringLiteral("TURN password (default bupt2026)."),
                      QStringLiteral("pass")});
    parser.addOption({QStringLiteral("p2p"),
                      QStringLiteral("Enable serverless P2P direct SIP calling mode.")});
    parser.addOption({QStringLiteral("colorbar"),
                      QStringLiteral("Use virtual Studio Cam / Colorbar generator as video capture source.")});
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
    if (parser.isSet(QStringLiteral("p2p"))) {
        const QString user = parser.isSet(QStringLiteral("user")) ? parser.value(QStringLiteral("user"))
                                                                  : cfg.username;
        const int localPort = parser.isSet(QStringLiteral("port"))
                                  ? parser.value(QStringLiteral("port")).toInt()
                                  : (cfg.localUdpPort > 0 ? cfg.localUdpPort : 5062);
        cfg = bupt::AccountConfig::p2pDirectPreset(user, localPort);
    }

    if (parser.isSet(QStringLiteral("profile"))) {
        cfg.profileName = parser.value(QStringLiteral("profile"));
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
        cfg.turnServer = parser.value(QStringLiteral("turn"));
        cfg.enableTurn = !cfg.turnServer.isEmpty();
        if (cfg.enableTurn) {
            cfg.enableIce = true;
        }
    }
    if (parser.isSet(QStringLiteral("turn-user"))) {
        cfg.turnUser = parser.value(QStringLiteral("turn-user"));
    }
    if (parser.isSet(QStringLiteral("turn-pass"))) {
        cfg.turnPass = parser.value(QStringLiteral("turn-pass"));
    }
    if (parser.isSet(QStringLiteral("colorbar"))) {
        cfg.useColorbarSource = true;
        cfg.videoSourceMode = QStringLiteral("studio");
    }
    if (parser.isSet(QStringLiteral("studio-cam"))) {
        cfg.useColorbarSource = true;
        cfg.videoSourceMode = QStringLiteral("studio");
    }
    if (parser.isSet(QStringLiteral("video-source"))) {
        const QString mode = parser.value(QStringLiteral("video-source")).trimmed().toLower();
        cfg.videoSourceMode = mode;
        cfg.useColorbarSource = (mode != QStringLiteral("camera"));
    }
    if (parser.isSet(QStringLiteral("null-audio"))) {
        cfg.useNullAudio = true;
    }
}

int runSelfTest(int argc, char* argv[]) {
    QCoreApplication app(argc, argv);
    QCoreApplication::setApplicationName(QStringLiteral("BUPT-SipPhone"));
    QCoreApplication::setApplicationVersion(QStringLiteral("2.0.0"));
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
    out << "Bound UDP Port: " << engine.boundUdpPort() << "\n";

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

    engine.shutdown();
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
    QApplication::setApplicationVersion(QStringLiteral("2.0.0"));
    QApplication::setOrganizationName(QStringLiteral("BUPT"));
    bupt::registerSipMetaTypes();

    QCommandLineParser parser;
    setupParser(parser);
    parser.process(app);

    const QString profile = parser.value(QStringLiteral("profile"));
    const QString dataDir = parser.value(QStringLiteral("data-dir"));

    auto storage = std::make_unique<bupt::CallStorage>(profile, dataDir);
    storage->load();

    bupt::AccountConfig cfg = storage->accountConfig();
    applyCliOverrides(parser, cfg);
    storage->setAccountConfig(cfg);
    storage->save();

    const bool autoAnswer = parser.isSet(QStringLiteral("auto-answer"));
    const int controlPort = parser.isSet(QStringLiteral("control-port"))
                                ? parser.value(QStringLiteral("control-port")).toInt()
                                : 0;

    bupt::MainWindow window(cfg, std::move(storage), autoAnswer, controlPort);
    window.show();

    return app.exec();
}
