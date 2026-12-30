// 严格按照《计算机网络实验》线下当面验收流程（5 项核心环节）编排的答辩讲稿。
// 所有抓包帧号、流量统计、音频幅度与桌面实测指标均从仓库原始清单实时读取并断言校验。
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const root = fileURLToPath(new URL('../', import.meta.url));
const read = p => JSON.parse(readFileSync(join(root, p), 'utf8'));
const data = read('captures/analysis_summary.json');
const repeat = read('release-macos/ice_repeated.json');
const desktop = read('docs/桌面发行校验.json');
const capLive = read('docs/抓包实测.json');
const lanLive = read('docs/局域网注册实测.json');
const macNew = read('release-macos/verification/e2e_run_report.json');
const winNew = read('release-windows/verification/e2e_run_report.json');
const iceNew = read('release-macos/verification/ice_repeated.json');
const winVm = read('release-windows/verification/local_dual_vm.json');
const macOpen = read('release-macos/verification/mac_open.json');
const p2pDesk = read('docs/p2p-interop/desktop.json');
const p2pVideo = read('docs/p2p-interop/video/interop.json');
const p2pMacFirst = read('docs/p2p-interop/mac-first/interop.json');

const capture = [null, ...Object.values(data.captures).sort((a,b) => a.filename.localeCompare(b.filename))];
assert.equal(String(data.runId), '52271168766');
assert.equal(repeat.commit, data.commit);
assert.equal(desktop.macos.commit, desktop.windows.commit);
assert.equal(desktop.macos.commit.slice(0,7), '529ffc6');
assert.equal(desktop.windows.releaseTag, 'v2.1.0');
assert.equal(String(desktop.windows.runId), '52468540702');
assert.equal(Object.keys(desktop.windows.files).length, 54);
assert.equal(Object.keys(read('release-macos/mach-o.json')).length, 11);
assert.equal(macNew.commit, desktop.macos.commit);
assert.equal(winNew.commit, desktop.windows.commit);
assert.equal(iceNew.commit, desktop.macos.commit);
assert.equal(capLive.commit, desktop.macos.commit);
assert.equal(lanLive.commit, desktop.macos.commit);
assert.ok(capLive.macLocal.passed && capLive.macLocal.frames === 13 && capLive.windowsLocal.frames === 37);
assert.ok(lanLive.passed && lanLive.calls.length === 2);
assert.ok(iceNew.runs.length === 10 && iceNew.runs.every(r => r.ice_updates === 1));
assert.ok(winVm.passed && winVm.singleFileOnly && winVm.extractedOnFirstRun && winVm.reusedCache);
assert.ok(macOpen.passed && macOpen.ivr.confirmed);
assert.ok(p2pDesk.passed && p2pDesk.commit === desktop.macos.commit && p2pDesk.macResponse === 180);
assert.equal(p2pMacFirst.calls.length, 14);
assert.equal(p2pMacFirst.reproductions.length, 2);
assert.equal(p2pVideo.calls.length, 2);
assert.equal(capture.length, 15);

for (const c of capture.slice(1).concat(Object.values(data.recordings))) {
  assert.equal(createHash('sha256').update(readFileSync(join(root,'captures',c.filename))).digest('hex'), c.sha256, c.filename);
}
const mac = read('release-macos/e2e_run_report.json');
const win = read('release-windows/e2e_run_report.json');
const endurance = read('release-macos/long-call/result.json');
assert.equal(endurance.binarySha256, mac.binarySha256);
assert.ok(endurance.passed && endurance.updates === 1 && endurance.samples.at(-1).ms >= 630000);
assert.deepEqual(Object.values(endurance.registrationSeconds), [[300,300,300],[300,300,300]]);
assert.equal(repeat.binarySha256, mac.binarySha256);
assert.equal(repeat.runs.length, 10);
assert.equal(new Set(repeat.runs.map(call => call.callId)).size, 10);
assert.equal(win.commit, data.commit);
assert.equal(String(win.runId), '52271168714');
assert.equal(mac.commit, data.commit);

const rfc = (...ids) => ids.map(id => 'https://www.rfc-editor.org/rfc/rfc' + id + '.html');
const files = (...ids) => ids.map(i => 'captures/' + capture[i].filename);
const imageDir = join(root, 'docs/screenshots');
const shot = (n, alt) => {
  const names = readdirSync(imageDir).filter(f => f.startsWith(String(n).padStart(2,'0') + '_') && f.endsWith('.png'));
  assert.equal(names.length, 1);
  return {name: 'docs/screenshots/' + names[0], path: join(imageDir, names[0]), alt};
};
const asset = (rel, alt) => {
  const full = join(root, rel);
  readFileSync(full);
  return {name: rel, path: full, alt};
};
const trace = (n, f) => {
  const packet = capture[n].sip.find(p => p.frame === f);
  assert.ok(packet, '找不到 SIP 报文 ' + n + ' #' + f);
  return packet;
};
const fmt = x => String(x);
const kind = k => k === 'audio' ? '语音' : '视频';
const streamRows = (streams, order) => [...streams].sort((a,b) =>
  (order * (Number(a.user) - Number(b.user))) || a.kind.localeCompare(b.kind));
const measured = (n, user, k) => capture[n].streams.find(s => s.user === user && s.kind === k);
const sig = (n, frames, methods) => assert.deepEqual(
  frames.map(f => { const p = trace(n, f); return p.status || p.method; }), methods);

sig(1, [1,2,3,4,5,6], ['REGISTER',401,'REGISTER',200,'OPTIONS',200]);
sig(2, [1,8,13,298,299,304,306], ['INVITE',200,'ACK','BYE',200,'MESSAGE','INVITE']);
sig(3, [13,15,23,24,29,30,1410,1472,2416,2417,2419,2424],
  ['INVITE','INVITE',200,200,'ACK','ACK','INVITE','INVITE','BYE','BYE',200,200]);
