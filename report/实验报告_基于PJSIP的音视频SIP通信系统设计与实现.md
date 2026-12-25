# 北京邮电大学计算机学院（国家示范性软件学院）

## 《计算机网络实验》课程实验报告

- **实验名称**：基于 PJSIP 开源协议栈的跨平台音视频 SIP 通信系统设计与实现
- **小组成员 1**：[成员1姓名]（学号：[成员1学号]）
- **小组成员 2**：[成员2姓名]（学号：[成员2学号]）
- **班级**：[班级]
- **指导教师**：张海旸
- **实验日期**：2026年12月

---

## 实验摘要

本实验围绕《计算机网络实验》课程中 VoIP 与实时多媒体通信的实验要求，基于开源通信协议栈 PJSIP 2.18 与跨平台界面框架 Qt 6，设计并实现了一套支持跨平台运行的音视频 SIP 通信软件（BUPT-SipPhone），同时使用 Python 3 标准库 `asyncio` 编写了兼容 RFC 3261 的本地 SIP 呼叫中心服务器（`bupt_sip_server.py`，内置测试分机与 `12345` 语音回环服务），并配合 `coturn 4.19.2` 搭建了本地 STUN/TURN 内网穿透测试环境。

在客户端核心实现上，我们没有停留在调用 PJSIP 示例程序的层面，而是结合底层模块接口完成了三项主要开发工作。第一，向 `pjsip_endpoint` 注册了自定义只读模块 `mod_bupt_sniffer`（优先级设为 `PJSIP_MOD_PRIORITY_TRANSPORT_LAYER - 1`），在不干扰原有事务与对话处理的前提下拦截全部收发 SIP/SDP 原始报文，通过 `Qt::QueuedConnection` 跨线程送至界面抓包面板查看。第二，借助 PJSIP 2.18 的视频会议桥（Video Conference Bridge）与自研无头渲染设备驱动 `QtSink Renderer`，在软件内部直接抽取远端解码帧与本地预览帧并完成 BT.601 格式转换，实现了嵌入式画中画显示，避免了传统 SDL 独立弹窗及 macOS 非主线程绘图的兼容问题；同时编写了内置虚拟视频源 `BUPT Studio Cam`，在没有物理摄像头的环境或双开联调时能够持续输出带动态波形和帧计数的 `640×480` I420 视频流。第三，在信令层组合启用 RFC 3581 `rport`/`received` 对称路由、`Contact` 公网地址重写和 15 秒 UDP 保活，在媒体层集成 PJNATH 的 ICE（RFC 8445）、STUN（RFC 5389）与 TURN（RFC 5766）机制，并实现了基于 `QUdpSocket` 的 STUN 映射地址诊断工具。

在界面与跨平台工程方面，我们将初版较为拥挤的三栏深色界面重构为左侧导航栏配合五页分区的浅色桌面布局（保留深色模式切换），分别承载音视频通话、联系人与拨号、即时消息、网络诊断与信令抓包以及账号与内网穿透设置。构建系统采用 CMake 统一管理，排查解决了 macOS 上 FFmpeg 9.0.2 移除 `AVCodec::pix_fmts` 字段导致的 PJSIP 编译报错，并通过 GitHub Actions 流水线（Run ID `51778313397`）在 Windows Server 2025 上完成了 MSVC x64 编译、依赖库打包及隔离 `PATH` 环境下的 `--self-test` 启动验证。测试阶段通过双客户端实机联调采集了 4 份真实 `.pcapng` 抓包文件（共计 3,236 个数据包），覆盖 Digest MD5 注册鉴权、无代理 P2P 音视频直连、代理呼叫/保持恢复（`re-INVITE`）/中文即时消息（`MESSAGE`）/RFC 2833 DTMF/通话 WAV 录音/IVR `12345` 以及 STUN/ICE/TURN 穿透场景，结合 `tshark 4.6.9` 逐帧解析并验证了各层协议字段与实时媒体传输性能。

**关键词**：VoIP；SIP（RFC 3261）；SDP；RTP/RTCP；PJSIP 2.18；Qt 6；内网穿透；ICE/STUN/TURN；Wireshark 分析

### 实验目标与主要完成工作

本次实验由两位同学分工协作完成，围绕“协议理解—源码改造—双平台编译—抓包验证”的实践路线，实际落地的工作内容归纳如下：

| 工作模块 | 具体完成内容与实际验证方式 |
| :--- | :--- |
| **客户端核心引擎（C++17）** | 基于 PJSIP 2.18 实现注册鉴权、无代理 P2P 与代理呼叫、H.264/VP8 双向视频、Hold/Resume `re-INVITE`、RFC 3428 中文 IM、RFC 2833 DTMF、音频会议桥 WAV 录音、底层信令钩子 `mod_bupt_sniffer`、无弹窗 `QtSink` 渲染桥与内置动态测试源 `BUPT Studio Cam` |
| **跨平台桌面界面（Qt 6）** | 设计五页分区现代桌面界面（默认浅色主题，支持一键切深色）：全宽视频通话舞台与浮动控制条、双栏通讯录与 3×4 拨号盘、双栏即时聊天窗口、500ms 实时 QoS 折线图与宽屏 SIP 抓包器、账号预设与 NAT 探测配置页 |
| **本地测试服务端与穿透环境** | 纯 Python 3 `asyncio` 实现 RFC 3261 注册/有状态代理/IVR `12345` 服务器 `bupt_sip_server.py`（单元测试 6/6 通过），支持客户端一键切换北邮校内实验平台 `10.105.240.15:5060`；集成 `coturn 4.19.2` 验证 STUN 反射与 TURN 中继 |
| **双平台编译与交付验证** | 完成 macOS ARM64 本地零警告编译（枚举 12 个视频设备、14 个编解码器）；通过 GitHub Actions 生成 Windows x64 便携包 `BUPT-SipPhone-win64.zip`（`31.16 MiB`），在剥离外部运行库的 Windows 环境下通过 `--self-test` 自检 |
| **抓包剖析与量化测试** | 录制 4 场景真实 `.pcapng` 文件（总计 3,236 帧），完成 Digest MD5 手算验算、SDP Offer/Answer 对照、H.264 FU-A 分片、RFC 2833 DTMF、STUN `XOR-MAPPED-ADDRESS` 异或还原以及 RTP 码率、抖动与 SIP 响应时延统计 |

---

# 第一章 实验背景与核心网络协议原理

## 1.1 VoIP 实时通信体系与协议栈定位

传统公用电话交换网（PSTN）依靠电路交换为每次通话独占固定物理信道，虽然时延稳定，但带宽利用率低且难以灵活承载视频、文本等综合业务。基于 IP 网络的语音与视频通信（VoIP）则将采集到的模拟音视频信号经过模数转换和压缩编码后，切分为 IP 数据报在分组交换网中传输。由于分组网络只提供尽力而为的转发服务，VoIP 系统普遍采用**控制平面与媒体平面分离**的体系结构：控制平面负责用户定位、身份认证、呼叫建立、媒体能力协商以及会话拆除；媒体平面则在协商完成后，由通信双方直接（或在受限网络中经中继节点）通过 UDP 传送高实时性的音视频流，以减少中间转发带来的排队时延。

本实验所构建的系统严格遵循 IETF 的 VoIP 协议族标准，各协议在 TCP/IP 分层模型中的位置及分工如表 1-1 所示。

| TCP/IP 分层 | 协议与主要标准 | 传输层与典型端口 | 在本系统中的职责与协作关系 |
| :--- | :--- | :--- | :--- |
| **应用层（会话控制）** | SIP（RFC 3261 / 3428 / 3581） | UDP / TCP `5060`（客户端可指定如 `5062`） | 处理终端注册绑定、Digest MD5 鉴权、呼叫建立（`INVITE`/`ACK`）、保持恢复（`re-INVITE`）、文本消息（`MESSAGE`）及挂断（`BYE`） |
| **应用层（媒体描述）** | SDP（RFC 4566 / 3264） | 封装在 SIP 消息体（`application/sdp`） | 依据 Offer/Answer 模型描述本端媒体流类型、接收端口、支持的编解码器参数及 ICE 候选地址列表 |
| **应用层（媒体承载）** | RTP（RFC 3550 / 6184 / 2833） | 动态偶数 UDP 端口（如 `4000`、`4002`） | 封装实时音频帧、H.264/VP8 视频分片及 DTMF 按键事件，借助序列号、时间戳与 SSRC 支持接收端重排和同步 |
| **应用层（质量控制）** | RTCP（RFC 3550） | 相邻奇数 UDP 端口（`RTP+1`，如 `4001`、`4003`） | 周期交换发送端报告（SR）与接收端报告（RR），统计丢包、到达间隔抖动与往返时延（RTT） |
| **应用层（NAT 穿透）** | STUN / TURN / ICE（RFC 5389 / 5766 / 8445） | UDP / TCP `3478`（中继端口 `49152–49300`） | STUN 获取公网反射地址；TURN 在对称 NAT 场景下提供媒体中继；ICE 汇总各类候选地址并做连通性检查择优通信 |
| **传输层** | UDP / TCP | 无连接数据报 / 面向连接字节流 | 音视频 RTP/RTCP 与 STUN 使用 UDP 避免重传引起队头阻塞；SIP 信令默认 UDP（带 `rport`），亦支持切换 TCP |
| **网络层与链路层** | IPv4 / Ethernet / Loopback | 路由寻址与本机环回接口（`lo0`） | 完成底层分组封装和转发，本实验本地测试床通过 `127.0.0.1` 与局域网接口实现隔离抓包与跨端联调 |

## 1.2 SIP 协议（RFC 3261）核心机制

会话初始协议（SIP）是一种基于纯文本编码的应用层信令协议，语法风格接近 HTTP/1.1，由起始行、若干消息头域、空行（`CRLF`）以及可选的消息体组成。其设计目标是将底层媒体传输与上层会话控制解耦，从而灵活支持语音、视频和即时消息等多种实时会话。

### 1.2.1 网络逻辑实体与 SIP URI 命名规范

RFC 3261 定义了六类逻辑成员，它们既可以独立部署在不同主机上，也可以合设于同一软件进程中。发起请求的终端逻辑称为用户代理客户端（UAC），响应请求的终端逻辑称为用户代理服务器（UAS），普通软电话程序同时具备这两项功能。注册服务器（Registrar）负责受理 `REGISTER` 请求，在验证用户身份后把用户的逻辑地址（AOR，Address-of-Record）与当前真实可达的 `Contact` 网络地址写入定位服务（Location Service）。代理服务器（Proxy Server）负责查询定位服务并转发信令；本项目编写的 `bupt_sip_server.py` 属于有状态代理，会在转发 `INVITE` 时插入 `Record-Route: <sip:server_ip:port;lr>` 头域，使后续对话内的 `re-INVITE`、`ACK` 和 `BYE` 继续经过代理节点路由。此外，重定向服务器（Redirect Server）不直接转发呼叫，而是回复 `302 Moved Temporarily` 指示主叫方改向新地址发起呼叫。

SIP 使用统一资源标识符（SIP URI）唯一标识用户或网络节点，基本形式为 `sip:user@host[:port][;uri-parameters]`（基于 TLS 加密时写作 `sips:`）。例如 `sip:3001@127.0.0.1:5060` 指向本地测试服务器的 `3001` 分机，`sip:12345@10.105.240.15` 指向北邮校内实验平台的语音测试号，而在无代理 P2P 模式下直接拨打 `sip:3002@127.0.0.1:5064` 即可跳过注册服务器直接寻址对端端口。

### 1.2.2 请求方法与响应状态码

SIP 依靠一组核心头域维护事务（Transaction）与对话（Dialog）状态：`Via` 按栈结构记录请求经过的每一跳地址，其 `branch=z9hG4bK...` 参数唯一标识一个事务；`From` 与 `To` 配合各自随机生成的 `tag` 以及全局唯一的 `Call-ID` 共同界定一条对话；`CSeq` 则由递增序号和方法名组成，用来匹配请求与响应并检测乱序重传。表 1-2 列出了本系统实现并在抓包中观察到的主要 SIP 方法与状态码。

| 分类 | 方法或状态码 | 协议语义说明 | 在本系统中的触发场景 |
| :--- | :--- | :--- | :--- |
| **核心方法** | `REGISTER` | 向注册服务器更新或注销（`Expires: 0`）用户位置绑定 | 分机 `3001`/`3002` 上线鉴权注册及退出注销 |
| **核心方法** | `INVITE` / `re-INVITE` | 发起新会话（附初始 SDP Offer），或在对话内修改媒体属性 | 发起语音/视频呼叫；通话保持（`a=sendonly`）与恢复（`a=sendrecv`） |
| **核心方法** | `ACK` | 对 `INVITE` 最终响应的三次握手确认 | 主叫收到 `200 OK` 后发出 `ACK`，双方随即启动 RTP 传输 |
| **核心方法** | `BYE` / `CANCEL` | `BYE` 拆除已建立的会话；`CANCEL` 取消尚未应答的呼叫 | 挂断通话回收音视频槽位；振铃阶段主叫主动取消 |
| **扩展方法** | `OPTIONS` | 查询终端支持的能力集合，常用于服务器探测终端在线状态 | 注册通过后服务器立即发送及每 30 秒周期下发保活 |
| **扩展方法** | `MESSAGE`（RFC 3428） | 携带 `text/plain; charset=UTF-8` 文本消息体，不建立媒体流 | 终端间互发中文即时消息（支持在通话期间并发收发） |
| **扩展方法** | `UPDATE` / `INFO` | `UPDATE`（RFC 3311）用于同步 ICE 优选候选；`INFO` 传带外信令 | ICE 连通性检查完成后通报 `a=remote-candidates` |
| **状态码** | `1xx`（`100`/`180`） | 临时响应：`100 Trying` 停止重传，`180 Ringing` 提示被叫振铃 | 代理收到 `INVITE` 立即回 `100`；被叫弹窗提示并回 `180` |
| **状态码** | `2xx`（`200 OK`） | 事务成功：注册成功、接听成功（附 SDP Answer）或消息送达 | 各类成功请求的标准最终响应 |
| **状态码** | `4xx`（`401`/`403`/`404`/`481`） | 客户端或路由错误：`401` 要求摘要认证，`403` 密码错，`404` 离线 | 首次无凭据 `REGISTER` 触发 `401 Unauthorized` 质询 |
| **状态码** | `5xx` / `6xx`（`500`/`603`） | 服务端异常或被叫全局拒绝（`603 Decline`） | 用户点击来电提示条中的“拒接”按钮 |

### 1.2.3 Digest MD5 质询-响应鉴权机制

为了防止用户口令以明文形式在网络上传输，RFC 3261 沿用了 RFC 2617 定义的 HTTP 摘要认证（Digest Authentication）。客户端初次发送不带 `Authorization` 头域的 `REGISTER` 时，服务器不直接放行，而是生成一次性随机字符串 `nonce`（本项目使用 128 位 `secrets.token_hex(16)`），返回 `401 Unauthorized` 并在 `WWW-Authenticate` 头域中给出认证域 `realm` 与算法 `MD5`。客户端收到挑战后，利用本地保存的密码依次计算三步哈希：

