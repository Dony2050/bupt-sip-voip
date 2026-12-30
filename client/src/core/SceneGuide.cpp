#include "SipTypes.h"

namespace bupt {
namespace {

QString demoLogin(const QString& user) {
    const QString pass = AccountConfig::demoPassword(user);
    return pass.isEmpty() ? user : user + QStringLiteral(" / ") + pass;
}

// Only the published classroom credentials may appear on a projected screen.
QString localLogin(const AccountConfig& cfg) {
    if (cfg.password.isEmpty()) return cfg.username + QStringLiteral(" / 待填写");
    if (cfg.password == AccountConfig::demoPassword(cfg.username)) return demoLogin(cfg.username);
    return cfg.username + QStringLiteral(" / 已填写");
}

QString binding(const AccountConfig& cfg) {
    const QString ip = cfg.localAddress.isEmpty() ? QStringLiteral("自动选网卡") : cfg.localAddress;
    const QString port = cfg.localUdpPort ? QString::number(cfg.localUdpPort) : QStringLiteral("0（自动）");
    return ip + QStringLiteral(" / ") + port;
}

}  // namespace

SceneGuide buildSceneGuide(const QString& requestedKey, const AccountConfig& activeCfg,
                           const QString& detectedLanHost, const QString& localSipUri,
                           int boundSipPort, int demoSipPort) {
    SceneGuide g;
    g.key = requestedKey == "lan" || requestedKey == "p2p" || requestedKey == "bupt" ||
            requestedKey == "campus_lan" || requestedKey == "vps"
                ? requestedKey : QStringLiteral("local");
    const bool current = g.key == activeSceneKey(activeCfg);
    const QString protocol = current && activeCfg.useTcp ? QStringLiteral("TCP") : QStringLiteral("UDP");
    const auto defaults = AccountConfig::localServerPreset();
    const bool previewLocal = g.key == "local" && !current;
    const QString user = previewLocal || activeCfg.username.trimmed().isEmpty() ? defaults.username : activeCfg.username.trimmed();
    const int serverPort = current ? activeCfg.registrarPort : previewLocal ? defaults.registrarPort : demoSipPort;
    const int port = serverPort > 0 && serverPort <= 65535 ? serverPort : defaults.registrarPort;
    SceneGuideSection self, peer;

    if (g.key == "campus_lan" || g.key == "vps") {
        const bool vps = g.key == "vps";
        const auto cfg = current ? activeCfg : AccountConfig::computerPreset(
            AccountConfig::isComputerUser(user) ? user : QStringLiteral("3001"), vps);
        const auto other = cfg.username == "3001" ? QStringLiteral("3004") : QStringLiteral("3001");
        const auto server = QStringLiteral("%1:%2").arg(cfg.registrarHost).arg(cfg.registrarPort);
        g.title = vps ? QStringLiteral("VPS 穿透") : QStringLiteral("校内局域网");
        g.subtitle = vps ? QStringLiteral("两台电脑可接入不同网络。选择此模式后自动注册。")
                         : QStringLiteral("两台电脑都需能访问校内 SIP 服务器。选择此模式后自动注册。");
        self.heading = QStringLiteral("本机 · 分机 %1").arg(cfg.username);
        self.rows = {
            {QStringLiteral("SIP 服务器"), server},
            {QStringLiteral("信令协议"), cfg.useTcp ? QStringLiteral("TCP") : QStringLiteral("UDP")},
            {QStringLiteral("本机 IP / 端口"), binding(cfg), false},
        };
        if (cfg.enableTurn) {
            self.rows.append({QStringLiteral("TURN 中继"), cfg.turnServer +
                              (cfg.useTurnTcp() ? QStringLiteral(" · TCP") : QStringLiteral(" · UDP"))});
        }
        peer.heading = QStringLiteral("另一台电脑 · 分机 %1").arg(other);
        peer.rows = {{QStringLiteral("右上角选择"), g.title, false},
                     {QStringLiteral("拨回本机"), cfg.username}};
        peer.note = QStringLiteral("等待两台电脑都显示「已注册」。");
        g.dialTip = QStringLiteral("已选中 %1，点「视频呼叫」，对方点「视频接听」。").arg(other);
        g.defaults = vps ? QStringLiteral("A 端 3001 用 TCP · B 端 3004 用 UDP\nICE 和 TURN 已启用，音视频走中继")
                         : QStringLiteral("A 端 3001 · B 端 3004 · UDP\n音视频在校内网直接传输");
        g.copyText = QStringLiteral("右上角选「%1」，使用分机 %2。双方注册成功后拨 %3。")
                         .arg(g.title, other, cfg.username);
    } else if (g.key == "p2p") {
        const auto other = user == "3004" ? QStringLiteral("3001") : QStringLiteral("3004");
        const auto otherPort = AccountConfig::defaultP2pPort(other);
        const auto uri = localSipUri.trimmed();
        const auto host = uri.section('@', 1).section(':', 0, 0);
        const bool ready = current && boundSipPort > 0 && !uri.isEmpty();
        const bool shareable = ready && !isLoopbackHost(host) && host != "0.0.0.0";
        g.title = QStringLiteral("P2P 直连");
        g.subtitle = QStringLiteral("两端选择能互通的网卡，无需服务器或密码。");
        self.heading = QStringLiteral("本机 · 确认直连地址");
        self.rows = {
            {QStringLiteral("SIP 用户名"), user},
            {QStringLiteral("本机 IP / 端口"), ready ? QStringLiteral("%1 / %2 · %3").arg(host).arg(boundSipPort).arg(protocol)
                : QStringLiteral("选择可互通的网卡 / %1 · %2").arg(current ? activeCfg.localUdpPort : AccountConfig::defaultP2pPort(user)).arg(protocol), false},
        };
        if (shareable) {
            self.rows.append({QStringLiteral("发给对方"), uri});
        } else if (ready) {
            self.note = QStringLiteral("此地址只能在本机使用。请点「切换网卡」，选择对方能访问的 IPv4。");
        } else {
            self.note = current ? QStringLiteral("尚未监听。请检查网卡，端口被占用时填 0。")
                                : QStringLiteral("切换并监听成功后显示本机 SIP 地址。");
        }
        peer.heading = QStringLiteral("另一台设备 · 选择「P2P 直连」");
        peer.rows = {
            {QStringLiteral("SIP 用户名"), other},
            {QStringLiteral("本机 IP"), QStringLiteral("选该设备上能与本机互通的 IPv4"), false},
            {QStringLiteral("端口 / 协议"), QStringLiteral("%1 · %2").arg(otherPort).arg(protocol)},
        };
        peer.note = QStringLiteral("端口占用时填 0，点「保存并应用」后复制实际地址。");
        g.dialTip = ready && !shareable
            ? QStringLiteral("同机测试可用回环地址。跨设备请先切换网卡。")
            : QStringLiteral("交换完整 SIP 地址，在左侧粘贴对方地址后呼叫。");
        g.defaults = QStringLiteral("UDP · 3001 端口 %1 · 3004 端口 %2\n本机 IP 自动选择，端口填 0 可自动分配")
                         .arg(AccountConfig::defaultP2pPort("3001")).arg(AccountConfig::defaultP2pPort("3004"));
        if (shareable) {
            g.copyText = QStringLiteral("P2P 直连｜无需服务器和密码\nSIP 用户名 %1，选择你设备的 IPv4，端口 %2 · %3。"
                                        "端口占用时填 0。\n点「保存并应用」，把你的 SIP 地址发给我。\n呼叫我请粘贴以下地址\n%4")
                             .arg(other).arg(otherPort).arg(protocol, uri);
        }
    } else if (g.key == "bupt") {
        const auto campus = AccountConfig::buptCampusPreset();
        const auto& cfg = current ? activeCfg : campus;
        const auto server = QStringLiteral("%1:%2").arg(cfg.registrarHost).arg(cfg.registrarPort);
        g.title = QStringLiteral("课程服务器");
        g.subtitle = QStringLiteral("先连接校园网或校园 VPN，服务器以课程通知为准。");
        self.heading = QStringLiteral("两端使用同一台校内服务器");
        self.rows = {
            {QStringLiteral("服务器地址"), cfg.registrarHost},
            {QStringLiteral("端口 / 协议"), QStringLiteral("%1 · %2").arg(cfg.registrarPort).arg(protocol)},
            {QStringLiteral("本机 IP / 端口"), binding(cfg), false},
        };
        peer.heading = QStringLiteral("两端分别填写自己的账号");
        peer.rows = {
            {QStringLiteral("SIP 用户名"), current && cfg.username != campus.username ? cfg.username : QStringLiteral("填写课程分配的个人分机号"), false},
            {QStringLiteral("鉴权密码"), QStringLiteral("填写该分机对应的密码"), false},
        };
        peer.note = QStringLiteral("不要共用账号。各自点「保存并应用」，等待两端显示「已注册」。");
        g.dialTip = QStringLiteral("拨对方的校内分机号。可先拨 12345 试音。");
        g.defaults = QStringLiteral("%1:%2 · UDP · 本机端口 0\n%3 仅为占位，密码留空，需按课程分配填写")
                         .arg(campus.registrarHost).arg(campus.registrarPort).arg(campus.username);
        if (current) {
            g.copyText = QStringLiteral("北邮校内｜连接校园网或校园 VPN\n服务器 %1 · %2，地址以课程通知为准。\n"
                                        "填写自己的校内分机和鉴权密码，本机 IP 自动，端口 0。注册后拨对方分机号，拨 12345 试音。")
                             .arg(server, protocol);
        }
    } else {
        const bool lan = g.key == "lan";
        const auto host = current ? activeCfg.registrarHost.trimmed() : lan ? detectedLanHost.trimmed() : defaults.registrarHost;
        const bool available = !lan || (!isLoopbackHost(host) && host != "0.0.0.0");
        const auto server = QStringLiteral("%1:%2").arg(host).arg(port);
        g.title = lan ? QStringLiteral("局域网") : QStringLiteral("本地双端");
        self.heading = lan ? QStringLiteral("本机 · 确认共用服务器") : QStringLiteral("本机 · 当前窗口");
        self.rows = {
            {QStringLiteral("服务器地址"), available ? host : QStringLiteral("未检测到局域网 IPv4"), available},
            {QStringLiteral("端口 / 协议"), QStringLiteral("%1 · %2").arg(port).arg(protocol)},
            {QStringLiteral("用户名 / 密码"), current ? localLogin(activeCfg) : demoLogin(user)},
            {QStringLiteral("本机 IP / 端口"), current ? binding(activeCfg)
                                       : lan ? QStringLiteral("自动选网卡 / 0（自动）") : QStringLiteral("127.0.0.1 / 0（自动）"), false},
        };
        if (lan) {
            g.subtitle = available ? QStringLiteral("开服务的电脑选「主机 3001」，另一台选「加入 3004」。")
                                   : QStringLiteral("请先连接 Wi-Fi 或热点，或在设置中填写服务器地址。");
            peer.heading = QStringLiteral("其他设备 · 任选一组用户名 / 密码");
            QStringList accounts;
            const auto add = [&](const QString& role, const QString& ext) {
                if (ext == user) return;
                const QString login = demoLogin(ext);
                peer.rows.append({role, login});
                accounts << role + QLatin1Char(' ') + login;
            };
            if (user != "3001") add(QStringLiteral("主机"), QStringLiteral("3001"));
            add(QStringLiteral("手机端"), QStringLiteral("3003"));
            add(QStringLiteral("电脑端"), QStringLiteral("3004"));
            add(QStringLiteral("其他设备"), QStringLiteral("3006"));
            peer.note = QStringLiteral("服务器填上方地址，本机 IP 留空。每台使用不同账号。");
            g.dialTip = QStringLiteral("注册后，本机拨对方分机号，对方拨 %1。").arg(user);
            g.defaults = QStringLiteral("服务器局域网 IP · 端口 %1 · UDP · 本机端口 0\n主机 3001，手机 3003，电脑 3004，其他 3006")
                             .arg(defaults.registrarPort);
            if (current && available) {
                g.copyText = QStringLiteral("局域网｜连接同一网络\n服务器地址 %1\n端口 %2 · %3，认证域 bupt-voip\n"
                                            "任选一组未用的用户名 / 密码\n%4\n服务器填上方地址。本机 IP 自动，端口 0。注册后拨 %5。")
                                 .arg(host).arg(port).arg(protocol, accounts.join(QLatin1Char('\n')), user);
            }
        } else {
            const auto other = user == "3002" ? QStringLiteral("3001") : QStringLiteral("3002");
            g.subtitle = QStringLiteral("右上角选择「本地双端」，自动启动服务和两个窗口。");
            peer.heading = QStringLiteral("另一窗口 · 使用分机 %1").arg(other);
            peer.rows = {
                {QStringLiteral("用户名 / 密码"), demoLogin(other)},
                {QStringLiteral("服务器地址"), QStringLiteral("与当前窗口相同"), false},
            };
            peer.note = QStringLiteral("3002 已关闭时，在主窗口重新选择「本地双端」即可补开。");
            g.dialTip = QStringLiteral("两端注册后，本机拨 %1，对方拨 %2。拨 12345 试音。").arg(other, user);
            g.defaults = QStringLiteral("%1:%2 · UDP · 本机端口 0\n主窗口 3001 / bupt3001 · 副窗口 3002 / bupt3002")
                             .arg(defaults.registrarHost).arg(defaults.registrarPort);
            if (current) {
                g.copyText = QStringLiteral("本地双端｜%1 · %2\n另一窗口用户名 / 密码 %3，本机 IP 127.0.0.1，端口 0。"
                                            "\n注册后拨 %4，拨 12345 试音。").arg(server, protocol, demoLogin(other), user);
            }
        }
    }
    g.sections = {self, peer};
    return g;
}

}  // namespace bupt
