# 北京邮电大学计算机学院（国家示范性软件学院）

## 《计算机网络实验》课程实验报告

- **实验名称**：基于 PJSIP 的音视频 SIP 通信系统设计与实现
- **小组成员 1**：[成员1姓名]（学号：[成员1学号]）
- **小组成员 2**：[成员2姓名]（学号：[成员2学号]）
- **所在班级**：[班级]
- **指导教师**：张海旸
- **完成日期**：2026 年 12 月

---

## 摘  要

本实验基于开源 VoIP 协议栈 PJSIP 2.18 与跨平台桌面框架 Qt 6，设计并实现了一套支持跨平台运行的音视频 SIP 通信软件（BUPT-SipPhone），同时使用 Python 3 标准库 `asyncio` 编写了兼容 RFC 3261 的本地 SIP 呼叫中心服务器（`bupt_sip_server.py`，内置测试分机及 `12345` 语音测试号），并结合 `coturn 4.19.2` 搭建了 STUN/TURN 内网穿透测试环境。

在客户端实现中，本小组深入 PJSIP 底层模块接口，主要完成了以下工作：向 `pjsip_endpoint` 注册自定义只读模块 `mod_bupt_sniffer` 截获全部收发 SIP/SDP 原始报文并经 `Qt::QueuedConnection` 跨线程送至界面查看；基于 PJSIP 2.18 视频会议桥与自研无头渲染驱动 `QtSink Renderer` 抽取远端解码帧与本地预览帧，实现嵌入式画中画渲染并避免 SDL 弹窗及 macOS 主线程绘图冲突；编写内置 24 fps 虚拟视频采集设备 `BUPT Studio Cam`，在无外接摄像头或单机双开联调时提供真实的动态 H.264 视频源；结合信令层 RFC 3581 `rport`/`received`、`Contact` 重写、UDP Keep-Alive 与媒体层 ICE/STUN/TURN 实现内网穿透，并集成 STUN NAT 类型探测与实时 QoS 统计功能。

界面方面，软件采用左侧导航栏搭配五页分区布局（默认浅色主题，支持切换深色模式），涵盖音视频通话、联系人与拨号盘、RFC 3428 即时消息、网络诊断与信令抓包以及账号与内网穿透设置。工程构建使用 CMake 统一管理，排查解决了 macOS 上 FFmpeg 9.0.2 移除 `AVCodec::pix_fmts` 字段导致的编译错误，并通过 GitHub Actions 在 Windows Server 2025 上完成 MSVC x64 编译、便携打包与隔离 `PATH` 下的 `--self-test` 启动验证，同时在 macOS 端输出了独立 `.app` 应用包与一键配置脚本。实机联调阶段采集了 4 份真实 `.pcapng` 抓包文件（共计 3,417 个数据包），对 Digest MD5 注册鉴权、无代理 P2P 音视频直连、代理呼叫/保持恢复（`re-INVITE`）/中文即时消息/RFC 2833 DTMF/WAV 录音/IVR `12345` 及 STUN/ICE/TURN 穿透进行了逐帧解剖与性能评估。

**关键词**：VoIP；SIP；SDP；RTP/RTCP；PJSIP 2.18；Qt 6；内网穿透；ICE/STUN/TURN；Wireshark 分析

---

# 第 1 章  实验目的与背景知识

## 1.1  实验目的与 VoIP 协议栈定位

传统电路交换电话网（PSTN）在通话期间独占固定物理信道，难以高效承载音视频综合业务。基于 IP 分组网络的语音和视频通信（VoIP）将采集到的音频和图像数字化并压缩编码后，封装为 IP 分组传输。由于 IP 网络只提供尽力而为的转发服务，VoIP 普遍采用控制平面与媒体平面分离的架构：控制平面负责终端注册、身份认证、呼叫建立、媒体能力协商与拆线；媒体平面在协商完成后直接通过 UDP 在通信双方（或中继服务器）之间传送高实时性音视频流，以降低端到端时延。

本次实验的目标是通过调研和二次开发开源 VoIP 协议栈，掌握 SIP、SDP、RTP/RTCP 以及 NAT 穿透协议的工作机制，完成具备跨平台运行能力的音视频软电话客户端与测试服务端，并借助 Wireshark 对真实通信报文开展协议字段级验证。表 1-1 总结了本系统涉及的协议在 TCP/IP 模型中的层次与分工。

**表 1-1  本系统核心通信协议在 TCP/IP 模型中的层次与作用**

| 协议层次 | 协议与标准 | 传输层与常用端口 | 在本系统中的主要作用 |
| :--- | :--- | :--- | :--- |
| 应用层（会话控制） | SIP（RFC 3261 / 3428 / 3581） | UDP / TCP 5060 | 终端注册、Digest MD5 鉴权、呼叫建立与拆线、保持恢复、即时消息 |
| 应用层（能力协商） | SDP（RFC 4566 / 3264） | 承载于 SIP 消息体 | 以 Offer/Answer 方式协商音视频端口、编解码格式及 ICE 候选地址 |
| 应用层（媒体传输） | RTP（RFC 3550 / 6184 / 2833） | 动态偶数 UDP 端口 | 封装音频帧、H.264/VP8 视频分片和 DTMF 事件，提供序号与时间戳 |
| 应用层（质量反馈） | RTCP（RFC 3550） | 对应奇数 UDP 端口 | 周期交互 SR/RR 报告，估算丢包率、到达间隔抖动与往返时延 |
| 应用层（内网穿透） | STUN / TURN / ICE（RFC 5389 / 5766 / 8445） | UDP / TCP 3478 | 探测公网反射地址、分配中继端口并对多类候选做连通性检查 |
| 传输层 | UDP / TCP | 无连接 / 面向连接 | 媒体与 STUN 用 UDP 避免队头阻塞；SIP 信令默认 UDP 并兼容 TCP |
| 网络层与链路层 | IPv4 / Ethernet / Loopback | 路由与本机环回 | 完成底层分组寻址与收发，本地联调经 `lo0` 与局域网接口传输 |

## 1.2  SIP 协议基本原理与 Digest MD5 鉴权

会话初始协议（SIP，RFC 3261）是基于纯文本编码的应用层控制协议，报文由起始行、消息头域、空行（`CRLF`）及可选消息体构成。RFC 3261 规定了六类网络逻辑实体：发起请求的客户端角色称为用户代理客户端（UAC），响应请求的服务端角色称为用户代理服务器（UAS），软电话终端同时包含二者；注册服务器（Registrar）接收 `REGISTER` 请求并将用户的逻辑地址（AOR）与实际可达的 `Contact` 地址写入定位服务（Location Service）；代理服务器（Proxy）依据定位服务转发信令，本系统实现的有状态代理会在 `INVITE` 中插入 `Record-Route: <sip:server:port;lr>`，确保后续对话内请求仍经代理路由；重定向服务器（Redirect）则回复 `302` 指示主叫改呼新地址。

SIP 使用统一资源标识符（SIP URI）标识用户，基本格式为 `sip:user@host[:port][;parameters]`。例如 `sip:3001@127.0.0.1:5060` 表示本地呼叫中心的 `3001` 分机，`sip:12345@10.105.240.15` 表示北邮校内实验平台的语音测试号，无代理直连模式下可直接拨打 `sip:3002@127.0.0.1:5064`。在报文头域中，`Via` 以栈式结构记录途经节点并用 `branch=z9hG4bK...` 标识事务，`From`/`To` 配合各自 `tag` 与 `Call-ID` 确定一条对话，`CSeq` 则用于匹配请求响应并区分重传。表 1-2 列出了本系统实现的主要方法与响应状态码。

**表 1-2  本系统实现并验证的主要 SIP 请求方法与状态码**

| 类别 | 方法或状态码 | 协议语义 | 本系统典型触发场景 |
| :--- | :--- | :--- | :--- |
| 核心方法 | `REGISTER` | 绑定或注销（`Expires: 0`）终端可达地址 | 分机上线注册与程序退出注销 |
| 核心方法 | `INVITE` / `re-INVITE` | 建立新会话或在已有对话内重新协商媒体 | 发起音视频呼叫、通话保持与恢复 |
| 核心方法 | `ACK` | 对 `INVITE` 最终响应的三次握手确认 | 收到 `200 OK` 后发送，开启媒体流 |
| 核心方法 | `BYE` / `CANCEL` | `BYE` 结束已接通对话；`CANCEL` 取消未应答呼叫 | 挂断通话释放资源；振铃时取消呼叫 |
| 扩展方法 | `OPTIONS` | 探测终端能力与链路可达性 | 注册后服务器立即下发及 30 s 周期保活 |
| 扩展方法 | `MESSAGE`（RFC 3428） | 传输文本消息体，不建立 RTP 会话 | 双端互发 UTF-8 中文即时消息 |
| 扩展方法 | `UPDATE` / `INFO` | 更新会话参数（RFC 3311）或发送带外信息 | ICE 连通检查后通告 `remote-candidates` |
| 状态码 | `100` / `180` | `100 Trying` 抑制重传；`180 Ringing` 表示振铃 | 代理受理呼叫及被叫振铃提示 |
| 状态码 | `200 OK` | 请求处理成功 | 注册通过、接听成功、IM 送达、挂断确认 |
| 状态码 | `401` / `403` / `404` | `401` 要求摘要鉴权；`403` 认证失败；`404` 未找到 | 首次无凭据注册触发 `401 Unauthorized` |
| 状态码 | `500` / `603` | 服务端内部错误或被叫主动拒接（`603 Decline`） | 用户点击来电横幅中的拒接按钮 |

为避免口令以明文形式在网络中暴露，RFC 3261 采用 RFC 2617 定义的 Digest MD5 质询-响应鉴权。客户端先发不带 `Authorization` 的 `REGISTER`；服务器生成 128 位随机 `nonce` 并回 `401 Unauthorized`，在 `WWW-Authenticate` 中指明认证域 `realm` 与算法 `MD5`。客户端本地计算三步摘要后递增 `CSeq`，将结果写入第二次 `REGISTER` 的 `Authorization` 头域发送：

`HA1 = MD5(username:realm:password)`，`HA2 = MD5(method:digest-uri)`，`response = MD5(HA1:nonce:HA2)`。