- `HA1 = MD5(username + ":" + realm + ":" + password)`
- `HA2 = MD5(method + ":" + digest-uri)`
- `response = MD5(HA1 + ":" + nonce + ":" + HA2)`（若带 `qop=auth`，则在 `nonce` 后拼接 `nc:cnonce:qop`）

随后客户端递增 `CSeq` 并生成新 `branch`，在第二次 `REGISTER` 的 `Authorization` 头域中携带上述 `response` 发出。服务器读取对应账号密码独立复算并用恒定时间比较函数 `secrets.compare_digest` 校验，一致则写入绑定表并返回 `200 OK`，否则回 `403 Forbidden`。在第四章场景一抓包（`01_register_digest_md5.pcapng` 帧 `#2/#3`）中，分机 `3001`（口令 `bupt3001`、域 `bupt-voip`、`nonce="920e4769310b93f80c81b6196a3834ca"`）算得 `HA1 = b7fb224ec1dfef67ef81dcb36f4e0fb6`、`HA2 = b4610a56bf9ee3c961153365f43a70bb`，最终 `response = c4f407b9b2177c1e180e4319f34f48f0`，与 Wireshark 捕获结果逐字节吻合。

## 1.3 SDP 媒体协商模型与 RTP/RTCP 传输机制

### 1.3.1 SDP 会话描述与 Offer/Answer 模型

SIP 本身不规定音频或视频的编码格式，这部分工作由会话描述协议（SDP，RFC 4566）承担。在 RFC 3264 的 Offer/Answer 协商流程中，主叫方在 `INVITE` 消息体中列出本端支持的所有媒体类型与编解码优先级清单（Offer），被叫方从中挑选双方交集并在 `200 OK` 中回复最终协商结果（Answer）。

一条典型的 SDP 报文分为会话级和媒体级两部分。会话级包含协议版本 `v=0`、发起者及会话版本号 `o=`（当会话内发起保持或恢复 `re-INVITE` 时版本号递增 1）、会话名 `s=pjmedia`、总带宽上限 `b=AS:` 以及时间描述 `t=0 0`。媒体级以 `m=<media> <port> <proto> <fmt list>` 开头，例如 `m=audio 4000 RTP/AVP 96 ... 0 8 100 120` 与 `m=video 4002 RTP/AVP 97 98 102`，随后通过 `c=IN IP4 <ip>` 指定接收地址，`a=rtcp:<port>` 指定伴随的 RTCP 端口，`a=sendrecv` / `a=sendonly` / `a=recvonly` 控制流方向，`a=rtpmap:` 将动态负载编号映射到具体编解码器（如 `96 speex/16000`、`97 H264/90000`），`a=fmtp:` 则传递编解码私有参数（如 H.264 的 `profile-level-id=42e01e; packetization-mode=1`）。若某端不支持或不需要某个媒体流（例如仅支持语音的 IVR `12345`），则在 Answer 中把对应 `m=` 行的端口置 `0` 显式拒绝。

### 1.3.2 RTP/RTCP、H.264 分片与 RFC 2833 DTMF

实时传输协议（RTP，RFC 3550）封装在 UDP 之上，固定报头为 12 字节，包含版本号 `V=2`、标记位 `M`（视频中用于指示当前包是一帧图像的最后一个分片）、7 位负载类型 `PT`、16 位递增序列号（用于检测丢包与乱序重排）、32 位采样时间戳（8 kHz 语音每 20 ms 步进 `160`，视频统一采用 `90000 Hz` 时钟）以及 32 位同步源标识 `SSRC`。

对于 `640×480` 的 H.264 视频，单个 IDR 关键帧编码后常达到数千字节，远超 1500 字节的以太网 MTU。依据 RFC 6184，参数集（SPS、PPS）与较小 P 帧直接按单 NALU 打包，而超大关键帧会被拆分为多个 **FU-A（Fragmentation Unit Type A，NAL Type = 28）** 分片包，它们共享同一 RTP 时间戳，首片置起始标志 `S=1`，末片置结束标志 `E=1` 且 RTP 头部 `M=1`，接收端按序列号重组后再送入解码器。

通话中的按键音（DTMF，如向 IVR 发送 `123#`）如果混在音频波形里经过低码率语音编码（如 Speex、iLBC）压缩，接收端极易误判。本系统优先按 RFC 2833 / RFC 4733 协商 `telephone-event` 动态负载类型（如 `PT=120` 或 `121`），把按键事件编号（`0–9` 对应 `0–9`，`*` 为 `10`，`#` 为 `11`）、音量和持续时长打包为 4 字节事件帧，并在按键结束时连续重发 3 帧置位 `E=1` 的结束包来对抗 UDP 丢包；如果对端不支持 RFC 2833，代码会自动改用 SIP `INFO` 发送。

与 RTP 配对运行的 RTCP 协议周期交换发送端报告（SR）与接收端报告（RR）。接收端按 RFC 3550 定义的一阶平滑公式实时估算到达间隔抖动（Inter-Arrival Jitter）：

$$J_i = J_{i-1} + \frac{|D(i-1, i)| - J_{i-1}}{16}, \quad D(i-1, i) = (R_i - R_{i-1}) - (S_i - S_{i-1})$$

其中 $R_i$ 是本地接收时间，$S_i$ 是 RTP 报头时间戳（折算到同一时钟单位）。发送端再结合 SR 携带的 NTP 时间戳和 RR 返回的最后 SR 时间戳（LSR）及处理延时（DLSR），即可算出往返时延 $\text{RTT} = A - \text{LSR} - \text{DLSR}$，这也是本系统网络诊断页实时曲线的数据来源。

## 1.4 NAT 地址映射原理、NAT 分类与 VoIP 穿透难题

网络地址转换（NAT）将局域网私有 IP（RFC 1918）与源端口改写为路由器公网出口 IP 和临时端口，缓解了 IPv4 地址短缺，但也给 SIP 和 RTP 通信带来了两类直接障碍。第一类障碍发生在信令层：SIP 客户端把自己的私有地址写进了应用层文本的 `Via` 和 `Contact` 头域中，普通路由器只改写三四层 IP/UDP 头部而不会重写应用层字段，导致服务器按 `Via` 回包失败，或后续来电按 `Contact` 路由不到私网主机；而且路由器往往会在几十秒无流量后清除 UDP 映射表项，造成被叫离线。第二类障碍发生在媒体层：SDP 的 `c=` 和 `m=` 同样记录着私有地址，并且不同类型 NAT 对外部入站数据包的过滤严格程度不同。表 1-3 总结了 RFC 3489 定义的四类 NAT 行为及本系统的应对方案。

| NAT 类型（RFC 3489） | 端口映射规则 | 外部入站过滤策略 | 常见网络场景 | 本系统对应的穿透方式 |
| :--- | :--- | :--- | :--- | :--- |
| **Full Cone NAT**（完全锥型） | 同一内网 `(IP_in, Port_in)` 固定映射到唯一公网 `(IP_pub, Port_pub)` | 允许任意外部主机向该公网端口发包 | 开放型路由或 DMZ 映射 | 通过 STUN 获取公网反射地址写入 SDP 即可直连 |
| **Restricted Cone NAT**（地址受限锥型） | 映射保持固定（Endpoint-Independent） | 仅放行内网主机此前主动访问过的外部 IP（不限端口） | 部分企业网关、校园网出口 | 经 SIP 交换候选地址后，双方通过 ICE 互发 STUN 打洞 |
| **Port Restricted Cone NAT**（端口受限锥型） | 映射保持固定（Endpoint-Independent） | 要求入站包的源 IP 与源端口都与先前出站目标完全匹配 | 家用 Wi-Fi 路由器、宿舍路由 | PJNATH ICE 对配对候选地址执行双向 STUN 连通性检查打洞 |
| **Symmetric NAT**（对称型 NAT） | 访问不同外部 `(DstIP, DstPort)` 分配不同公网端口 | 严格隔离各目标的映射端口，STUN 反射端口无法给对端复用 | 4G/5G 移动网、严格政企防火墙 | P2P 打洞失效，由 ICE 自动切换至 `coturn` TURN 中继转发 |

综合以上分析，单纯依赖某一种技巧无法覆盖所有网络环境。本项目采用**信令层与媒体层分层协作**的穿透架构：信令层开启 RFC 3581 `rport`（由服务器填入观测到的真实源 IP `received=` 与端口 `rport=` 实现对称回包）、启用 `Contact` 公网地址自动重写以及 15 秒周期 UDP `\r\n` 心跳保活；媒体层则启用 PJNATH 的 ICE + STUN + TURN 框架，同时收集本地直连（`host`）、STUN 反射（`srflx`）和 TURN 中继（`relay`）候选写入 SDP，通过连通性检查优先建立低时延 P2P 通道，仅在遇到对称 NAT 打洞失败时回退至 TURN 中继。

---

# 第二章 开源软件选型、系统架构与核心代码实现

## 2.1 开源组件来源、许可协议与技术特点

立项初期，我们在 PJSIP、Linphone（Belle-SIP）、Sofia-SIP 与 BareSIP 之间做了技术调研。Linphone 依赖树较重、Windows 下源码编译配置繁琐；Sofia-SIP 近年社区更新放缓且缺少完整的内置视频会议桥与 ICE/TURN 封装；相比之下，**PJSIP 2.18** 使用纯 C 编写，自带内存池管理与事件轮询机制，从底层的 SIP/SDP 解析、音视频编解码到 PJNATH（STUN/TURN/ICE）一应俱全，并且从 2.18 版本起正式提供了官方 CMake 构建支持，非常适合跨 macOS 与 Windows 同步开发。表 2-1 整理了本系统实际采用的全部开源组件及其分工。

| 开源软件 / 库 | 官方来源与实测版本 | 许可协议 | 技术特点与本项目用途 |
| :--- | :--- | :--- | :--- |
| **PJSIP（pjproject）** | Teluu / `github.com/pjsip/pjproject` (`v2.18`) | GPLv2 / 商业双许可 | 模块化 VoIP 协议与媒体栈，包含 PJLIB、PJLIB-UTIL、PJNATH、PJMEDIA、PJSIP 与 PJSUA，作为软电话底层引擎 |
| **Qt 6 Widgets** | The Qt Company（macOS `6.12.1` / Win64 `6.8.3`） | LGPLv3 | 跨平台 C++ 桌面 UI 框架，提供 QSS 样式表、`QPainter` 绘图与跨线程信号槽队列，承载五页分区界面 |
| **Cisco OpenH264** | Cisco / `github.com/cisco/openh264`（`2.6.0` / `vcpkg`） | BSD-2-Clause | 开源 H.264/AVC Baseline 实时编解码器，支持码率控制与 RFC 6184 分片，作为两平台默认视频编码器（`H264/97`） |
| **libvpx / VideoToolbox** | WebM `libvpx` 与 Apple VideoToolbox | BSD-3 / 系统框架 | `libvpx` 提供跨平台 `VP8/102` 备选编码；macOS 同时开启硬件 `VideoToolbox`（`H264/98`）减轻 CPU 负担 |
| **SDL2 & libyuv** | Simple DirectMedia Layer / Chromium | zlib / BSD | 提供底层跨平台色彩转换和视频测试驱动支撑（界面主显示由自研 `QtSink` 接管，SDL2 仅作为兼容备选） |
| **FFmpeg（工具库）** | FFmpeg Project（macOS `9.0.2`） | LGPLv2.1+ | 在 macOS 上供 PJMEDIA 调用 `libswscale` 缩放与 `libavformat`；通过编译宏屏蔽其 9.0 版本已删除的旧视频编码接口 |
| **coturn** | `github.com/coturn/coturn`（`4.19.2`） | BSD-3-Clause | 标准 RFC 5389/5766 STUN/TURN 服务器，支持 `lt-cred-mech` 长期凭证认证与 `allow-loopback-peers` 回环中继测试 |
| **Wireshark / tshark** | Wireshark Foundation（`4.6.9`） | GPLv2 | 协议抓包与解剖工具，支持 SIP/SDP/RTP/H.264/RFC 2833/STUN/TURN 解析，用于验证每一步信令与媒体报文 |

PJSIP 2.18 内部遵循严格的分层设计，最底层是 **PJLIB**（屏蔽操作系统差异，提供 `pj_pool_t` 内存池、`pj_grp_lock_t` 引用计数锁、线程抽象和 `ioqueue` 异步套接字）和 **PJLIB-UTIL**（MD5/HMAC、DNS SRV、CRC32 等协议工具）；中层由三大核心库并列构成，分别是处理内网穿透的 **PJNATH**（STUN/TURN/ICE）、处理音视频采集编解码与会议桥混音/分流的 **PJMEDIA** 以及实现 RFC 3261 状态机的 **PJSIP**；最上层则是聚合这些能力的 **PJSUA-LIB**（C 接口）与 **PJSUA2**（C++ 封装）。本项目直接调用 `pjsua-lib` 并在需要深入定制的环节（如信令拦截、视频会议桥抽帧与虚拟摄像头注册）直接接入底层 `pjsip`/`pjmedia` 接口，既保留了简洁的会话控制流程，又拥有足够的底层控制力。

## 2.2 系统总体分层架构与通信拓扑

为了将界面交互代码与复杂的 C 协议栈回调彻底隔离，同时方便两位成员并行开发，我们将客户端 `BUPT-SipPhone` 划分为表现层（Qt 6）、核心层（C++17）、协议栈层（PJSIP 2.18）与系统驱动层四个层次，整体架构与外部服务端拓扑如图 2-1 所示。

![图 2-1 BUPT-SipPhone 系统分层架构与通信拓扑图](../docs/diagrams/01_system_architecture.png)

*图 2-1 BUPT-SipPhone 客户端四层软件架构及与 SIP 呼叫中心、`coturn` 服务器、对端终端的通信拓扑*

表现层（`client/src/ui/`）围绕 `MainWindow` 与 `QStackedWidget` 构建了五页分区界面（通话舞台、联系人与拨号、即时消息、网络诊断与信令抓包、账号与内网穿透设置），该层不引入任何 PJSIP 头文件，仅通过定义好的结构体（`SipTypes.h`）与信号槽向核心层发起请求。核心层（`client/src/core/`）采用 PIMPL 模式封装 `SipEngine`，内部协调 `SipPacketSniffer`、`VideoFrameSink`、`StudioTestCam`、`MediaStatsCollector` 与 `CallStorage` 五个子模块。

在多线程同步设计上，PJSIP 内部的网络收发与音视频编解码运行在独立的 `pj_thread` 工作线程中，而 Qt 规定所有 `QWidget` 的创建与重绘只能在 GUI 主线程执行。如果直接从 PJSUA 回调函数修改界面控件，程序在 macOS 和 Windows 上都会出现随机崩溃或死锁。因此我们在 `SipTypes.h` 中将所有跨线程传递的结构体通过 `Q_DECLARE_METATYPE` 注册至 Qt 元对象系统，并在 `SipEngine` 的每一个静态 PJSUA 回调中统一使用 `QMetaObject::invokeMethod(..., Qt::QueuedConnection)` 把数据和视频帧异步投递回主线程事件循环；反之，从主线程调用 PJSUA 接口前则通过 `ensurePjThreadRegistered()` 保证调用线程已登记到 PJLIB。