sig(3, [286,287,288,289,291,292,293,294], ['MESSAGE','MESSAGE',200,200,'MESSAGE','MESSAGE',200,200]);
sig(4, [145,146,147,148], ['UPDATE','UPDATE',200,200]);
sig(6, [7,10,14], ['INVITE',200,'ACK']);
sig(7, [25,26,27,28,29,30,31,32,39,41,196,198], ['CANCEL',200,'CANCEL',200,487,'ACK',487,'ACK',603,603,486,486]);
sig(8, [18,22,31,40,210,214,295,297], ['REGISTER','REGISTER','INVITE',200,200,'ACK','BYE',200]);
sig(9, [22,161,168,319,326,673,1162], [200,'INVITE',200,'INVITE',200,'INVITE',200]);
assert.equal(trace(11,5).branch, trace(12,5).branch);
assert.equal(trace(11,5).callId, trace(12,5).callId);
assert.equal(capture[5].stun.find(p => p.frame === 163)?.kind, 'success');
assert.equal(capture[5].firstChannel, 181);
assert.deepEqual(measured(3,'3001','audio').byPt, {'96':675,'120':30});

const qa = data.linkComparison;
const aud = data.recordings;
const trials = repeat.runs;
const minDecoded = Math.min(...trials.flatMap(t => Object.values(t.samples).map(s => s.remoteFrames)));
const maxDecoded = Math.max(...trials.flatMap(t => Object.values(t.samples).map(s => s.remoteFrames)));
const newIceFrames = iceNew.runs.flatMap(t => Object.values(t.samples).map(s => s.remoteFrames));
const newIceMin = Math.min(...newIceFrames), newIceMax = Math.max(...newIceFrames);
const p2p180Min = Math.min(...p2pMacFirst.calls.map(c => c.observed180Ms));
const p2p180Max = Math.max(...p2pMacFirst.calls.map(c => c.observed180Ms));
const deskVideo = p2pDesk.calls.find(c => c.video);
const lanVideo = lanLive.calls.find(c => c.video);
assert.ok(deskVideo && deskVideo.last.mac.remoteFrames === 52 && deskVideo.last.win.remoteFrames === 88);
assert.ok(lanVideo && lanVideo.last.mac.remoteFrames === 52 && lanVideo.last.win.remoteFrames === 82);

const flow09 = read('docs/媒体时间轴.json').files['09_voice_to_video'];
assert.equal(flow09.sha256, capture[9].sha256);
const target09 = capture[9].streams.findIndex(s => s.user === '3002' && s.kind === 'video');
const frames09 = flow09.tracks[target09];
const pause09 = frames09.slice(1).reduce((best,b,i) => {
  const a = frames09[i], us = b[1] - a[1];
  return us > best.us ? {a,b,us} : best;
}, {us:0});
const others09 = flow09.tracks.map(rows => rows.filter(r => r[0] > pause09.a[0] && r[0] < pause09.b[0]).length);
const audioCount09 = capture[9].streams.reduce((sum,s,i) => sum + (s.kind === 'audio' ? others09[i] : 0), 0);
const returnVideo09 = others09[capture[9].streams.findIndex(s => s.user === '3001' && s.kind === 'video')];
assert.deepEqual([pause09.a[0], pause09.b[0], pause09.a[2], pause09.b[2], pause09.us], [601, 1586, 28, 29, 5980452]);

const missed = qa.streams.find(s => s.kind === 'audio' && s.user === '3002');
const fraction = (100 * missed.unmatched / missed.sent).toFixed(2);
const rr = f => capture[14].rtcp.find(b => b.frame === f && b.reports?.some(r => r.ssrc === missed.ssrc))
  .reports.find(r => r.ssrc === missed.ssrc);
assert.deepEqual([missed.firstAbsent.sequence, missed.lastAbsent.sequence, missed.unmatched], [12804, 12973, 170]);
assert.deepEqual([rr(794).fraction256, rr(1743).fraction256, rr(1743).cumulativeLost], [168, 0, missed.unmatched]);

export const chartSource = 'captures/analysis_summary.json, recordings.recording、muted_at_receiver 的 440 和 660 字段。每段 WAV 中央 0.6 秒的六段投影幅度均值，单位为 16 位 PCM 采样幅度。';
export const amplitude = ['440','660'].map(hz => ({
  name: hz + ' Hz', values: [aud.recording[hz], aud.muted_at_receiver[hz]],
}));

const s03 = streamRows(capture[3].streams, 1).sort((a,b) => a.kind.localeCompare(b.kind));
const port = addr => addr.split(':').at(-1);
const hex = id => id.toString(16).toUpperCase().padStart(8,'0');
const ci = 'https://github.com/Dony2050/bupt-sip-voip/actions/runs/';
const sections = ['验收目录','一、系统功能','二、环境与协作','三、架构与技术','四、内网穿透','五、消息收发'];
export const slides = [];
function page(part, title, subtitle, content, cues, sources) {
  const pictures = content.pictures || [];
  slides.push({
    section: sections[part], title, subtitle: subtitle.replace(/[。.]$/, ''), ...content, cues,
    sources: [...sources, ...pictures.map(p => p.name)],
  });
}
const table = (widths, rows, opts = {}) => ({widths, rows, ...opts});
const view = (picture, points) => ({pictures: [picture], points});
const report = '实验报告第 ';

// ============================================================================
// 封面与汇报目录（紧扣《计算机网络实验》5 项线下验收流程）
// ============================================================================
page(0, '基于 PJSIP 的\n音视频 SIP 通信系统', '北京邮电大学计算机学院\n计算机网络实验 · 课程验收汇报', {
  cover: true,
  pictures: [shot(6, 'Windows 便携客户端用 VP8 建立的无代理视频通话，远端彩条与本地 Studio Cam 画中画')],
  authors: '李宇星    2026110864\n林艺翔    2026110865',
  teacher: '指导教师    张海旸',
  date: '2026 年 12 月',
}, [
  '林艺翔开场介绍项目 BUPT-SipPhone：基于 PJSIP 2.18 与 Qt 6 实现跨平台音视频 SIP 客户端，配套 Python 呼叫中心服务端与抓包分析工具。',
  '本次汇报严格按照课程线下验收流程的五项要求依次展开：功能展示、开发环境与小组协作、系统架构与核心技术、内网穿透技术、网络消息收发过程。',
], ['course_materials/04_验收流程.png', 'course_materials/03_评分标准.jpg', report + '1.1 节']);