服务器读取该账号密码独立复算并比对，一致则写入位置绑定并回复 `200 OK`，否则拒绝为 `403 Forbidden`。在第四章场景一抓包中，我们将实测 `nonce` 代入该公式复算，结果与 Wireshark 捕获的 `response` 逐字节吻合。

## 1.3  SDP 媒体协商与 RTP/RTCP 传输机制

SIP 消息体携带的 SDP（RFC 4566）按 RFC 3264 的 Offer/Answer 模型完成媒体参数协商。主叫在 `INVITE` 中列出本端支持的音视频端口与编解码清单（Offer），被叫挑选双方交集并在 `200 OK` 中回复最终方案（Answer）。SDP 会话级字段包含协议版本 `v=0`、发起者与递增版本号 `o=`、会话名 `s=`、带宽上限 `b=AS:` 及时间 `t=0 0`；媒体级字段以 `m=<media> <port> <proto> <fmt>` 开头，配合连接地址 `c=`、RTCP 端口 `a=rtcp:`、媒体方向（`a=sendrecv`、`a=sendonly`、`a=recvonly`）、负载类型映射 `a=rtpmap:` 与私有参数 `a=fmtp:`（如 H.264 的 `profile-level-id=42e01e; packetization-mode=1`）。若某端不支持某一媒体流，则在 Answer 中把对应 `m=` 行的端口置 `0` 显式拒绝。

实时媒体由运行在 UDP 之上的 RTP（RFC 3550）承载。RTP 固定报头长 12 字节，包含版本号 `V=2`、标记位 `M`、7 位负载类型 `PT`、16 位序列号、32 位时间戳和 32 位同步源 `SSRC`。由于 `640×480` H.264 关键帧（IDR）编码后体积常大于以太网 1500 字节 MTU，RFC 6184 规定小尺寸 SPS/PPS 和 P 帧可单 NALU 封装，而超大帧需拆分为多个 FU-A（NAL Type = 28）分片，各分片共享相同 RTP 时间戳，末片置位 `E=1` 与 RTP `M=1` 供接收端重组。对于通话中的按键信号（DTMF），直接经低码率语音编码压缩容易失真，因此系统优先按 RFC 2833 / RFC 4733 以动态 `telephone-event` 负载打包为 4 字节事件帧，并在按键结束时连续重发 3 帧 `E=1` 报文防止丢包。

与 RTP 配套的 RTCP 协议定期交换 SR 和 RR 报文。接收端依据 RFC 3550 一阶低通公式持续估算到达间隔抖动：

$$J_i = J_{i-1} + \frac{|D(i-1, i)| - J_{i-1}}{16}, \quad D(i-1, i) = (R_i - R_{i-1}) - (S_i - S_{i-1})$$

其中 $R_i$ 为本地接收时刻，$S_i$ 为 RTP 时间戳（折算至统一时钟单位）。发送端结合 SR 中的 NTP 时间戳与 RR 返回的 LSR、DLSR 字段，即可算出端到端往返时延 $\text{RTT} = A - \text{LSR} - \text{DLSR}$。

## 1.4  NAT 地址转换原理与内网穿透机制

网络地址转换（NAT）把局域网私有 IP 与源端口映射为公网出口 IP 与临时端口，给端到端 VoIP 通信带来两层障碍：在信令层，普通 NAT 只改写 IP/UDP 头部而不修改应用层文本里的 `Via` 与 `Contact`，导致响应无法回送或入站呼叫寻址失败，且 UDP 映射表项无流量时容易超时被回收；在媒体层，SDP 携带的私网 RTP 端口同样无法直接被外网访问，而且不同类型 NAT 对外部入站包的过滤策略存在本质差异。表 1-3 对 RFC 3489 划分的四类 NAT 进行了对比。

**表 1-3  RFC 3489 四种 NAT 类型特性与穿透策略对比**

| NAT 类型 | 地址/端口映射行为 | 外部入站过滤规则 | 典型网络环境 | 本系统穿透策略 |
| :--- | :--- | :--- | :--- | :--- |
| Full Cone NAT（完全锥型） | 同一内网 `(IP, Port)` 固定映射至唯一公网端点 | 允许任意外部主机发包 | 开放商业路由、DMZ | 经 STUN 获取公网映射地址即可直连 |
| Restricted Cone NAT（地址受限锥型） | 映射保持不变 | 仅放行内网曾发送过包的外部 IP | 部分企业网、校园出口 | SIP 交换候选后由 ICE 发起双向打洞 |
| Port Restricted Cone NAT（端口受限锥型） | 映射保持不变 | 要求外部源 IP 与源端口均匹配出站目标 | 家用路由器、宿舍路由 | PJNATH ICE 精确配对并双向打洞 |
| Symmetric NAT（对称型 NAT） | 访问不同目标 `(IP, Port)` 分配不同公网端口 | 严格隔离各目标映射，反射端口不可复用 | 4G/5G 移动网、严格防火墙 | P2P 打洞失效，由 ICE 回退至 TURN 中继 |

针对上述问题，本系统采用信令层与媒体层配合的分层方案：信令层启用 RFC 3581 `rport` 由服务器注入观测到的真实源地址 `received` 与端口 `rport` 实现对称回包，客户端据此自动重写 `Contact` 并每 15 秒发送 UDP `\r\n` 保活；媒体层则通过 PJNATH 启用 ICE + STUN + TURN，同时收集本地直连（`host`）、STUN 反射（`srflx`）和 TURN 中继（`relay`）候选写入 SDP，连通性检查优先建立低时延直连，在对称 NAT 下自动切至 `coturn` 中继。

---

# 第 2 章  开源软件分析与系统设计

## 2.1  开源组件选型与 PJSIP 协议栈结构

在方案选型阶段，我们对比了 PJSIP、Linphone（Belle-SIP）、Sofia-SIP 与 BareSIP 等开源项目。Linphone 的跨平台依赖较为庞大，Sofia-SIP 缺乏内置视频会议桥与现代 ICE/TURN 封装，而 PJSIP 2.18 采用纯 C 编写，内置内存池管理、异步事件队列、音视频编解码与 PJNATH 穿透库，并从 2.18 版本起正式支持 CMake 构建，便于同时在 macOS 与 Windows 上维护同一套工程文件。表 2-1 列出了本系统选用的全部开源组件。

**表 2-1  系统选用的主要开源组件与用途**

| 开源组件 | 来源与实测版本 | 许可协议 | 在本系统中的主要用途 |
| :--- | :--- | :--- | :--- |
| PJSIP（pjproject） | `github.com/pjsip/pjproject` (`2.18`) | GPLv2 / 双许可 | VoIP 核心协议与媒体栈，承载 SIP/SDP/RTP/RTCP/ICE/STUN/TURN |
| Qt 6 Widgets | The Qt Company（macOS `6.12.1` / Win64 `6.8.3`） | LGPLv3 | 跨平台桌面界面框架，负责五页布局、`QPainter` 绘图及跨线程信号槽 |
| Cisco OpenH264 | `github.com/cisco/openh264`（`2.6.0` / `vcpkg`） | BSD-2-Clause | 跨平台 H.264/AVC 实时视频编解码器（`H264/97`） |
| libvpx / VideoToolbox | WebM `libvpx` / Apple VideoToolbox | BSD-3 / 系统框架 | `libvpx` 提供跨平台 `VP8/102`；macOS 另启用硬件 `H264/98` |
| SDL2 & libyuv | libsdl.org / Chromium | zlib / BSD | 像素格式转换及底层兼容视频驱动支持 |
| FFmpeg（工具库） | FFmpeg Project（macOS `9.0.2`） | LGPLv2.1+ | 在 macOS 供 PJMEDIA 调用 `libswscale` 缩放（编译宏关闭其旧编码包装） |
| coturn | `github.com/coturn/coturn`（`4.19.2`） | BSD-3-Clause | 标准 RFC 5389/5766 STUN/TURN 穿透与本地回环中继服务器 |
| Wireshark / tshark | Wireshark Foundation（`4.6.9`） | GPLv2 | 抓包解剖与媒体流统计验证 |

PJSIP 2.18 在架构上分为六个主要层次：最底层是提供跨平台操作系统抽象、内存池（`pj_pool_t`）、组锁（`pj_grp_lock_t`）和套接字轮询的 **PJLIB** 以及包含 MD5/HMAC/CRC32 等算法工具的 **PJLIB-UTIL**；中间层并列包含内网穿透库 **PJNATH**、多媒体处理与音视频会议桥 **PJMEDIA** 以及模块化信令栈 **PJSIP**；最上层则通过 **PJSUA-LIB** 向应用程序暴露统一的账号注册、呼叫调度和媒体管理接口。本项目以 `pjsua-lib` 为主控入口，并在报文拦截、视频抽帧与虚拟摄像头注册处直接调用底层 `pjsip`/`pjmedia` 接口。

## 2.2  系统总体架构与跨线程交互设计

为了隔离 C 语言协议栈回调与 Qt 界面逻辑，客户端 `BUPT-SipPhone` 采用四层架构设计，与外部 SIP 呼叫中心、`coturn` 服务器及对端终端的连接关系如图 2-1 所示。

![图 2-1  系统总体分层架构与通信拓扑](../docs/diagrams/01_system_architecture.png)

*图 2-1  系统总体分层架构与通信拓扑*

表现层（`client/src/ui/`）通过 `MainWindow` 与 `QStackedWidget` 组织五个独立功能页面（通话舞台、联系人与拨号、即时消息、网络诊断、账号与内网穿透设置），界面代码不直接包含 PJSIP 头文件，所有操作均经由 `SipTypes.h` 定义的元类型数据结构与核心层通信。核心层（`client/src/core/`）使用 PIMPL 模式封装 `SipEngine`，内部集成 `SipPacketSniffer`、`VideoFrameSink`、`StudioTestCam`、`MediaStatsCollector` 与 `CallStorage` 五个模块。

线程安全是 PJSIP 与 Qt 结合时必须妥善处理的问题。PJSIP 的网络收发与音视频编解码运行在独立的 `pj_thread` 线程中，而 Qt 要求一切界面控件只能在主线程更新。因此我们将自定义结构体全部注册到 Qt 元对象系统（`Q_DECLARE_METATYPE`），在所有 PJSUA 静态回调函数中统一调用 `QMetaObject::invokeMethod(..., Qt::QueuedConnection)` 将事件与 `QImage` 视频帧异步排入主线程队列；主线程调用 PJSUA API 前则通过 `ensurePjThreadRegistered()` 保证线程已在 PJLIB 登记。