在网络拓扑侧，客户端内置了三种预设配置便于不同场合测试：本地呼叫中心模式（连接本机 `bupt_sip_server.py:5060` 与 `coturn:3478`）、无代理 P2P 直连模式（不发 `REGISTER`，直接呼叫 `sip:<IP>:<Port>`）以及北邮校内实验平台模式（预填 `10.105.240.15:5060` 与校内测试分机 `12345`）。

## 2.3 PJSIP 底层模块消息分发与 `mod_bupt_sniffer` 信令拦截实现

PJSIP 的 SIP 核心通过全局唯一的端点对象 `pjsip_endpoint` 调度所有注册模块（`pjsip_module`）。收到 UDP/TCP 数据报后，传输层解析出 `pjsip_rx_data` 并交给端点，端点按模块优先级数值从小到大依次调用各模块的 `on_rx_request` 或 `on_rx_response`。若某一模块返回 `PJ_TRUE`，说明报文已被消费，分发立即终止；返回 `PJ_FALSE` 则继续流向事务层（`PRIORITY: 48`）、对话/UA 层（`PRIORITY: 32`）与 PJSUA 应用层（`PRIORITY: 64`）。发送报文时则逆向经过 `on_tx_request` / `on_tx_response` 后进入传输层写出。

为了在客户端界面内直接查看每一条真实 SIP/SDP 报文（方便演示和调试而无需反复切回 Wireshark），我们在 `client/src/core/SipPacketSniffer.cpp` 中定义了一个轻量级模块 `mod-bupt-sniffer`，将其优先级设为 `PJSIP_MOD_PRIORITY_TRANSPORT_LAYER - 1`，挂在传输层之后、所有协议处理层之前。该模块在接收回调里始终返回 `PJ_FALSE`、在发送回调里返回 `PJ_SUCCESS`，仅做只读拷贝并提取源目的地址与完整原始文本，对原有事务状态机零影响，其分发与跨线程投递路径如图 2-2 所示。

![图 2-2 PJSIP 2.18 模块分发链与 mod_bupt_sniffer 信令拦截架构图](../docs/diagrams/02_pjsip_message_dispatch.png)

*图 2-2 PJSIP 2.18 协议栈模块分发优先级链与 `mod_bupt_sniffer` 只读拦截机制*

下面摘录 `client/src/core/SipPacketSniffer.cpp` 中的核心截获与注册逻辑（第 134–247 行）：

```cpp
// client/src/core/SipPacketSniffer.cpp — PJSIP 底层只读信令拦截模块
void handleRx(pjsip_rx_data* rdata) {
    if (!rdata) return;
    SipPacketRecord rec;
    if (rdata->msg_info.msg_buf && rdata->msg_info.len > 0) {
        rec.rawMessage = QString::fromUtf8(rdata->msg_info.msg_buf,
                                           rdata->msg_info.len);
    }
    rec.srcAddr = QStringLiteral("%1:%2")
        .arg(QString::fromUtf8(rdata->pkt_info.src_name))
        .arg(rdata->pkt_info.src_port);
    rec.dstAddr  = formatTransportLocalAddr(rdata->tp_info.transport);
    rec.protocol = formatProtocol(rdata->tp_info.transport);
    fillCommonFields(rec, rdata->msg_info.msg, false);
    emitRecord(rec);
}

void handleTx(pjsip_tx_data* tdata) {
    if (!tdata) return;
    SipPacketRecord rec;
    if (tdata->buf.start && tdata->buf.cur > tdata->buf.start) {
        const auto len = static_cast<int>(tdata->buf.cur - tdata->buf.start);
        rec.rawMessage = QString::fromUtf8(tdata->buf.start, len);
    }
    rec.srcAddr  = formatTransportLocalAddr(tdata->tp_info.transport);
    rec.dstAddr  = QStringLiteral("%1:%2")
        .arg(QString::fromUtf8(tdata->tp_info.dst_name))
        .arg(tdata->tp_info.dst_port);
    rec.protocol = formatProtocol(tdata->tp_info.transport);
    fillCommonFields(rec, tdata->msg, true);
    emitRecord(rec);
}

// 接收回调返回 PJ_FALSE，让原始报文继续进入事务层与对话层
pj_bool_t onRxRequest(pjsip_rx_data* rdata)  { handleRx(rdata); return PJ_FALSE; }
pj_bool_t onRxResponse(pjsip_rx_data* rdata) { handleRx(rdata); return PJ_FALSE; }
pj_status_t onTxRequest(pjsip_tx_data* tdata)  { handleTx(tdata); return PJ_SUCCESS; }
pj_status_t onTxResponse(pjsip_tx_data* tdata) { handleTx(tdata); return PJ_SUCCESS; }

pjsip_module mod_bupt_sniffer = {
    nullptr, nullptr,
    {const_cast<char*>("mod-bupt-sniffer"), 16},
    -1,
    PJSIP_MOD_PRIORITY_TRANSPORT_LAYER - 1, // 紧贴传输层的最高截获优先级
    nullptr, nullptr, nullptr, nullptr,
    &onRxRequest, &onRxResponse, &onTxRequest, &onTxResponse,
    nullptr
};

bool SipPacketSniffer::registerModule(PacketCallback callback) {
    unregisterModule();
    pjsip_endpoint* endpt = pjsua_get_pjsip_endpt();
    if (!endpt) return false;
    {
        std::lock_guard<std::mutex> lock(g_snifferMutex);
        g_packetCallback = std::move(callback);
    }
    mod_bupt_sniffer.id = -1;
    if (pjsip_endpt_register_module(endpt, &mod_bupt_sniffer) != PJ_SUCCESS) {
        return false;
    }
    m_registered = true;
    return true;
}
```

初始化顺序上有两个细节非常关键：第一，`SipEngine::initialize()` 在 `pjsua_init()` 刚完成、尚未创建 UDP 传输和发起注册之前就注册 `mod_bupt_sniffer`，这样从第一条无鉴权 `REGISTER` 开始的所有交互都能完整记录下来；第二，`handleTx` 优先读取 PJSIP 已经序列化好的发送缓冲区 `tdata->buf.start .. tdata->buf.cur`，因此界面中看到的 `Content-Length`、随机 `branch` 与 SDP 内容和实际网卡发出的字节完全一致。

## 2.4 音视频采集、编解码、Qt 画中画渲染与 `BUPT Studio Cam`

在早期测试 PJSIP 自带的 `vidgui` 示例时，我们发现它默认借助 SDL2 弹出独立的系统窗口来显示远端和本地视频。这种做法有两个明显弊端：一是无法与 Qt 主界面融为一体，很难在视频上叠加分辨率、码率或画中画（PiP）预览；二是在 macOS 上，Cocoa 严格要求窗口创建和刷新必须在主线程进行，而 PJSIP 后台视频线程直接驱动 SDL2 窗口很容易触发运行期断言异常。

为此，我们在 PJSIP 2.18 的视频会议桥基础上重新设计了音视频处理链路，完整数据流如图 2-3 所示。

![图 2-3 音视频采集、编解码、传输与 Qt 画中画渲染流水线图](../docs/diagrams/03_av_media_pipeline.png)

*图 2-3 客户端音视频处理流水线：集成 `BUPT Studio Cam` 采集、视频会议桥抽帧、`QtSink` 无弹窗渲染及音频会议桥混音录音*

具体而言，视频显示部分由 `VideoFrameSink.cpp` 中的两项机制协同完成。首先，通过 `pjmedia_vid_register_factory()` 注册一个轻量级无头渲染设备驱动 `QtSink Renderer`，并将账号配置的 `vid_rend_dev` 与预览窗口渲染器全部指向该设备，同时关闭 `vid_in_auto_show` 和 `vid_preview_enable_native`。这样 PJMEDIA 的视频管线正常运转，但永远不会弹出多余的 SDL 窗口。其次，在通话媒体激活（`on_call_media_state`）或开启本地预览时，`VideoFrameSink::attachToConfSlot()` 创建自定义 `pjmedia_port`，通过 `pjsua_vid_conf_add_port()` 和 `pjsua_vid_conf_connect()` 分别连接到远端解码槽位（`med.stream.vid.dec_slot`）与本地预览槽位，在 `put_frame` 回调中拿到原始解码帧，节流后用定点 BT.601 公式转为 `QImage::Format_RGB32` 投递给 `VideoStageWidget` 绘制主画面与右下角画中画。由于 PJSIP 2.18 的视频会议桥在移除端口时采用异步延迟销毁机制，我们还必须显式调用 `pjmedia_port_init_grp_lock()` 绑定组锁并设置 `on_destroy` 回调，等待会议桥释放全部引用后再回收 `pj_pool_t`，避免挂断通话时产生野指针崩溃。

`client/src/core/VideoFrameSink.cpp` 的核心桥接与色彩转换代码如下（第 295–485 行）：

```cpp
// client/src/core/VideoFrameSink.cpp — 视频会议桥挂载与 BT.601 I420->RGB32 转换
bool VideoFrameSink::attachToConfSlot(pjsua_conf_port_id srcSlot,
                                      const QString& portName,
                                      FrameCallback callback) {
    if (srcSlot == PJSUA_INVALID_ID) return false;
    detach();

    pjsua_vid_conf_port_info srcInfo;
    pj_bzero(&srcInfo, sizeof(srcInfo));
    if (pjsua_vid_conf_get_port_info(srcSlot, &srcInfo) != PJ_SUCCESS)
        return false;

    pjmedia_format sinkFmt = srcInfo.format;
    const auto* vfd = pjmedia_format_get_video_format_detail(&sinkFmt, PJ_TRUE);
    if (!vfd || vfd->size.w == 0 || vfd->size.h == 0) {
        pjmedia_format_init_video(&sinkFmt, PJMEDIA_FORMAT_I420,
                                  kDefaultWidth, kDefaultHeight, 15, 1);
    }

    auto state = std::make_shared<PortState>();
    state->pool = pjsua_pool_create(portName.toUtf8().constData(), 4096, 4096);
    pj_str_t pjName;
    pj_strdup2(state->pool, &pjName, portName.toUtf8().constData());
    pj_bzero(&state->port, sizeof(state->port));
    pjmedia_port_info_init2(&state->port.info, &pjName,
                            PJMEDIA_SIG_CLASS_PORT_VID('Q', 'T'),
                            PJMEDIA_DIR_RENDER, &sinkFmt);

    auto* holder = new std::shared_ptr<PortState>(state);
    state->port.put_frame       = &VideoFrameSink::onPutFrame;
    state->port.on_destroy      = &VideoFrameSink::onPortDestroy;
    state->port.port_data.pdata = holder;
    state->callback = std::move(callback);
    state->srcSlot  = srcSlot;
    state->active.store(true, std::memory_order_release);

    // PJSIP 2.18 视频会议桥要求端口初始化组锁，配合 on_destroy 异步回收内存池
    if (pjmedia_port_init_grp_lock(&state->port, state->pool, nullptr) != PJ_SUCCESS)
        return false;
    if (pjsua_vid_conf_add_port(state->pool, &state->port, nullptr,
                                &state->sinkSlot) != PJ_SUCCESS) {
        pjmedia_port_destroy(&state->port);
        return false;
    }
    if (pjsua_vid_conf_connect(srcSlot, state->sinkSlot, nullptr) != PJ_SUCCESS) {
        pjsua_vid_conf_remove_port(state->sinkSlot);
        pjmedia_port_destroy(&state->port);
        return false;
    }
    std::lock_guard<std::mutex> lock(m_mutex);
    m_current = state;
    return true;
}

inline QRgb yuvToRgb(int yVal, int uVal, int vVal) {
    const int c = yVal - 16, d = uVal - 128, e = vVal - 128;
    const int r = clampByte((298 * c + 409 * e + 128) >> 8);
    const int g = clampByte((298 * c - 100 * d - 208 * e + 128) >> 8);
    const int b = clampByte((298 * c + 516 * d + 128) >> 8);
    return qRgb(r, g, b);
}
```

此外，在双开本地客户端做视频联调与自动化抓包时，两台实例无法同时独占一台物理摄像头；而 PJSIP 内置的 SMPTE 彩条测试源不仅画面刺眼，而且画面静止不动，导致 H.264 帧间编码码率极低，难以真实检验动态视频传输与 FU-A 分片。因此我们在 `client/src/core/StudioTestCam.cpp` 中用纯 C++17 编写了一个零外部依赖的自定义采集驱动 **`BUPT Studio Cam`**（实现 `pjmedia_vid_dev_factory_op` 接口，同时支持 macOS 与 Windows 编译）。该驱动预先缓存好柔和深蓝网格底图，每帧在不到 `0.6 ms` 内叠加呼吸状态点、当前终端 SIP URI 标签、实时计时器、单调递增的 `Frame #` 帧号以及双谐波动态曲线，再按 BT.601 标准将 RGB 转为 `640×480` 的 `PJMEDIA_FORMAT_I420` 帧送入视频会议桥和 OpenH264 编码器。在设置页或通话中，用户也可以随时在 `BUPT Studio Cam`、真实摄像头（AVFoundation / DirectShow）与 `Colorbar` 之间热切换。

## 2.5 双层内网穿透技术与 NAT 探测实现

对应第一章 1.4 节讨论的四类 NAT 限制，我们在客户端与服务端之间建立了信令层与媒体层协同配合的穿透机制，整体原理如图 2-4 所示。

![图 2-4 NAT 四种类型对比与信令层+媒体层双层内网穿透原理图](../docs/diagrams/04_nat_traversal_ice.png)

*图 2-4 RFC 3489 四种 NAT 类型对比及 BUPT-SipPhone 信令层与媒体层分层穿透原理*

在信令层，客户端开启 RFC 3581 `rport`（`disable_rport = PJ_FALSE`）与 `allow_via_rewrite = PJ_TRUE`，在发出的顶层 `Via` 头域附带空 `rport` 参数。服务端 `bupt_sip_server.py` 收到报文后立即把观测到的实际源 IP 写入 `received=`、源端口写入 `rport=`，并按该地址回送响应。当客户端从 `200 OK` 中发现自己的公网映射地址发生变化时，`PJSUA_CONTACT_REWRITE_ALWAYS_UPDATE` 会自动刷新注册绑定，再辅以 15 秒周期的 UDP `\r\n` 心跳包维持路由器 NAT 表项不超时。

在媒体层，`SipEngine` 为账号启用了 PJNATH 的 ICE（RFC 8445）、STUN（RFC 5389）与 TURN（RFC 5766）功能。呼叫建立前，PJNATH 并行收集本地网卡地址（`host`）、经 `coturn:3478` 反射得到的公网地址（`srflx`）以及经长期凭证 `bupt:bupt2026` 申请到的中继端口（`relay`，端口区间 `49152–49300`）写入 SDP。双方交换 SDP 后按优先级执行 STUN 连通性测试：局域网或锥型 NAT 下优先以 `host`/`srflx` 直连以获得最低时延；对称 NAT 打洞失败时自动回退至 `relay` 通道保证通话正常接通。另外，我们在开发机上开启代理工具时遇到过虚拟网卡 `198.18.0.0/15` 排在接口列表首位、污染 SIP/RTP 地址的问题，为此编写了 `resolveLocalIpv4()` 显式过滤 `198.18.0.0/15`、`169.254.0.0/16` 与 `utun`/`docker` 接口，同时在开启 ICE 时保持 `rtp_cfg.bound_addr = 0.0.0.0`，以满足 RFC 8445 收集非回环 `host` 候选的要求。

