#include "SipLesson.h"

namespace bupt {
namespace {
QString field(const QStringList& lines, const QString& name, const QString& compact = {}) {
    for (const auto& line : lines) {
        const int colon = line.indexOf(':');
        if (colon < 1) continue;
        const auto key = line.left(colon).trimmed().toLower();
        if (key == name || key == compact) return line.mid(colon + 1).trimmed().left(150);
    }
    return {};
}

QString party(const QString& value) {
    static const QRegularExpression sip(R"(sips?:([^@;>\s]+)@)", QRegularExpression::CaseInsensitiveOption);
    return sip.match(value).captured(1).left(12);
}

QString mediaHint(const SipPacketRecord& p) {
    QStringList hints;
    const auto sections = p.rawMessage.section("\n\n", 1).split("\nm=");
    for (int i = 1; i < sections.size() && hints.size() < 2; ++i) {
        const auto m = sections[i].section('\n', 0, 0).simplified().split(' ');
        if (m.size() < 4 || (m[0] != "audio" && m[0] != "video")) continue;
        const auto kind = m[0] == "audio" ? QStringLiteral("音频") : QStringLiteral("视频");
        const auto port = m[1].section('/', 0, 0).left(5);
        auto value = port == "0" ? QStringLiteral("停用") : QStringLiteral("端口 %1").arg(port);
        if (port != "0") {
            if (sections[i].contains("\na=sendonly")) value += "，只发";
            else if (sections[i].contains("\na=recvonly")) value += "，只收";
            else if (sections[i].contains("\na=inactive")) value += "，暂停";
        }
        hints << kind + value;
    }
    return hints.join("  ·  ");
}
}  // namespace

SipLesson explainSip(const SipPacketRecord& p, const QList<SipPacketRecord>& history) {
    SipLesson lesson;
    const auto headers = p.rawMessage.section("\n\n", 0, 0).split('\n');
    const auto first = headers.first().simplified();
    const auto method = (p.response ? p.cseq.section(' ', 1, 1) : first.section(' ', 0, 0)).toUpper();
    lesson.method = method;
    const int code = p.response ? first.section(' ', 1, 1).toInt() : 0;
    const auto from = party(field(headers, "from", "f"));
    const auto toHeader = field(headers, "to", "t");
    const auto to = party(toHeader);
    const bool inDialog = toHeader.contains(";tag=", Qt::CaseInsensitive);
    const bool unregister = method == "REGISTER" && (field(headers, "expires") == "0" ||
        field(headers, "contact", "m").contains(QRegularExpression(R"(;\s*expires\s*=\s*0(?:\D|$))",
                                                                  QRegularExpression::CaseInsensitiveOption)));
    bool changed = !p.response && inDialog;
    bool removed = unregister;
    int inviteCode = 0;
    for (auto it = history.crbegin(); (method == "ACK" || p.response) && it != history.crend(); ++it) {
        const auto& old = *it;
        if (old.id >= p.id || p.callId.isEmpty() || old.callId != p.callId) continue;
        if (method == "ACK" && !inviteCode && old.response &&
            old.cseq == p.cseq.section(' ', 0, 0) + " INVITE")
            inviteCode = old.rawMessage.section(' ', 1, 1).toInt();
        if (old.cseq != p.cseq || p.cseq.isEmpty()) continue;
        if (p.response && !old.response && old.branch == p.branch) {
            const auto request = old.rawMessage.section("\n\n", 0, 0).split('\n');
            changed = field(request, "to", "t").contains(";tag=", Qt::CaseInsensitive);
            removed |= field(request, "expires") == "0";
            break;
        }
    }
    auto set = [&](const QString& title, const QString& meaning, const QString& key = {}) {
        lesson.title = title;
        lesson.meaning = meaning;
        lesson.key = key.isEmpty() ? QStringLiteral("CSeq %1").arg(p.cseq.left(32)) : key;
    };
    const auto media = p.hasSdp ? mediaHint(p) : QString();
    const auto seq = QStringLiteral("CSeq %1").arg(p.cseq.left(32));
    if (!p.response) {
        if (method == "REGISTER") {
            if (removed) set("注销分机", "请服务器移除这个分机的联系地址。", "有效期设为 0 表示注销");
            else if (!field(headers, "authorization").isEmpty() || !field(headers, "proxy-authorization").isEmpty())
                set("验证身份", "客户端带上认证摘要，再次申请注册。", "Authorization 携带认证信息，页面已隐藏");
            else set("注册分机", "把分机号和当前联系地址登记到服务器。", "Contact 告诉服务器来电应转到哪里");
        } else if (method == "INVITE") {
            if (changed) set("重新协商", "通话中再次发出邀请，调整音视频或保持状态。", media);
            else set("发起呼叫", QStringLiteral("%1 邀请 %2 通话。%3")
                     .arg(from.isEmpty() ? QStringLiteral("主叫") : from, to.isEmpty() ? QStringLiteral("被叫") : to,
                          p.hasSdp ? QStringLiteral("SDP 列出可用的媒体参数。") : QString()),
                     media.isEmpty() ? QStringLiteral("From 是主叫，To 是被叫") : media);
        } else if (method == "ACK") {
            if (inviteCode >= 300) set("确认未接通", QStringLiteral("主叫确认收到了 %1 应答，这次邀请未成功。").arg(inviteCode), "ACK 本身无需应答");
            else set("确认应答", inviteCode >= 200 ? "主叫确认收到成功应答，这轮协商完成。" : "主叫确认收到了邀请的最终应答。", "ACK 本身无需再回 200 OK");
        } else if (method == "BYE") set("结束通话", p.outgoing ? "本机先挂断，通知对方结束通话。" : "对方先挂断，通知本机结束通话。", "接收方用 200 OK 确认收到 BYE");
        else if (method == "CANCEL") set("取消拨号", "主叫在接通前撤回呼叫。", "接通前用 CANCEL，接通后用 BYE");
        else if (method == "MESSAGE") set("发送消息", "用 SIP 传递即时消息，页面已隐藏正文。", "200 OK 表示请求成功，无法证明已读");
        else if (method == "OPTIONS") set("探测能力", "询问对端是否在线、支持哪些操作。", "不会发起通话，支持的操作见应答中的 Allow");
        else if (method == "INFO") set("会话内通知", "在通话中传递控制信息，例如按键。", "Content-Type 表示内容类型");
        else if (method == "UPDATE") set("更新会话", "更新通话参数或刷新会话计时。", media);
        else if (method == "PRACK") set("确认临时应答", "告诉对端已收到指定的临时应答。", "RAck 指出确认的是哪条临时应答");
        else if (method == "SUBSCRIBE") set("订阅状态", "申请接收后续的状态变化通知。", "Event 指出订阅的事件类型");
        else if (method == "NOTIFY") set("报告状态", "向订阅方报告事件或状态变化。", "Event 指出通知的事件类型");
        else set("SIP 请求", "请对端执行首行指定的操作。", seq);
    } else if (code == 100) set("正在处理", "下一跳已收到请求，正在处理或转发。", "还不能判断被叫是否响铃");
    else if (code == 180) set("被叫响铃", "被叫端正在提醒用户接听，通话尚未接通。", "接听后通常会返回 200 OK");
    else if (code == 183) set("呼叫进行中", "接通前报告进度，可能已经可以播放提示音。", media);
    else if (code >= 200 && code < 300) {
        if (method == "INVITE") set(changed ? "同意调整媒体" : "接受通话邀请",
            changed ? "对方接受了这次媒体参数变更。" : "被叫同意接听，接下来由主叫发 ACK 确认。", media.isEmpty() ? seq : media);
        else if (method == "REGISTER") set(removed ? "注销成功" : "注册请求成功",
            removed ? "服务器已接受注销请求。" : "服务器已登记分机地址，现在可以按分机号呼叫。", seq);
        else if (method == "BYE") set("挂断已确认", "接收方确认收到挂断请求，通话结束。", seq + "　这里无需 ACK");
        else if (method == "CANCEL") set("收到撤销请求", "已接受取消请求，原邀请还需单独应答。", "原 INVITE 通常收到 487");
        else if (method == "MESSAGE") set("消息请求成功", "接收方接受了消息请求，无法判断用户是否已读。", seq);
        else if (method == "OPTIONS") set("探测成功", "对端可以响应能力查询，未建立通话。", "Allow 列出支持的 SIP 操作");
        else set("请求处理成功", QStringLiteral("对端接受了 %1 请求。").arg(method.left(24)), seq);
    } else if (code == 401 || code == 407) set("要求身份验证",
        code == 407 ? "代理要求客户端验证身份。" : "服务器要求验证身份，首次注册时很常见。",
        "看下一次带认证信息的请求能否得到 200 OK");
    else if (code == 403) set("操作被禁止", "服务器拒绝了请求，请核对账号权限。");
    else if (code == 404) set("未找到目标", "服务器找不到目标，请核对分机号和注册状态。");
    else if (code == 408) set("请求超时", "规定时间内没有等到所需响应。", "仅凭超时无法判定是防火墙问题");
    else if (code == 480) set("暂时无法接通", "被叫暂时不可用，请检查是否已注册。");
    else if (code == 486 || code == 600) set("对方忙线", "对端报告忙碌，没有接受这次邀请。", "主叫仍需发 ACK 确认收到最终应答");
    else if (code == 487) set("邀请已终止", "原请求在完成前终止，常见于主叫取消拨号。", "往前找 CANCEL，往后找 ACK");
    else if (code == 488) set("协商失败", "对端无法接受会话参数，请核对支持的编码。");
    else if (code == 603) set("对方拒接", "被叫明确拒绝了这次邀请。");
    else if (code >= 500 && code < 600) set("服务处理失败", "服务端暂时无法完成这次请求。", seq);
    else set(code < 200 ? "临时应答" : "请求未成功", QStringLiteral("这是对 %1 的 %2 应答。").arg(method.left(24)).arg(code), seq);
    return lesson;
}
}  // namespace bupt
