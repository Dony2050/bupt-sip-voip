// 既有课程实验的讲稿。表格里的流量、音频幅度与实验编号直接取自本次采集清单。
// 锚点更新时要审阅每一条讲解，不允许在新抓包上静默沿用旧帧号。
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const root = fileURLToPath(new URL('../', import.meta.url));
const read = p => JSON.parse(readFileSync(join(root, p), 'utf8'));
const data = read('captures/analysis_summary.json');
const repeat = read('release-macos/ice_repeated.json');
const capture = [null, ...Object.values(data.captures).sort((a,b) => a.filename.localeCompare(b.filename))];
assert.equal(String(data.runId), '52251429957');
assert.equal(repeat.commit, data.commit);
assert.equal(capture.length, 15);
for (const c of capture.slice(1).concat(Object.values(data.recordings))) {
  assert.equal(createHash('sha256').update(readFileSync(join(root,'captures',c.filename))).digest('hex'), c.sha256, c.filename);
}
const mac = read('release-macos/e2e_run_report.json');
const win = read('release-windows/e2e_run_report.json');
const endurance = read('release-macos/long-call/result.json');
assert.equal(endurance.binarySha256,mac.binarySha256);
assert.ok(endurance.passed && endurance.updates === 1 && endurance.samples.at(-1).ms >= 630000);
assert.deepEqual(Object.values(endurance.registrationSeconds), [[300,300,300],[300,300,300]]);
assert.equal(repeat.binarySha256,mac.binarySha256);
assert.equal(repeat.runs.length,10);
assert.equal(new Set(repeat.runs.map(call=>call.callId)).size,10);
assert.equal(win.commit, data.commit);
assert.equal(String(win.runId), '52251429996');
assert.equal(mac.commit, data.commit);
const rfc = (...ids) => ids.map(id => 'https://www.rfc-editor.org/rfc/rfc'+id+'.html');
const files = (...ids) => ids.map(i => 'captures/'+capture[i].filename);
const imageDir = join(root,'docs/screenshots');
const shot = (n,alt) => {
  const names = readdirSync(imageDir).filter(f => f.startsWith(String(n).padStart(2,'0')+'_') && f.endsWith('.png'));
  assert.equal(names.length, 1);
  return {name: 'docs/screenshots/'+names[0], path:join(imageDir,names[0]), alt};
};
const trace = (n,f) => {
  const packet = capture[n].sip.find(p => p.frame === f);
  assert.ok(packet,'找不到 SIP 报文 '+n+' #'+f);
  return packet;
};
const fmt = x => String(x);
const kind = k => k === 'audio' ? '语音' : '视频';
const streamRows = (streams,order) => [...streams].sort((a,b) =>
  (order*(Number(a.user)-Number(b.user))) || a.kind.localeCompare(b.kind));
const sip03 = (at,ok,ack) => {
  const [a,b,c] = [at,ok,ack].map(n => trace(3,n));
  assert.deepEqual([a.method,b.status,c.method],['INVITE',200,'ACK']);
  assert.equal(a.cseq,b.cseq);
  assert.equal(a.cseq,c.cseq);
  return [at+' / '+ok+' / '+ack,fmt(a.cseq)];
};
// Recheck the observations used outside the tables as well. These explicit
// frame anchors must be reviewed together with the speaker notes on a new run.
const measured = (n,user,kind) => capture[n].streams.find(s=>s.user===user && s.kind===kind);
const sig = (n,frames,methods) => assert.deepEqual(
  frames.map(f=>{const p=trace(n,f);return p.status || p.method;}),methods);