为了方便用户在设置页面直接诊断当前网络环境，`SipEngine::runNatDetection()` 在调用 PJSIP 原生 `pjsua_detect_nat_type()` 的同时，使用 Qt `QUdpSocket` 手动组装标准的 20 字节 RFC 5389 STUN Binding Request（带 Magic Cookie `0x2112A442` 与 96 位随机 Transaction ID），解析返回报文中的 `0x0020 XOR-MAPPED-ADDRESS` 属性还原真实反射端口与 IP，并结合检测结果输出穿透配置建议。相关核心实现摘录自 `client/src/core/SipEngine.cpp`：

```cpp
// client/src/core/SipEngine.cpp — 信令层 rport/Contact 与媒体层 ICE/STUN/TURN 配置
pjsip_cfg()->endpt.disable_rport = cfg.enableRport ? PJ_FALSE : PJ_TRUE;
accCfg.allow_contact_rewrite  = cfg.allowContactRewrite ? PJ_TRUE : PJ_FALSE;
accCfg.contact_rewrite_method = PJSUA_CONTACT_REWRITE_ALWAYS_UPDATE;
accCfg.allow_via_rewrite      = cfg.enableRport ? PJ_TRUE : PJ_FALSE;
accCfg.ka_interval            = cfg.keepAliveSec > 0 ? cfg.keepAliveSec : 0;
accCfg.ka_data                = pj_str(const_cast<char*>("\r\n"));

// 启用 PJNATH ICE + STUN + TURN
accCfg.ice_cfg_use            = PJSUA_ICE_CONFIG_USE_CUSTOM;
accCfg.ice_cfg.enable_ice     = cfg.enableIce ? PJ_TRUE : PJ_FALSE;
accCfg.sip_stun_use           = (hasStun && !cfg.p2pMode)
                                ? PJSUA_STUN_USE_DEFAULT : PJSUA_STUN_USE_DISABLED;
accCfg.media_stun_use         = (hasStun && cfg.enableIce)
                                ? PJSUA_STUN_USE_DEFAULT : PJSUA_STUN_USE_DISABLED;

accCfg.turn_cfg_use           = PJSUA_TURN_CONFIG_USE_CUSTOM;
accCfg.turn_cfg.enable_turn   = (cfg.enableTurn && !turnSrvUtf8.isEmpty())
                                ? PJ_TRUE : PJ_FALSE;
if (accCfg.turn_cfg.enable_turn) {
    accCfg.turn_cfg.turn_server    = pj_str(turnSrvUtf8.data());
    accCfg.turn_cfg.turn_conn_type = PJ_TURN_TP_UDP;
    accCfg.turn_cfg.turn_auth_cred.type = PJ_STUN_AUTH_CRED_STATIC;
    accCfg.turn_cfg.turn_auth_cred.data.static_cred.realm =
        pj_str(const_cast<char*>("*"));
    accCfg.turn_cfg.turn_auth_cred.data.static_cred.username =
        pj_str(turnUserUtf8.data());
    accCfg.turn_cfg.turn_auth_cred.data.static_cred.data_type = PJ_STUN_PASSWD_PLAIN;
    accCfg.turn_cfg.turn_auth_cred.data.static_cred.data =
        pj_str(turnPassUtf8.data());
}
```

```cpp
// client/src/core/SipEngine.cpp — RFC 5389 STUN Binding 与 XOR-MAPPED-ADDRESS 解码
QByteArray req(20, '\0');
auto* r = reinterpret_cast<uint8_t*>(req.data());
r[0] = 0x00; r[1] = 0x01; // Binding Request
r[4] = 0x21; r[5] = 0x12; r[6] = 0xA4; r[7] = 0x42; // Magic Cookie
for (int i = 8; i < 20; ++i)
    r[i] = static_cast<uint8_t>(QRandomGenerator::global()->bounded(256));
// 收到 0x0101 Binding Success Response 并校验 Transaction ID 后解析属性：
if ((attrType == 0x0020 || attrType == 0x0001) && attrLen >= 8 && family == 0x01) {
    uint16_t mappedPort = (b[valPos + 2] << 8) | b[valPos + 3];
    uint32_t ipRaw = (uint32_t(b[valPos + 4]) << 24) | (uint32_t(b[valPos + 5]) << 16) |
                     (uint32_t(b[valPos + 6]) << 8)  |  uint32_t(b[valPos + 7]);
    if (attrType == 0x0020) { // XOR-MAPPED-ADDRESS 按 RFC 5389 异或还原
        mappedPort ^= 0x2112;
        ipRaw      ^= 0x2112A442u;
    }
    *outMappedAddr = QStringLiteral("%1:%2")
        .arg(QHostAddress(ipRaw).toString()).arg(mappedPort);
}
```

## 2.6 扩展通信功能、五页分区界面与本地 SIP 呼叫中心设计

在完成基础音视频通话与穿透引擎后，我们继续补齐了实际软电话常用的状态监控、会话控制与本地服务端测试能力。

首先是实时网络质量采集模块 `MediaStatsCollector.cpp`。引擎内定时器每 `500 ms` 遍历当前通话的活跃媒体轨道，调用 `pjsua_call_get_stream_stat()` 读取 RTCP 往返时延（RTT）、接收端到达间隔抖动（Jitter）、收发包数与累计丢包数，根据两次采样间的时间差 `dtSec` 和字节增量实时换算音视频双向码率（kbps），并借助 `pjsua_call_get_med_transport_info()` 读出 ICE 当前获胜的候选对地址。核心代码如下：

```cpp
// client/src/core/MediaStatsCollector.cpp — 500ms RTCP QoS 采集与增量码率计算
pjsua_stream_stat stat;
pj_bzero(&stat, sizeof(stat));
if (pjsua_call_get_stream_stat(callId, med.index, &stat) == PJ_SUCCESS) {
    curAudioTxBytes = stat.rtcp.tx.bytes;
    curAudioRxBytes = stat.rtcp.rx.bytes;
    snap.txPackets += stat.rtcp.tx.pkt;
    snap.rxPackets += stat.rtcp.rx.pkt;
    snap.rxLost    += static_cast<quint32>(stat.rtcp.rx.loss);
    const unsigned rttUsec = stat.rtcp.rtt.last > 0 ? stat.rtcp.rtt.last
                                                    : stat.rtcp.rtt.mean;
    const unsigned jitUsec = stat.rtcp.rx.jitter.last > 0 ? stat.rtcp.rx.jitter.last
                                                          : stat.rtcp.rx.jitter.mean;
    if (rttUsec > 0) snap.rttMs    = static_cast<double>(rttUsec) / 1000.0;
    if (jitUsec > 0) snap.jitterMs = static_cast<double>(jitUsec) / 1000.0;
}
snap.videoRxKbps = computeKbps(curVideoRxBytes, m_prevVideoRxBytes, dtSec);
```

其次是通话扩展控制功能。通话保持与恢复分别调用 `pjsua_call_set_hold()` 和 `pjsua_call_reinvite(targetId, PJSUA_CALL_UNHOLD, nullptr)`，通过对话内 `re-INVITE` 切换 `a=sendonly` 与 `a=sendrecv`；即时消息基于 `pjsua_im_send()` 发送 UTF-8 编码的 RFC 3428 `MESSAGE` 报文，并在 `on_pager2` 回调中写入 `CallStorage` 的本地 JSON 文件；DTMF 优先以 `PJSUA_DTMF_METHOD_RFC2833` 发送，失败时自动退回 SIP `INFO`；通话录音则调用 `pjsua_recorder_create()` 创建一个 `16 kHz / 16-bit` 单声道 PCM WAV 写入端口，在 PJMEDIA 音频会议桥上同时连通本地麦克风（槽位 `0`）和远端语音槽位，实现双方声音实时混音保存。

在图形界面设计上，我们的第一版实现曾采用单屏三栏深色布局，把联系人、视频舞台、拨号盘、图表和抓包日志全部挤在同一个页面中，实际使用时信息密度过高、文字容易截断。在后续重构中，我们改为类似现代桌面通信软件的**左侧深蓝导航栏（`76px`）+ 五页 `QStackedWidget` 分区布局**，默认启用清爽高对比度的浅色主题（`bupt_light.qss`），并保留一键切换深色主题（`bupt_theme.qss`）。五个独立页面分别承担音视频通话、联系人与拨号盘、双栏即时消息、网络监控与宽屏 SIP 抓包、账号与内网穿透设置，使视频舞台、折线图和原始 SIP 报文解析区域都获得了充裕的展示空间。另外，客户端还提供了 `--control-port` 本地环回 JSON 自动化接口和无界面 `--self-test` 自检参数，方便脚本驱动联调与云端持续集成测试。

服务端方面，为避免在非校园网环境下无法连接校内服务器 `10.105.240.15`，我们使用纯 Python 3 `asyncio` 实现了零第三方依赖的本地呼叫中心 `server/sip_server/bupt_sip_server.py`，同时监听 UDP 与 TCP 5060 端口。服务端支持账号注册与 Digest MD5 鉴权、`Via` 头域 `received`/`rport` 自动注入、注册后立即下发与周期 30 秒的 `OPTIONS` 保活、`Record-Route;lr` 有状态呼叫代理以及四级对话内路由解析（外部 `Route` -> 活动对话表 -> 注册绑定表 -> Request-URI）。此外，服务端内置了 `12345` 语音测试分机（模拟北邮校内测试号），接听后会先播放一段编码为 20 ms G.711 PCMU RTP 包的 440Hz/554Hz/659Hz/880Hz 欢迎提示音，1.6 秒后自动切入对称 RTP 语音回环。其 Digest MD5 校验与 `rport` 注入代码摘录如下：

```python
# server/sip_server/bupt_sip_server.py — Via rport 注入与 Digest MD5 校验
def inject_via_nat_params(via_value: str, src_ip: str, src_port: int) -> str:
    """RFC 3261 18.2.1 & RFC 3581: 写入 received=<src_ip> 并填充 rport=<src_port>"""
    via = parse_via(via_value)
    via.set_param("received", src_ip)
    if via.has_param("rport"):
        existing = via.get_param("rport")
        if existing is None or existing == "":
            via.set_param("rport", str(src_port))
    return via.to_string()

def compute_digest_response(username: str, realm: str, password: str,
                            method: str, uri: str, nonce: str,
                            qop=None, nc=None, cnonce=None) -> str:
    ha1 = hashlib.md5(f"{username}:{realm}:{password}".encode("utf-8")).hexdigest()
    ha2 = hashlib.md5(f"{method}:{uri}".encode("utf-8")).hexdigest()
    material = f"{ha1}:{nonce}:{nc or ''}:{cnonce or ''}:{qop}:{ha2}" if qop \
               else f"{ha1}:{nonce}:{ha2}"
    return hashlib.md5(material.encode("utf-8")).hexdigest()
```

---

# 第三章 开发环境、小组协作方法与跨平台编译流程

## 3.1 开发环境与依赖版本清单

本实验的主要编码与本地抓包调试在 macOS Apple Silicon（ARM64）机器上进行，同时为了保证课程验收时可以直接在 Windows 电脑上双击运行，我们在 GitHub Actions 的 Windows Server 2025（x64）环境中配置了完整的 MSVC 编译与打包流程。表 3-1 列出了本地开发、Windows 交付与服务端联调所用的实际软件版本。

| 环境类别 | 组件 / 工具 | 实测版本与平台 | 用途说明 |
| :--- | :--- | :--- | :--- |
| **macOS 本地环境** | 操作系统与芯片 | macOS 27.0.1（Build 26A434），Apple Silicon `arm64` | 主力代码编写、双客户端音视频联调与自动化抓包 |
| **macOS 本地环境** | 编译器与构建链 | Apple Clang + CMake `4.5.2` + Ninja | C++17 编译与 PJSIP 2.18 静态库构建 |
| **macOS 本地环境** | UI 与多媒体库 | Qt `6.12.1`、SDL2、OpenH264、libvpx、FFmpeg `9.0.2`、Opus | Homebrew 统一安装；提供 H.264/VP8 编解码与 Qt 界面 |
| **Windows x64 环境** | CI 主机与 SDK | `windows-latest`（Windows Server 2025，SDK `10.0.26100.0`） | 洁净环境下自动编译、打包并验证 Windows 便携版 |
| **Windows x64 环境** | 编译器与生成器 | Visual Studio 18（2026）Enterprise，MSVC `19.52.37032.0` + Ninja | 生成原生 PE32+ x86-64 可执行文件，使用 Windows Schannel |
| **Windows x64 环境** | UI 与第三方依赖 | Qt `6.8.3`（`win64_msvc2022_64`）+ `vcpkg`（`x64-windows`） | 由 `vcpkg` 提供 `sdl2`、`openh264`、`libvpx`、`opus` 库与 DLL |
| **服务端与分析环境** | SIP 与 NAT 服务 | Python `3.12.16`（`bupt_sip_server.py`）+ `coturn 4.19.2` | 本地 RFC 3261 注册/代理/IVR `12345` 及 UDP/TCP `3478` 服务 |
| **服务端与分析环境** | 抓包与文档工具 | Wireshark / `tshark 4.6.9`、`python-docx 1.2.0`、LibreOffice | `.pcapng` 协议字段解剖、图表绘制与实验报告生成 |

## 3.2 两人小组 GitFlow 分支协作规范与职责分工

两位同学在开发过程中采用精简版 GitFlow 工作流来协同管理代码仓库，并在功能分支合入 `main` 前执行交叉代码审查和自动编译检查，整体分支协作与持续集成流程如图 3-1 所示。

![图 3-1 两人小组 GitFlow 分支协作与 GitHub Actions 自动化构建流水线图](../docs/diagrams/06_dev_gitflow_cicd.png)

*图 3-1 两人小组分支管理、接口契约评审与 Windows x64 自动打包流程*

两位成员的具体模块分工如表 3-2 所示：

| 小组成员 | 负责分支 | 主要负责目录与模块 | 联调接口与主要产出 |
| :--- | :--- | :--- | :--- |
| **[成员1姓名]**（学号：[成员1学号]） | `feature/core-pjsip`<br>`feature/server-capture` | `client/src/core/*`、`client/config/config_site.h`、`client/CMakeLists.txt`、`server/sip_server/bupt_sip_server.py`、`server/turn_server/*`、`scripts/run_e2e_capture.py` | 定义 `SipTypes.h` 与 `SipEngine.h` 公共头文件；实现 PJSIP 引擎、视频会议桥、`BUPT Studio Cam`、ICE/STUN/TURN、本地 SIP 服务器及抓包分析脚本 |
| **[成员2姓名]**（学号：[成员2学号]） | `feature/ui-qt6`<br>`ci/windows-release` | `client/src/ui/*`、`client/resources/*`、`client/src/main.cpp`、`.github/workflows/build-windows.yml`、`client/scripts/build_windows.ps1`、`docs/diagrams/*` | 基于 `SipEngine.h` 信号槽接口开发五页浅/深双主题 Qt 6 界面、QoS 图表与信令查看器；维护 Windows 自动构建脚本并完成双平台验收测试 |