## 2.3  PJSIP 消息分发机制与底层信令拦截实现

PJSIP 收到网络数据报后，传输层将其解析为 `pjsip_rx_data` 交给端点 `pjsip_endpoint`，端点按模块优先级数值从小到大依次触发各模块的 `on_rx_request` 或 `on_rx_response`。若某模块返回 `PJ_TRUE`，分发链终止；返回 `PJ_FALSE` 则继续流向事务层、对话层与 PJSUA 应用层。发送报文时则逆向经过 `on_tx_request` / `on_tx_response` 进入传输层。

利用该机制，我们在 `client/src/core/SipPacketSniffer.cpp` 中编写了只读拦截模块 `mod-bupt-sniffer`，将其优先级设为 `PJSIP_MOD_PRIORITY_TRANSPORT_LAYER - 1`，在接收钩子中始终返回 `PJ_FALSE`、在发送钩子中返回 `PJ_SUCCESS`，仅拷贝完整原始报文文本与源目的端口供界面抓包器展示，不改变协议栈原有行为。其调度与跨线程传递过程如图 2-2 所示。

![图 2-2  PJSIP 模块分发链与 mod_bupt_sniffer 信令拦截机制](../docs/diagrams/02_pjsip_message_dispatch.png)

*图 2-2  PJSIP 模块分发链与 mod_bupt_sniffer 信令拦截机制*

`client/src/core/SipPacketSniffer.cpp` 中的核心报文截获与模块注册实现摘录如下：

```cpp
void handleRx(pjsip_rx_data* rdata) {
    if (!rdata) return;
    SipPacketRecord rec;
    if (rdata->msg_info.msg_buf && rdata->msg_info.len > 0)
        rec.rawMessage = QString::fromUtf8(rdata->msg_info.msg_buf, rdata->msg_info.len);
    rec.srcAddr = QStringLiteral("%1:%2")
        .arg(QString::fromUtf8(rdata->pkt_info.src_name)).arg(rdata->pkt_info.src_port);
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
        .arg(QString::fromUtf8(tdata->tp_info.dst_name)).arg(tdata->tp_info.dst_port);
    rec.protocol = formatProtocol(tdata->tp_info.transport);
    fillCommonFields(rec, tdata->msg, true);
    emitRecord(rec);
}

pj_bool_t onRxRequest(pjsip_rx_data* rdata)  { handleRx(rdata); return PJ_FALSE; }
pj_bool_t onRxResponse(pjsip_rx_data* rdata) { handleRx(rdata); return PJ_FALSE; }
pj_status_t onTxRequest(pjsip_tx_data* tdata)  { handleTx(tdata); return PJ_SUCCESS; }
pj_status_t onTxResponse(pjsip_tx_data* tdata) { handleTx(tdata); return PJ_SUCCESS; }

pjsip_module mod_bupt_sniffer = {
    nullptr, nullptr, {const_cast<char*>("mod-bupt-sniffer"), 16}, -1,
    PJSIP_MOD_PRIORITY_TRANSPORT_LAYER - 1,
    nullptr, nullptr, nullptr, nullptr,
    &onRxRequest, &onRxResponse, &onTxRequest, &onTxResponse, nullptr
};
```

初始化时，`SipEngine::initialize()` 在 `pjsua_init()` 完成后、`pjsua_transport_create()` 之前注册该模块，确保从首条 `REGISTER` 到最终 `BYE` 的全部报文都能完整捕获；且 `handleTx` 直接读取已序列化完毕的 `tdata->buf` 缓冲区，与实际写入套接字的报文逐字节一致。

## 2.4  音视频媒体处理、Qt 画中画渲染与虚拟测试摄像头

PJSIP 自带的 `vidgui` 示例通过 SDL2 创建独立浮动的系统窗口显示视频，不仅难以融入主界面画中画排版，在 macOS 上还会因为后台视频线程直接调用 Cocoa 视图接口而引发运行期崩溃。为解决这一问题，我们基于 PJSIP 2.18 视频会议桥搭建了新的音视频处理管线，如图 2-3 所示。

![图 2-3  音视频采集、编解码、传输与 Qt 画中画渲染流水线](../docs/diagrams/03_av_media_pipeline.png)

*图 2-3  音视频采集、编解码、传输与 Qt 画中画渲染流水线*

渲染侧由 `VideoFrameSink.cpp` 的两部分机制实现：第一，向 `pjmedia_vid_register_factory()` 注册自研无头渲染设备 `QtSink Renderer`，关闭 `vid_in_auto_show` 与 `vid_preview_enable_native`，令 PJMEDIA 正常驱动解码器出帧但不弹出任何外部窗口；第二，在媒体激活时调用 `pjsua_vid_conf_add_port()` 与 `pjsua_vid_conf_connect()` 将自定义 `pjmedia_port` 分别接入远端解码槽位（`med.stream.vid.dec_slot`）和本地预览槽位，在 `put_frame` 回调中拿到原始视频帧，经定点 BT.601 公式转为 `QImage::Format_RGB32` 异步送入 `VideoStageWidget` 绘制主画面和右下角画中画。由于 PJSIP 2.18 移除视频会议桥端口属于异步操作，我们显式调用 `pjmedia_port_init_grp_lock()` 并绑定 `on_destroy` 回调，等待会议桥释放全部引用后再回收 `pj_pool_t`，杜绝挂断时的悬空指针问题。核心代码如下：

```cpp
// client/src/core/VideoFrameSink.cpp — 视频会议桥挂载与 BT.601 YUV->RGB 转换
bool VideoFrameSink::attachToConfSlot(pjsua_conf_port_id srcSlot,
                                      const QString& portName,
                                      FrameCallback callback) {
    if (srcSlot == PJSUA_INVALID_ID) return false;
    detach();
    pjsua_vid_conf_port_info srcInfo;
    pj_bzero(&srcInfo, sizeof(srcInfo));
    if (pjsua_vid_conf_get_port_info(srcSlot, &srcInfo) != PJ_SUCCESS) return false;

    pjmedia_format sinkFmt = srcInfo.format;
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

    if (pjmedia_port_init_grp_lock(&state->port, state->pool, nullptr) != PJ_SUCCESS)
        return false;
    if (pjsua_vid_conf_add_port(state->pool, &state->port, nullptr,
                                &state->sinkSlot) != PJ_SUCCESS ||
        pjsua_vid_conf_connect(srcSlot, state->sinkSlot, nullptr) != PJ_SUCCESS) {
        pjmedia_port_destroy(&state->port);
        return false;
    }
    std::lock_guard<std::mutex> lock(m_mutex);
    m_current = state;
    return true;
}

inline QRgb yuvToRgb(int yVal, int uVal, int vVal) {
    const int c = yVal - 16, d = uVal - 128, e = vVal - 128;
    return qRgb(clampByte((298 * c + 409 * e + 128) >> 8),
                clampByte((298 * c - 100 * d - 208 * e + 128) >> 8),
                clampByte((298 * c + 516 * d + 128) >> 8));
}
```

采集侧方面，单机双开联调时两个进程无法共用一台物理摄像头，而 PJSIP 内置的 SMPTE 彩条静止不动且画面刺眼，测出的 H.264 帧间码率远低于真实视频通话。为此我们在 `client/src/core/StudioTestCam.cpp` 中实现了自定义采集设备 **`BUPT Studio Cam`**（`pjmedia_vid_dev_factory`）。该设备内置一段打包在 Qt 资源（`:/video/studio_loop.mjpg`，亦支持环境变量 `BUPT_STUDIO_VIDEO` 覆盖）中的 24 fps 流体光波测试视频，解码后按 BT.601 标准转为 `640×480` `PJMEDIA_FORMAT_I420` 帧送入视频会议桥和 OpenH264 编码器（若资源缺失则自动回退到内置程序化波形渲染）。用户在通话中或设置页均可随时在 `BUPT Studio Cam`、真实摄像头（macOS AVFoundation / Windows DirectShow）与 `Colorbar` 间切换。

## 2.5  双层内网穿透设计与 NAT 探测实现

结合第 1 章分析，我们在客户端和服务端之间同时部署了信令层与媒体层穿透机制，原理如图 2-4 所示。

![图 2-4  NAT 四种类型对比与信令层+媒体层内网穿透原理](../docs/diagrams/04_nat_traversal_ice.png)

*图 2-4  NAT 四种类型对比与信令层+媒体层内网穿透原理*

信令层启用 RFC 3581 `rport`、`allow_via_rewrite`、`PJSUA_CONTACT_REWRITE_ALWAYS_UPDATE` 与 15 秒周期 UDP `\r\n` Keep-Alive；媒体层依托 PJNATH 开启 ICE、STUN 与可选 TURN 中继，自动收集 `host`、`srflx`、`relay` 候选并在连通性检查后优选最优通道。针对开发机运行代理工具产生 `198.18.0.0/15` 虚拟网卡干扰的问题，`resolveLocalIpv4()` 显式排除了 `198.18.0.0/15`、`169.254.0.0/16` 与 `utun`/`docker` 接口，而开启 ICE 时则保留 `rtp_cfg.bound_addr = 0.0.0.0` 以满足 RFC 8445 收集非回环局域网 `host` 候选的要求。

为了能在界面中直接诊断 NAT 映射地址，`SipEngine::runNatDetection()` 在触发 PJSIP 原生 RFC 3489 探测的同时，通过 `QUdpSocket` 手动组装 20 字节 RFC 5389 STUN Binding Request 并解析响应中的 `0x0020 XOR-MAPPED-ADDRESS` 属性。核心配置与解码代码摘录自 `client/src/core/SipEngine.cpp`：