sig(2,[1,8,13,254,255,260,262],['INVITE',200,'ACK','BYE',200,'MESSAGE','INVITE']);
sig(3,[13,15,23,24,29,30,2439,2440,2441,2442],['INVITE','INVITE',200,200,'ACK','ACK','BYE','BYE',200,200]);
sig(3,[284,285,286,287,289,290,291,292],['MESSAGE','MESSAGE',200,200,'MESSAGE','MESSAGE',200,200]);
sig(4,[147,148,149,150],['UPDATE','UPDATE',200,200]);
sig(6,[7,10,14],['INVITE',200,'ACK']);
sig(7,[25,26,27,28,29,30,31,32,39,41,219,221],['CANCEL',200,'CANCEL',200,487,'ACK',487,'ACK',603,603,486,486]);
sig(8,[17,21,30,39,221,224,318,320],['REGISTER','REGISTER','INVITE',200,200,'ACK','BYE',200]);
sig(10,[2,9,14,271,272],['INVITE',200,'ACK','BYE',200]);
assert.equal(trace(7,25).cseq,14935);
assert.deepEqual(['3001','3002'].map(u=>measured(3,u,'video').internalGaps),[0,0]);
assert.deepEqual([109,114].map(f=>capture[4].stun.find(p=>p.frame===f)?.useCandidate),[true,true]);
assert.equal(capture[5].stun.find(p=>p.frame===155)?.kind,'success');
assert.equal(capture[5].firstChannel,181);
assert.deepEqual(measured(3,'3001','audio').byPt,{'96':680,'120':30});
const qa = data.linkComparison;
const aud = data.recordings;
const trials = repeat.runs;
assert.ok(trials.every(t => t.ice_updates === 1));
const minDecoded = Math.min(...trials.flatMap(t=>Object.values(t.samples).map(s=>s.remoteFrames)));
export const chartSource = 'captures/analysis_summary.json, recordings.recording、muted_at_receiver 的 440 和 660 字段。每段 WAV 中央 0.6 秒的六段投影幅度均值，单位为 16 位 PCM 采样幅度。';
export const amplitude = ['440','660'].map(hz=>({
  name:hz+' Hz', values:[aud.recording[hz],aud.muted_at_receiver[hz]],
}));
const ci = 'https://github.com/Dony2050/bupt-sip-voip/actions/runs/';
const sections = ['验收流程','现场功能','环境与协作','系统实现','NAT 穿越','消息收发','结论'];
export const slides = [];
function page(part, title, subtitle, content, cues, sources) {
  const pictures = content.pictures || [];
  slides.push({section:sections[part],title,subtitle:subtitle.replace(/[。.]$/,''),...content,cues,
    sources:[...sources,...pictures.map(p=>p.name)]});
}
const table = (widths, rows, opts={}) => ({widths,rows,...opts});
const view = (picture, points) => ({pictures:[picture], points});
const report = '实验报告第 ';
page(0, '基于 PJSIP 的\n音视频 SIP 通信系统','北京邮电大学计算机学院\n计算机网络实验', {
  cover:true, pictures:[shot(6,'Windows 便携客户端用 VP8 建立的无代理视频通话，彩条为远端画面，右下角是本机的 Studio Cam 预览')],
  authors:'李宇星    2026110864\n林艺翔    2026110865',teacher:'指导教师    张海旸',date:'2026 年 12 月',
},[
  '林艺翔开场。两台软电话显示已接通时，怎样确认语音和图像确实送到了对方？我们先操作，再从报文中找答案。',
  '李宇星在另一端准备接听。封面截图来自 Windows 独立测试，使用虚拟源。'
],['《计算机网络实验》第四章 VoIP 讲义与线下验收流程',report+'3.2、4.2 节']);

page(0,'从现场通话到逐包复核','两人先接通分机，再解释客户端如何协商媒体、穿越网关和处理中断。',{
  table:table([206,482,480],[
    ['验收环节','两人配合演示','核对依据'],
    ['现场功能','测试回声、分机通话和无代理回拨','两个窗口的声音、图像和记录'],
    ['环境与协作','对照编译环境和分工讲解联调','构建清单、回归记录和便携包'],
    ['系统实现','跟踪来电、视频授权和静音','回调、媒体方向和录音幅度'],
    ['NAT 穿越','对照内外侧地址与最终媒体路径','注册响应、候选对和中继数据'],
    ['消息收发','从注册讲到拆线，再定位单向中断','14 份接口抓包和双端应用记录'],
  ]),foot:'文件编号 01 至 14 对应离线复核页的场景。# 后的数字是该文件内的帧号。'
},[
  '先在两个窗口确认不同的分机号、配置目录和实际监听端口，保留诊断页。若只有一台电脑，需说明采用同机双进程。',
  '现场运行和保存的抓包来自不同轮次。打开 docs/抓包复核.html，选择同一份文件，再定位具体帧。'
],['《计算机网络实验》线下当面验收流程','docs/验收与验证.md','docs/抓包索引.md']);

page(1,'主画面显示对端，画中画显示本机','3002 收到 3001 发来的 H.264 视频，窗口已解码 133 帧。',
  view(shot(1,'Windows 分机 3002 正在接收 640×480 的 Studio Cam 画面，本地预览为彩条'),[
    ['从语音开始','先拨 12345 检查回声，再由 3001 呼叫 3002。接听后双方轮流说话。'],
    ['接收与发送分开','抓包 09 的 #167 中，被叫先只接收视频。被叫开启发送后，#303 确认双向视频。'],
    ['只暂停图像','关掉视频发送，检查对端声音是否持续。再次开启时核对解码帧增量。'],
  ]),[
    '林艺翔演示，李宇星在接听端说明应答时的媒体选择。用耳机做真人通话，虚拟模式下只核对测试源和计数。',
    '图中测试片和彩条方向不同，便于发现误把本地预览贴到远端窗口的问题。画面上的 133 是解码累计值。WAV 输入时不外放，音量面板只调发送音量。'
  ],['release-windows/e2e_run_report.json',...files(9),report+'3.2、5.5 节']);

