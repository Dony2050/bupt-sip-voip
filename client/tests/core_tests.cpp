#include "CallStorage.h"
#include "SipTrace.h"

#include <QCoreApplication>
#include <QDebug>
#include <QFile>
#include <QTemporaryDir>

using namespace bupt;

#define CHECK(expr) do { if (!(expr)) { qCritical() << __LINE__ << #expr; return 1; } } while (0)

int main(int argc, char** argv) {
    QCoreApplication app(argc, argv);
    const auto a = QStringLiteral("Alice@proxy:5070");
    CHECK(canonicalPeerKey("Alice", "Proxy", 5070) == a);
    CHECK(canonicalPeerKey("\"Example\" <sip:Alice@Proxy:5070;transport=tcp>;tag=3") == a);
    CHECK(canonicalPeerKey("sip:Alice@Proxy:5060", "proxy", 5070) != a);
    CHECK(canonicalPeerKey("sip:alice@Proxy:5070") != a);
    CHECK(canonicalPeerKey("sip:10.0.0.1:5060", "proxy", 5070) == "sip:10.0.0.1");
    CHECK(canonicalPeerKey("sips:Alice@proxy:5061") != canonicalPeerKey("sip:Alice@proxy"));
    auto cfg = AccountConfig::localServerPreset();
    CHECK(selectAudioRoute(cfg, true, false) == AudioRoute::NoDevice);
    CHECK(selectAudioRoute(cfg, false, true) == AudioRoute::NoDevice);
    CHECK(selectAudioRoute(cfg, false, false) == AudioRoute::NoDevice);
    CHECK(!cfg.useNullAudio && selectAudioRoute(cfg, true, true) == AudioRoute::System);
    auto virtualAudio = cfg;
    virtualAudio.useNullAudio = true;
    CHECK(selectAudioRoute(virtualAudio, true, true) == AudioRoute::ClockOnly);
    virtualAudio.audioFile = QStringLiteral("测试音.wav");
    CHECK(selectAudioRoute(virtualAudio, false, false) == AudioRoute::WaveFile);
    cfg.registrarPort = 5070;
    cfg.audioCodec = "opus";
    cfg.videoCodec = "vp8";
    auto mediaPreset = AccountConfig::p2pDirectPreset();
    mediaPreset.copyMediaFrom(cfg);
    CHECK(mediaPreset.p2pMode && mediaPreset.password.isEmpty() && mediaPreset.audioCodec == "opus");
    CHECK(!mediaPreset.usesVirtualSource());
    mediaPreset.videoSourceMode = "colorbar";
    CHECK(mediaPreset.usesVirtualSource());
    CHECK(dialUri("3002", cfg) == "sip:3002@127.0.0.1:5070");
    CHECK(dialUri("sips:alice@proxy", cfg).isEmpty());
    CHECK(dialUri("127.0.0.1:65536", cfg).isEmpty());
    CHECK(dialUri("3002", AccountConfig::p2pDirectPreset()).isEmpty());
    CHECK(dialUri("10.10.10.2:5077", AccountConfig::p2pDirectPreset()) == "sip:10.10.10.2:5077");
    CHECK(AccountConfig::defaultP2pPort("3001") == 5062);
    CHECK(AccountConfig::defaultP2pPort("3002") == 5064);
    CHECK(AccountConfig::defaultP2pPort("3003") == 5066);
    CHECK(AccountConfig::defaultP2pPort("3004") == 5068);
    CHECK(AccountConfig::defaultP2pPort("3005") == 5070);
    CHECK(AccountConfig::defaultP2pPort("3006") == 5072);
    CHECK(AccountConfig::demoPassword("3004") == "bupt3004");
    CHECK(AccountConfig::demoPassword("3005") == "bupt3005");
    CHECK(AccountConfig::demoPassword("3006") == "bupt3006");
    const auto campusPreset = AccountConfig::buptCampusPreset();
    CHECK(campusPreset.username == "3005" && campusPreset.registrarHost == "10.105.240.15" &&
          campusPreset.registrarPort == 5060);
    const auto localCustom = AccountConfig::localServerPreset("3002", "bupt3002", 0, 5070, 3479);
    CHECK(localCustom.registrarHost == "127.0.0.1" && localCustom.registrarPort == 5070 &&
          localCustom.turnServer == "127.0.0.1:3479");
    const auto lanPreset = AccountConfig::lanServerPreset("10.0.0.10", "3001", "bupt3001", 5060, 3478);
    CHECK(!lanPreset.p2pMode && lanPreset.registrarHost == "10.0.0.10" && lanPreset.registrarPort == 5060 &&
          lanPreset.localAddress.isEmpty() && lanPreset.turnServer == "10.0.0.10:3478");
    CHECK(dialUri("3002", lanPreset) == "sip:3002@10.0.0.10:5060");

    // Scene guide generation tests across all 4 modes
    CHECK(activeSceneKey(AccountConfig::localServerPreset("3001", "bupt3001")) == "local");
    CHECK(activeSceneKey(lanPreset) == "campus_lan");
    CHECK(activeSceneKey(AccountConfig::p2pDirectPreset("3001", 5062)) == "p2p");
    CHECK(activeSceneKey(campusPreset) == "bupt");

    const auto visible = [](const SceneGuide& guide) {
        QString text = guide.subtitle + guide.defaults + guide.dialTip;
        for (const auto& sec : guide.sections) {
            text += sec.heading + sec.note;
            for (const auto& row : sec.rows) text += row.label + row.value;
        }
        return text;
    };
    const auto gLocal = buildSceneGuide("local", AccountConfig::localServerPreset(), {});
    CHECK(gLocal.key == "local" && gLocal.sections.size() == 2);
    CHECK(gLocal.defaults.contains("127.0.0.1:5060") && gLocal.defaults.contains("UDP") &&
          gLocal.copyText.contains("3002 / bupt3002") && gLocal.dialTip.contains("拨 3002"));
    const auto gLocalB = buildSceneGuide("local", localCustom, {});
    CHECK(gLocalB.copyText.contains("3001 / bupt3001") && gLocalB.copyText.contains("127.0.0.1:5070") &&
          gLocalB.dialTip.contains("拨 3001") && gLocalB.defaults == gLocal.defaults);

    const auto gLan = buildSceneGuide("lan", AccountConfig::lanServerPreset("10.0.0.11"), "192.168.1.91");
    CHECK(gLan.key == "lan" && gLan.sections.size() == 2 && gLan.defaults.contains("5060"));
    CHECK(gLan.copyText.contains("10.0.0.11\n端口 5060") && gLan.copyText.contains("3003 / bupt3003") &&
          gLan.copyText.contains("3004 / bupt3004") && gLan.copyText.contains("3006 / bupt3006") &&
          gLan.copyText.contains("bupt-voip") && !gLan.copyText.contains("3478"));
    auto lanComputer = AccountConfig::lanServerPreset("192.168.1.31", "3004", "private-test-value", 5088);
    lanComputer.useTcp = true;
    const auto gComputer = buildSceneGuide("lan", lanComputer, "192.168.1.91");
    CHECK(gComputer.defaults == gLan.defaults && gComputer.copyText.contains("192.168.1.31\n端口 5088 · TCP") &&
          !gComputer.copyText.contains("bupt3004") && gComputer.copyText.contains("3001 / bupt3001") &&
          !visible(gComputer).contains(lanComputer.password) && !gComputer.copyText.contains(lanComputer.password));
    const auto gLanFallback = buildSceneGuide("lan", AccountConfig::localServerPreset(), "127.0.0.1");
    CHECK(gLanFallback.copyText.isEmpty() && visible(gLanFallback).contains("未检测到局域网 IPv4"));

    const auto preview = buildSceneGuide("p2p", lanPreset, "192.168.1.20", "sip:3001@192.168.1.21:60123", 60123);
    CHECK(preview.copyText.isEmpty() && !visible(preview).contains("sip:") && !visible(preview).contains("60123"));
    const auto directA = AccountConfig::p2pDirectPreset("3001", 0);
    const auto notReady = buildSceneGuide("p2p", directA, "192.168.1.20");
    CHECK(notReady.copyText.isEmpty() && visible(notReady).contains("尚未监听"));
    const auto gP2p = buildSceneGuide("p2p", directA, "192.168.1.20", "sip:3001@10.211.55.2:57123", 57123);
    CHECK(gP2p.key == "p2p" && gP2p.title == "P2P 直连" && gP2p.sections.size() == 2);
    CHECK(gP2p.defaults.contains("5062") && gP2p.defaults.contains("5068") && !gP2p.defaults.contains("57123"));
    CHECK(gP2p.copyText.contains("sip:3001@10.211.55.2:57123") && gP2p.copyText.count("sip:") == 1 &&
          !gP2p.copyText.contains("192.168.1.20") && gP2p.copyText.contains("3004") &&
          gP2p.copyText.contains("5068 · UDP") && gP2p.copyText.contains("保存并应用"));
    auto directB = AccountConfig::p2pDirectPreset("3004", 5068);
    directB.useTcp = true;
    const auto peerGuide = buildSceneGuide("p2p", directB, "10.211.55.3", "sip:3004@10.211.55.3:5068;transport=tcp", 5068);
    CHECK(peerGuide.title == gP2p.title && peerGuide.copyText.contains("sip:3004@10.211.55.3:5068;transport=tcp") &&
          peerGuide.copyText.count("sip:") == 1 && peerGuide.copyText.contains("3001") && peerGuide.copyText.contains("5062 · TCP") &&
          !peerGuide.copyText.contains("10.211.55.2") && !peerGuide.copyText.contains("UDP"));
    const auto loopback = buildSceneGuide("p2p", directA, "192.168.1.20", "sip:3001@127.0.0.1:5062", 5062);
    CHECK(loopback.copyText.isEmpty() && visible(loopback).contains("只能在本机使用") && visible(loopback).contains("切换网卡"));

    const auto gBupt = buildSceneGuide("bupt", AccountConfig::buptCampusPreset("student", "campus-secret"), {});
    CHECK(gBupt.defaults.contains("10.105.240.15:5060") && gBupt.defaults.contains("3005 仅为占位"));
    CHECK(!visible(gBupt).contains("campus-secret") && !gBupt.copyText.contains("campus-secret") &&
          !gBupt.copyText.contains("student") && gBupt.dialTip.contains("12345"));
    for (const auto& guide : {gLocal, gLan, gP2p, gBupt}) {
        CHECK(!guide.defaults.isEmpty() && !guide.dialTip.isEmpty() && !guide.copyText.isEmpty());
        CHECK(!visible(guide).contains("队友") && !guide.copyText.contains("队友"));
    }

    const auto p2p = AccountConfig::p2pDirectPreset();
    CHECK(replyUri("sip:3002@127.0.0.1", "<sip:3002@127.0.0.1:61555;ob>", p2p) == "sip:3002@127.0.0.1:61555");
    CHECK(replyUri("sip:3002@127.0.0.1", "sip:3002@127.0.0.1:61555", cfg) == "sip:3002@127.0.0.1:5070");
    CHECK(replyUri("sip:3002@127.0.0.1:5060", "sip:3002@127.0.0.1:61555", cfg) == "sip:3002@127.0.0.1:5060");
    CHECK(replyUri("sip:3002@other", "", cfg) == "sip:3002@other");

    SipPacketRecord signal;
    signal.rawMessage = "INVITE sip:x@host SIP/2.0\r\nCall-ID: abc\r\nCSeq: 3 INVITE\r\n"
                        "Via: SIP/2.0/UDP host;branch=z9hG4bK.one\r\n"
                        "Authorization: Digest opaque=test-secret\r\n\tcontinued-secret\r\n"
                        "Content-Type: application/sdp\r\n\r\nv=0\r\nm=audio 4000 RTP/AVP 8\r\n"
                        "m=video 0 RTP/AVP 96\r\na=ice-pwd:secret\r\na=candidate:1\r\n";
    signal.outgoing = true;
    signal.monotonicMs = 200;
    signal.id = 1;
    describeSignal(signal);
    CHECK(signal.hasSdp && signal.callId == "abc" && signal.branch == "z9hG4bK.one");
    CHECK(signal.candidateCount == 1 && !signal.rawMessage.contains("secret"));
    SipPacketRecord reply;
    reply.rawMessage = "SIP/2.0 200 OK\r\ni: abc\r\nCSeq: 3 INVITE\r\nv: SIP/2.0/UDP host;branch=z9hG4bK.one\r\n"
                       "Accept: application/sdp\r\nContent-Length: 0\r\n\r\n";
    reply.monotonicMs = 235;
    describeSignal(reply);
    CHECK(reply.response && !reply.hasSdp && requestTiming({signal, reply}, 1).contains("35 ms"));
    reply.cseq = "3 CANCEL";
    CHECK(requestTiming({signal, reply}, 1).isEmpty());
    reply.cseq = "3 INVITE";
    reply.branch += ".other";
    CHECK(requestTiming({signal, reply}, 1).isEmpty());
    SipPacketRecord message;
    message.rawMessage = "MESSAGE sip:a@b SIP/2.0\nContent-Type: text/plain\n\nsecret";
    describeSignal(message);
    CHECK(!message.hasSdp && !message.rawMessage.contains("secret"));

    QTemporaryDir dir;
    CHECK(dir.isValid());
    // An R3 file has only accountConfig. Exercise both roles across a real
    // save/reload, including a detour through a local 3001 session on B.
    for (const auto& user : {QStringLiteral("3001"), QStringLiteral("3004")}) {
        const bool aSide = user == "3001";
        const auto peer = aSide ? QStringLiteral("3004") : QStringLiteral("3001");
        const auto name = "computer-" + user;
        auto vps = AccountConfig::computerPreset(user, true);
        CHECK(vps.password.isEmpty() && vps.turnPass.isEmpty());
        CHECK(activeSceneKey(vps) == "vps" && vps.registrarHost == AccountConfig::vpsHost() && vps.registrarPort == 15060);
        CHECK(vps.useTcp == aSide && vps.useTurnTcp() == aSide && vps.enableIce && vps.enableTurn && vps.forceRelay);
        CHECK(vps.stunServer == AccountConfig::vpsTurnServer() && vps.turnServer == vps.stunServer && vps.turnUser == user);
        vps.password = "test-sip-" + user;
        vps.turnPass = "test-turn-" + user;
        vps.rememberPasswords = true;
        vps.videoSourceMode = "camera";
        vps.audioCodec = "opus";
        vps.localUdpPort = 5099;
        vps.localAddress = "192.0.2.10";
        const auto guide = buildSceneGuide("vps", vps, {});
        CHECK(guide.key == "vps" && guide.copyText.contains(peer) && guide.dialTip.contains(peer));
        CHECK(!visible(guide).contains(vps.password) && !visible(guide).contains(vps.turnPass) &&
              !guide.copyText.contains(vps.password) && !guide.copyText.contains(vps.turnPass));
        CallStorage legacy(name, dir.path());
        legacy.setAccountConfig(vps);
        CHECK(legacy.contacts().size() == 1 && legacy.contacts().first().sipUri == dialUri(peer, vps));
        CHECK(legacy.save());
        CallStorage first(name, dir.path());
        CHECK(first.load());
        auto lan = first.computerPreset(false, peer);
        CHECK(lan.username == user && lan.profileName == name && lan.password == AccountConfig::demoPassword(user));
        CHECK(lan.isCampusLan() && !lan.useTcp && !lan.enableTurn && !lan.enableIce && !lan.forceRelay);
        CHECK(lan.stunServer.isEmpty() && lan.turnPass != vps.turnPass && lan.turnUser != user);
        CHECK(lan.localAddress.isEmpty() && lan.localUdpPort == 0 && lan.videoSourceMode == "camera" && lan.audioCodec == "opus");
        CHECK(buildSceneGuide("campus_lan", lan, {}).dialTip.contains(peer));
        first.setAccountConfig(lan);
        CHECK(first.save());
        CallStorage second(name, dir.path());
        CHECK(second.load() && second.accountConfig().password == lan.password);
        second.setAccountConfig(AccountConfig::localServerPreset());
        CHECK(second.save());
        CallStorage third(name, dir.path());
        CHECK(third.load());
        auto restored = third.computerPreset(true, peer);
        CHECK(restored.username == user && restored.useTurnTcp() == aSide && restored.rememberPasswords &&
              restored.password == vps.password && restored.turnPass == vps.turnPass &&
              restored.localAddress.isEmpty() && restored.localUdpPort == 0);
        restored.rememberPasswords = false;
        third.setAccountConfig(restored);
        third.setAccountConfig(lan);
        CHECK(third.save() && third.computerPreset(true, peer).password == vps.password);
        CallStorage fourth(name, dir.path());
        CHECK(fourth.load() && fourth.computerPreset(true, peer).password.isEmpty() &&
              fourth.computerPreset(true, peer).turnPass.isEmpty());
        vps.turnServer = "192.0.2.1:3478";
        fourth.setAccountConfig(vps);
        CHECK(fourth.computerPreset(true, peer).turnPass.isEmpty());
        fourth.setAccountConfig(AccountConfig::computerPreset(peer, false));
        CHECK(fourth.computerPreset(true, user).password.isEmpty());
        fourth.setProfile("another", dir.path());
        vps.registrarPort = 5060;
        CHECK(activeSceneKey(vps) == "lan");
        fourth.setAccountConfig(vps);
        CHECK(fourth.computerPreset(true, user).password.isEmpty());
    }

    CallStorage directBook("direct", dir.path());
    directB.localAddress = "10.211.55.3";
    directBook.setAccountConfig(directB);
    CHECK(directBook.contacts().isEmpty());
    directBook.addContact({"Peer", "sip:3001@192.168.1.45:5062", "P2P", ""});
    CHECK(directBook.save());
    CallStorage loadedBook("direct", dir.path());
    CHECK(loadedBook.load() && loadedBook.contacts().size() == 1 &&
          loadedBook.contacts().first().sipUri == "sip:3001@192.168.1.45:5062");
    CallStorage book("book", dir.path());
    book.setAccountConfig(AccountConfig::localServerPreset());
    book.setContacts({{"队友 3004", "sip:3004@127.0.0.1:5060", "跨设备分机", "队友电脑分机 (bupt3004)"},
                      {"我的联系人", "sip:3004@127.0.0.1:5060", "跨设备分机", "自定义备注"}});
    CHECK(book.contacts().at(0).name == "电脑端 3004" && book.contacts().at(1).name == "我的联系人");
    CallStorage store("tests", dir.path());
    CHECK(!store.load());
    store.setAccountConfig(cfg);
    const auto owner = canonicalAccountKey(cfg);
    store.setContacts({});
    CallHistoryItem call;
    call.peerUri = a;
    store.addCallHistory(call);
    ChatMessageItem out;
    out.peerUri = "sip:" + a;
    out.outgoing = true;
    out.deliveryState = 0;
    out.delivered = false;
    for (int id : {12, 13, 14}) {
        out.pendingId = id;
        out.text = QString::number(id);
        store.addChatMessage(out);
    }
    CHECK(!store.updateOutgoingMessageStatus("other", 12, false, "fail"));
    CHECK(store.updateOutgoingMessageStatus(owner, 13, true, "OK"));
    CHECK(store.updateOutgoingMessageStatus(owner, 12, false, "fail"));
    CHECK(!store.updateOutgoingMessageStatus(owner, 12, true, "duplicate"));
    CHECK(store.chatMessages().at(0).deliveryState == 2);
    CHECK(store.chatMessages().at(1).deliveryState == 1);
    CHECK(store.chatMessages().at(2).deliveryState == 0);
    CHECK(store.chatMessagesForPeer(owner, "Alice@proxy", "proxy", 5070).isEmpty());

    auto other = cfg;
    other.registrarPort = 5060;
    store.setAccountConfig(other);
    CHECK(store.chatMessages().isEmpty() && store.callHistory().isEmpty());
    CHECK(!store.contacts().isEmpty());
    store.addCallHistory(call);
    store.clearCallHistory();
    store.clearChatMessages();
    CHECK(store.save());
    CallStorage reloaded("tests", dir.path());
    CHECK(reloaded.load());
    CHECK(reloaded.accountConfig().videoCodec == "vp8" && reloaded.accountConfig().audioCodec == "opus");
    reloaded.setAccountConfig(cfg);
    CHECK(reloaded.callHistory().size() == 1 && reloaded.contacts().isEmpty());
    CHECK(reloaded.chatMessages().size() == 3 && reloaded.chatMessages().at(2).deliveryState == 3);
    reloaded.clearChatMessagesForPeer(owner, a);
    CHECK(reloaded.chatMessages().isEmpty());
    reloaded.setProfile("different", dir.path());
    CHECK(reloaded.callHistory().isEmpty() && reloaded.chatMessages().isEmpty());

    QFile file(store.storageFilePath());
    CHECK(file.open(QIODevice::WriteOnly));
    file.write(R"({"schemaVersion":1,"accountConfig":{"username":"x"},"callHistory":[{"direction":"out"}],"contacts":[]})");
    file.close();
    CHECK(store.load() && store.contacts().isEmpty() && store.callHistory().size() == 1);
    CHECK(store.save() && store.load() && store.callHistory().size() == 1);
    for (const QByteArray broken : {QByteArray("{"), QByteArray("{}"), QByteArray(R"({"schemaVersion":7,"accountConfig":{"username":"x"}})")}) {
        CHECK(file.open(QIODevice::WriteOnly));
        CHECK(file.write(broken) == broken.size());
        file.close();
        CHECK(!store.load() && !store.save());
        CHECK(file.open(QIODevice::ReadOnly) && file.readAll() == broken);
        file.close();
    }
    return 0;
}