```cpp
// client/src/core/SipEngine.cpp — 信令层 rport/Contact 与媒体层 ICE/STUN/TURN 配置
pjsip_cfg()->endpt.disable_rport = cfg.enableRport ? PJ_FALSE : PJ_TRUE;
accCfg.allow_contact_rewrite  = cfg.allowContactRewrite ? PJ_TRUE : PJ_FALSE;
accCfg.contact_rewrite_method = PJSUA_CONTACT_REWRITE_ALWAYS_UPDATE;
accCfg.allow_via_rewrite      = cfg.enableRport ? PJ_TRUE : PJ_FALSE;
accCfg.ka_interval            = cfg.keepAliveSec > 0 ? cfg.keepAliveSec : 0;
accCfg.ka_data                = pj_str(const_cast<char*>("\r\n"));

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
    accCfg.turn_cfg.turn_auth_cred.data.static_cred.realm = pj_str(const_cast<char*>("*"));
    accCfg.turn_cfg.turn_auth_cred.data.static_cred.username = pj_str(turnUserUtf8.data());
    accCfg.turn_cfg.turn_auth_cred.data.static_cred.data_type = PJ_STUN_PASSWD_PLAIN;
    accCfg.turn_cfg.turn_auth_cred.data.static_cred.data = pj_str(turnPassUtf8.data());
}
```

```cpp
// client/src/core/SipEngine.cpp — RFC 5389 STUN Binding 与 XOR-MAPPED-ADDRESS 解析
QByteArray req(20, '\0');
auto* r = reinterpret_cast<uint8_t*>(req.data());
r[0] = 0x00; r[1] = 0x01; // Binding Request
r[4] = 0x21; r[5] = 0x12; r[6] = 0xA4; r[7] = 0x42; // Magic Cookie
for (int i = 8; i < 20; ++i)
    r[i] = static_cast<uint8_t>(QRandomGenerator::global()->bounded(256));
// 校验 0x0101 Binding Success Response 及 Transaction ID 后：
if ((attrType == 0x0020 || attrType == 0x0001) && attrLen >= 8 && family == 0x01) {
    uint16_t mappedPort = (b[valPos + 2] << 8) | b[valPos + 3];
    uint32_t ipRaw = (uint32_t(b[valPos + 4]) << 24) | (uint32_t(b[valPos + 5]) << 16) |
                     (uint32_t(b[valPos + 6]) << 8)  |  uint32_t(b[valPos + 7]);
    if (attrType == 0x0020) { mappedPort ^= 0x2112; ipRaw ^= 0x2112A442u; }
    *outMappedAddr = QStringLiteral("%1:%2").arg(QHostAddress(ipRaw).toString()).arg(mappedPort);
}
```

## 2.6  五页图形界面、扩展通话功能与本地 SIP 服务器设计

除基本语音和视频通话外，客户端还整合了通话保持/恢复（`pjsua_call_set_hold` / `pjsua_call_reinvite`）、RFC 3428 中文即时消息（`pjsua_im_send`）、RFC 2833 优先/SIP INFO 兜底 DTMF、基于 PJMEDIA 音频会议桥混音的 `16 kHz / 16-bit` 单声道 WAV 录音（`pjsua_recorder_create`）以及实时 RTCP 质量监控。其中 `MediaStatsCollector` 每 `500 ms` 调用 `pjsua_call_get_stream_stat()` 读取音视频流的累计收发字节、丢包计数、RTCP 到达间隔抖动与 RTT，结合相邻采样点的时间差 $\Delta t$ 按 $\Delta \text{bytes} \times 8 / (1000 \cdot \Delta t)$ 实时换算音频与视频瞬时码率，同时查询 ICE 传输状态与最终协商的远端媒体端口。账号参数、通讯录、通话记录（上限 200 条）和即时消息记录（上限 500 条）则由 `CallStorage` 按配置文件名隔离存储为 JSON 文件，方便同机双开 `3001` 与 `3002` 实例互不覆盖。

在图形界面上，我们将早期较拥挤的单屏三栏布局重构为左侧导航栏配合五个独立功能页面的浅色桌面布局（保留深色模式切换），使视频画面、QoS 折线图和原始 SIP 报文解析区域均拥有宽敞的可视空间。同时针对被叫振铃状态修复了呼入/呼出 180 提示文案区分问题，并保留 `--control-port` 环回 JSON 控制接口与 `--self-test` 命令行自检模式，便于自动化回归测试与跨机部署验收。

为了脱离校园网也能完整复现注册鉴权、有状态代理与 `12345` 语音测试分机，我们使用纯 Python 3 `asyncio` 编写了本地服务器 `server/sip_server/bupt_sip_server.py`，零第三方依赖实现了 UDP/TCP 双栈 Registrar、Digest MD5 鉴权、`Via` `received`/`rport` 自动写入、注册后立即发送和周期 30 秒的 `OPTIONS` 保活、`Record-Route;lr` 代理转发以及内置 IVR `12345`（先发 1.6 秒 440Hz/880Hz G.711 PCMU 欢迎音，随后自动切入对称 RTP 语音回环）。其关键鉴权与 NAT 参数注入函数如下：

```python
# server/sip_server/bupt_sip_server.py — Via rport 注入与 Digest MD5 复算
def inject_via_nat_params(via_value: str, src_ip: str, src_port: int) -> str:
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

# 第 3 章  开发环境、协作流程与跨平台编译

## 3.1  开发环境与工具版本

本实验在 macOS Apple Silicon（ARM64）机器上完成主要代码开发、双端联调与抓包分析，并通过 GitHub Actions 在 Windows Server 2025（x64）环境中自动编译、打包与验证 Windows 版本。表 3-1 给出了各环境的主要工具与依赖版本。

**表 3-1  本地开发、Windows 交付与服务端联调环境清单**

| 环境类别 | 组件 / 工具 | 实测版本与平台 | 用途说明 |
| :--- | :--- | :--- | :--- |
| macOS 本地环境 | 操作系统与架构 | macOS 27.0.1（Build 26A434），Apple Silicon `arm64` | 代码开发、双端音视频联调与自动化抓包 |
| macOS 本地环境 | 编译器与构建工具 | Apple Clang + CMake `4.5.2` + Ninja | C++17 编译与 PJSIP 2.18 静态库构建 |
| macOS 本地环境 | 界面与多媒体库 | Qt `6.12.1`、SDL2、OpenH264、libvpx、FFmpeg `9.0.2`、Opus | Homebrew 安装，提供音视频编解码与 Qt 界面 |
| Windows x64 环境 | CI 运行器与 SDK | `windows-latest`（Windows Server 2025，SDK `10.0.26100.0`） | 云端洁净环境自动编译、打包与自检 |
| Windows x64 环境 | 编译器与生成器 | Visual Studio 18（2026）MSVC `19.52.37032.0` + Ninja | 生成原生 PE32+ x86-64 可执行文件 |
| Windows x64 环境 | 界面与第三方库 | Qt `6.8.3`（`win64_msvc2022_64`）+ `vcpkg`（`x64-windows`） | `vcpkg` 安装 `sdl2`、`openh264`、`libvpx`、`opus` |
| 服务端与分析环境 | SIP / NAT / 抓包 | Python `3.12.16`、`coturn 4.19.2`、Wireshark / `tshark 4.6.9` | 本地呼叫中心、STUN/TURN 服务及协议解剖 |

## 3.2  双人分工与 Git 协作规范

两位小组成员使用精简版 GitFlow 分支策略管理代码，开发新功能时在各自特性分支上提交，通过交叉审阅后再合入 `main` 主干并触发远端 Windows 构建，分支与构建流程如图 3-1 所示。

![图 3-1  双人 GitFlow 分支协作与跨平台 CI/CD 构建流程](../docs/diagrams/06_dev_gitflow_cicd.png)

*图 3-1  双人 GitFlow 分支协作与跨平台 CI/CD 构建流程*

两位成员的具体分工见表 3-2：

**表 3-2  小组成员模块分工与主要产出**

| 小组成员 | 负责分支 | 负责目录与模块 | 主要产出 |
| :--- | :--- | :--- | :--- |
| [成员1姓名]（学号：[成员1学号]） | `feature/core-pjsip`<br>`feature/server-capture` | `client/src/core/*`、`client/config/config_site.h`、`client/CMakeLists.txt`、`server/*`、`scripts/run_e2e_capture.py` | 定义 `SipTypes.h`/`SipEngine.h` 公共契约；完成 PJSIP 核心引擎、视频会议桥、`BUPT Studio Cam`、ICE/STUN/TURN、本地 SIP 服务器及抓包分析脚本 |
| [成员2姓名]（学号：[成员2学号]） | `feature/ui-qt6`<br>`ci/windows-release` | `client/src/ui/*`、`client/resources/*`、`client/src/main.cpp`、`.github/workflows/build-windows.yml`、`client/scripts/build_windows.ps1` | 实现五页浅/深双主题 Qt 6 界面、QoS 折线图与信令查看器；维护 Windows 自动打包流程、macOS 独立应用分发及回归验收 |

开发前我们首先确定并冻结了 `SipTypes.h` 和 `SipEngine.h` 中的信号槽接口，因此界面从早期的三栏布局重构为五页布局时，核心协议代码无需返工。仓库通过 `.gitignore` 排除编译缓存、第三方源码和大型压缩包，保留了清晰的演进提交记录（最新版本 `main @ a42af1d`）。

## 3.3  `config_site.h` 站点配置与 CMake 跨平台构建

PJSIP 在编译阶段读取 `pjlib/include/pj/config_site.h` 控制音视频模块和编解码开关。我们将统一配置保存在 `client/config/config_site.h`，构建时同步复制到 `pjproject/pjlib/include/pj/config_site.h`：

```c
/* client/config/config_site.h — PJSIP 2.18 跨平台站点配置 */
#ifndef __PJ_CONFIG_SITE_H__
#define __PJ_CONFIG_SITE_H__

#define PJMEDIA_HAS_VIDEO                   1
#define PJMEDIA_HAS_LIBYUV                  1
#define PJMEDIA_VIDEO_DEV_HAS_SDL           1
#define PJMEDIA_VIDEO_DEV_HAS_CBAR_SRC      1
#define PJMEDIA_VIDEO_DEV_HAS_NULL          1