page(1,'拨号、按键和消息各有自己的去向','通话中可以切换页面。按键走已协商的 RTP 流，文字用独立的 SIP MESSAGE。',{
  pictures:[shot(2,'联系人与拨号盘，可发起语音或视频呼叫'),shot(3,'3001 和 3002 的双向会话，可查看消息发送状态')],
  captions:[
    ['联系人与拨号盘','选分机发起会话。通话中输入 58#，由另一端复述收到的三个按键。'],
    ['文字与记录','双向发送中文，切换联系人再返回。检查回执与原消息匹配，端口不同的直连记录各自保留。'],
  ],
},[
  '林艺翔分别演示通话历史、号码回拨、清除当前账号的记录和切换会话。使用专用演示账号，不清除个人数据。',
  '李宇星发回一条消息，再从第三分机发另一条。成功应答只说明消息请求已处理，不能说明人已读。拨号盘沿用 RFC 2833 名称。'
],['client/src/core/CallStorage.cpp','client/src/ui/MainWindow.cpp',...files(2,3,7),...rfc(3428,4733)]);

page(1,'从信令状态定位到实际媒体流','诊断页用 Call-ID 聚焦对话，再按 CSeq、请求方法与分支核对应答。',
  view(shot(4,'Windows 诊断页显示当前对话的 13 条记录与一条 INVITE 应答的关联信息'),[
    ['邀请是否成功','从 23 条中筛出 13 条记录，选中 INVITE 应答，核对原请求与 SDP。'],
    ['媒体是否到达','查看音视频收发计数与 SSRC，再看是否成功解码。无采样时显示未知。'],
    ['导出供复查','按当前筛选条件导出，隐藏鉴权、消息正文和 ICE 口令。抓包帧号另从接口文件读取。'],
  ]),[
    '演示选择对话、方法检索、清除筛选和导出。若筛选后找不到文字消息，切回所有对话按 MESSAGE 检索。',
    '本页为 Windows 窗口。应用序号与后面 Linux 抓包的帧号彼此独立。导出内容仍可能含网络地址，展示前需复核。'
  ],['client/src/core/SipTrace.cpp','client/src/ui/SipInspectorWidget.cpp','client/src/core/MediaStatsCollector.cpp']);

page(1,'无代理回拨要保留对端的实际端口','切换到直连模式后，双方交换界面显示的完整 SIP 地址。',
  view(shot(5,'macOS 账号和网络设置，提供 4 模式一键预设、编辑当前 STUN 目标并检查 Binding 结果'),[
    ['四模式快捷切换','顶栏与设置页一键切换本地双端、局域网跨设备、P2P 直连和北邮校内，自动探测本机 IPv4。'],
    ['再试历史回拨','抓包 02 中，3002 把消息发回 32867 端口，随后按这条记录重新发起语音。'],
    ['单独验证映射','设置页按当前输入异步探测。本次回环探测仅反映该套接字的映射。'],
  ]),[
    '保存当前测试设置，切换直连时先结束原通话。演示两端主题与历史独立，地址变化后重新复制当前 URI。',
    '抓包 10 的两端使用独立虚拟网卡。在 #2、#9、#14 和 #271、#272 中核对端点，实机还须排除无线隔离与防火墙影响。'
  ],['client/src/core/StunProbe.cpp','client/src/ui/SettingsDialog.cpp',...files(2,10)]);

page(2,'同一份客户端源码在三个系统上运行','C++17 与 Qt Widgets 实现界面，PJSIP 2.18 处理信令和媒体。',{
  table:table([232,395,541],[
    ['运行平台','构建与部署','实测范围'],
    ['Windows x64','MSVC 19.52、Qt 6.8.3','在中文路径中验证便携包和 7 个场景'],
    ['macOS arm64','Apple Clang、Qt 6.8.3','解压后跑 9 个场景，另测 Cocoa 直连'],
    ['Ubuntu 24.04','CMake、独立网络命名空间','9 个回环场景，3 种网络实验，另测容器'],
  ]),summary:'两个桌面平台都使用虚拟音视频源。Mac 的 Cocoa 直连由同一台机器上的两个进程完成。',
  foot:'应用提交 '+data.commit.slice(0,7)+'。Windows 构建 52251429996，Linux 构建及采集 52251429957。'
},[
  '林艺翔打开构建清单。Windows 保留插件、编解码器和运行库。中文目录曾导致 WAV 读取失败。启用进程 UTF-8 后，在同为代码页 1252 的环境通过。Mac 保留框架链接并使用临时签名。',
  '两端代码一致，平台依赖版本有差异。Mac 在 27.0.1 上运行，部署目标为 13.0。Windows 执行环境为 Server 2025，仍需在教室验证设备。'
],['release-windows/BUILD_VERIFICATION.txt','release-macos/README_macOS使用说明.txt',ci+'52251429996',ci+'52251429957','docs/windows-path/before.txt','docs/windows-path/after.txt']);