page(0, '汇报目录：紧扣五项线下验收流程', '逐项回应课程验收要求，结合跨平台程序现场演示与 14 份原始接口抓包分析', {
  table: table([246, 562, 360], [
    ['验收流程环节', '本组汇报与现场展示重点', '对应页码'],
    ['1. 系统功能展示', '语音通话、视频通信、五页图形界面、消息/按键/录音与诊断', '第 3–6 页'],
    ['2. 开发环境与协作', '三平台编译构建、单文件打包、统一分工与跨系统联调实测', '第 7–9 页'],
    ['3. 系统架构与技术', '分层软件架构、PJSIP 模块分发、媒体桥管线与静音定量验证', '第 10–13 页'],
    ['4. 内网穿透技术', '双 SNAT 对称路由、STUN/ICE/TURN 提名对比与 UPDATE 修复', '第 14–16 页'],
    ['5. 网络消息收发', '注册鉴权、代理两跳时序、RTP/RTCP、会话控制与双点中断恢复', '第 17–20 页'],
  ]),
  foot: '对标 A 档评分标准：实现视频等复杂通信、自研 Qt 图形界面、深入抓包分析并支持双端现场验收。',
}, [
  '本页直接对应课程验收流程 1 至 5 项，方便老师按顺序核查每项指标。',
  '汇报结束后即刻切入现场演示：支持单机按需双开、局域网代理与跨机 P2P 直连，并配套 6 页图文手册与离线抓包复核页。',
], ['course_materials/04_验收流程.png', 'docs/验收与验证.md', 'output/pdf/现场验收操作手册.pdf']);

// ============================================================================
// 一、现场两位同学展示系统的所有功能（语音、视频、界面、其他功能）
// ============================================================================
page(1, '一、功能展示：自研五页界面与四模式引导', '基于 Qt 6 Widgets 从零构建图形界面，支持单窗口按需双开与三步场景引导', {
  ...view(asset('docs/acceptance/local.png', '客户端通话页展示四模式切换、右侧三步通话配置、默认配置与演示分机速查'), [
    ['五页功能与双主题', '内置通话舞台、拨号与联系人、即时消息、网络诊断、账号设置五页，支持深浅主题切换。'],
    ['按需双开免脚本', '单窗口启动不预启服务；选「本地双端」自动拉起内嵌 BUPT-LocalSIP 与 3002 副窗口。'],
    ['四模式三步引导', '覆盖本地双端、局域网、P2P 直连与校内平台；右侧标签仅预览不误切，3001–3006 分角色。'],
  ]),
  foot: 'v2.1.0（529ffc6）实测界面。本地 5060 占用自动换端口，3002 默认用 Studio Cam 与空声卡防硬件冲突。',
}, [
  '林艺翔现场打开客户端，展示五页导航栏、深浅主题与顶栏四模式切换。点击右侧配置标签显示「预览 · 未切换」，不会误改当前账号。',
  '演示单机启动：右上角选「本地双端」后自动启动回环服务与 3002 窗口，重选直接唤回既有副窗口，切换模式或退出主窗口同步回收资源。',
], ['client/src/ui/MainWindow.cpp', 'client/src/core/SceneGuide.cpp', 'client/src/ui/LocalDualSession.cpp', report + '2.4 节']);

page(1, '一、功能展示：双向语音与 H.264/VP8 视频', '覆盖 12345 语音回声、代理分机互拨、无代理 P2P 直连及语音中途升级视频', {
  ...view(shot(1, 'Windows 分机 3002 接收 640×480 的 H.264 视频画面，右下角显示本地彩条画中画'), [
    ['全模式语音通信', '支持 Opus 与 G.711 等编码；可拨 12345 验回声、经代理互拨或 P2P 直连。'],
    ['视频与按需升级', '支持 H.264/VP8 双向视频（640×480）及画中画预览；语音升级视频时被叫默认仅收，授权才发。'],
    ['精细化通话控制', '支持独立停发视频（语音不中断）、静音、本地/远端保持与恢复、占线回 486 及视频源切换。'],
  ]),
  foot: '左图为 Windows 便携版代理视频通话（已解码 162 帧），远端 Studio Cam 与本地彩条区分防错绑。',
}, [
  '林艺翔与李宇星现场配合演示：先拨 12345 验证回声，再由 3001 发起语音呼叫 3002，通话中升级视频并确认接收方主动授权后才开启本地画面。',
  '演示通话中仅暂停视频发送（语音持续）、切换静音与保持恢复，并说明画中画可随时切换实体摄像头、Studio Cam 与彩条源。',
], ['release-windows/e2e_run_report.json', ...files(2, 3, 6, 9), report + '3.2、5.5 节']);

page(1, '一、功能展示：消息、DTMF 按键与本地录音', '扩展实现多账号联系人管理、RFC 4733 电话事件、双向中文消息与混音 WAV 录音', {
  pictures: [
    shot(2, '联系人与拨号盘界面，支持分机速拨、通话历史回拨与 DTMF 按键发送'),
    shot(3, '3001 与 3002 双向即时消息会话界面，显示每条消息的送达回执'),
  ],
  captions: [
    ['联系人、历史与 DTMF 按键', '按账号隔离联系人与历史记录，保留直连实际端口以便回拨；通话中输入 58# 经 RFC 4733 准确还原。'],
    ['SIP MESSAGE 与混音录音', '双向中文即时消息按唯一标识追踪 200 回执；支持 16 kHz PCM16 混音录音与防覆盖保护。'],
  ],
  foot: '抓包 02、03、07 已验证跨端口直连回拨、独立 Call-ID 消息、30 个按键事件包及录音中安全退出。',
}, [
  '林艺翔演示联系人管理、历史回拨与通话中输入 58# 按键，李宇星在收端核对识别出的三个按键并互发中文消息。',
  '说明多账号隔离：不同模式下的同名分机数据独立存储；点击录音可录制双端混音 WAV，重复开始或目标已存在时拒绝覆盖。',
], ['client/src/core/CallStorage.cpp', ...files(2, 3, 7), ...rfc(3428, 4733), report + '2.4、5.2、5.3 节']);