#ifndef PJMEDIA_HAS_OPENH264_CODEC
#   define PJMEDIA_HAS_OPENH264_CODEC       1
#endif
#ifndef PJMEDIA_HAS_VPX_CODEC
#   define PJMEDIA_HAS_VPX_CODEC            1
#   define PJMEDIA_HAS_VPX_CODEC_VP8        1
#endif
#ifndef PJMEDIA_HAS_FFMPEG
#   if defined(__APPLE__)
#       define PJMEDIA_HAS_FFMPEG           1
#   else
#       define PJMEDIA_HAS_FFMPEG           0
#   endif
#endif
/* 屏蔽 FFmpeg 9.0.2 移除 AVCodec::pix_fmts 引发的旧编解码包装器冲突 */
#ifndef PJMEDIA_HAS_FFMPEG_VID_CODEC
#   define PJMEDIA_HAS_FFMPEG_VID_CODEC     0
#endif

#if defined(_WIN32)
#   define PJMEDIA_VIDEO_DEV_HAS_DSHOW      1
#elif defined(__APPLE__)
#   define PJMEDIA_VIDEO_DEV_HAS_DARWIN     1
#   define PJMEDIA_HAS_VID_TOOLBOX_CODEC    1
#endif

/* 调大单包上限，容纳多组 ICE 候选和音视频 SDP */
#define PJSIP_MAX_PKT_LEN                   6000
#endif
```

相比传统使用 Visual Studio 2019 打开 `.sln`、手工逐个工程配置 SDL2/FFmpeg/OpenH264 路径的做法，PJSIP 2.18 原生支持 CMake 并导出 `PjConfig.cmake`。客户端 `client/CMakeLists.txt` 只需 `find_package(Pj CONFIG)` 并链接 `Pj::pjsua-lib` 与 Qt6，所有底层依赖和平台系统库即可自动解析。此外，启用 ICE/TURN 后单条 `INVITE` 加完整 SDP 实测可达 `5,227` 字节，将 `PJSIP_MAX_PKT_LEN` 调高至 `6000` 避免了大报文被截断。

## 3.4  Windows x64 自动编译与 macOS 独立分发验证

Windows 端同时提供本地构建脚本 `client/scripts/build_windows.ps1` 与 GitHub Actions 自动流水线 `.github/workflows/build-windows.yml`。流水线在 `windows-latest` 上初始化 MSVC x64 与 Qt `6.8.3`，使用 `vcpkg` 安装 `sdl2`、`openh264`、`libvpx`、`opus`，以 Ninja 编译安装 PJSIP 2.18 静态库（TLS 采用 Windows 原生 `schannel`），随后编译 Release 版 `BUPT-SipPhone.exe`，经 `windeployqt` 汇集 Qt 插件、`vcpkg` DLL 及 MSVC 14.52 CRT 运行库，最后清空外部 `PATH` 执行 `--self-test --null-audio` 验证不依赖本机运行环境：

```yaml
# .github/workflows/build-windows.yml — PJSIP 静态构建与隔离 PATH 自检
cmake -S $pjSrc -B $pjBuild -G Ninja `
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$pjInstall" `
  -DCMAKE_PREFIX_PATH="$vcpkgPrefix" `
  -DCMAKE_IGNORE_PREFIX_PATH="C:/Strawberry/c;C:/msys64/mingw64;C:/msys64/usr" `
  -DBUILD_SHARED_LIBS=OFF -DPJ_WITH_CXX=ON -DPJLIB_WITH_SSL=schannel `
  -DPJMEDIA_WITH_VIDEO=ON -DPJMEDIA_WITH_FFMPEG=OFF `
  -DPJMEDIA_WITH_VIDEODEV_DSHOW=ON -DPJMEDIA_WITH_VIDEODEV_SDL=ON `
  -DPJMEDIA_WITH_OPEN_H264_CODEC=ON -DPJMEDIA_WITH_VPX_CODEC=ON -DPJMEDIA_WITH_OPUS_CODEC=ON

$env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
Start-Process -FilePath "$pkgDir\BUPT-SipPhone.exe" `
  -ArgumentList "--self-test", "--null-audio" -NoNewWindow -Wait -PassThru
```

包含 24 fps 流体光波 `BUPT Studio Cam` 与五页界面的最新提交（`a42af1d`）已在云端通过构建，产物归档于 `release-windows/BUPT-SipPhone-win64/`，校验记录保存于 `release-windows/BUILD_VERIFICATION.txt`，关键验证结果汇总见表 3-3。

**表 3-3  Windows x64 便携版与 macOS 独立应用包交付验证清单**

| 交付平台与维度 | 实测验证数据 |
| :--- | :--- |
| Windows CI 构建记录 | GitHub Actions Run `#51811342241`（Job `160176839340`，提交 `a42af1d`），状态 `success`，热缓存耗时 `4m 51s`（首次冷缓存基线 Run `#51743236603` 耗时 `16m 55s`）；PJSIP 6 项多媒体后端全部 `BOOL=ON` |
| Windows 可执行文件与便携包 | `BUPT-SipPhone.exe`：`PE32+ x86-64`，`8,211,456 B`（`7.83 MiB`，内嵌 MJPEG 资源），SHA-256 `fdb773c3...fe5b`；`BUPT-SipPhone-win64.zip` 为 `36,010,804 B`（`34.34 MiB`，Python `zipfile` 打包确认中文 README 启用 UTF-8 `0x800` 标志），解压 `77 MB` 共 `32` 个文件（含 Qt6、`SDL2`、`openh264-8`、`opus` 及 MSVC 14.52 CRT） |
| macOS 源码脚本与独立 `.app` | 提供一键源码编译脚本 `scripts/setup_macos.sh`（自动识别 Apple Silicon/Intel）；打包独立应用 `release-macos/BUPT-SipPhone.app`（`116 MB`），经 `macdeployqt` 与递归 `install_name_tool` 重定位后，全部 `73` 个 Mach-O 文件 `otool -L` 检测无任何 `/opt/homebrew` 依赖，`codesign --verify --deep --strict` 通过；`ditto` 打包为 `BUPT-SipPhone-macos-arm64.zip`（`48.91 MiB`） |

在剥离外部运行库的隔离 `PATH="C:\Windows\System32;C:\Windows"` 下，Windows 端实测 `--self-test --null-audio` 退出码为 `0`（stderr 为空）：

```text
=== BUPT-SipPhone Self-Test ===
Engine initialized: PASS
Local SIP URI: sip:selftest@127.0.0.1:49403  |  Bound UDP Port: 49403
Video Devices (7):
  [0] SDL renderer  [1] Colorbar generator  [2] Colorbar-active
  [3] Null capture  [4] Null renderer  [5] QtSink Renderer  [6] BUPT Studio Cam
Codecs (13):
  AUDIO: speex(16k/8k/32k), iLBC, GSM, PCMU, PCMA, G722, opus/48000/2, L16
  VIDEO: H264/97 (prio=250), VP8/102 (prio=240)
Self-Test completed cleanly. (exit code: 0)
```

macOS 独立 `.app` 在隔离 `PATH=/usr/bin:/bin` 下执行 `--self-test --null-audio` 同样以退出码 `0` 通过，成功识别 `12` 个视频设备（含 `Metal`、`AVF` 摄像头、`QtSink Renderer` 与 `BUPT Studio Cam`）以及 `14` 个编解码器（含 `H264/97`、`H264/98`、`VP8/102`）。

## 3.5  跨平台编译中遇到的问题与处理

构建双平台版本期间，本小组排查并解决了以下四类典型兼容问题：

1. **macOS 上 FFmpeg 9.0.2 结构体变更冲突**：Homebrew 最新 FFmpeg `9.0.2`（`libavcodec 63.x`）移除了 `AVCodec::pix_fmts` 和 `supported_framerates`，导致 PJSIP 2.18 的 `ffmpeg_vid_codecs.c` 编译报错。查明该文件仅用于封装早期 H.263p 后，我们在 `config_site.h` 中保留 `PJMEDIA_HAS_FFMPEG=1` 供 `libswscale` 缩放使用，同时置 `PJMEDIA_HAS_FFMPEG_VID_CODEC=0`，H.264 与 VP8 改由 OpenH264、VideoToolbox 和 libvpx 提供，在不修改上游源码的前提下通过编译。
2. **CMake 模块大小写遮蔽问题**：macOS APFS 与 Windows NTFS 均默认不区分大小写，Qt6 自带的 `FindFFmpeg.cmake` 会遮蔽 PJSIP 导出包所需的 `FindFFMPEG.cmake`。在 `client/CMakeLists.txt` 中将 `find_package(Pj CONFIG)` 置于 `find_package(Qt6)` 之前，消除了符号解析错误。
3. **Windows CI 运行器第三方工具链干扰**：GitHub Actions `windows-latest` 镜像预装了 Strawberry Perl 与 MSYS2/MinGW，CMake 自动探测时容易让 MSVC 误链 MinGW 头文件或静态库。通过 `-DCMAKE_IGNORE_PREFIX_PATH` 显式屏蔽相关路径后，链接过程完全收敛于 `vcpkg` 与 Windows SDK。
4. **可执行子系统与动态库重定位**：将 `BUPT_WIN32_GUI` 默认设为 `OFF` 以便 CI 捕获 `--self-test` 标准输出；在打包 macOS 独立 `.app` 时，针对 `sdl2-compat` 运行期经 `dlopen` 加载 `libSDL3.0.dylib` 的特性，通过递归 `install_name_tool` 补全 `@loader_path` 搜索路径，保证跨机双击运行不依赖 Homebrew 环境。

---

# 第 4 章  系统测试与 Wireshark 抓包分析

## 4.1  测试拓扑与多模式服务器接入

客户端支持在三种通信模式间随时切换，以便覆盖不同实验环境：一是本地呼叫中心与 STUN/TURN 穿透环境，通过 `server/start_testbed.sh` 在本机启动 `bupt_sip_server.py`（`127.0.0.1:5060` UDP+TCP，内置分机 `3001`/`3002`/`3003` 与测试号 `12345`）和 `coturn 4.19.2`（`127.0.0.1:3478`，域 `bupt-voip.local`，凭证 `bupt:bupt2026`，中继端口 `49152–49300`，开启 `allow-loopback-peers`），两台真实客户端分别以 `3001`（`5062`）和 `3002`（`5064`）上线联调；二是无代理 P2P 直连模式，跳过注册直接拨打 `sip:<IP>:<Port>`；三是北邮校内实验平台预设（`10.105.240.15:5060` 及校内测试分机 `12345`），连接校园网后填入个人分机密码即可接入。

## 4.2  客户端实机运行效果