page(2,'两人怎样验证同一个通话操作？','李宇星负责协议栈与测试服务，林艺翔负责桌面交互、诊断和跨平台交付。',{
  table:table([206,482,480],[
    ['联调对象','李宇星','林艺翔'],
    ['账号与网络','生成注册、传输和 ICE 配置','校验输入，保存成功生效的配置'],
    ['通话状态','复制回调信息，报告接通和保持','按通话编号刷新按钮与当前对端'],
    ['音视频','连接媒体桥，反馈发送状态与帧','显示远端画面、本地预览和计数'],
    ['实验取证','运行呼叫中心，分析接口抓包','核对诊断页和便携目录的实测结果'],
  ]),summary:'主叫在代理通话中暂停视频。观察期间，被叫仍收到 75 个音频包，未收到新的视频包。'
},[
  '李宇星打开 SipTypes.h 说明配置和媒体样本。林艺翔展示 MainWindow 如何把动作回执变成界面状态。',
  '以抓包 03 对应的应用自动化记录为例。音频增量来自接收计数，停发后还需重新开启并验证解码继续增长。'
],['client/src/core/SipTypes.h','captures/e2e_run_report.json',report+'3.2、4.4 节']);

page(3,'同一次通话中，信令和媒体各走哪条路？','抓包 03 的 SIP 信令经过代理。通话建立后，两端通过协商好的端口直接交换音视频。',{
  architecture:true, foot:'此图对应普通代理呼叫。无代理时终端直接发送 SIP 请求。ICE 也可选择经 TURN 转发媒体。'
},[
  '林艺翔先看两侧的 Qt 页面。来电由工作线程复制信息，界面按引擎实例和通话编号复核。每个视频方向只保留一个待显示事件。',
  '李宇星讲中间的注册和代理。PJSIP 观察模块复制必要字段后返回 PJ_FALSE。PJSUA 管理单个通话槽，忙时返回 486，PJMEDIA 连接设备、编码器与网络。',
  '关闭时先断开控制连接，停止统计与探测，再结束录音与预览。协议栈停止回调后才释放接收对象。旧版曾在退出时访问已销毁的缓冲表，现由各连接自行缓冲。'
],['client/src/core/SipPacketSniffer.cpp','client/src/core/SipEngine.cpp','client/src/core/VideoFrameSink.cpp','server/sip_server/bupt_sip_server.py',...files(3,7)]);

page(3,'3001 静音后，录音里还剩谁的声音？','3001 输入 440 Hz 测试音，3002 输入 660 Hz。静音前后都由 3002 录制混音。',{
  chart:amplitude,chartTitle:'录音中的两种测试音幅度（PCM 采样值）',
  points:[
    ['音频如何进入通话','PJMEDIA 会议桥将本地输入送入通话端口，录音槽同时接收本地与对端声音。'],
    ['远端分量降至零','静音后，440 Hz 幅度从 '+aud.recording['440'].toFixed(2)+' 降到 0，660 Hz 仍有 '+aud.muted_at_receiver['660'].toFixed(2)+'。'],
    ['验证范围','测试音能区分音源。语音清晰度和声学回声仍需用真实设备试听。'],
  ],foot:'抓包 03 配套录音。每段取中央 0.6 秒，分别计算六个 100 ms 窗口的目标频率幅度，再求均值。'
},[
  '林艺翔展示静音、录音和播放。停发本地声音时仍可能存在 RTP 流量，不能用总包数代替声音测量。',
  '录音使用 16 kHz 单声道 PCM。另一项测试在录音中退出，检查 WAV 文件头、两个频率和历史记录是否保留。'
],[chartSource,'captures/call_recording_3001_3002.wav','captures/muted_3001.wav','captures/exit_recording.wav',report+'5.3 节']);

assert.equal(trace(11,5).branch,trace(12,5).branch);
assert.equal(trace(11,5).callId,trace(12,5).callId);
page(4,'同一条 REGISTER 穿过网关后换了源地址','抓包 11 和 12 的 Call-ID、CSeq '+trace(11,5).cseq+' 与顶层 Via 分支相同，可确定为同一次请求。',{
  table:table([231,332,605],[
    ['观察点','IP 与 UDP 来源','SIP 报文中的地址'],
    ['内侧 11 #5',trace(11,5).src,'Via 和 Contact 都写着终端的内侧地址'],
    ['外侧 12 #5',trace(12,5).src,'IP 来源改变，Via 仍保留 10.30.1.2'],
    ['响应 12 #6',trace(12,6).src,'401 写回 received=192.0.2.2 和 rport='+trace(12,6).rport],
    ['重试 12 #7',trace(12,7).src,'客户端更新 Contact，#8 确认注册成功'],
  ]),summary:'rport 帮助本次响应返回请求源。后续请求还要找到有效的注册绑定，媒体则要单独协商路径。',
  foot:'两台终端各经过一个独立的源地址转换网关。示例网段配置在隔离网络的虚拟接口上。'
},[
  '打开 11 和 12，按同一事务找 REGISTER。两个文件恰好都是第 5 帧，跨接口无法靠帧号配对。',
  '第二台终端由 10.30.2.2 映射到 198.51.100.2。3001 单独探测的 STUN 端口是 51706，不能填成 REGISTER 的源端口。'
],[...files(11,12),'captures/network/network_report.json',...rfc(3581,8489)]);