page(1, '一、功能展示：内置实时抓包与离线诊断复核', '诊断页整合实时 QoS 质量曲线、本地 SIP 实时抓包时序图、中文协议解读与 pcapng 导出', {
  ...view(asset('docs/acceptance/capture-windows.png', 'Windows v2.1.0 诊断页展示内置实时网络抓包、SIP 呼叫时序梯形图、中文解读与 pcapng 导出'), [
    ['内置实时抓包与时序', '支持自动选卡（lo0 / Npcap / 以太网）捕获本机 SIP 报文，实时绘制呼叫时序并附简明中文解读。'],
    ['SDP 定位与一键导出', '点击箭头即查看脱敏原文并定位 SDP 音视频端口；支持一键导出标准 pcapng 供 Wireshark 核验。'],
    ['QoS 监控与离线复核', '500 ms 采样 RTT/抖动/码率与 ICE 路径；配套 14 份抓包离线复核页（48 条 TShark 复核过滤式）。'],
  ]),
  foot: 'v2.1.0 实测：macOS lo0 抓 13 帧、Win Npcap 抓 37 帧、跨系统直连双端各 15 帧，均与导出 pcapng 核对一致。',
}, [
  '林艺翔在通话前点击「网络抓包 -> 开始抓包」，现场打通一通电话再返回诊断页，展示自动绘制的 INVITE/100/180/200/ACK/BYE 时序箭头、中文说明和 SDP 媒体端口定位，并可一键导出 pcapng 文件。',
  '说明应用层监控、内置抓包与离线 14 份原始接口抓包的互补关系：48 条离线过滤式均由 TShark 4.6.9 逐条复核，精确匹配 13,368 条 RTP 记录。',
], ['docs/抓包实测.json', 'client/src/core/SipTrace.cpp', 'client/src/ui/SipInspectorWidget.cpp', 'docs/抓包复核.html', report + '2.5、3.4 节']);

// ============================================================================
// 二、讲解开发环境和小组协作方法
// ============================================================================
page(2, '二、开发环境与协作：三平台构建与部署体系', '统一基于 C++17、Qt 6.8.3 与 PJSIP 2.18（提交 bd4a7189）完成跨平台构建与验证', {
  table: table([202, 430, 536], [
    ['运行平台', '开发环境与核心依赖', '打包部署与自动化验证'],
    ['Windows x64', 'VS 2022 (MSVC)、CMake + Ninja、vcpkg、Qt 6.8.3、PyInstaller 6.16.0', '54 文件便携包 + .NET 单文件 EXE（内嵌本地服务），进程 UTF-8 清单过中文路径 7 场景'],
    ['macOS arm64', 'Xcode Clang、CMake、Qt 6.8.3、静态 OpenH264 / libvpx / Opus', '11 个 arm64 Mach-O 独立应用包 + 临时签名，9 场景、10 轮 ICE、系统启动与 Cocoa 双开'],
    ['Ubuntu 24.04', 'GCC / CMake、Qt 6、Python asyncio 服务端、coturn、dumpcap', '隔离网络命名空间 9 回环场景 + 3 独立拓扑 14 份抓包，TShark 4.2.2/4.6.9 复算'],
  ]),
  summary: 'Windows 经 vcpkg 集成 SDL2/OpenH264/libvpx/Opus，三平台共享 config_site.h；抓包基线 03b6aec，桌面发布 v2.1.0（529ffc6）。',
  foot: 'Linux 采集 CI 52271168766，Windows v2.1.0 构建 CI ' + desktop.windows.runId + '，支持 scripts/verify_desktop.py 离线核验。',
}, [
  '林艺翔说明三平台环境搭建：Windows 用 VS 2022 x64 开发者终端 + vcpkg 安装媒体库，经 CMake+Ninja 编译并嵌入进程级 UTF-8 清单，解决代码页 1252 下中文路径 WAV 打开失败问题。',
  '针对课程交付 Windows 可执行程序与源码的要求，使用 PyInstaller 封装内嵌本地服务 BUPT-LocalSIP，再用 .NET Framework 4.8 生成可单独复制的 Windows 单文件 BUPT-SipPhone.exe。',
], ['docs/桌面发行校验.json', 'release-windows/BUILD_VERIFICATION.txt', 'release-macos/README_macOS使用说明.txt', ci + desktop.windows.runId, report + '3.1、7.1 节']);

page(2, '二、开发环境与协作：小组分工与联调方法', '两人共同联调通话功能，核对界面显示、信令记录和实际音视频收发情况是否一致', {
  table: table([206, 482, 480], [
    ['工作环节', '李宇星（2026110864）', '林艺翔（2026110865）'],
    ['功能开发', '呼叫服务与音视频传输', '终端交互与通话控制'],
    ['系统联调', '信令交互与网络连通性分析', '通话状态与媒体质量分析'],
    ['测试与交付', '服务端测试与协议验证', '端到端测试与跨平台部署'],
  ]),
  summary: '基于 Git 版本管理与 CI 自动构建，以 AccountConfig、状态回调、媒体采样与抓包索引为接口契约，三方互证每次通话操作。',
  foot: '联调实例（抓包 03）：主叫暂停视频期间，被叫音频增量 75 包、视频增量 0 包，界面状态与底层报文完全一致。',
}, [
  '两人共同联调通话功能，核对界面显示、信令记录和实际音视频收发情况是否一致。功能开发上，李宇星侧重呼叫服务与音视频传输，林艺翔侧重终端交互与通话控制。',
  '系统联调与测试交付中，李宇星侧重信令交互、网络连通性分析及服务端测试与协议验证；林艺翔侧重通话状态、媒体质量分析及端到端测试与跨平台部署。',
], ['client/src/core/SipTypes.h', 'captures/e2e_run_report.json', 'scripts/verify_desktop.py', report + '3.2 节']);

