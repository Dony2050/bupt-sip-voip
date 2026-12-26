# BUPT-SipPhone

基于开源协议栈 **PJSIP 2.18** 与 **Qt 6** 开发的跨平台（macOS / Windows）音视频 SIP 通信软件，配套符合 RFC 3261 的轻量级本地 SIP 呼叫中心 / IVR 服务器与 `coturn` STUN/TURN 内网穿透测试环境。本项目为北京邮电大学计算机学院（国家示范性软件学院）《计算机网络实验》课程项目。

![BUPT-SipPhone 通话界面](docs/screenshots/01_page_call_video.png)

---

## 目录

- [功能特性](#功能特性)
- [技术栈](#技术栈)
- [系统架构与目录结构](#系统架构与目录结构)
- [快速开始](#快速开始)
- [跨设备联调指南](#跨设备联调指南)
- [从源码构建](#从源码构建)
- [测试与抓包分析](#测试与抓包分析)
- [实验报告与演示文档](#实验报告与演示文档)
- [项目成员](#项目成员)
- [许可协议](#许可协议)

---

## 功能特性

- **多种 SIP 接入模式**：支持连接本地自建 SIP 呼叫中心、无代理服务器 P2P 点对点直连，以及一键切换对接北邮校内 Freeiris2 平台（`10.105.240.15:5060`）。
- **实时双向音视频通信**：支持 Opus / G.722 / PCMU / PCMA / Speex 语音编码与 H.264（OpenH264 / Apple VideoToolbox）/ VP8 视频编码；通过 PJSIP 2.18 视频会议桥与自定义无头渲染驱动 `QtSink` 将远端视频与本地画中画（PiP）直接嵌入 Qt 主界面。
- **内置虚拟测试视频源**：提供 `BUPT Studio Cam` 虚拟视频采集设备（640×480 @ 24fps 无缝循环动画，支持替换为自定义 MP4），便于无外接摄像头或单机双开环境下的真实 H.264 编码联调。
- **内网穿透与 NAT 诊断**：信令层支持 RFC 3581 `Via rport/received` 对称响应路由、Contact 地址重写与 UDP Keep-Alive；媒体层集成 PJNATH ICE / STUN / TURN（RFC 8445 / 5389 / 5766），内置一键 STUN NAT 类型探测。
- **扩展通信与协议诊断**：支持通话保持与恢复（`re-INVITE`）、RFC 3428 UTF-8 即时消息（`SIP MESSAGE`）、RFC 2833 拨号盘 DTMF、双向混音 WAV 通话录音、实时 RTCP QoS 曲线监控，以及基于 `pjsip_module` 的内置 SIP/SDP 原始信令监视器。
- **配套本地服务端**：提供零外部依赖的 Python 3 `asyncio` SIP 注册与状态代理服务器（支持 Digest MD5 401 鉴权、`OPTIONS` 保活与内置 `12345` 语音测试分机）以及 `coturn` 配置。

---

## 技术栈

| 层级 | 技术与组件 | 说明 |
|---|---|---|
| 客户端界面 | C++17 / Qt 6 (Widgets, Gui, Network) | 左侧导航栏 5 页面分区布局，支持浅色 / 深色主题切换 |
| 通信协议栈 | PJSIP 2.18 (PJSUA / PJMEDIA / PJNATH) | SIP 信令、音视频媒体桥、ICE / STUN / TURN 穿透 |
| 音视频编解码 | OpenH264 / VideoToolbox / libvpx / Opus / SDL2 | 跨平台 H.264、VP8 与多速率音频编解码 |
| 构建与分发 | CMake / Ninja / MSVC / GitHub Actions | 支持 macOS 本地编译、`.app` 打包与 Windows x64 自动构建 |
| 测试服务端 | Python 3 `asyncio` / `coturn` | RFC 3261 注册代理、IVR `12345` 与 STUN / TURN 服务 |
| 协议分析 | Wireshark / `tshark` / Python | 端到端自动抓包（`.pcapng`）与协议字段解析 |

---

## 系统架构与目录结构

![系统总体分层架构与通信拓扑](docs/diagrams/01_system_architecture.png)

```text
.
├── client/                     # C++17 + Qt 6 + PJSIP 2.18 客户端源码与构建脚本
│   ├── CMakeLists.txt          # 跨平台 CMake 工程配置
│   ├── config/config_site.h    # PJSIP 视频与编解码编译宏配置
│   ├── src/
│   │   ├── main.cpp            # 程序入口与命令行参数解析
│   │   ├── core/               # SipEngine、SipPacketSniffer、VideoFrameSink、StudioTestCam、QoS 与存储
│   │   └── ui/                 # 五页面 Qt 6 界面组件（通话、拨号、消息、诊断、设置）
│   ├── resources/              # 样式表、图标与内置测试视频资源
│   └── scripts/                # Windows MSVC 本地构建脚本 (build_windows.ps1)
├── server/                     # 本地 SIP 呼叫中心与 coturn 测试环境
│   ├── sip_server/             # bupt_sip_server.py（RFC 3261 Registrar / Proxy / IVR 12345）
│   ├── turn_server/            # coturn STUN/TURN 配置文件
│   ├── tests/                  # 服务端自动化单元测试
│   ├── start_testbed.sh        # 一键启动 SIP + coturn 服务
│   └── stop_testbed.sh         # 一键停止服务
├── demo/                       # 单机双分机免配置演示目录
│   ├── profiles/               # 预置分机 3001 / 3002 配置文件
│   ├── start_dual_demo.command # macOS 一键启动后端服务 + 双分机窗口
│   ├── stop_demo.command       # macOS 一键关闭演示环境
│   └── win_start_3001/3002.bat # Windows 双分机快捷启动脚本
├── scripts/                    # 环境搭建、抓包联调与图表/视频生成脚本
│   ├── setup_macos.sh          # macOS 源码一键安装与编译脚本
│   ├── make_studio_video.py    # 生成或替换内置测试视频流
│   ├── run_e2e_capture.py      # 双端自动化联调、截图与抓包
│   ├── analyze_pcaps.py        # tshark 协议解析与统计绘图
│   └── generate_diagrams.py    # 架构与协议时序图生成脚本
├── captures/                   # 4 组实测 Wireshark .pcapng 抓包与分析数据
├── docs/                       # 架构图、界面截图与抓包解析图
├── report/                     # 课程实验报告（Markdown / Word / PDF 及生成脚本）
├── presentation/               # 验收答辩 PPT（PPTX / PDF 及生成脚本）
├── release-windows/            # Windows x64 便携可执行包与 CI 验证记录
├── release-macos/              # macOS ARM64 独立 .app 便携包与使用说明
└── .github/workflows/          # GitHub Actions Windows x64 自动编译流水线
```

---

## 快速开始

### 1. macOS 单机一键体验（双分机互拨）

在访达中直接双击 `demo/start_dual_demo.command`，或在终端运行：

```bash
./demo/start_dual_demo.command
```

脚本会自动启动本地 SIP 服务器（`127.0.0.1:5060`）、`coturn` 服务（`127.0.0.1:3478`）并弹出两个已自动注册好的客户端窗口（分机 `3001` 与 `3002`）。在 `3001` 窗口点击「分机 3002」→「视频呼叫」，并在 `3002` 窗口点击「视频接听」即可体验双向音视频通话。结束体验后运行：

```bash
./demo/stop_demo.command
```

### 2. 使用免安装便携包

- **Windows x64**：解压 `release-windows/BUPT-SipPhone-win64.zip`，双击运行 `BUPT-SipPhone.exe`（已打包全部 Qt 6、SDL2、OpenH264、Opus 与 MSVC 运行库 DLL）。
- **macOS (Apple Silicon)**：解压 `release-macos/BUPT-SipPhone-macos-arm64.zip`，如首次打开触发系统隔离提示，在终端执行：
  ```bash
  xattr -cr BUPT-SipPhone.app
  open BUPT-SipPhone.app
  ```

### 3. 默认测试账号

本地服务端内置以下测试账号（鉴权域 `realm=bupt-voip`）：

| 账号 | 密码 | 说明 |
|---|---|---|
| `3001` / `3002` / `3003` | `bupt3001` / `bupt3002` / `bupt3003` | 默认互拨测试分机 |
| `alice` / `bob` | `bupt1234` / `bupt1234` | 备用测试账号 |
| `12345` | 无需注册 | 内置 IVR 语音自动应答与回环测试号 |
| STUN / TURN (`3478`) | 用户名 `bupt` / 密码 `bupt2026` | `coturn` 穿透与中继凭证 |

---

## 跨设备联调指南

1. **连接北邮校内服务器**：打开客户端「设置」页，点击顶部预设 **「北邮校内 10.105.240.15」**，填入分配的用户名与密码并保存即可注册，支持拨打校内 IVR `sip:12345@10.105.240.15:5060`。
2. **局域网自建呼叫中心（支持电脑与手机 Linphone 互联）**：
   ```bash
   LAN_IP=$(ipconfig getifaddr en0)
   ./server/stop_testbed.sh
   ./server/start_testbed.sh --advertised-ip "$LAN_IP" --lan-ip "$LAN_IP"
   ```
   各端在设置中将 SIP 服务器设为 `<LAN_IP>:5060`、STUN/TURN 设为 `<LAN_IP>:3478` 并登录不同分机即可跨设备互通（若校园网 Wi-Fi 开启 AP 隔离，建议改用有线网口或同一手机热点）。
3. **无服务器 P2P 直连**：两端右上角均切换为 **「P2P 直连」**，直接呼叫对方 `sip:<用户名>@<对方IP>:<端口>`。

---

## 从源码构建

### macOS（支持 Apple Silicon 与 Intel）

克隆仓库后运行一键构建脚本（自动通过 Homebrew 安装依赖、编译 PJSIP 2.18 并构建客户端）：

```bash
git clone https://github.com/Dony2050/bupt-sip-voip.git
cd bupt-sip-voip
./scripts/setup_macos.sh
```

构建完成后可执行自检：

```bash
./client/build/BUPT-SipPhone --self-test --null-audio
```

### Windows x64（Visual Studio / MSVC）

在安装 Visual Studio（含 C++ 桌面开发工具）、CMake、Qt 6 与 vcpkg（`sdl2 openh264 libvpx opus`）后，于仓库根目录运行：

```powershell
.\client\scripts\build_windows.ps1
```

仓库同时配置了 `.github/workflows/build-windows.yml`，推送至 `main` 分支后会在 `windows-latest` Runner 自动完成编译、依赖部署、`--self-test` 校验并归档便携压缩包。

---

## 测试与抓包分析

```bash
# 运行本地 SIP 服务端单元测试
python3 server/tests/test_sip_server.py

# 启动双客户端自动联调并录制 4 组 Wireshark .pcapng 抓包与界面截图
.venv/bin/python scripts/run_e2e_capture.py --binary client/build/BUPT-SipPhone

# 调用 tshark 解析抓包并生成统计报告与图表
.venv/bin/python scripts/analyze_pcaps.py
```

如需自定义内置虚拟摄像头视频画面，可将任意本地 MP4 转换为测试循环流：

```bash
.venv/bin/python scripts/make_studio_video.py --input /path/to/video.mp4
```

---

## 实验报告与演示文档

- **课程实验报告**：[`report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.docx`](report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.docx) · [PDF 版本](report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.pdf) · [Markdown 原文](report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.md)
- **验收汇报 PPT**：[`presentation/BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx`](presentation/BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx) · [PDF 版本](presentation/BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pdf)

修改源码或文稿后，可通过以下脚本重新生成文档与无损 PDF：

```bash
.venv/bin/python report/build_report.py
.venv/bin/python presentation/build_ppt.py
```

---

## 项目成员

北京邮电大学计算机学院（国家示范性软件学院）《计算机网络实验》小组：

- **李宇星**（学号：`2026110864`）— PJSIP 核心引擎、音视频媒体桥、`BUPT Studio Cam`、内网穿透模块、本地 SIP 服务端与抓包分析
- **林艺翔**（学号：`2026110865`）— Qt 6 五页面图形界面与主题设计、QoS 监控与信令监视器、Windows/macOS 跨平台构建与打包
- **指导教师**：张海旸

---

## 许可协议

本项目客户端核心通信栈基于 [PJSIP](https://www.pjsip.org/)（GPLv2 / 商业双许可），界面基于 [Qt 6](https://www.qt.io/)（LGPLv3），视频编解码使用 OpenH264（BSD）与 libvpx（BSD）。本项目代码与文档仅供北京邮电大学课程学习与实验教学参考。