page(4,'拿到 TURN 地址，媒体也可能直达','普通 ICE 和强制中继各完成 8 次分配，最后选中的候选对不同。',
  {...view(shot(7,'Mac 诊断页逐流显示 ICE 候选类型，两路均选用 relay'),[
    ['抓包 04 选中直达路径','#109 和 #114 的检查携带提名标志。更新后的音频端口为 20822 和 20725，未见 ChannelData。'],
    ['抓包 05 选中中继','#43 分配地址，#155 证实通道绑定。从 #181 起共见 '+capture[5].channelData+' 个 ChannelData 包。'],
    ['抓包 12 经过双网关','两个客户端分别通过中继交换音视频。末次采样时，两端已解码 78 帧和 84 帧。'],
  ]),foot:'左图是另一次 Mac 测试。右侧端口、帧号和封装计数取自 Linux 接口抓包。'},
  [
    '按 host、srflx、relay 介绍主机、服务器反射与中继候选。STUN 用于探测和检查，ICE 选择可用地址对，TURN 负责转交媒体。',
    '04 的初始 SDP 音频端口是 45118，最终用 20822。05 中还看到 1169 个裸 RTP 包，同一负载可能从通道和转发两侧各看到一次。',
    '如果追问长通话，打开独立的 Mac 记录。末次采样位于 '+(endurance.samples.at(-1).ms/1000).toFixed(3)+' 秒。两端分别完成两次续注册，8 个 TURN 分配续期后在挂断时释放。此项使用服务日志与双端采样。'
  ],[...files(4,5,11,12),'docs/持续通话复验.md',report+'6.2 节',...rfc(8445,8656)]);

page(4,'一次 ICE 协商为何触发数百条 UPDATE？','代理看到了数百个不同的 CSeq，说明客户端反复生成了新请求。',{
  table:table([291,252,625],[
    ['Mac 实验','入站 UPDATE 数','可复核的结果'],
    ['修复前第一次','347','代理收到的响应含 343 个不同的 CSeq'],
    ['修复前第二次','364','代理收到的响应含 361 个不同的 CSeq'],
    ['修复后 '+trials.length+' 轮','每轮 1 条','每轮重新启动双端，末次各解码至少 '+minDecoded+' 帧'],
  ]),summary:'地址差异可能持续存在。程序每轮只自动更新一次，ICE 重新协商时再重置标记。',
  foot:'前两次为带调试改动的开发构建。复测使用最终便携版。仅统计代理接收请求的一跳。'
},[
  '李宇星打开 CMake 中对固定版本的调整。地址不同时，原始条件绕过了本轮已经发送的检查。更换上游代码后要重新审阅此处。',
  '自动 UPDATE 的限制不阻止用户发起保持或恢复。在抓包 04 中，#147 至 #150 是两跳的一轮请求与响应。'
],['docs/ice-baseline/','client/config/pj_ice_update.cmake','release-macos/ice_repeated.json',...files(4),...rfc(3311)]);

page(5,'注册成功后，用 12345 验证语音回程','本地呼叫中心先核对注册身份，再由语音分机应答邀请。',{
  table:table([234,375,559],[
    ['抓包与帧号','请求与结果','怎样理解'],
    ['01 #1 至 #4','REGISTER，401，再到 200','CSeq 从 '+trace(1,1).cseq+' 增至 '+trace(1,3).cseq+'，绑定 300 秒'],
    ['01 #5 至 #10','OPTIONS 和注销请求','信令检查成功，Expires 为 0 时移除绑定'],
    ['06 #7、#10、#14','INVITE、200、ACK','接受 PCMA，视频端口置 0，保留媒体行顺序'],
    ['06 #'+capture[6].echo.inbound+'、#'+capture[6].echo.returned,'首组匹配的回声','上下行载荷各 160 字节，使用独立的序号'],
  ]),summary:'提示音后找到 '+capture[6].echo.matched+' 对相同的音频载荷。周期测试音会重复，不能用首对匹配的时间差推算精确时延。',
  foot:'01 来自本地注册实验，06 来自另一次 IVR 呼叫。校内平台需使用现场获配的分机复验。'
},[
  '初次请求没有鉴权头。收到挑战后，客户端带鉴权信息提交新的注册请求。随后演示 01 的 #11 至 #20，说明新注册和退出注销。',
  '06 的 8 kHz G.711 A 律每个样本占一字节，160 字节对应 20 ms。服务端只提供语音，无共同音频格式时返回 488。'
],[...files(1,6),'server/sip_server/bupt_sip_server.py',...rfc(3261,3264)]);