软件主界面按左侧深蓝导航栏划分五个页面，默认使用浅色主题并支持切换深色模式。图 4-1 至图 4-6 展示了两台客户端以 `1080×680`（2× Retina `2160×1360`）真实运行时的完整界面效果。

![图 4-1  音视频通话主界面（浅色主题，代理 H.264 通话与通话录音）](../docs/screenshots/01_page_call_video.png)

*图 4-1  音视频通话主界面（浅色主题，代理 H.264 通话与通话录音）*

如图 4-1 所示，通话建立后主舞台显示远端解码出的 24 fps 流体光波 `BUPT Studio Cam` 视频，右下角嵌套本端画中画预览，左上角 HUD 实时显示 `H264 640x480 · 30fps · RTT 1.2ms`，右上角在录音期间显示 `REC 00:04`，底部浮动栏提供静音、视频开关、视频源切换、保持、录音、DTMF、音量和挂断控制。

![图 4-2  联系人通讯录与 3×4 拨号盘页面](../docs/screenshots/02_page_dialpad_contacts.png)

*图 4-2  联系人通讯录与 3×4 拨号盘页面*

图 4-2 为联系人与拨号页，左侧支持通讯录与通话记录切换、搜索和增删操作（附快捷语音/视频按钮），右侧为 3×4 拨号盘和常用快捷目标芯片，空闲时输入 SIP URI，通话期间点击按键自动发送 RFC 2833 DTMF 事件。

![图 4-3  基于 RFC 3428 的双栏即时消息页面](../docs/screenshots/03_page_im_chat.png)

*图 4-3  基于 RFC 3428 的双栏即时消息页面*

图 4-3 展示了通话期间双向收发 UTF-8 中文 SIP `MESSAGE` 的即时消息界面，左侧按联系人组织会话列表，右侧显示聊天气泡与送达时间戳。

![图 4-4  网络质量监控与 SIP/SDP 信令实时抓包页面](../docs/screenshots/04_page_diagnostics_qos_sip.png)

*图 4-4  网络质量监控与 SIP/SDP 信令实时抓包页面*

图 4-4 为网络诊断与信令抓包页，上半区实时展示 `RTT 0.2 ms`、`Jitter 0.7 ms`、`丢包率 0.00%`、收发包计数（`TX 324 / RX 286`）以及两幅折线图（右图清晰记录了通话保持期间码率降至 0 后又恢复的过程）；下半区由 `mod_bupt_sniffer` 驱动，左侧按方向列示已拦截报文，右侧展开所选报文的原始 SIP 头域与 SDP 体。

![图 4-5  账号配置、内网穿透参数与 STUN NAT 实时探测页面](../docs/screenshots/05_page_settings_nat.png)

*图 4-5  账号配置、内网穿透参数与 STUN NAT 实时探测页面*

图 4-5 为账号与内网穿透设置页，左卡片配置服务器预设、账号密码及视频源（当前选中 `BUPT Studio Cam`），右卡片配置 ICE、STUN、TURN 以及 `rport`/`Contact` 重写参数；点击“一键探测 NAT 类型”后，下方结果显示 `Open / Loopback (RFC 5389 STUN Binding 成功)`，映射地址为 `127.0.0.1:53427`。

![图 4-6  深色主题下的无代理 P2P 直连双向视频通话](../docs/screenshots/06_page_p2p_dark_mode.png)

*图 4-6  深色主题下的无代理 P2P 直连双向视频通话*

图 4-6 展示了切换为深色主题并在无代理 P2P 模式下直接呼叫 `sip:3002@127.0.0.1:15064` 的运行状态，顶部指示 `P2P 直连 · 3001:5062`，HUD 显示 `H264 640x480 · 30fps · RTT 3.1ms · P2P`。

## 4.3  音视频通话完整信令时序

图 4-7 总结了系统在注册鉴权、经代理发起音视频呼叫、对话内保持恢复与消息控制以及拆线释放四个阶段中的完整消息收发顺序，左下方同时标出了拨打内置 IVR `12345` 的信令交互。

![图 4-7  完整 SIP/SDP/RTP/RTCP 通信时序图](../docs/diagrams/05_sip_protocol_sequence.png)

*图 4-7  完整 SIP/SDP/RTP/RTCP 通信时序图*

## 4.4  Wireshark 抓包逐场景协议分析

通过 `scripts/run_e2e_capture.py` 驱动双端联调，我们在 `captures/` 目录下录制了 4 份标准 `.pcapng` 文件（总计 3,417 个真实数据包），再由 `tshark 4.6.9` 解析验证并将统计结果写入 `captures/analysis_summary.json`。以下逐场景展开字段级分析。

### 4.4.1  场景一：SIP 注册与 Digest MD5 鉴权（`01_register_digest_md5.pcapng`）

本场景历时 `5.58 s`，捕获 20 个纯 SIP 报文（`REGISTER: 8`、`401: 4`、`200: 6`、`OPTIONS: 2`），记录了分机 `3001`（`5062`）和 `3002`（`5064`）上线鉴权、`OPTIONS` 保活以及退出注销（`Expires: 0`）。图 4-8 展示了 Wireshark 解析视图（聚焦帧 `#2` `401 Unauthorized`）。