page(2, '二、开发环境与协作：跨系统联调与单文件实测', '完成 Mac 与 Windows 11 虚拟机跨系统 P2P 及局域网 3004 互通，闭环排查防火墙拦截', {
  ...view(asset('docs/p2p-interop/mac-first/video-connected-win.png', 'Windows 11 虚拟机在 P2P 直连中解码 Mac 发来的 640×480 H.264 画面并显示本地彩条'), [
    ['跨系统 P2P 与局域网', 'v2.1.0 实测 Mac 与 Win11 P2P 语音收 180、视频解码 52/88 帧；局域网 3001 与 3004 注册及视频（52/82 帧）全通。'],
    ['定位防火墙入站拦截', '借 Event 5152/5157 定位临时目录触发公用网络阻止规则，固定路径复测 14/14 首拨全通（' + p2p180Min + '–' + p2p180Max + ' ms）。'],
    ['单文件与双开验证', 'Win 空目录单文件首次解压即用并复用缓存；重选复用 PID ' + winVm.firstPid + '，' + winVm.verifiedPortReleaseCycles + ' 轮切 P2P 释放端口，5060 占用自动回退 ' + winVm.fallbackPort + '。'],
  ]),
  foot: '左图为 Windows 11 虚拟机实测画面。单文件版优先复用同目录便携包，保持可执行路径稳定以维持防火墙许可。',
}, [
  '李宇星介绍跨系统联调排障：早期 Mac 首拨 Windows 5068 无响铃，通过对比临时目录与固定目录并短暂开启 WFP 审计，抓到 5 条 5152 丢包和 5 条 5157 连接阻止，确认是按路径绑定的显式阻止规则；切至固定目录后 14/14 首拨全通。',
  '同步展示 v2.1.0 跨系统新验证：Mac 作局域网主机、Win 以 3004 接入注册并完成音视频通话；Win 单文件版实测 3 轮本地双开↔P2P 切换自动释放套接字，5060 被占自动改用 ' + winVm.fallbackPort + '。',
], ['docs/P2P互通实测.md', 'docs/p2p-interop/desktop.json', 'docs/局域网注册实测.json', 'docs/p2p-interop/mac-first/interop.json', 'release-windows/verification/local_dual_vm.json', report + '7.2 节']);

// ============================================================================
// 三、讲解系统架构和核心技术
// ============================================================================
page(3, '三、架构与技术：分层软件架构与通信拓扑', '采用四层解耦设计与独立进程服务端，严格分离信令控制面与音视频媒体面', {
  ...view(asset('docs/diagrams/01_system_architecture.png', 'BUPT-SipPhone 四层客户端架构与 SIP 代理、coturn 及对端终端拓扑图'), [
    ['客户端四层解耦', '表现层（Qt 6）→ 核心层（SipEngine / SipTrace / VideoSink / 场景托管）→ PJSIP 2.18 → OS 接口。'],
    ['信令与媒体分离拓扑', 'Python 呼叫中心（5060）负责注册与代理转发；普通通话 RTP 直连，受限 NAT 经 coturn（3478）中继，12345 终结回声。'],
    ['按需双开进程托管', 'LocalDualSession 经私有 QLocalServer 通道与 stdin EOF 管理内嵌服务与 3002 生命周期，退出无残留进程。'],
  ]),
  foot: '架构兼顾跨平台移植性、多终端互操作与独立抓包取证能力；服务端支持 UDP/TCP 双传输。',
}, [
  '李宇星结合架构图讲解整体分层：底层使用 PJSIP 2.18（PJSUA-LIB + PJSIP + PJMEDIA + PJNATH + PJLIB），右侧服务端与客户端独立进程运行，支持代理、P2P 直连、TURN 中继与 12345 回声四种数据路径。',
  '林艺翔补充核心层模块：SipEngine 封装协议栈，SceneGuide 与 LocalDualSession 分别承载三步引导和按需双开生命周期管理。',
], ['docs/diagrams/01_system_architecture.png', 'client/src/core/SipEngine.cpp', 'server/sip_server/bupt_sip_server.py', report + '2.1 节']);

page(3, '三、架构与技术：PJSIP 信令分发与线程隔离', '通过自定义 PJSIP 模块旁路监听报文，以值拷贝与队列投递严守跨线程安全边界', {
  ...view(asset('docs/diagrams/02_pjsip_message_dispatch.png', 'PJSIP 模块接收与发送路径、mod_bupt_sniffer 观察点及 Qt 队列投递示意图'), [
    ['零侵入协议栈抓包', '注册 mod_bupt_sniffer 模块于 Transport 与 Transaction 之间，复制字段后返回 PJ_FALSE 交由后续协议层处理。'],
    ['工作线程到 UI 隔离', '来电回调在工作线程深拷贝 URI/Contact，原子占用单呼叫槽后经 Qt 队列投递；主线程处理前复核呼叫编号防竞态。'],
    ['单路保护与逆序关闭', '并发上限为 1（忙时直接回 486）；退出先停控制口与子进程，再逆序释放录音、预览与呼叫。'],
  ]),
  foot: '重构连接自有读缓冲与逆序销毁后，三平台在附着控制连接与半行输入下退出码均为 0（docs/control-exit）。',
}, [
  '李宇星沿信令分发图讲解 PJSIP 内部收发流水线：Transport 层收到报文后依次经自定义观察模块、Transaction 状态机、Dialog 会话层进入 PJSUA 回调。',
  '林艺翔补充线程安全与退出机制：严禁在工作线程直接操作 Qt 控件；旧版退出崩溃正是因为窗口析构期套接字回调访问已释放缓冲表，现已改为连接自有缓冲并严格逆序释放。',
], ['docs/diagrams/02_pjsip_message_dispatch.png', 'client/src/core/SipPacketSniffer.cpp', 'client/src/core/SipEngine.cpp', 'docs/control-exit/before.json', report + '2.2、7.1 节']);