page(5,'同一个 PT 96 在两通电话里代表不同编码','先找到本次 SDP 应答的媒体行和 rtpmap，再解释每条 RTP 流的载荷。',{
  table:table([263,255,321,329],[
    ['场景','应答帧','语音格式与时钟','视频格式与时钟'],
    ['02 无代理','#8','PT 96   Opus 48 kHz','PT 102  VP8 90 kHz'],
    ['03 代理','#24','PT 96  Speex 16 kHz','PT 97  H.264 90 kHz'],
    ['06 语音应答端','#10','PT 8  PCMA 8 kHz','端口为 0，拒绝视频'],
    ['08 TCP 信令','#221','PT 0  PCMU 8 kHz','纯语音回声'],
  ]),summary:'02 直接邀请 60603 端口，无注册请求。08 的 SIP 走 TCP，语音仍走 UDP。',
  foot:'PT 是 RTP 载荷类型。时钟频率用于解释时间戳，不能直接读成视频帧率。'
},[
  '从 02 的 #1、#8、#13 到 #254、#255 讲直连建立与拆线。3002 从历史发起的语音回拨在 #262。',
  '08 中，3002 的 Contact 声明端口 35449，#30 却沿已建立的 TCP 连接发往 44415。#221 的 Contact 保留 transport=tcp，#224 为 ACK，#318 和 #320 确认该次回声通话拆线。'
],[...files(2,3,6,8),...rfc(3550,8866)]);

page(5,'代理两侧为何各有一条 200 OK？','抓包 03 里同一次邀请经过两跳，代理按 Via 转回响应，并用 Record-Route 留在后续路径上。',{
  ...view(shot(8,'离线页按抓包文件与对话筛选后，定位 03 的 INVITE 及对应应答'),[
    ['请求到达被叫','#13 到达代理。#15 增加一层 Via，转给 3002。#17 和 #18 传回振铃。'],
    ['成功应答返回','#23 从被叫返回，带两层 Via。代理移去自身的一层，#24 到达主叫。'],
    ['确认与结束','#29 和 #30 转交 ACK。#2439 与 #2440 转交 BYE，#2441 与 #2442 逐跳确认。'],
  ]),foot:'在离线复核页选择 03，按 Call-ID 筛选后点击请求帧。可下载原始文件并在 Wireshark 中逐层核查。'
},[
  '把 #13 和 #15 的源端口、顶层分支与下层 Via 对照。#14 和 #16 分别是两个 100 Trying。',
  '成功 INVITE 的 ACK 使用新分支，按路由集转发。应答的 200 单独没有方法含义，必须看 CSeq 所属请求。'
],[...files(3),'docs/抓包复核.html#03',report+'4.3 节',...rfc(3261)]);

const s03 = streamRows(capture[3].streams,1).sort((a,b)=>a.kind.localeCompare(b.kind));
const port = addr => addr.split(':').at(-1);
const hex = id => id.toString(16).toUpperCase().padStart(8,'0');
const tones = s03.flatMap(s=>s.events);
assert.equal(tones.map(t=>t.digit).join(''),'58#');
page(5,'四条 RTP 流分别来自哪一端？','抓包 03 用协商端口、方向和同步源标识 SSRC 区分媒体。四条流共记录 '+capture[3].rtpPackets+' 个裸 RTP 包。',{
  table:table([188,244,252,140,137,207],[
    ['发送端','源端口 / 目标端口','SSRC（十六进制）','首帧','包数','末次抖动'],
    ...s03.map(s => [s.user+' '+kind(s.kind),port(s.src)+' / '+port(s.dst),hex(s.ssrc),'#'+s.first,fmt(s.packets),s.finalJitterMs.toFixed(4)+' ms']),
  ],{right:[3,4,5]}),
  summary:'相邻语音包 #31 和 #37 的时间戳相差 320，按 16 kHz 换算为 20 ms。视频包 #50、#51、#55、#56 共用同一个时间戳，只有最后一包的 M 位为 1。',
  foot:'末次抖动由抓包到达间隔估计。接收端的 RTCP 报告使用自己的采样时刻和时钟单位。'
},[
  '在 Wireshark 过滤 rtp.ssrc == 0x6a31b371，#31 起的 710 包含 680 个语音包和 30 个电话事件包。',
  '在 #2443 找到同一 SSRC 的接收报告，抖动为 9 个时钟单位，约 0.563 ms。它与表中最后的接口估计值来自不同位置。',
  '本轮四路 RTP 全程均无缺号；单点观测无法证明是否丢包，稍后用 13、14 的两个接口给出可配对的丢包证据。'
],[...files(3),'captures/analysis_summary.json 中 03 的 streams 和 rtcp 字段',report+'5.1、5.2 节',...rfc(3550,6184)]);