实际配合中有三点经验让联调顺畅很多。第一是先约定头文件再并行写代码：动手前我们共同定下了 `SipTypes.h` 和 `SipEngine.h` 中所有信号、槽函数以及配置结构体字段，之后核心层与界面层可以独立推进，后期界面从三栏重构为五页时，核心层代码几乎不需要改动。第二是合理配置 `.gitignore`（排除 `client/build/`、`client/third_party/`、`.venv/` 和临时预览图），并按功能模块拆分为清晰的原子提交（从最早的 `802ab2b` 站点配置，依次演进到服务端 `e5d59b0`、核心引擎 `5bbf1e5`、界面 `952ebb9`、Windows CI `b162a71` 以及最新五页重构与虚拟摄像头提交 `a61ec99`）。第三是给客户端加了 `--self-test` 参数，每次提交合入 `main` 后不仅在本地跑单元测试，还能让 GitHub Actions 在 Windows 虚拟机里实际启动编译出的 `.exe` 验证运行库完整。

## 3.3 `config_site.h` 关键编译宏配置解析

PJSIP 在编译阶段依赖 `pjlib/include/pj/config_site.h` 决定是否启用视频子系统、各平台采集驱动以及具体编解码器。为了保证 macOS 和 Windows 使用同一份站点配置，我们将它放在版本库的 `client/config/config_site.h`，在构建脚本中自动复制到 `pjproject/pjlib/include/pj/config_site.h`。完整内容如下：

```c
/* client/config/config_site.h — BUPT-SipPhone PJSIP 2.18 跨平台站点配置 */
#ifndef __PJ_CONFIG_SITE_H__
#define __PJ_CONFIG_SITE_H__

/* 启用视频子系统与 libyuv 像素格式库 */
#define PJMEDIA_HAS_VIDEO                   1
#define PJMEDIA_HAS_LIBYUV                  1

/* 启用 SDL2、Colorbar 彩条与 Null 虚拟设备 */
#define PJMEDIA_VIDEO_DEV_HAS_SDL           1
#define PJMEDIA_VIDEO_DEV_HAS_CBAR_SRC      1
#define PJMEDIA_VIDEO_DEV_HAS_NULL          1

/* 启用跨平台 H.264 (OpenH264) 与 VP8 (libvpx) 编解码器 */
#ifndef PJMEDIA_HAS_OPENH264_CODEC
#   define PJMEDIA_HAS_OPENH264_CODEC       1
#endif
#ifndef PJMEDIA_HAS_VPX_CODEC
#   define PJMEDIA_HAS_VPX_CODEC            1
#endif
#ifndef PJMEDIA_HAS_VPX_CODEC_VP8
#   define PJMEDIA_HAS_VPX_CODEC_VP8        1
#endif
#ifndef PJMEDIA_HAS_FFMPEG
#   if defined(__APPLE__)
#       define PJMEDIA_HAS_FFMPEG           1
#   else
#       define PJMEDIA_HAS_FFMPEG           0
#   endif
#endif
/* FFmpeg 9.0.2 (libavcodec 63.x) 移除了 AVCodec::pix_fmts 与 supported_framerates，
 * 会导致 PJSIP 2.18 的 legacy ffmpeg_vid_codecs.c 编译失败；保留 PJMEDIA_HAS_FFMPEG=1
 * 供 swscale 使用，同时关闭旧 FFmpeg 编码包装器，由 OpenH264/VideoToolbox/libvpx 负责视频编码 */
#ifndef PJMEDIA_HAS_FFMPEG_VID_CODEC
#   define PJMEDIA_HAS_FFMPEG_VID_CODEC     0
#endif

/* 按操作系统启用对应摄像头驱动与硬件编解码 */
#if defined(_WIN32)
#   define PJMEDIA_VIDEO_DEV_HAS_DSHOW      1
#elif defined(__APPLE__)
#   define PJMEDIA_VIDEO_DEV_HAS_DARWIN     1
#   define PJMEDIA_HAS_VID_TOOLBOX_CODEC    1
#endif

/* 调大 SIP 单包缓冲上限，容纳携带多组 ICE 候选和音视频编解码的大尺寸 SDP */
#define PJSIP_MAX_PKT_LEN                   6000

#endif /* __PJ_CONFIG_SITE_H__ */
```

与往年实验指导中在 Visual Studio 2019 里打开 `.sln`、手工为几十个子工程添加 SDL2/FFmpeg/OpenH264 头文件与库目录的方式相比，PJSIP 2.18 的官方 CMake 构建方式明显更可靠。编译安装 PJSIP 后会自动导出 `lib/cmake/Pj/PjConfig.cmake`，我们的客户端 `client/CMakeLists.txt` 只需要 `find_package(Pj CONFIG)` 并链接 `Pj::pjsua-lib`，所有底层传递静态库和编译宏即可自动带入。此外，我们在开启 ICE 和 TURN 后发现单条 `INVITE` 加上完整 SDP（含音频、视频、文本三轨道及多网卡 `host`/`srflx`/`relay` 候选）达到了 `5,268` 字节，超出了 PJSIP 默认包长限制，因此将 `PJSIP_MAX_PKT_LEN` 明确增大到 `6000`。

## 3.4 Windows x64 编译流程与 GitHub Actions 自动打包验证

为了既支持在本地 Windows 电脑用 Visual Studio 2022/2026 一键构建，也能在云端自动化复现打包，我们编写了本地脚本 `client/scripts/build_windows.ps1` 以及 GitHub Actions 工作流 `.github/workflows/build-windows.yml`。整个 Windows 构建分为五个步骤：初始化 MSVC x64 编译环境并安装 Qt `6.8.3`；通过 `vcpkg` 安装 `sdl2`、`openh264`、`libvpx` 和 `opus`（`x64-windows`）；浅克隆 PJSIP `2.18`、注入 `config_site.h` 并以 Ninja 构建静态库（SSL 选用 Windows 原生 `schannel`，省去额外打包 OpenSSL），编译前还会扫描 `CMakeCache.txt` 确认 6 项音视频选项均为 `ON`；配置并编译 Release 版本的 `BUPT-SipPhone.exe`；最后运行 `windeployqt --release --no-translations --no-compiler-runtime`，汇集 `vcpkg` 动态库与 MSVC 14.52 C++ 运行库（`vcruntime140*`、`msvcp140*`、`concrt140`），并在清空外部工具路径的隔离 `PATH` 下运行 `--self-test --null-audio` 做便携性验收。

`.github/workflows/build-windows.yml` 中的核心构建与隔离自检步骤如下：

```yaml
# .github/workflows/build-windows.yml — PJSIP 2.18 静态构建与隔离 PATH 自检
cmake -S $pjSrc -B $pjBuild -G Ninja `
  -DCMAKE_BUILD_TYPE=Release `
  -DCMAKE_INSTALL_PREFIX="$pjInstall" `
  -DCMAKE_PREFIX_PATH="$vcpkgPrefix" `
  -DCMAKE_IGNORE_PREFIX_PATH="C:/Strawberry/c;C:/msys64/mingw64;C:/msys64/usr" `
  -DBUILD_SHARED_LIBS=OFF -DPJ_WITH_CXX=ON -DPJLIB_WITH_SSL=schannel `
  -DPJMEDIA_WITH_VIDEO=ON -DPJMEDIA_WITH_FFMPEG=OFF `
  -DPJMEDIA_WITH_VIDEODEV_DSHOW=ON -DPJMEDIA_WITH_VIDEODEV_SDL=ON `
  -DPJMEDIA_WITH_OPEN_H264_CODEC=ON -DPJMEDIA_WITH_VPX_CODEC=ON `
  -DPJMEDIA_WITH_OPUS_CODEC=ON

# 剥离 Qt/vcpkg/MSVC 路径后运行自检，确认便携目录不依赖本机预装环境
$env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
Start-Process -FilePath "$pkgDir\BUPT-SipPhone.exe" `
  -ArgumentList "--self-test", "--null-audio" -NoNewWindow -Wait -PassThru
```

五页界面重构与 `BUPT Studio Cam` 合入主干（提交 `a61ec99`）后，该工作流在 GitHub Actions 上成功运行并通过全部检查，产物已下载归档至 `release-windows/BUPT-SipPhone-win64/`，完整构建日志记录于 `release-windows/BUILD_VERIFICATION.txt`。主要验证数据汇总如表 3-3 所示。

| 验证项目 | 实测结果（来源：`release-windows/BUILD_VERIFICATION.txt`） |
| :--- | :--- |
| **GitHub Actions 构建记录** | Run ID **`51778313397`**（Job ID `160071585199`，提交 `a61ec99`），状态 **`success`**；命中缓存后总耗时 **`3m 21s`**（首次冷缓存基线 Run `#51743236603` 耗时 `16m 55s`） |
| **编译链与 PJSIP 后端选项** | VS 18（2026）MSVC `19.52.37032.0` + Qt `6.8.3`；6 项开关 `VIDEO`、`DSHOW`、`SDL`、`OPEN_H264`、`VPX`、`OPUS` 全部验证为 `BOOL=ON` |
| **可执行文件信息与校验和** | `BUPT-SipPhone.exe`：`PE32+ executable (console) x86-64, for MS Windows`，精确体积 **`4,590,592 bytes`（`4.38 MiB`）**，SHA-256：`4af5e376f9500a8b9d6caeb77b34dfdd76790c3ad5cb7e565ea7b6641e4f8f3a` |
| **便携压缩包与目录明细** | `BUPT-SipPhone-win64.zip` 体积 **`32,673,861 bytes`（`31.16 MiB`）**，SHA-256 `20ad589b...55435cfc334b`，已用 Python `zipfile` 重打确保中文说明文件启用 ZIP UTF-8 标志位 `0x800`；解压后 `74 MB`，含 `32` 个文件（1 个 EXE + 30 个 DLL/插件 + 1 份 UTF-8 说明文档） |
| **打包动态库构成** | Qt 6 运行库（`Qt6Core`/`Gui`/`Widgets`/`Network`/`Svg`、`platforms/qwindows.dll`、`tls/qschannelbackend.dll` 等）、多媒体库（`SDL2.dll` `1.68 MB`、`openh264-8.dll` `823 KB`、`opus.dll` `447 KB`；`libvpx`/`libyuv`/`libpj*` 静态链接）及 MSVC 14.52 CRT（`vcruntime140*`、`msvcp140*`、`concrt140.dll`） |

在剥离外部运行库的隔离 `PATH="C:\Windows\System32;C:\Windows"` 下，Windows 运行器实测执行 `BUPT-SipPhone.exe --self-test --null-audio` 的输出如下（退出码 `0`，标准错误为空）：

```text
11:35:08.260  os_core_win32.c !pjlib 2.18 for win32 initialized
11:35:08.266     pjsua_core.c  .PJSUA state changed: NULL --> CREATED
=== BUPT-SipPhone Self-Test ===
Engine initialized: PASS
Local SIP URI: sip:selftest@127.0.0.1:50022
Bound UDP Port: 50022
Video Devices (7):
  - [0] SDL renderer [SDL][render]
  - [1] Colorbar generator [Colorbar][capture]
  - [2] Colorbar-active [Colorbar][capture]
  - [3] Null capture [Null][capture]
  - [4] Null renderer [Null][render]
  - [5] QtSink Renderer [QtSink][render]
  - [6] BUPT Studio Cam [BUPTStudio][capture]
Codecs (13):
  - AUDIO: speex/16000/1 (prio=130), speex/8000/1, speex/32000/1, iLBC/8000/1,
           GSM/8000/1, PCMU/8000/1, PCMA/8000/1, G722/16000/1, opus/48000/2, L16
  - VIDEO: H264/97 (prio=250), VP8/102 (prio=240)
Self-Test completed cleanly. (exit code: 0)
```

## 3.5 macOS ARM64 本地构建与典型编译问题排查

在 macOS ARM64 本地编译时，我们先用 CMake 把 PJSIP 2.18 静态安装至 `client/third_party/pjsip-install`，再通过 `-DPJSIP_PREFIX=client/third_party/pjsip-install` 配置并编译客户端，产出 `client/build/BUPT-SipPhone`（零警告、零错误）。运行 `--self-test --null-audio` 退出码为 `0`，成功识别 4 个音频设备、12 个视频设备（包括 `[0] Metal`、`[1] MacBook Pro的相机 [AVF]`、`[5] SDL renderer`、`[7] Colorbar-active`、`[10] QtSink Renderer` 与 `[11] BUPT Studio Cam`）以及 14 个音视频编解码器（音频 11 个 + 视频 `H264/97`、`H264/98`、`VP8/102`）。

整个跨平台编译过程中我们前后排查了四个比较棘手的工程问题：

1. **FFmpeg 9.0.2（`libavcodec 63.x`）移除 `AVCodec::pix_fmts` 引发的编译错误**：macOS 上 Homebrew 安装的 FFmpeg 9.0.2 彻底删除了废弃的结构体字段 `AVCodec::pix_fmts` 与 `AVCodec::supported_framerates`（改为 `avcodec_get_supported_config()` 接口），导致 PJSIP 2.18 源码里的 `pjmedia-codec/ffmpeg_vid_codecs.c` 无法编译。直接改上游源码容易破坏构建可复现性；查阅代码后我们确认该文件只用于封装老旧的 H.263p 视频编解码器，而我们的 H.264 与 VP8 已经由 OpenH264、VideoToolbox 和 libvpx 提供。于是我们在 `config_site.h` 中保留 `PJMEDIA_HAS_FFMPEG=1`（继续供 `libswscale` 使用），同时设置 `PJMEDIA_HAS_FFMPEG_VID_CODEC=0` 跳过该文件，不改动一行上游代码即恢复正常编译。
2. **CMake 模块名大小写冲突导致的 `FindFFmpeg.cmake` 遮蔽**：macOS 的 APFS 和 Windows 的 NTFS 默认对文件名大小写不敏感。Qt 6 自带 `FindFFmpeg.cmake`，而 PJSIP 导出包在加载时查找的是自己的 `FindFFMPEG.cmake`。最初我们把 `find_package(Qt6)` 写在前面，结果 Qt 的模块遮蔽了 PJSIP 的查找脚本，导致链接期报符号缺失。将 `find_package(Pj CONFIG)` 移到 `find_package(Qt6)` 之前并在调用时临时前置 `CMAKE_MODULE_PATH` 后，两平台均再未复现该问题。
3. **Windows 运行器预装工具链的库路径污染**：GitHub Actions 的 `windows-latest` 镜像自带 Strawberry Perl 与 MSYS2/MinGW，CMake 自动探测依赖时有可能误读 MinGW 目录下的 `.a` 或头文件，造成 MSVC 链接失败。我们在工作流中显式传入 `-DCMAKE_IGNORE_PREFIX_PATH="C:/Strawberry/c;C:/msys64/mingw64;C:/msys64/usr"`，并确保 MSVC、Qt6 与 vcpkg 三者同为 64 位架构。
4. **Windows 命令行自检输出捕获与 macOS SDL 线程冲突**：在 `client/CMakeLists.txt` 中我们把 `BUPT_WIN32_GUI` 选项默认设为 `OFF`，确保在 Windows CI 中运行 `BUPT-SipPhone.exe --self-test` 时标准输出能正常写入日志管道；而在视频显示层用无头 `QtSink Renderer` 取代外部 SDL 窗口，也从根本上避开了 macOS 非主线程操作 Cocoa 窗口引发的崩溃。