page(3, '三、架构与技术：音视频媒体管线与发送授权', '基于 PJMEDIA 会议桥与自研视频接收器，实现零积压渲染与三条件独立发送授权', {
  ...view(asset('docs/diagrams/03_av_media_pipeline.png', '音频会议桥、视频采集编解码、网络传输与 Qt 渲染管线图'), [
    ['音频会议桥与路由', '16 kHz 会议桥统一连接设备/WAV/空声卡、通话端口与录音槽；按实际音频路径动态控制静音与增益权限。'],
    ['视频采集与零积压渲染', '自研 Studio Cam（640×480@24fps）实现采集口；VideoFrameSink 转 RGB32，每方向仅留 1 帧。'],
    ['三条件独立视频授权', '本机视频开关、SDP 编码方向与用户同意三者独立判定；语音升级默认 recvonly，停发后跨保持恢复不自动重开。'],
  ]),
  foot: '重绑媒体槽时递增代际编号过滤旧槽迟到帧；显示丢帧策略仅作用于渲染层，不干扰网络丢包统计。',
}, [
  '李宇星讲解 PJMEDIA 音视频编解码与会议桥：音频支持 Opus/Speex/PCMA/PCMU，视频采用 OpenH264 与 libvpx（VP8），支持真实摄像头、Studio Cam 与彩条三类采集源。',
  '林艺翔说明渲染与授权控制：VideoFrameSink 限制每方向最多 1 个待渲染事件，避免界面卡顿时画面延迟持续增大；用户关闭本地视频后，对端保持再恢复绝不会私自重开摄像头。',
], ['docs/diagrams/03_av_media_pipeline.png', 'client/src/core/StudioTestCam.cpp', 'client/src/core/VideoFrameSink.cpp', report + '2.3 节']);

page(3, '三、架构与技术：会议桥混音与静音定量验证', '3001 注入 440 Hz、3002 注入 660 Hz，静音前后均由 3002 录制 16 kHz PCM16 混音检验', {
  chart: amplitude,
  chartTitle: '接收端混音录音的两种测试音幅度（PCM 采样值）',
  points: [
    ['会议桥混音机制', 'PJMEDIA 会议桥同时将本地输入与远端解码音频汇入录音槽，静音直接切断本地上行通道。'],
    ['远端分量归零验证', '3001 静音后，440 Hz 幅度从 ' + aud.recording['440'].toFixed(2) + ' 降至 0.00，本地 660 Hz 仍维持 ' + aud.muted_at_receiver['660'].toFixed(2) + '。'],
    ['退出收尾保护', '另测录音中退出（抓包 07），WAV 文件头、440/660 Hz 信号与历史均完整保留，防误覆盖。'],
  ],
  foot: '抓包 03 配套录音。每段截取中央 0.6 秒均分六个 100 ms 窗口，计算正余弦投影幅度均值。',
}, [
  '林艺翔说明为何做频谱定量测量：仅凭总 RTP 包数无法证实静音后对方真的听不到本端声音（可能仍有静音包或舒适噪声）。',
  '通过 440 Hz 与 660 Hz 双频正弦测试音对照，证实本端静音彻底切断远端接收的 440 Hz 分量而不影响本地 660 Hz 分量。',
], [chartSource, 'captures/call_recording_3001_3002.wav', 'captures/muted_3001.wav', 'captures/exit_recording.wav', report + '5.3 节']);

// ============================================================================
// 四、讲解系统穿透内网的技术
// ============================================================================
page(4, '四、内网穿透技术：信令对称路由与双 SNAT 实测', '双终端分别位于独立私网网关之后，抓包 11（内侧）与 12（外侧）同步对照同一次注册', {
  table: table([220, 310, 638], [
    ['观察点与帧号', 'IP / UDP 来源', '信令穿越机制与实测字段变化'],
    ['内侧 11 #5', trace(11,5).src, '首次 REGISTER 携带空 rport，Via 与 Contact 均为私网地址'],
    ['外侧 12 #5', trace(12,5).src, 'SNAT 改写外层源 IP，应用层 Via sent-by 仍保留 10.30.1.2'],
    ['响应 12 #6', trace(12,6).src, '401 回填 received=192.0.2.2 与 rport=' + trace(12,6).rport + '（RFC 3581 对称回程）'],
    ['重试 12 #7–#8', trace(12,7).src, '客户端据此自动更新公网 Contact 并携鉴权重发，注册成功'],
  ]),
  summary: '信令层依赖 Via rport、公网 Contact 改写与 OPTIONS 保活；媒体层使用独立 UDP 套接字，须由 ICE/STUN/TURN 单独穿越。',
  foot: '两帧 Call-ID、CSeq ' + trace(11,5).cseq + ' 与顶层 Via 分支完全一致。3001 独立 STUN 探测端口为 54114，证实映射不可互换。',
}, [
  '李宇星讲内网穿透的分层原理：NAT 网关仅改写 IP/UDP 首部而不改写应用层 SIP/SDP 文本。信令侧通过在 Via 携带 rport 参数，使服务端按实际源地址回送响应，再由客户端自动修正 Contact。',
  '第二台终端 3002 由 10.30.2.2 映射至 198.51.100.2:35235。不同 UDP 套接字映射相互独立，因此信令穿透成功不能代替媒体穿透。',
], [...files(11, 12), 'captures/network/network_report.json', ...rfc(3581, 8489), report + '6.1 节']);