page(5,'保持、文字与按键如何区分？','同一通电话里，保持沿用邀请对话，文字另起事务，按键共享音频 RTP 流。',{
  table:table([160,282,271,455],[
    ['操作','帧号（抓包 03）','CSeq、方法或 PT','可见变化'],
    ['建立',...sip03(13,24,29),'双方均为 sendrecv'],
    ['文字','284 至 292','MESSAGE','两条消息各有自己的 Call-ID'],
    ['按键 58#','295 至 398','PT 120','30 个包对应 3 个电话事件'],
    ['保持',...sip03(1413,1427,1434),'主叫 sendonly，被叫 recvonly'],
    ['恢复',...sip03(1477,1487,1494),'双方恢复 sendrecv'],
  ]),foot:'建立、保持和恢复按主叫所在一跳列出 INVITE、200、ACK 的帧号。CSeq 数值属于同一发送方。'
},[
  'MESSAGE 的两跳响应分别在 #286、#287 和 #291、#292。选择原 INVITE 的 Call-ID 后，这两组文字消息会被筛掉。',
  '按键 5、8、# 的首帧分别为 #295、#326、#367。每个事件发 10 包，结束位出现三次。持续时间为 2560 个时钟单位，即 160 ms。',
  '恢复后还要看双端音频和解码计数。停止一种媒体的发送与整通电话保持是两种操作。'
],[...files(3),report+'4.4、5.2 节',...rfc(3428,4733)]);

page(5,'撤销、拒接和忙线怎样结束邀请？','抓包 07 记录三种未接通的呼叫。只有把响应与请求方法配对，才能解释状态码。',{
  table:table([250,294,624],[
    ['触发方式','关键帧','结果'],
    ['主叫在振铃时撤销','#25 至 #28','CANCEL 收到 200，撤销请求成功'],
    ['原邀请结束','#29 至 #32','INVITE 收到 487，两跳分别确认 ACK'],
    ['被叫明确拒接','#39 至 #42','603 Decline，主叫之后可以重拨'],
    ['第三分机呼入','#216 至 #222','486 Busy Here，原通话继续收发媒体'],
  ]),summary:'INVITE 和 CANCEL 的 CSeq 数值都是 14935。只看数字会把撤销成功误读成接听成功。'
},[
  '用过滤器 sip.CSeq.seq == 14935 同时找出两类请求，检查 CSeq 方法。#26 和 #28 属于撤销，#29 和 #31 属于邀请。',
  '第三端来电时，确认原会话的音频仍在增长。再看 3003 的文字消息是否误入 3002 的聊天窗口。'
],[...files(7),'captures/e2e_run_report.json 中 lifecycle 场景',...rfc(3261)]);

const flow09 = read('docs/媒体时间轴.json').files['09_voice_to_video'];
assert.equal(flow09.sha256,capture[9].sha256);
const target = capture[9].streams.findIndex(s=>s.user==='3002'&&s.kind==='video');
const frames = flow09.tracks[target];
const pause = frames.slice(1).reduce((best,b,i)=>{
  const a=frames[i], us=b[1]-a[1];
  return us>best.us?{a,b,us}:best;
},{us:0});
const others = flow09.tracks.map(rows=>rows.filter(r=>r[0]>pause.a[0]&&r[0]<pause.b[0]).length);
const audioCount = capture[9].streams.reduce((sum,s,i)=>sum+(s.kind==='audio'?others[i]:0),0);
const returnVideo = others[capture[9].streams.findIndex(s=>s.user==='3001'&&s.kind==='video')];
assert.deepEqual([pause.a[0],pause.b[0],pause.a[2],pause.b[2],pause.us],[608,1560,31,32,5783275]);
sig(9,[22,160,167,296,303,667,1154],[200,'INVITE',200,'INVITE',200,'INVITE',200]);
assert.deepEqual([167,667,1154].map(f=>trace(9,f).sdp[1].direction),Array(3).fill('recvonly'));
assert.equal(trace(9,167).sdp[1].port,20072);
assert.equal(trace(9,303).sdp[1].direction,'sendrecv');
page(5,'停发近 6 秒，视频序号为什么仍连续？','抓包 09 记录了语音升级视频、被叫暂停画面，以及双方分别保持和恢复的过程。',{
  ...view(shot(14,'同一时间轴对照四路 RTP，被叫视频两包相隔 5783.275 毫秒，其他三路仍有数据'),[
    ['先查发送许可','被叫在 #167 选择只收画面。用户主动发图后，#303 应答双向视频。'],
    ['查看停发前后两包','#608 和 #1560 相隔 '+(pause.us/1000).toFixed(3)+' ms，序号从 31 增至 32，未跳号。'],
    ['对照同一通话的其他流','期间仍有 '+audioCount+' 个音频包和 '+returnVideo+' 个反向视频包。长间隔与主动停发相符。'],
  ]),foot:'离线页选择 09 的 3002 视频。横轴为抓包点的到达时间，每格 100 ms。逐包数据可回到 Wireshark 复查。'
},[
  '林艺翔打开时间轴，切换到 3002 视频，点上一包和下一包，对照序号和到达时间。再点 #667 和 #1154 查看被叫在恢复后只接收视频。',
  '李宇星说明音频由 3001 发出 260 包、3002 发出 266 包。视频时钟为 90 kHz。媒体时间戳与网络到达时刻使用不同的时基。',
  '不能从一段空白推出传输丢包。下一页对比两侧同时抓到的受控中断。'
],[...files(9),'docs/抓包复核.html#09/media/3002/video','docs/媒体时间轴.json',report+'5.5 节']);