![图 4-8  场景一 Wireshark 抓包视图（01_register_digest_md5.pcapng，聚焦帧 #2）](../docs/screenshots/wireshark_01_register.png)

*图 4-8  场景一 Wireshark 抓包视图（01_register_digest_md5.pcapng，聚焦帧 #2）*

表 4-1 拆解了分机 `3001` 上线过程前 6 帧（`#1`–`#6`）的关键字段：

**表 4-1  场景一（分机 3001 注册与保活）前 6 帧关键 SIP 头域拆解**

| 帧号与时间 | 源 -> 目的端口 | 报文与长度 | 关键头域真实值与协议说明 |
| :--- | :--- | :--- | :--- |
| `#1` (`0.000 s`) | `5062 -> 5060` | `REGISTER` (`556 B`) | `Request-URI: sip:127.0.0.1:5060`；`Via: ...5062;rport;branch=z9hG4bKPjEDB152C9...`；`Call-ID: 73AB3965-275B-4998-ADFB-907707261FE1`；`CSeq: 24764 REGISTER`；`Contact: <sip:3001@127.0.0.1:5062;ob>`；`Expires: 300`；无 `Authorization` |
| `#2` (`0.002 s`) | `5060 -> 5062` | `401 Unauthorized` (`507 B`) | 耗时 `1.94 ms`；服务端向 `Via` 注入 `rport=5062` 与 `received=127.0.0.1`；下发 `WWW-Authenticate: Digest realm="bupt-voip", nonce="f27c6409a28e7600792ffb725b04f413", algorithm=MD5` |
| `#3` (`0.012 s`) | `5062 -> 5060` | `REGISTER` (`742 B`) | 沿用同一 `Call-ID`，`CSeq` 增为 `24765 REGISTER`，新事务 `branch`；新增 `Authorization: Digest username="3001", realm="bupt-voip", nonce="f27c6409a28e7600792ffb725b04f413", uri="sip:127.0.0.1:5060", response="8ca27951db157acb9568f08b8c3967af", algorithm=MD5` |
| `#4` (`0.015 s`) | `5060 -> 5062` | `200 OK` (`498 B`) | 耗时 `3.17 ms`；摘要校验通过，返回 `Contact: <sip:3001@127.0.0.1:5062;ob>;expires=300` 与 `Server: BUPT-SIP-Server/1.0` |
| `#5` (`0.016 s`) | `5060 -> 5062` | `OPTIONS` (`450 B`) | 注册成功后 `0.51 ms` 内服务器主动向注册端口下发 `OPTIONS`（`CSeq: 1 OPTIONS`）探测双向连通性 |
| `#6` (`0.016 s`) | `5062 -> 5060` | `200 OK` (`823 B`) | 客户端在 `0.36 ms` 内应答 `200 OK`，在 `Allow`/`Supported` 中通告支持全部扩展方法 |

将帧 `#2` 质询中的 `nonce` 与分机口令 `bupt3001` 代入公式手工验算：先算得 `HA1 = MD5("3001:bupt-voip:bupt3001") = b7fb224ec1dfef67ef81dcb36f4e0fb6`，`HA2 = MD5("REGISTER:sip:127.0.0.1:5060") = b4610a56bf9ee3c961153365f43a70bb`，再算得 `MD5(HA1:f27c6409a28e7600792ffb725b04f413:HA2) = 8ca27951db157acb9568f08b8c3967af`，与帧 `#3` 抓包载荷完全一致。

### 4.4.2  场景二：无代理 P2P 双向音视频通话（`02_p2p_av_call.pcapng`）

本场景历时 `9.29 s`，共捕获 1,225 个数据包（`SIP/SDP: 2`、`SIP: 5`、`RTP 音频: 102`、`H.264 视频: 1,092`、`RTCP: 24`）。图 4-9 展示了无代理 P2P 场景的抓包视图（聚焦帧 `#1` `INVITE + SDP`）。

![图 4-9  场景二 Wireshark 抓包视图（02_p2p_av_call.pcapng，聚焦帧 #1）](../docs/screenshots/wireshark_02_p2p_av.png)

*图 4-9  场景二 Wireshark 抓包视图（02_p2p_av_call.pcapng，聚焦帧 #1）*

主叫 `3001`（`5062`）直接向 `3002`（`5064`）发出 `INVITE`（帧 `#1`，`1,983 B`，无 `Record-Route`）；被叫于 `26.11 ms` 回 `100 Trying`（`#2`）、`27.93 ms` 回 `180 Ringing`（`#3`），于 `393.32 ms` 应答 `200 OK`（`#6`，`1,411 B`），主叫发 `ACK`（`#13`）建立媒体流。真实捕获的 SDP Offer（`#1`）与 Answer（`#6`）核心内容对照如下：

```text
--- [帧 #1 SDP Offer (Content-Length: 1329)] ---
v=0  |  o=- 4007271325 4007271325 IN IP4 127.0.0.1  |  s=pjmedia  |  b=AS:1192
m=audio 4000 RTP/AVP 96 97 98 99 3 0 8 9 100 120 121 122 123
c=IN IP4 127.0.0.1  |  a=rtcp:4001 IN IP4 127.0.0.1  |  a=sendrecv
a=rtpmap:96 speex/16000  |  a=rtpmap:0 PCMU/8000  |  a=rtpmap:100 opus/48000/2
a=rtpmap:120 telephone-event/16000  |  a=fmtp:120 0-16
m=video 4002 RTP/AVP 97 98 102
c=IN IP4 127.0.0.1  |  b=TIAS:1024000  |  a=rtcp:4003 IN IP4 127.0.0.1  |  a=sendrecv
a=rtpmap:97 H264/90000  |  a=fmtp:97 profile-level-id=42e01e; packetization-mode=1
a=rtpmap:102 VP8/90000  |  a=rtcp-fb:* nack pli

--- [帧 #6 SDP Answer (Content-Length: 759)] ---
v=0  |  o=- 4007271325 4007271326 IN IP4 127.0.0.1  |  s=pjmedia  |  b=AS:1192
m=audio 4006 RTP/AVP 96 120  |  a=rtcp:4007  |  a=rtpmap:96 speex/16000
m=video 4008 RTP/AVP 97      |  a=rtcp:4009  |  a=rtpmap:97 H264/90000
a=fmtp:97 profile-level-id=42e01e; packetization-mode=1  |  a=rtcp-fb:* nack pli
```

协商确定音频走 `4000 <-> 4006`（`speex/16000`），视频走 `4002 <-> 4008`（`H264/90000`）。由于 `BUPT Studio Cam` 持续输出 24 fps 流体光波画面，编码器产生了大量含 FU-A 分片的 H.264 分组，双向视频实测均速 `1,068.94 kbps`（共 1,092 帧，平均包长 `1,015.2 B`，平均抖动 `1.784 ms`），音频均速 `8.21 kbps`，挂断 `BYE -> 200 OK`（`#1220/#1223`）耗时仅 `0.61 ms`。

### 4.4.3  场景三：代理呼叫、通话保持、IM、DTMF 与 IVR `12345`（`03_proxy_av_hold_im_dtmf.pcapng`）

本场景经本地有状态代理服务器（`127.0.0.1:5060`）测试全部通话控制与扩展功能，历时 `21.78 s`，共捕获 1,936 个数据包（`SIP: 53`、`SIP/SDP: 14`、`RTP 音频: 377`、`H.264 视频: 1,394`、`RTP EVENT DTMF: 40`、`RTCP: 58`）。图 4-10 聚焦于保持通话发出的对话内 `re-INVITE`（帧 `#663`）。

![图 4-10  场景三 Wireshark 抓包视图（03_proxy_av_hold_im_dtmf.pcapng，聚焦帧 #663）](../docs/screenshots/wireshark_03_proxy_hold_im.png)

*图 4-10  场景三 Wireshark 抓包视图（03_proxy_av_hold_im_dtmf.pcapng，聚焦帧 #663）*

结合报文头域与媒体流数据，可以对本场景五项扩展功能逐一核验：

1. **有状态代理与路由保持**：代理转发的帧 `#15` 在 `Via` 栈顶压入自身事务标识（`branch=z9hG4bK-pxy-73c25dd6...`），插入 `Record-Route: <sip:127.0.0.1:5060;lr>`，并将 `Request-URI` 重写为被叫 `3002` 注册的接触地址 `sip:3002@127.0.0.1:5064;ob`，保证后续对话内请求继续经代理路由。
2. **对话内通话保持与恢复（`re-INVITE`）**：帧 `#663/#665` 沿用既有 `Call-ID: EE2F8524...` 与双方 `tag`，携带 `Route: <sip:127.0.0.1:5060;lr>`，`CSeq` 由 `8708` 增至 `8709`，SDP `o=` 版本号由 `4007271342` 递增为 `4007271343`，媒体方向属性修改为 `a=sendonly` 以暂停音视频回传；随后帧 `#724/#726`（`CSeq: 8710`，版本 `4007271344`）将方向恢复为 `a=sendrecv`，视频码率随即恢复。
3. **带内 RFC 2833 DTMF 按键事件**：帧 `#1023`–`#1175` 捕获了依次发送 `1`、`2`、`3`、`#` 的 40 个 `RTP EVENT` 报文，每键对应 10 帧，持续时间由 `320` 采样步进至 `2560`，末尾连续重发 3 帧 `end_of_event=True` 防丢包（其中 `#` 键对应 Event `11`）。
4. **RFC 3428 中文即时消息**：帧 `#1475/#1476` 与 `#1594/#1595` 为双端互发的 UTF-8 中文 `MESSAGE`（`Content-Type: text/plain`，`Content-Length: 65`），无需新建 RTP 媒体流，经代理中转并收到 `200 OK` 确认的平均耗时为 `2.91 ms`。
5. **本地 WAV 混音录音与 IVR `12345` 测试**：通话期间录制的 `captures/call_recording_3001_3002.wav` 经 `ffprobe` 检验为有效的 `16 kHz / 16-bit` 单声道 PCM WAV 文件（时长 `13.54 s`，体积 `433,324 B`）。主叫挂断后继续拨打 `sip:12345@127.0.0.1:5060`（帧 `#1750`–`#1928`），与内置 IVR 协商 `PCMU/8000`（服务端 RTP 端口 `64156`）并依次接收到欢迎提示音与对称回环语音流。

### 4.4.4  场景四：STUN / ICE / TURN 内网穿透（`04_nat_stun_ice_turn.pcapng`）

本场景启用 ICE、STUN（`127.0.0.1:3478`）、`coturn` TURN（`bupt:bupt2026`）及 SIP `rport`/`Contact` 重写，历时 `13.90 s`，共捕获 236 个数据包，其中包含 172 个 STUN/TURN 报文（`STUN: 130`、`CLASSIC-STUN: 42`）、`SIP: 34`、`SIP/SDP: 8`、`RTCP: 18` 和 `RTP: 4`。图 4-11 聚焦帧 `#2` 的 RFC 5389 STUN 绑定响应。

![图 4-11  场景四 Wireshark 抓包视图（04_nat_stun_ice_turn.pcapng，聚焦帧 #2）](../docs/screenshots/wireshark_04_nat_stun_ice.png)

*图 4-11  场景四 Wireshark 抓包视图（04_nat_stun_ice_turn.pcapng，聚焦帧 #2）*

逐项核对信令层与媒体层穿透协议细节如下：在信令层，分机 `3001` 与 `3002` 注册响应帧 `#7`/`#9`（`rport=5062;received=127.0.0.1`）和 `#32`/`#34`（`rport=5064;received=127.0.0.1`）均完整记录了服务端按 RFC 3581 注入的对称路由参数。在媒体层，帧 `#2`（`68 B`，耗时 `12.47 ms`）为 `coturn` 返回的 `Binding Success Response`，`Magic Cookie = 0x2112a442`，`XOR-MAPPED-ADDRESS` 中异或端口 `0xc971` 按 `0xc971 ^ 0x2112 = 0xe863 = 59491` 还原，异或 IP `0x5e12a443` 按 `0x5e12a443 ^ 0x2112a442 = 0x7f000001` 还原为 `127.0.0.1`，尾部 `FINGERPRINT` 校验 `CRC-32: 0x408f1bae [correct]`；设置页点击 NAT 探测触发的帧 `#46` 异或端口 `0xf1a1 ^ 0x2112 = 53427`，与图 4-5 显示的 `127.0.0.1:53427` 吻合。

帧 `#60`–`#78` 记录了 PJNATH 向 `3478` 发起 TURN `Allocate Request`、收到 `401 Unauthenticated (realm: bupt-voip.local)` 挑战后携带长期凭据重发并获配中继端口（音频 `49251`/`49175`、视频 `49242`/`49285`）的完整交互。随后帧 `#95` 的初始 `INVITE`（总长 `5,227 B`，SDP `4,591 B`）同时携带了 `host`、`srflx`、`relay` 三类候选；双端完成 STUN 连通性检查后，主叫发出帧 `#187` RFC 3311 `UPDATE` 补充动态发现的 `prflx` 候选及最终选定的 `a=remote-candidates:1 100.95.58.40 4038 2 100.95.58.40 4020`。由于 ICE 探测发现两端局域网地址可直接通信，媒体流在优选后绕过低优先级的本地回环 TURN 中继直接走网卡直连，因此回环抓包文件仅录到 4 个初始音频 RTP 包，这正好印证了 RFC 8445 优先直连、中继兜底的选路逻辑。

## 4.5  媒体流质量与信令时延统计分析

基于全部 4 份 `.pcapng` 文件的数据，`scripts/analyze_pcaps.py` 生成了图 4-12 所示的四面板统计图表。

![图 4-12  基于真实 PCAPNG 抓包的 RTP/RTCP 媒体质量与 SIP 信令时延统计](../docs/diagrams/07_pcap_rtp_qos_analysis.png)

*图 4-12  基于真实 PCAPNG 抓包的 RTP/RTCP 媒体质量与 SIP 信令时延统计*

表 4-2 至表 4-4 给出了四组场景的完整数据包分布、音视频码率/抖动指标及 SIP 事务响应时延统计（数据均源自 `captures/analysis_summary.json`）。

**表 4-2  四组实验场景抓包协议分布汇总（共 3,417 个数据包）**

| 实验场景与抓包文件 | 时长 | 总帧数 | SIP / SDP | 音频 RTP | 视频 H.264 | RTCP / DTMF | STUN / TURN |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 场景一：`01_register_digest_md5.pcapng` | `5.58 s` | `20` | `20 / 0` | `0` | `0` | `0 / 0` | `0` |
| 场景二：`02_p2p_av_call.pcapng` | `9.29 s` | `1,225` | `5 / 2` | `102` | `1,092` | `24 / 0` | `0` |
| 场景三：`03_proxy_av_hold_im_dtmf.pcapng` | `21.78 s` | `1,936` | `53 / 14` | `377` | `1,394` | `58 / 40` | `0` |
| 场景四：`04_nat_stun_ice_turn.pcapng` | `13.90 s` | `236` | `34 / 8` | `4` | `0` | `18 / 0` | `172` |
| 合计 | `50.55 s` | `3,417` | `112 / 24` | `483` | `2,486` | `100 / 40` | `172` |

**表 4-3  音视频 RTP 媒体流码率、包长与 RFC 3550 抖动统计**

| 场景与媒体流 | 协商编解码器 | 帧数 | 载荷总字节 | 平均码率 | 平均包长 | 平均抖动 | P95 抖动 | 丢包率 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 场景二 P2P 音频 | `speex/16000` | `102` | `8,820 B` | `8.21 kbps` | `86.5 B` | `5.611 ms` | `10.385 ms` | `0.00%` |
| 场景二 P2P 视频 | `H.264/90000` | `1,092` | `1,108,615 B` | `1,068.94 kbps` | `1,015.2 B` | `1.784 ms` | `3.941 ms` | `0.00%` |
| 场景三 代理+IVR 音频 | `speex/16k` + `PCMU/8k` | `377` | `53,200 B` | `24.17 kbps` | `141.1 B` | `0.775 ms` | `2.064 ms` | `0.00%` |
| 场景三 代理视频 | `H.264/90000` | `1,394` | `1,395,465 B` | `827.64 kbps` | `1,001.1 B` | `0.609 ms` | `2.989 ms` | `0.00%` |
| 场景四 ICE 初始音频 | `speex/16000` | `4` | `608 B` | `243.20 kbps` | `152.0 B` | `0.028 ms` | `0.028 ms` | `0.00%` |

**表 4-4  全场景 SIP 信令事务响应时延统计**

| SIP 事务类型 | 样本数 | 最小 / 最大时延 | 平均响应时延 | 说明 |
| :--- | :---: | :---: | :---: | :--- |
| `REGISTER -> 401` | `12` | `0.66 ms / 33.94 ms` | `7.00 ms` | 首包鉴权挑战签发 |
| `REGISTER -> 200` | `12` | `0.56 ms / 8.63 ms` | `2.75 ms` | Digest MD5 复算与绑定落表 |
| `OPTIONS -> 200` | `10` | `0.36 ms / 24.30 ms` | `4.80 ms` | 保活心跳往返 |
| `INVITE -> 100` | `8` | `1.33 ms / 152.46 ms` | `47.91 ms` | 远低于 RFC 3261 默认 T1（500 ms） |
| `INVITE -> 180` | `6` | `1.45 ms / 182.54 ms` | `73.77 ms` | 含代理查找与被叫振铃处理 |
| `INVITE -> 200` | `10` | `16.59 ms / 517.03 ms` | `283.95 ms` | 含保持恢复 `re-INVITE`、IVR 及模拟振铃延时 |
| `MESSAGE -> 200` | `4` | `1.20 ms / 4.11 ms` | `2.91 ms` | 中文即时消息转发确认 |
| `UPDATE -> 200` | `2` | `1.66 ms / 2.29 ms` | `1.98 ms` | ICE 候选更新确认 |
| `BYE -> 200` | `6` | `0.61 ms / 31.99 ms` | `10.37 ms` | 会话释放与端口回收 |

对照 ITU-T G.114 建议（单向时延 `< 150 ms`、抖动 `< 30 ms`、丢包 `< 1%`），系统实测丢包率为 `0.00%`，动态 24 fps 视频在 `827.6–1,068.9 kbps` 双向吞吐下平均抖动仅为 `0.61–1.78 ms`，语音平均抖动 `0.78–5.61 ms`，图 4-12（1）中通话保持期间视频码率归零并随即恢复的曲线也直观验证了 `re-INVITE` 媒体控制的即时性。

---

# 第 5 章  调试问题总结与实验心得

## 5.1  主要故障排查记录

表 5-1 记录了开发与测试中遇到的 7 个典型技术故障及其排查结论。

**表 5-1  开发与测试过程中的主要故障排查记录**

| 编号 | 故障现象 | 根因分析 | 解决措施 |
| :---: | :--- | :--- | :--- |
| 1 | macOS 编译 PJSIP 2.18 时 `ffmpeg_vid_codecs.c` 报 `pix_fmts` 成员不存在 | FFmpeg `9.0.2`（`libavcodec 63.x`）移除了旧版 `AVCodec::pix_fmts` 与 `supported_framerates` | 在 `config_site.h` 保持 `PJMEDIA_HAS_FFMPEG=1`（供 `swscale`），置 `PJMEDIA_HAS_FFMPEG_VID_CODEC=0`，H.264/VP8 改由 OpenH264、VideoToolbox 与 libvpx 提供 |
| 2 | 视频挂断或切换分辨率时偶发崩溃于 `pjmedia_vid_conf` | PJSIP 2.18 移除视频会议桥端口为异步操作，同步释放 `pj_pool_t` 导致媒体线程悬空访问 | 为自定义端口调用 `pjmedia_port_init_grp_lock()` 并注册 `on_destroy`，待引用归零后再释放内存池 |
| 3 | macOS 启用视频时弹出独立 SDL 窗口并偶发 AppKit 线程异常 | PJSIP 默认用后台媒体线程操作 SDL2 窗口，违背 macOS 主线程更新 UI 规则 | 关闭原生显示，编写无头渲染驱动 `QtSink Renderer`，通过会议桥抽帧并用 `Qt::QueuedConnection` 送交 Qt 主线程绘制 |
| 4 | 开启本机代理后 SIP/SDP 出现 `198.18.0.x` 地址；强绑 `127.0.0.1` 又致 ICE 失败 | 虚拟网卡 `198.18.0.0/15` 排在系统网卡前列；而 RFC 8445 要求 ICE 收集非回环 `host` 候选 | 在 `resolveLocalIpv4()` 剔除 `198.18.0.0/15` 与 `utun`/`docker`；开启 ICE 时保留 `rtp_cfg.bound_addr = 0.0.0.0` |
| 5 | macOS 普通用户运行 `tshark -i lo0` 报 `/dev/bpf0: Permission denied` | 当前启动会话未激活 Wireshark `ChmodBPF` 权限，无法直接读取 `/dev/bpf0` | 在 `run_e2e_capture.py` 增加透明回环旁路捕获模式，原样记录双端与服务端线缆字节并写成标准 `.pcapng`，交由 `tshark 4.6.9` 原生解剖 |
| 6 | 初版单屏三栏界面拥挤，且 SMPTE 彩条静止刺眼、码率失真 | 多组件挤在单屏导致文字截断；静止彩条无法检验动态 H.264 编码与分片 | 将界面重构为五页浅色布局（保留深色模式）；在 `StudioTestCam.cpp` 内嵌 24 fps 流体光波 MJPEG 测试源 |
| 7 | Windows 便携压缩包中文说明解压乱码；macOS `.app` 跨机缺动态库 | 原 ZIP 未置位 UTF-8 标志 `0x800`；`macdeployqt` 未自动处理 `sdl2-compat` 的 `libSDL3` | 改用 Python `zipfile` 打包确保 `0x800` 标志位；递归 `install_name_tool` 重定位全部 73 个 Mach-O 文件至 0 Homebrew 依赖 |

## 5.2  实验收获与不足

完成本次实验后，我们对计算机网络协议的理解从课本上的时序框图真正落到了代码和抓包字节层面。无论是自己编写 `bupt_sip_server.py` 注入 `Via rport/received`、因为超过 5 KB 的 ICE SDP 报文调大 `PJSIP_MAX_PKT_LEN`，还是手算验算帧 `#3` 的 Digest MD5 值和帧 `#2` 的 STUN `XOR-MAPPED-ADDRESS` 端口号，都让我们直观看到了协议字段之间严密的配合关系。在工程实践上，排查 `pjmedia_vid_conf` 异步释放和 macOS 线程边界也加深了我们对 C/C++ 多线程资源管理的认识，而 CMake 跨平台配置与 GitHub Actions 隔离 `PATH` 自检则显著减少了换机验收时的环境问题。

目前系统仍存在若干可以继续改进的地方：为了便于课程明文抓包分析，默认未开启 SIP over TLS 与 SRTP 加密，后续可利用已集成的 OpenSSL/Schannel 增加安全通信开关；客户端目前以一对一音视频为主，未来可依托 PJMEDIA 会议桥合屏或开源 SFU 扩展多人视频会议；此外还可以利用 `tc`/`netem` 构造高丢包弱网环境，进一步验证 RTCP NACK/PLI 与自适应码率调节效果，并在北邮校园网下测试纯 IPv6 免 NAT 互通。

---

## 参考文献

[1] Rosenberg J, Schulzrinne H, Camarillo G, et al. RFC 3261: SIP: Session Initiation Protocol[S]. IETF, 2002.
[2] Handley M, Jacobson V, Perkins C. RFC 4566: SDP: Session Description Protocol[S]. IETF, 2006.
[3] Rosenberg J, Schulzrinne H. RFC 3264: An Offer/Answer Model with the Session Description Protocol (SDP)[S]. IETF, 2002.
[4] Schulzrinne H, Casner S, Frederick R, Jacobson V. RFC 3550: RTP: A Transport Protocol for Real-Time Applications[S]. IETF, 2003.
[5] Wang Y-K, Even R, Kristensen T, Jesup R. RFC 6184: RTP Payload Format for H.264 Video[S]. IETF, 2011.
[6] Schulzrinne H, Taylor T. RFC 4733: RTP Payload for DTMF Digits, Telephony Tones, and Telephony Signals[S]. IETF, 2006.
[7] Campbell B, Rosenberg J, Schulzrinne H, et al. RFC 3428: Session Initiation Protocol (SIP) Extension for Instant Messaging[S]. IETF, 2002.
[8] Rosenberg J, Schulzrinne H. RFC 3581: An Extension to the Session Initiation Protocol (SIP) for Symmetric Response Routing[S]. IETF, 2003.
[9] Petit-Huguenin M, Salgueiro G, Rosenberg J, et al. RFC 8489 / RFC 5389: Session Traversal Utilities for NAT (STUN)[S]. IETF, 2008 / 2020.
[10] Reddy T, Johnston A, Matthews P, Rosenberg J. RFC 8656 / RFC 5766: Traversal Using Relays around NAT (TURN)[S]. IETF, 2010 / 2020.
[11] Keranen A, Holmberg C, Rosenberg J. RFC 8445: Interactive Connectivity Establishment (ICE)[S]. IETF, 2018.
[12] Teluu Ltd. PJSIP 2.18 Developer's Guide & API Reference[EB/OL]. https://docs.pjsip.org/, 2025.