page(4, '四、内网穿透技术：STUN/ICE 提名与 TURN 中继', '对比普通 ICE（04）、强制中继（05）与双 SNAT（12），并验证 633 秒长通话续期', {
  ...view(shot(7, 'Mac 诊断页显示音视频两路各自提名的 ICE 候选对，均选用 relay 中继路径'), [
    ['三级候选与提名机制', 'PJNATH 收集 host、srflx（STUN）与 relay（TURN）候选；经连通性检查由 USE-CANDIDATE 提名最终地址对。'],
    ['直达与中继实测对照', '04 虽分配 8 路 TURN 但选 host 对 host（零中继）；05 与 12 选 relay，转发 ' + capture[5].channelData + ' 与 ' + capture[12].channelData + ' 个 ChannelData。'],
    ['633 秒长通话续期', 'Mac 强制中继实测 ' + (endurance.samples.at(-1).ms/1000).toFixed(3) + ' s（跨 300 s 注册与 600 s TURN 租期），双端各续注册 2 次，8 路分配全额续期并正常释放。'],
  ]),
  foot: '左图为 Mac 实测诊断页；右侧数据来自 Linux 抓包 04/05/12（12 末次解码 85/91 帧）及 Mac 持续通话日志。',
}, [
  '李宇星拆解 STUN、TURN、ICE 三者分工：STUN 探测反射映射并执行连通性检查，TURN 在直连不可达时分配中继地址并用 ChannelBind/ChannelData 转发，ICE 负责编排候选优先级与提名。',
  '强调常见误判：04 初始 SDP 写着中继端口 45162 且完成了 8 次 TURN 分配，但 #109/#114 提名了主机候选，#145 UPDATE 切回 21295/19979，实际零中继流量；05 才在 #163 绑定通道并于 #181 起出现 ChannelData。',
], [...files(4, 5, 11, 12), 'docs/持续通话复验.md', ...rfc(8445, 8656), report + '6.2 节']);

page(4, '四、内网穿透技术：STUN 探测与 ICE 缺陷修复', '设置页内置异步 STUN 探测工具，并定位修复 PJSUA 2.18 的自动 UPDATE 循环缺陷', {
  table: table([268, 224, 676], [
    ['实验批次（macOS）', '代理入站 UPDATE', '问题根因与修复后复测结论'],
    ['修复前第一次', '347 条', '响应含 343 个互异 CSeq，证实客户端持续发起全新 UPDATE 事务'],
    ['修复前第二次', '364 条', '响应含 361 个互异 CSeq，多候选下地址差异分支绕过单轮已发检查'],
    ['修复后 10 轮复测', '每轮 1 条', '03b6aec 末次解码 ' + minDecoded + '–' + maxDecoded + ' 帧；v2.1.0（529ffc6）复测解码 ' + newIceMin + '–' + newIceMax + ' 帧'],
  ]),
  summary: '通过 client/config/pj_ice_update.cmake 将两条自动更新触发分支统一纳入本轮去重约束，同时保留重新协商重置与手动保持能力。',
  foot: '设置页另提供异步 STUN Binding 探测（RFC 8489），实时校验源端点、事务 ID 与映射地址而不误判 NAT 类型。',
}, [
  '李宇星讲解在 ICE 实测中发现并修复的协议栈缺陷：PJSUA 2.18 在 ICE 提名结束后有两条分支触发 UPDATE，原代码仅对第一条检查「本轮已发」标记，导致多候选场景下不断产生新 CSeq 的 UPDATE 风暴。',
  '展示 CMake 构建期补丁逻辑，并用 03b6aec 与 v2.1.0（529ffc6）两版各 10 轮独立重启试验验证每轮严格只发 1 条自动 UPDATE。',
], ['docs/ice-baseline/', 'client/config/pj_ice_update.cmake', 'release-macos/ice_repeated.json', 'release-macos/verification/ice_repeated.json', ...files(4), ...rfc(3311), report + '6.3 节']);

// ============================================================================
// 五、讲解音视频通信过程中的网络消息收发过程
// ============================================================================
page(5, '五、消息收发过程：注册鉴权与代理两跳时序', '沿真实抓包帧号串联 REGISTER 鉴权、代理两跳建链、路由集转发及异常/TCP 处理', {
  ...view(asset('docs/diagrams/04_proxy_signals.png', '按抓包 03 原始帧号绘制的主叫 3001、SIP 代理与被叫 3002 两跳信令时序图'), [
    ['注册鉴权与保活（01）', 'REGISTER #1 → 401 #2（Digest MD5）→ #3 → 200 #4（300 s）；OPTIONS #5–#6 保活，Expires=0 注销。'],
    ['两跳建链与路由（03）', '#13 经代理压入 Via 与 Record-Route 转发 #15；两跳 200（#23/#24）剥 Via，ACK（#29/#30）沿 Route 送达。'],
    ['多模式与异常（02/07/08）', 'P2P 02 直连；07 按方法区分 CANCEL 200 与 487、603、486；TCP 08 复用连接，媒体仍走 UDP。'],
  ]),
  foot: '左图为抓包 03 实际帧号时序（建链 #13–#30，拆线 BYE #2416–#2424）。各文件内帧号独立自 1 起始。',
}, [
  '李宇星对照代理时序图从头梳理一次完整 SIP 通话的消息流转：先讲 01 的 Digest MD5 注册挑战与注销，再沿 03 的 #13→#15→#17/#18→#23/#24→#29/#30 讲清为何代理两侧各有一条 200 OK，以及 Record-Route 如何指导后续 ACK 与 BYE。',
  '补充 07 与 08 关键考点：07 中 INVITE 与 CANCEL 的 CSeq 同为 3322，必须结合 CSeq 方法区分；08 中 3002 Contact 声明 37057 而代理沿已有 TCP 56589 连接下发 INVITE，且音频仍走 UDP/RTP。',
], ['docs/diagrams/04_proxy_signals.png', ...files(1, 2, 3, 7, 8), ...rfc(3261), report + '4.1–4.6 节']);