const missed = qa.streams.find(s => s.kind==='audio' && s.user==='3002');
const fraction = (100*missed.unmatched/missed.sent).toFixed(2);
const rr = f=>capture[14].rtcp.find(block=>block.frame===f&&block.reports?.some(r=>r.ssrc===missed.ssrc))
  .reports.find(r=>r.ssrc===missed.ssrc);
assert.deepEqual([missed.firstAbsent.sequence,missed.lastAbsent.sequence,missed.unmatched],[32592,32743,152]);
assert.deepEqual([rr(819).fraction256,rr(1707).fraction256,rr(1707).cumulativeLost],[150,0,missed.unmatched]);
page(5,'中断时，只有 3002 发出的媒体出现缺包','从 3002 到 3001 的链路受控中断 '+qa.application.durationMs+' ms。分流后按完整 RTP 数据报逐包配对。',{
  table:table([294,218,196,226,234],[
    ['数据方向','媒体','发送包数','接收包数','未匹配包数'],
    ...streamRows(qa.streams,-1).map(s=>[s.user+' 发给 '+(s.user==='3002'?'3001':'3002'),kind(s.kind),fmt(s.sent),fmt(s.received),fmt(s.unmatched)]),
  ],{right:[2,3,4]}),
  summary:'受影响的语音流全程缺包率为 '+fraction+'%。接收端的 RTCP 报告按区间计算，#819 为 58.59%。#1707 的区间丢失率已回到 0，累计仍少 152 包。',
  foot:'抓包 13 与 14 来自同一次通话的两侧。链路恢复后，接收端又解码了 '+qa.application.decodedAfter+' 帧视频。'
},[
  '从 13 找到发送时连续的音频序号 32592 至 32743，再在 14 查找前后边界。反向媒体正常，客户端保持在原通话内。',
  '14 中两条 SR 的第一个报告块在 UDP 载荷偏移 28 处。跳过四字节的音频 SSRC，比较 96 00 00 98 与 00 00 00 98。首字节表示区间比例，后面三个字节是累计数。',
  '150 除以 256 得约 58.59%。RTCP 报告区间和整通电话的分母不同。打开 14 的 3002 音频，对照 09 的视频，前者从 32591 跳到 32744，后者序号连续。'
],[...files(9,13,14),'captures/analysis_summary.json 中 linkComparison 字段',report+'6.4 节',...rfc(3550)]);

page(6,'哪些结论还需要在教室确认？','桌面程序与隔离网络分别完成了功能验证，现场还要检查真实设备和校园网。',{
  closing:true,points:[
    ['校内呼叫中心','使用获配账号注册，按当日指定短号测试回声，再进行分机互拨。保留实际响应与帧号。'],
    ['两台实体电脑','戴耳机试双向语音，切换摄像头，检查双向收发。交换实际地址，核对跨机回拨与网络策略。'],
    ['按一次通话复核','记录 Call-ID、编码和选中路径。对照双端声音、解码帧和拆线结果，保留失败与重试记录。'],
  ],foot:'本地服务使用教学凭据，信令和媒体未加密。仅用于受控实验网络。'
},[
  '两人可用 docs/现场记录表.html 离线填写实际网络、系统、设备和结果，导出后核对文件。讲义中的地址与短号由课程现场确认。',
  '如需复查，打开离线页和 Wireshark。现场没有校园网时，只展示本地实验，并明确留下校内项目待测。'
],['docs/现场记录表.html','docs/现场记录表.md','docs/验收与验证.md',report+'7.2 节']);
assert.equal(slides.length,22);
if (process.argv[1]===fileURLToPath(import.meta.url)) {
  console.log('Verified',slides.length,'slides. Capture run',data.runId,'Windows',win.runId,'revision',data.commit);
}