---

# 第四章 实验过程、功能演示与 Wireshark 深度抓包分析

## 4.1 实验测试拓扑与服务器接入方式

为了在不同网络条件下验证系统功能，我们在客户端顶部栏和设置页内置了三种通信模式，可以随时切换：

第一种是**本地呼叫中心与 STUN/TURN 穿透环境**，用于全功能联调与抓包。通过执行 `server/start_testbed.sh` 在本机同时启动自研 SIP 服务器 `bupt_sip_server.py`（监听 `127.0.0.1:5060` UDP+TCP，内置测试分机 `3001`/`3002`/`3003` 及测试 IVR `12345`）和 `coturn 4.19.2`（监听 `127.0.0.1:3478`，域 `bupt-voip.local`，凭证 `bupt:bupt2026`，中继端口 `49152–49300`，开启 `allow-loopback-peers` 允许本机回环中继）。实验时同时运行两台真实 `BUPT-SipPhone` 图形客户端，分别登录分机 `3001`（监听 `5062`）与 `3002`（监听 `5064`），使用 `BUPT Studio Cam` 作为视频源，完成注册、语音/视频通话、通话保持与恢复、中文即时消息、DTMF 按键、WAV 录音、拨打 IVR `12345` 以及 ICE/STUN/TURN 穿透测试。

第二种是**无代理 P2P 直连模式**。在右上角下拉框切换至“P2P 直连”后，客户端不发送 `REGISTER` 注册报文，直接暴露本地监听端点 `sip:3001@<IP>:5062`，主叫在输入框直接填对端地址（如 `sip:3002@127.0.0.1:5064`）即可发起端到端双向音视频呼叫，适合局域网内无中心服务器时快速连通。

第三种是**北邮校内实验平台模式**。客户端在 `AccountConfig::buptCampusPreset()` 与默认通讯录中预置了校内 Freeiris2 服务器 `10.105.240.15:5060` 及语音测试分机 `sip:12345@10.105.240.15:5060`。连接北邮校园网后，只需在设置页点击“北邮校内 `10.105.240.15`”按钮并填入个人分机密码，即可直接向校内服务器注册和拨测。

## 4.2 系统五页分区界面与实机运行结果

经过界面重构后，软件采用左侧导航栏搭配五个独立功能页面的布局，默认呈现简洁的浅色主题，并在左下角提供深色模式切换。以下 6 张实机截图（Retina 分辨率 `2440×1560`）完整记录了两台客户端真实通话期间各个页面的运行状态。

![图 4-1 音视频通话主舞台（浅色默认主题，代理 H.264 双向视频与通话录音）](../docs/screenshots/01_page_call_video.png)

*图 4-1 第 0 页“通话”舞台（浅色主题）：主画面流畅显示经 H.264 编解码传输的远端 `3002` 动态画面（`BUPT Studio Cam` 实时波形与 `Frame #0066` 帧号），右下角嵌套本端 `3001` 画中画预览；左上角 HUD 显示 `H264 640x480 · 30fps · RTT 0.0ms`，右上角亮起红色 `REC 00:04` 录音计时，底部浮动控制条集成静音、视频开关、视频源切换、保持、录音、DTMF、音量和挂断按钮*

![图 4-2 联系人通讯录与现代 3×4 拨号盘页面](../docs/screenshots/02_page_dialpad_contacts.png)

*图 4-2 第 1 页“拨号”界面：采用左右等宽双卡片布局，左侧支持通讯录与通话记录切换、关键字搜索及联系人增删（每条联系人自带语音/视频快捷呼叫按钮）；右侧提供大尺寸 3×4 拨号盘和常用快捷目标芯片，空闲时用于编辑 SIP URI，通话中点击按键自动触发 RFC 2833 DTMF 发送*

![图 4-3 基于 RFC 3428 SIP MESSAGE 的双栏即时消息页面](../docs/screenshots/03_page_im_chat.png)

*图 4-3 第 2 页“消息”界面：左侧为按联系人分组的会话列表，右侧为消息对话区；截图记录了通话进行中分机 `3001` 与 `3002` 双向互发 UTF-8 中文 SIP `MESSAGE` 的实时气泡及送达状态，顶部可直接发起语音或视频呼叫*

![图 4-4 网络监控与 SIP/SDP 信令实时诊断工作台](../docs/screenshots/04_page_diagnostics_qos_sip.png)

*图 4-4 第 3 页“诊断”界面：上半区展示 4 项实时指标卡（`RTT 0.2 ms`、`Jitter 0.3 ms`、`丢包率 0.00%`、`H264 640x480 · UDP`）及两幅 `QPainter` 矢量曲线图（右图清晰记录了通话保持期间视频码率跌落至 0 后恢复的完整波动）；下半区为宽屏分栏的内置 SIP 抓包器，已截获 21 条真实报文，选中 `#18 INVITE [SDP]` 后右侧直接展示带语法高亮的完整原始 SIP 头域与 SDP 体*

![图 4-5 账号配置与内网穿透（ICE/STUN/TURN）及 NAT 探测页面](../docs/screenshots/05_page_settings_nat.png)

*图 4-5 第 4 页“设置”界面：左卡片集中配置三种服务器预设、账号凭据和视频源选择（当前选中 `BUPT Studio Cam`）；右卡片配置 ICE、STUN、TURN 参数以及信令层 `Via rport`、`Contact` 重写和 15 秒 Keep-Alive，点击“一键探测 NAT 类型”后下方即时输出 `Open / Loopback (RFC 5389 STUN Binding 成功)` 及反射映射地址 `127.0.0.1:56296`*

![图 4-6 深色主题下的无代理 P2P 直连视频通话画面](../docs/screenshots/06_page_p2p_dark_mode.png)

*图 4-6 深色主题与无代理 P2P 直连模式：顶部切换为 `P2P 直连 · 3001:5062`，不依赖注册服务器直接与 `sip:3002@127.0.0.1:15064` 建立双向 H.264 视频通话（HUD 显示 `H264 640x480 · 30fps · RTT 0.2ms · P2P`），深色界面在暗光环境下对比度柔和舒适*

## 4.3 音视频通信完整信令交互时序

图 4-7 给出了本系统从终端注册上线、代理呼叫协商、通话中保持恢复/IM/DTMF 交互到最终拆线释放的完整网络消息时序，同时在左下方标出了拨打内置 IVR `12345` 的交互流程。

![图 4-7 完整 SIP/SDP/RTP/RTCP 通信时序图](../docs/diagrams/05_sip_protocol_sequence.png)

*图 4-7 BUPT-SipPhone 完整信令与媒体交互时序：左栏为 Digest MD5 注册鉴权、`OPTIONS` 保活与 IVR `12345` 测试；右栏为经代理服务器转发的音视频呼叫、Hold/Resume `re-INVITE`、IM/DTMF 与 `BYE` 拆线*

整条通话流程可以自然拆分为四个阶段。在**注册阶段**，客户端通过 `REGISTER -> 401 -> REGISTER(Digest MD5) -> 200 OK` 完成身份校验并登记真实网络位置，服务器随即回发 `OPTIONS` 探测在线状态。在**呼叫建立阶段**，主叫发送带音视频 SDP Offer 的 `INVITE`，代理服务器立即回复 `100 Trying` 并压入自身 `Via` 与 `Record-Route;lr` 转发至被叫；被叫振铃回复 `180 Ringing`，接听后返回带 SDP Answer 的 `200 OK`，主叫发 `ACK` 完成三次握手后，双方直接通过协商端口互传 RTP 音视频与 RTCP 报告。在**通话控制阶段**，保持与恢复通过对话内 `re-INVITE` 改变 SDP 方向属性实现，按键和文字消息则分别通过 RFC 2833 RTP 事件包和 SIP `MESSAGE` 并发传输。最后在**释放阶段**，挂断方发出 `BYE` 经 `Route` 抵达对端，收到 `200 OK` 后两端同步断开音视频会议桥并关闭 UDP 套接字。

## 4.4 Wireshark 真实抓包逐场景分析

为了从分组和字节级别验证协议实现是否符合 RFC 标准，我们通过 `scripts/run_e2e_capture.py` 驱动两台真实客户端与本地服务端完成 4 组独立测试场景，在 `captures/` 目录下保存了 4 份标准 `.pcapng` 文件（总计 3,236 个数据包），再交由 `tshark 4.6.9` 逐帧解析并导出统计结果至 `captures/analysis_summary.json`。下面按四个场景依次展开协议分析。

### 4.4.1 场景一：SIP 注册与 Digest MD5 鉴权（`01_register_digest_md5.pcapng`）

本场景录制时长 `4.33 s`，共捕获 **20** 个 SIP 报文（`REGISTER: 8`、`401: 4`、`200: 6`、`OPTIONS: 2`），记录了分机 `3001`（`5062`）与分机 `3002`（`5064`）的上线鉴权、`OPTIONS` 保活探测以及退出时的注销（`Expires: 0`）。图 4-8 展示了 Wireshark 三栏解析视图（聚焦帧 `#2` `401 Unauthorized`）。