page(5, '五、消息收发过程：SDP 与四路 RTP/RTCP', '依据 SDP 应答端口、方向与动态 rtpmap 定位媒体流，抓包 03 全程记录 ' + capture[3].rtpPackets + ' 个裸 RTP 包', {
  table: table([188, 268, 242, 132, 131, 207], [
    ['发送端与媒体', 'UDP 端口（源/目）', 'SSRC（十六进制）', '首帧', '包数', '末次抖动'],
    ...s03.map(s => [s.user + ' ' + kind(s.kind), port(s.src) + ' / ' + port(s.dst), hex(s.ssrc), '#' + s.first, fmt(s.packets), s.finalJitterMs.toFixed(4) + ' ms']),
  ], {right: [3, 4, 5]}),
  summary: '动态 PT 须按当次 SDP 应答解析（02 PT96=Opus，03 PT96=Speex）；语音 20 ms/包（时间戳差 320），视频单帧多包共用时间戳且尾包 M=1。',
  foot: '3001 语音含 675 个 Speex 包与 30 个按键包；#2422 RTCP SR 报告零丢包、抖动 0.625 ms；06 回声端置视频端口 0 并回环 165 对 PCMA。',
}, [
  '李宇星讲 SDP 到 RTP 的映射：展示 03 #24 应答中音频端口 22178（PT 96 Speex/16000、PT 120 telephone-event）和视频端口 22180（PT 97 H264/90000），说明为何不能用全局静态表解释动态 PT。',
  '结合表内数据说明：相邻语音包 #34 与 #42 时间戳相差 320（16 kHz 下即 20 ms）；视频一帧跨多个 RTP 包（#32/#33/#35/#36 同时间戳、尾包 M=1），不可直接用包率充当帧率；四路全程无缺号。',
], [...files(2, 3, 6), 'captures/analysis_summary.json', ...rfc(3264, 3550, 8866), report + '5.1、5.2、5.4 节']);

page(5, '五、消息收发过程：保持、视频升级与主动停发', '区分会话内重协商、独立消息事务与按键载荷，并由逐包时间轴辨别主动停发', {
  ...view(shot(14, '离线复核页展示抓包 09 四路 RTP 共用时间轴，被叫视频两包相隔 5980.452 ms 且序号连续'), [
    ['保持、消息与按键（03）', '保持发会话内 re-INVITE（#1410/#1472）；MESSAGE 独立 Call-ID；按键 58# 共用音频 SSRC。'],
    ['升级视频与授权（09）', '初始语音 #22，升级 #161 后被叫应答 recvonly（#168）；主动授权 #319/#326 才双向，关闭后跨保持不重开。'],
    ['主动停发辨别依据', '09 中 3002 视频 #601 至 #1586 隔 ' + (pause09.us/1000).toFixed(3) + ' ms 且序号 28→29 连续，同期音频 ' + audioCount09 + '、反向视频 ' + returnVideo09 + ' 包正常。'],
  ]),
  foot: '左图为离线复核页抓包 09 时间轴（每格 100 ms），可一键复制 Wireshark 过滤式逐包核对。',
}, [
  '林艺翔演示离线复核页 09 的媒体时间轴，切换到 3002 视频流查看停发前后两包 #601 与 #1586：时间相隔近 6 秒而 RTP 序列号紧接递增，证明是主动停发而非网络丢包。',
  '李宇星补充对比 03 中的三类通话中操作：保持靠会话内 re-INVITE 改 SDP 方向，文字消息走独立 Call-ID 的 SIP MESSAGE，DTMF 按键走 PT 120 复用音频流（每键 10 包、3 个 E=1 结束包、160 ms）。',
], [...files(3, 9), 'docs/抓包复核.html#09/media/3002/video', 'docs/媒体时间轴.json', ...rfc(3428, 4733), report + '4.4、5.5 节']);

page(5, '五、消息收发过程：单向阻断双点实测与总结', '路由器单向阻断 3002 → 3001 持续 ' + qa.application.durationMs + ' ms，抓包 13（发侧）与 14（收侧）逐包匹配核对', {
  table: table([294, 218, 196, 226, 234], [
    ['媒体流方向', '媒体类型', '发送侧包数', '接收侧包数', '未匹配缺包'],
    ...streamRows(qa.streams, -1).map(s => [
      s.user + ' → ' + (s.user === '3002' ? '3001' : '3002'), kind(s.kind), fmt(s.sent), fmt(s.received), fmt(s.unmatched),
    ]),
  ], {right: [2, 3, 4]}),
  summary: '受阻语音缺 170 包（序号 12804–12973），全程丢包率 ' + fraction + '%；RTCP #794 区间丢包 65.62%，恢复后 #1743 归零且原对话继续解码 ' + qa.application.decodedAfter + ' 帧。',
  foot: '项目全面达成 A 档验收指标（音视频通信、自研 Qt 界面、14 份抓包分析与跨平台程序）；汇报完毕，进入现场演示与提问。',
}, [
  '李宇星对比前一页的主动停发（序号连续）与本页的真实网络丢包（双点抓包 13/14 逐包哈希匹配，音频序号 12804–12973 连续缺失 170 包、视频缺失 60 包，反向零丢包），并解释 RTCP #794 区间丢包率（168/256=65.62%）与全程丢包率（170/548=31.02%）的分母差异。',
  '林艺翔总结：汇报已完整覆盖验收流程五项核心内容，实体设备与校内平台现场实测可配合 docs/现场记录表.html 离线留存；感谢各位老师聆听，下面请看现场实时通话演示。',
], [...files(13, 14), 'captures/analysis_summary.json', 'docs/现场记录表.html', ...rfc(3550), report + '6.4、7.4 节']);

assert.equal(slides.length, 20);
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  console.log('Verified', slides.length, 'acceptance-aligned slides. Capture run', data.runId, 'Desktop', desktop.macos.commit.slice(0,7), 'WinCI', desktop.windows.runId);
}