![图 4-8 场景一 Wireshark 抓包三栏视图（01_register_digest_md5.pcapng，聚焦帧 #2）](../docs/screenshots/wireshark_01_register.png)

*图 4-8 场景一 `01_register_digest_md5.pcapng` 抓包视图：完整记录双端鉴权注册与 `OPTIONS` 保活过程，中栏展开帧 `#2` 的 `Via rport/received` 注入与 `WWW-Authenticate` 摘要质询参数*

表 4-1 对分机 `3001` 上线过程的前 6 帧（`#1`–`#6`）做了逐字段拆解：

| 帧号与时间 | 源 -> 目的端口 | 报文类型与长度 | 真实抓包关键头域与协议分析 |
| :--- | :--- | :--- | :--- |
| **#1** (`0.000s`) | `5062 -> 5060` | `REGISTER` (`556 B`) | `Request-URI: sip:127.0.0.1:5060`；`Via: SIP/2.0/UDP 127.0.0.1:5062;rport;branch=z9hG4bKPjC3CA5AA8...`（空 `rport` 请求对称路由）；`From/To: <sip:3001@127.0.0.1>`（`From tag=6A926F08...`，`To` 无 tag）；`Call-ID: 6FB60EED-DC2E-48F5-BF0B-72A97476C820`；`CSeq: 64918 REGISTER`；`Contact: <sip:3001@127.0.0.1:5062;ob>`；`Expires: 300`；未带 `Authorization` |
| **#2** (`0.002s`) | `5060 -> 5062` | `401 Unauthorized` (`507 B`) | 往返耗时 **`1.52 ms`**；服务端向 `Via` 写入 **`rport=5062`** 与 **`received=127.0.0.1`**；为 `To` 加上 `tag=bupt-db0da0f39917`；返回质询：`WWW-Authenticate: Digest realm="bupt-voip", nonce="920e4769310b93f80c81b6196a3834ca", algorithm=MD5` |
| **#3** (`0.011s`) | `5062 -> 5060` | `REGISTER` 含鉴权 (`742 B`) | 沿用相同 `Call-ID`，生成新 `branch=z9hG4bKPj4348E30A...`，`CSeq` 增为 **`64919 REGISTER`**；携带 `Authorization: Digest username="3001", realm="bupt-voip", nonce="920e4769310b93f80c81b6196a3834ca", uri="sip:127.0.0.1:5060", response="c4f407b9b2177c1e180e4319f34f48f0", algorithm=MD5` |
| **#4** (`0.017s`) | `5060 -> 5062` | `200 OK` (`498 B`) | 耗时 **`5.35 ms`**；摘要校验通过，写入位置绑定并回应 `Contact: <sip:3001@127.0.0.1:5062;ob>;expires=300`、`Expires: 300` 与 `Server: BUPT-SIP-Server/1.0` |
| **#5** (`0.017s`) | `5060 -> 5062` | `OPTIONS` (`450 B`) | 注册成功后 **`0.59 ms`** 内服务器主动向 `sip:3001@127.0.0.1:5062;ob` 发送 `OPTIONS`（`CSeq: 1 OPTIONS`）确认终端 NAT 通道双向可达，与校内 Freeiris2 行为一致 |
| **#6** (`0.020s`) | `5062 -> 5060` | `200 OK` (`823 B`) | 客户端在 **`2.81 ms`** 内回复 `200 OK`，在 `Allow`/`Supported` 中通告支持 `INVITE, UPDATE, MESSAGE, OPTIONS, replaces, timer, trickle-ice` 等方法与扩展 |

我们将帧 `#2` 里的 `nonce` 与账号 `3001`/`bupt3001` 代入 Digest MD5 公式手工验算：

- `HA1 = MD5("3001:bupt-voip:bupt3001") = b7fb224ec1dfef67ef81dcb36f4e0fb6`
- `HA2 = MD5("REGISTER:sip:127.0.0.1:5060") = b4610a56bf9ee3c961153365f43a70bb`
- `response = MD5("b7fb224ec1dfef67ef81dcb36f4e0fb6:920e4769310b93f80c81b6196a3834ca:b4610a56bf9ee3c961153365f43a70bb") = c4f407b9b2177c1e180e4319f34f48f0`

该结果与帧 `#3` 实测的 `response` 值逐位一致。此外，抓包尾部的帧 `#13`–`#20` 也验证了客户端下线发送 `Expires: 0` 注销请求时同样要经过 `401` 质询验证，防止被恶意伪造注销。

### 4.4.2 场景二：无代理 P2P 直连双向音视频通话（`02_p2p_av_call.pcapng`）

本场景在不经过任何 SIP 代理的情况下直接建立两端音视频通话，历时 `8.81 s`，共捕获 **1,148** 个数据包（`SIP/SDP: 2`、`SIP: 5`、`RTP 音频: 100`、`H.264 视频: 1,017`、`RTCP: 24`）。图 4-9 展示了该场景的 Wireshark 抓包视图（聚焦帧 `#1` `INVITE + SDP`）。

![图 4-9 场景二 Wireshark 抓包三栏视图（02_p2p_av_call.pcapng，聚焦帧 #1）](../docs/screenshots/wireshark_02_p2p_av.png)

*图 4-9 场景二 `02_p2p_av_call.pcapng` 抓包视图：帧 `#1/#2/#3/#8/#13` 直接完成两端 `INVITE -> 100 -> 180 -> 200 OK -> ACK` 握手，随后直传双向 `H.264` 视频、`Speex` 音频与 `RTCP` 报告，帧 `#1143/#1146` 完成 `BYE` 拆线*

主叫 `3001`（`5062`）直接向 `3002`（`5064`）发出 `INVITE sip:3002@127.0.0.1:5064 SIP/2.0`（帧 `#1`，`1,982 B`，不含 `Record-Route`）；被叫分别在 `4.15 ms` 和 `4.63 ms` 回 `100 Trying`（`#2`）和 `180 Ringing`（`#3`），于 `357.87 ms` 自动接听并返回 `200 OK`（`#8`，`1,410 B`），主叫回发 `ACK`（`#13`）。以下是真实抓包中 SDP Offer（帧 `#1`）与 Answer（帧 `#8`）的核心协商对照：

```text
--- [帧 #1 主叫 SDP Offer (Content-Length: 1328)] ---
v=0
o=- 4007187068 4007187068 IN IP4 127.0.0.1
s=pjmedia  |  b=AS:1192  |  t=0 0  |  a=X-nat:0
m=audio 4000 RTP/AVP 96 97 98 99 3 0 8 9 100 120 121 122 123
c=IN IP4 127.0.0.1  |  b=TIAS:96000  |  a=rtcp:4001 IN IP4 127.0.0.1  |  a=sendrecv
a=rtpmap:96 speex/16000  |  a=rtpmap:0 PCMU/8000  |  a=rtpmap:100 opus/48000/2
a=rtpmap:120 telephone-event/16000  |  a=fmtp:120 0-16
m=video 4002 RTP/AVP 97 98 102
c=IN IP4 127.0.0.1  |  b=TIAS:1024000  |  a=rtcp:4003 IN IP4 127.0.0.1  |  a=sendrecv
a=rtpmap:97 H264/90000  |  a=fmtp:97 profile-level-id=42e01e; packetization-mode=1
a=rtpmap:102 VP8/90000  |  a=rtcp-fb:* nack pli

--- [帧 #8 被叫 SDP Answer (Content-Length: 759)] ---
v=0
o=- 4007187068 4007187069 IN IP4 127.0.0.1
s=pjmedia  |  b=AS:1192  |  t=0 0  |  a=X-nat:0
m=audio 4006 RTP/AVP 96 120
c=IN IP4 127.0.0.1  |  a=rtcp:4007 IN IP4 127.0.0.1  |  a=sendrecv
a=rtpmap:96 speex/16000  |  a=rtpmap:120 telephone-event/16000  |  a=fmtp:120 0-16
m=video 4008 RTP/AVP 97
c=IN IP4 127.0.0.1  |  b=TIAS:1024000  |  a=rtcp:4009 IN IP4 127.0.0.1  |  a=sendrecv
a=rtpmap:97 H264/90000  |  a=fmtp:97 profile-level-id=42e01e; packetization-mode=1
a=rtcp-fb:* nack pli
```

协商完成后，音频在端口 `4000 <-> 4006`（RTCP `4001 <-> 4007`）采用 `speex/16000` 传输，视频在端口 `4002 <-> 4008`（RTCP `4003 <-> 4009`）采用 `H264/90000` 传输。观察 H.264 视频分组序列可以看到完整的编码结构：帧 `#70/#71`（`54 B` / `44 B`）与 `#75/#76` 分别是双端发出的 `SPS` 和 `PPS` 参数集，紧随其后的帧 `#73/#74/#79/#80/#83`（均约 `1,120–1,176 B`，共享同一时间戳 `1441410414`）即为典型的 RFC 6184 FU-A 分片 IDR 关键帧。由于 `BUPT Studio Cam` 画面带有连续运动的波形、脉冲指示点与逐帧递增的计数器，编码器需要持续更新画面细节，因此本场景双向 H.264 实测均速达到 **`1,034.24 kbps`**（共 `1,017` 帧，平均包长 `1,001.4 B`，与我们配置的 `512 kbps` 单向目标编码码率 × 双向吻合），音频均速 `8.51 kbps`，挂断事务 `BYE -> 200 OK`（`#1143/#1146`）仅用 `0.34 ms`。

### 4.4.3 场景三：代理呼叫、保持恢复 (`re-INVITE`)、IM、DTMF 与 IVR `12345`（`03_proxy_av_hold_im_dtmf.pcapng`）

本场景经过本地代理服务器（`127.0.0.1:5060`）串联测试了注册呼叫、通话保持与恢复、RFC 2833 按键、中文即时消息、WAV 通话录音以及拨打 IVR `12345`，全程历时 `20.96 s`，共捕获 **1,836** 个数据包（`SIP: 53`、`SIP/SDP: 14`、`RTP 音频: 372`、`H.264 视频: 1,299`、`RTP EVENT DTMF: 40`、`RTCP: 58`）。图 4-10 聚焦于通话保持触发的对话内 `re-INVITE`（帧 `#614`）。

![图 4-10 场景三 Wireshark 抓包三栏视图（03_proxy_av_hold_im_dtmf.pcapng，聚焦帧 #614）](../docs/screenshots/wireshark_03_proxy_hold_im.png)

*图 4-10 场景三 `03_proxy_av_hold_im_dtmf.pcapng` 抓包视图：清晰展示代理双 `Via`、帧 `#614` 保持 `re-INVITE`（`a=sendonly`）、RFC 2833 DTMF 事件、`MESSAGE` 中文消息及 IVR `12345` 语音呼叫*

各项交互的抓包实证如下：

1. **有状态代理与 `Record-Route` 路由锁定（帧 `#13` / `#15`）**：分机 `3001` 向 `5060` 发送 `INVITE sip:3002@127.0.0.1:5060` 后，服务器回复 `100 Trying`，并在向 `3002`（`5064`）转发的帧 `#15` 中将 `Request-URI` 替换为定位表里的 `sip:3002@127.0.0.1:5064;ob`，将 `Max-Forwards` 从 `70` 减为 `69`，压入服务器自身的 `Via: SIP/2.0/UDP 127.0.0.1:5060;branch=z9hG4bK-pxy-5285a816...;rport`，并添加 **`Record-Route: <sip:127.0.0.1:5060;lr>`**，确保后续对话内消息继续通过服务器中转。
2. **通话保持与恢复 `re-INVITE`（帧 `#614/#616` 与 `#669/#671`）**：点击“保持”后，分机 `3001` 发出帧 `#614` 对话内 `re-INVITE`，保持原 `Call-ID: 524BD2FB-C5DE-4ECE-A374-9EBC42C8B823` 和双方 `tag`，携带 `Route: <sip:127.0.0.1:5060;lr>`，`CSeq` 从 `16581` 升至 `16582`，SDP 会话版本号从 `4007187083` 增至 **`4007187084`**，音频和视频方向属性同步变为 **`a=sendonly`**。对端回 `200 OK`（`a=recvonly`）后媒体流随即暂停（这在图 4-12 的吞吐量曲线上表现为一个明显的零码率区间）。约 2 秒后点击恢复，帧 `#669`（`CSeq: 16583`，SDP 版本 **`4007187085`**）切回 **`a=sendrecv`**，双向视频与语音立即恢复。
3. **RFC 2833 DTMF 事件包（帧 `#976`–`#1132`）**：通话期间依次发送按键 `1`、`2`、`3`、`#`，`tshark` 准确解析出 **40 帧 `RTP EVENT`**——每键 10 帧（持续时间由 `320` 递增至 `2560`，末尾连续 3 帧 `end_of_event=True`）：Event `1` 对应 `#976..#1010`，Event `2` 对应 `#1011..#1047`，Event `3` 对应 `#1048..#1106`，`#` 键（Event `11`）对应 `#1107..#1132`。
4. **RFC 3428 中文即时消息（帧 `#1412`–`#1508`）**：帧 `#1412` 为 `MESSAGE sip:3002@127.0.0.1:5060 SIP/2.0`，设置 `Content-Type: text/plain; charset=UTF-8`、`Content-Length: 65`，载荷承载 UTF-8 中文正文“你好 3002！这是 BUPT-SipPhone RFC 3428 即时消息测试。”，经代理转发并获 `200 OK` 确认的平均耗时为 **`1.28 ms`**。
5. **通话录音与 IVR `12345` 测试（帧 `#1650`–`#1828`）**：通话期间录制的 `captures/call_recording_3001_3002.wav` 经 `ffprobe` 检验为有效的 `16 kHz / 16-bit` 单声道 PCM 混音 WAV 文件，时长 `12.86 s`，文件大小 **`411,564` 字节（`401.9 KB`）**。挂断后，分机 `3001` 拨打 `sip:12345@127.0.0.1:5060`（帧 `#1650`），服务器以 UAS 身份依次回复 `100`/`180`/`200 OK`（帧 `#1653`，`s=BUPT IVR Echo & Tone Service (12345)`，协商 `m=audio 52937 RTP/AVP 0 121` 即 `PCMU/8000` 并用 `m=text 0` 拒绝非音频流），持续下发 20 ms G.711 欢迎音与回环包，于帧 `#1827/#1828` 挂断。

### 4.4.4 场景四：内网穿透 STUN / ICE / TURN 协议分析（`04_nat_stun_ice_turn.pcapng`）

本场景同时开启 ICE、STUN（`127.0.0.1:3478`）、`coturn` TURN 中继（`bupt:bupt2026`）以及 SIP `rport`/`Contact` 重写，历时 `13.37 s`，共捕获 **232** 个数据包，其中包括 **172 个 STUN/TURN 报文**（`STUN: 130`、`CLASSIC-STUN: 42`）、`SIP: 32`、`SIP/SDP: 8`、`RTCP: 18` 和 `RTP: 2`。图 4-11 展示了本场景 Wireshark 抓包视图（聚焦帧 `#2` 的 RFC 5389 STUN 绑定响应）。

![图 4-11 场景四 Wireshark 抓包三栏视图（04_nat_stun_ice_turn.pcapng，聚焦帧 #2）](../docs/screenshots/wireshark_04_nat_stun_ice.png)

*图 4-11 场景四 `04_nat_stun_ice_turn.pcapng` 抓包视图：中栏展开帧 `#2` STUN `Binding Success Response` 中的 `XOR-MAPPED-ADDRESS (127.0.0.1:63063)` 与 `FINGERPRINT CRC-32 [correct]`，上栏同时记录 TURN `Allocate Request` 与带 ICE 候选的 `INVITE`*

针对本场景抓包中的四个关键协议环节分析如下：

1. **RFC 5389 STUN `XOR-MAPPED-ADDRESS` 与 `FINGERPRINT` 验算（帧 `#1/#2` 与 `#45/#46`）**：客户端 `63243` 端口向 `coturn:3478` 发送 `Binding Request`（`#1`），`0.361 ms` 后收到 `68` 字节的 `Binding Success Response`（`#2`，`Message Type: 0x0101`，`Magic Cookie: 0x2112a442`）。其中 `XOR-MAPPED-ADDRESS` 字段的异或端口为 `0xd745`、异或 IP 为 `0x5e12a443`：
   - 端口还原：`0xd745 ^ 0x2112 = 0xf657 = 63063`；
   - IPv4 还原：`0x5e12a443 ^ 0x2112a442 = 0x7f000001 = 127.0.0.1`。
   末尾 `FINGERPRINT` 属性校验 `CRC-32: 0xe0f40acd [correct]`。此外，在设置页点击“一键探测 NAT 类型”触发的帧 `#45/#46` 耗时 `0.209 ms`，异或端口 `0xfafa ^ 0x2112 = 56296`，解码得到 `127.0.0.1:56296`，与图 4-5 界面上显示的反射地址完全一致。
2. **RFC 5766 TURN 中继分配与鉴权（帧 `#60`–`#79`）**：建立媒体传输前，PJNATH 向 `coturn:3478` 发出 `Allocate Request (REQUESTED-TRANSPORT: UDP)`（帧 `#60`，`76 B`），`coturn` 按长期凭证机制返回 `Allocate Error Response 401 (Unauthenticated)`（帧 `#68`，携带 `REALM: bupt-voip.local` 与随机 `NONCE`）。随后客户端用 `bupt:bupt2026` 计算 HMAC-SHA1 `MESSAGE-INTEGRITY` 重发请求，成功获得 `49152–49300` 区间内的中继端口（音频 `49209`/`49224`、视频 `49161`）。
3. **RFC 8445 四类 ICE 候选与路径优选（帧 `#95` 与 `#185`）**：主叫在帧 `#95` 的 `INVITE`（总长 `5,268 B`，SDP 长 `4,605 B`，带 `+sip.ice` 标签）中同时列出了三类候选：本地主机候选（`a=candidate:Had33702 1 UDP 2130706175 10.211.55.2 4034 typ host`）、STUN 反射候选（`a=candidate:Sc6120000 1 UDP 1694498815 127.0.0.1 52725 typ srflx ...`）以及 TURN 中继候选（`a=candidate:R7f000001 1 UDP 16777215 127.0.0.1 49209 typ relay ...`）。在双向 STUN 连通性检查完成后，主叫发送 RFC 3311 **`UPDATE`**（帧 `#185`），携带探测阶段动态发现的第四类候选 **`prflx`**（`a=candidate:Pc6120000 1 UDP 1862267391 10.211.55.2 4034 typ prflx ...`）以及获胜对端地址 `a=remote-candidates:1 10.211.55.2 4010 2 10.211.55.2 4020`。这也直观解释了为什么本场景回环抓包文件里仅记录到 2 个初始 RTP 包：ICE 成功探测到两端局域网网卡 `10.211.55.2` 可直接互通，因此把高优先级的媒体路径直接切换至局域网直连，跳过了低优先级的本地回环 TURN 中继，与 RFC 8445 优先直连、中继兜底的机制完全吻合。
4. **信令层 `rport`/`received` 校验**：抓包中的帧 `#7/#9/#11/#32/#34/#36/#96/#97` 均带有服务器注入的 `rport` 与 `received` 参数，保证了信令响应原路对称回传。

## 4.5 媒体流 QoS 量化分析与性能评估

使用 `scripts/analyze_pcaps.py` 对上述 4 份 `.pcapng` 文件的分组时间序列与载荷大小做统计后，绘制出图 4-12 所示的四面板分析图，从音视频吞吐量波动、RFC 3550 到达间隔抖动、跨场景报文占比和 SIP 事务响应时延四个方面评估系统的实时通信表现。

![图 4-12 基于真实 PCAPNG 抓包的 RTP/RTCP 媒体质量与 SIP 信令时延统计图](../docs/diagrams/07_pcap_rtp_qos_analysis.png)

*图 4-12 实测抓包量化统计：（1）场景三音视频吞吐量曲线（`0.5 s` 窗口），清晰可见 `4.5–7.0 s` 通话保持期间视频码率降为 0 及尾部 IVR `12345` 的语音流；（2）RFC 3550 到达间隔抖动曲线；（3）四组抓包各协议帧数统计；（4）八类 SIP 事务实测平均响应时延*

以下三张表格汇总了来自 `captures/analysis_summary.json` 的全部实测数据：

**表 4-2 四组实验场景抓包协议分布汇总表（总计 3,236 个数据包）**

| 实验场景与抓包文件 | 时长 | 总帧数 | SIP / SDP | 音频 RTP | 视频 H.264 | RTCP / DTMF | STUN / TURN | 核心协议验证结果 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **场景一**：`01_register_digest_md5.pcapng` | `4.33 s` | `20` | `20 / 0` | `0` | `0` | `0 / 0` | `0` | Digest MD5、`rport`、`OPTIONS` 均通过 |
| **场景二**：`02_p2p_av_call.pcapng` | `8.81 s` | `1,148` | `5 / 2` | `100` | `1,017` | `24 / 0` | `0` | 无代理 P2P 音视频与 RTCP 均通过 |
| **场景三**：`03_proxy_av_hold_im_dtmf.pcapng` | `20.96 s` | `1,836` | `53 / 14` | `372` | `1,299` | `58 / 40` | `0` | 代理、`re-INVITE`、IM、DTMF、IVR 均通过 |
| **场景四**：`04_nat_stun_ice_turn.pcapng` | `13.37 s` | `232` | `32 / 8` | `2` | `0` | `18 / 0` | `172` | STUN XOR、TURN Allocate、4 类 ICE 均通过 |
| **总计** | **`47.47 s`** | **`3,236`** | **`110 / 24`** | **`474`** | **`2,316`** | **`100 / 40`** | **`172`** | **四组场景全部协议项验证通过** |

**表 4-3 音视频 RTP 媒体流码率、平均包长与 RFC 3550 抖动统计表**

| 场景与媒体流 | 协商编解码器 | 帧数 | 载荷总字节 | 平均码率 | 平均包长 | 平均抖动 (Mean) | P95 抖动 | 丢包率 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **场景二 P2P 音频** | `speex/16000` | `100` | `8,720 B` | `8.51 kbps` | `87.2 B` | `0.843 ms` | `3.028 ms` | `0.00%` |
| **场景二 P2P 视频** | `H.264/90000` | `1,017` | `1,018,409 B` | `1,034.24 kbps` | `1,001.4 B` | `2.348 ms` | `7.469 ms` | `0.00%` |
| **场景三 代理+IVR 音频** | `speex/16k` + `PCMU/8k` | `372` | `52,950 B` | `24.94 kbps` | `142.3 B` | `0.234 ms` | `0.353 ms` | `0.00%` |
| **场景三 代理视频** | `H.264/90000` | `1,299` | `1,287,686 B` | `802.53 kbps` | `991.3 B` | `0.437 ms` | `2.769 ms` | `0.00%` |
| **场景四 ICE 初始音频** | `speex/16000` | `2` | `304 B` | `121.60 kbps` | `152.0 B` | `0.045 ms` | `0.045 ms` | `0.00%` |

**表 4-4 全场景 SIP 信令事务响应时延统计表**

| SIP 事务类型 | 样本数 | 最小 / 最大时延 | 平均响应时延 | 时延特征分析 |
| :--- | :---: | :---: | :---: | :--- |
| `REGISTER -> 401`（鉴权质询） | `12` | `0.76 ms / 3.07 ms` | **`1.52 ms`** | 异步事件循环即时生成 128 位随机数并回复 |
| `REGISTER -> 200`（鉴权通过） | `12` | `0.44 ms / 5.35 ms` | **`1.52 ms`** | MD5 校验与注册表更新开销极低 |
| `OPTIONS -> 200`（存活保活） | `9` | `0.13 ms / 2.81 ms` | **`0.55 ms`** | 轻量级心跳报文对主业务基本无负载 |
| `INVITE -> 100`（临时响应） | `8` | `0.60 ms / 6.24 ms` | **`2.41 ms`** | 远小于 RFC 3261 默认 T1 重传周期（500 ms） |
| `INVITE -> 180`（振铃响应） | `6` | `2.13 ms / 12.60 ms` | **`5.93 ms`** | 包含代理查找、双 `Via` 转发及被叫响铃处理 |
| `INVITE -> 200`（接听/重协商） | `10` | `3.36 ms / 361.70 ms` | **`190.16 ms`** | 含保持恢复 `re-INVITE`（3–8 ms）、IVR（85.6 ms）及振铃等待（~357 ms） |
| `MESSAGE -> 200`（即时消息） | `4` | `0.87 ms / 2.07 ms` | **`1.28 ms`** | 毫秒级确认送达，与音视频流互不阻塞 |
| `UPDATE -> 200`（ICE 更新） | `2` | `0.88 ms / 1.22 ms` | **`1.05 ms`** | ICE 连通性检查完成后快速同步优选对端候选 |
| `BYE -> 200`（挂断拆线） | `6` | `0.34 ms / 8.16 ms` | **`3.11 ms`** | 挂断响应及时，视频会议桥端口与套接字清理迅速 |

参照 ITU-T G.114 语音通信质量标准（单向时延低于 `150 ms`、抖动低于 `30 ms`、丢包率低于 `1%`），本系统在实测中保持了 `0.00%` 丢包率，音频平均抖动为 `0.234–0.843 ms`，动态视频画面在 `802.5–1,034.2 kbps` 双向高吞吐下平均抖动仍控制在 `0.437–2.348 ms` 以内，所有 SIP 事务均在数毫秒级完成响应（不含人工或模拟振铃等待时间），满足实时音视频交互的流畅性要求。

---

# 第五章 问题排查记录与实验总结体会

## 5.1 典型工程问题排查与解决记录

在从编译协议栈、编写核心模块到重构界面、自动抓包与 Windows 打包的整个开发周期中，我们遇到并解决了不少实际问题。表 5-1 挑选了其中 7 个最有代表性的故障，记录它们的现象、根因分析以及最终处理办法。

| 编号 | 遇到的问题现象 | 根因分析 | 解决措施与结果 |
| :---: | :--- | :--- | :--- |
| **1** | macOS 编译 PJSIP 2.18 时 `ffmpeg_vid_codecs.c` 报错 `no member named 'pix_fmts'` | Homebrew 安装的 FFmpeg `9.0.2`（`libavcodec 63.x`）移除了旧字段 `AVCodec::pix_fmts` 与 `supported_framerates`，与 PJSIP 2.18 的旧 H.263p 包装器不兼容 | 在 `config_site.h` 保持 `PJMEDIA_HAS_FFMPEG=1` 供 `swscale` 使用，同时设 `PJMEDIA_HAS_FFMPEG_VID_CODEC=0`，H.264/VP8 由 OpenH264、VideoToolbox 与 libvpx 承担；不改上游源码即编译通过 |
| **2** | 视频挂断或分辨率变化时偶发崩溃，栈回溯停在 `pjmedia_vid_conf` | PJSIP 2.18 视频会议桥的 `pjsua_vid_conf_remove_port()` 是异步移除操作，提前同步释放 `pj_pool_t` 会让后台媒体线程踩到悬空内存 | 在 `VideoFrameSink.cpp` 中为自定义端口调用 `pjmedia_port_init_grp_lock()` 并绑定 `on_destroy` 回调，等会议桥引用计数清零后自动释放内存池；多轮呼叫与切换视频源再无崩溃 |
| **3** | macOS 上默认视频预览弹出独立 SDL 窗口并偶发 AppKit 主线程异常 | PJSIP 默认用 SDL2 在后台媒体线程创建系统窗口，违反 macOS Cocoa 仅限主线程更新 UI 的约束，也无法做成内嵌画中画 | 关闭 `vid_in_auto_show` 与原生预览，编写无头渲染工厂 `QtSink Renderer`，再经视频会议桥抽帧后用 `Qt::QueuedConnection` 交给 Qt 主线程绘制；两平台渲染效果完全统一 |
| **4** | 开启本地代理后 SIP/SDP 出现 `198.18.0.x` 地址导致收不到回包；若强绑 `127.0.0.1` 则 ICE 协商失败 | 代理虚拟网卡（`utun`）使用的 `198.18.0.0/15` 排在系统网卡列表前面；而 RFC 8445 要求 ICE 必须能收集非回环局域网 `host` 候选 | 在 `SipEngine.cpp` 的 `resolveLocalIpv4()` 中跳过 `198.18.0.0/15`、`169.254.0.0/16` 与 `utun`/`docker` 网卡；启用 ICE 时保持 `rtp_cfg.bound_addr = 0.0.0.0`，非 ICE 与 ICE 模式均恢复正常 |
| **5** | macOS 上普通用户运行 `tshark -i lo0` 提示 `/dev/bpf0: Permission denied` | 当前会话未启用 Wireshark 的 `ChmodBPF` 权限，无法打开 `/dev/bpf0`（但 `tshark -r` 读包不受限制） | 在 `scripts/run_e2e_capture.py` 中增加 `tshark`/`tap` 双模式：无 BPF 权限时自动切到透明回环 UDP/TCP 旁路捕获器，原样记录双客户端与服务端的线缆字节并写成标准 `.pcapng`，经 `tshark 4.6.9` 完整解剖 |
| **6** | 初版单屏三栏深色界面过于拥挤，且内置 SMPTE 彩条过于刺眼、静态码率失真 | 将通讯录、视频、拨号盘、图表和抓包全挤在单页导致窄列截断；静止彩条使 H.264 帧间码率压到几十 kbps，无法模拟动态视频 | 将界面重构为左侧导航栏加五页浅色分区布局（保留深色切换）；在 `StudioTestCam.cpp` 实现零依赖虚拟视频源 `BUPT Studio Cam`，输出带实时波形与帧号的动态 I420 视频流 |
| **7** | Windows 便携压缩包在 Windows 资源管理器中解压时中文说明文件名乱码 | 初始打包工具未给 ZIP 条目设置 UTF-8 标志位（bit 11 `0x800`），导致非 UTF-8 系统代码页解码失败 | 改用 Python `zipfile.ZipFile`（自动置位 `0x800`）重新打包 `BUPT-SipPhone-win64.zip`，同时在 CI 中打包全部 MSVC 14.52 CRT 并在隔离 `PATH` 下跑 `--self-test` 确认退出码为 `0` |

## 5.2 实验收获与体会

完整走完这次计算机网络综合实验，我们对课本上抽象的协议分层和网络编程细节有了更实在的认识。

首先是把 RFC 文档、协议栈代码和抓包字节真正对应了起来。以前看 SIP 和 NAT 的流程图，总觉得 `Via` 里的 `rport`、SDP 的 `a=sendonly` 或者 STUN 的 `XOR-MAPPED-ADDRESS` 只是概念；直到自己在 `bupt_sip_server.py` 里写出 `Via` 参数注入逻辑，在 `config_site.h` 里因为 5,268 字节的 ICE `INVITE` 报文去调大 `PJSIP_MAX_PKT_LEN`，又亲手用 Python 复算出帧 `#3` 的 Digest MD5 值 `c4f407b9...` 以及把 `0xd745 ^ 0x2112` 还原成端口号 `63063` 时，网络报文的每一处字段设计为什么这么规定才真正清晰起来。

其次是体会到实时多媒体程序在线程边界和内存生命周期上的严谨性。把纯 C 的 PJSIP 异步回调和 C++ 的 Qt 6 界面结合在一起并不只是调用几个 API，我们因为视频会议桥异步释放内存和 macOS 非主线程绘图的限制反复排查了多次，最终通过 `pjmedia_port_init_grp_lock()`、`QtSink` 无头渲染工厂和 `Qt::QueuedConnection` 队列把线程边界彻底理清。

最后是工程协作与跨平台交付意识的提升。在两周时间里，先定头文件契约再分头开发、用 CMake 取代手工配 IDE 路径、在界面不好用时果断做五页重构，以及借助 GitHub Actions 在 Windows 虚拟机里做隔离 `PATH` 启动测试，都实实在在地减少了“自己电脑能跑、换台机器就报错”的返工成本。

## 5.3 现存不足与后续改进方向

目前的系统虽然满足了课程实验的各项通信与验证要求，但距离实际投入日常使用仍有几处可以继续完善的地方：

1. **端到端加密传输（SIP over TLS 与 SRTP）**：为了方便本次实验用 Wireshark 直接观察明文 SIP、SDP 与 RTP 字段，默认采用 UDP SIP 和明文 RTP。由于编译时已经集成了 OpenSSL（macOS）与 Windows Schannel，后续可以在设置页增加安全开关，支持 `sips:` TLS 信令加密和 SDES/DTLS-SRTP 媒体加密。
2. **多方音视频会议支持**：当前客户端面向一对一音视频通话（同时允许管理多路来电保持切换），后续可以利用 PJMEDIA 自带的音频/视频会议桥合屏能力扩展小型多方会议，或者接入开源 SFU 服务器支持多人同屏。
3. **弱网环境下的自适应码率控制**：本实验主要在本地环回与局域网环境下完成测试，后续可以结合 `tc`/`netem` 模拟高丢包与高抖动链路，利用 RTCP NACK/PLI 反馈动态调整 OpenH264 编码码率和帧率，并开启 Opus 带内前向纠错（FEC）。
4. **IPv6 支持与跨端扩展**：北邮校园网已普遍部署 IPv6，后续可以打开 PJSIP 的 IPv6 双栈传输选项，在纯 IPv6 环境下测试免 NAT 端到端直连通话。

---

## 参考文献与主要技术标准

1. Rosenberg J, Schulzrinne H, Camarillo G, et al. **RFC 3261**: SIP: Session Initiation Protocol[S]. IETF, 2002.
2. Handley M, Jacobson V, Perkins C. **RFC 4566**: SDP: Session Description Protocol[S]. IETF, 2006.
3. Rosenberg J, Schulzrinne H. **RFC 3264**: An Offer/Answer Model with the Session Description Protocol (SDP)[S]. IETF, 2002.
4. Schulzrinne H, Casner S, Frederick R, Jacobson V. **RFC 3550**: RTP: A Transport Protocol for Real-Time Applications[S]. IETF, 2003.
5. Wang Y-K, Even R, Kristensen T, Jesup R. **RFC 6184**: RTP Payload Format for H.264 Video[S]. IETF, 2011.
6. Schulzrinne H, Taylor T. **RFC 4733 (obsoletes RFC 2833)**: RTP Payload for DTMF Digits, Telephony Tones, and Telephony Signals[S]. IETF, 2006.
7. Campbell B, Rosenberg J, Schulzrinne H, et al. **RFC 3428**: Session Initiation Protocol (SIP) Extension for Instant Messaging[S]. IETF, 2002.
8. Rosenberg J, Schulzrinne H. **RFC 3581**: An Extension to the Session Initiation Protocol (SIP) for Symmetric Response Routing (`rport`)[S]. IETF, 2003.
9. Petit-Huguenin M, Salgueiro G, Rosenberg J, et al. **RFC 8489 / RFC 5389**: Session Traversal Utilities for NAT (STUN)[S]. IETF, 2008 / 2020.
10. Reddy T, Johnston A, Matthews P, Rosenberg J. **RFC 8656 / RFC 5766**: Traversal Using Relays around NAT (TURN)[S]. IETF, 2010 / 2020.
11. Keranen A, Holmberg C, Rosenberg J. **RFC 8445**: Interactive Connectivity Establishment (ICE)[S]. IETF, 2018.
12. Teluu Ltd. PJSIP 2.18 Developer's Guide & API Reference[EB/OL]. https://docs.pjsip.org/, 2025.
