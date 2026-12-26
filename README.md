# BUPT-SipPhone · 基于 PJSIP 2.18 的跨平台音视频 SIP 通信系统

北京邮电大学计算机学院（国家示范性软件学院）《计算机网络实验》课程项目。项目基于 **PJSIP 2.18** 与 **Qt 6** 实现跨平台（macOS ARM64 / Windows x64）音视频 SIP 通信终端，并配套 Python 3 RFC 3261 SIP 呼叫中心 / IVR 服务器与 `coturn 4.19.2` STUN/TURN 测试环境，包含完整源码、Windows x64 与 macOS ARM64 便携运行包、Wireshark 抓包数据、35 页标准黑白课程实验报告及 21 页验收汇报 PPT。

> **提交前占位符替换提醒**：正式提交前，请将以下文件中的成员占位符替换为实际信息：
> - `report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.md`（修改后运行下方命令重新生成 `.docx` 与无损 `.pdf`）
> - `presentation/build_ppt.py`（修改后运行下方命令重新生成 `.pptx` 与无损 `.pdf`）
> - 待替换字段：`[成员1姓名]`、`[成员1学号]`、`[成员2姓名]`、`[成员2学号]`、`[班级]`（指导教师已填写为 `张海旸`）。

---

## 目录结构与交付内容

| 目录 / 文件 | 说明 |
|---|---|
| [`client/`](client/) | **C++17 + Qt 6 + PJSIP 2.18 客户端源码**：`CMakeLists.txt`、`config/config_site.h`、`src/core/`（`SipEngine`、`SipPacketSniffer`、`VideoFrameSink`、24fps 流光动画 `StudioTestCam`、`MediaStatsCollector`、`CallStorage`）、`src/ui/`（左侧导航栏 5 页面分区布局：通话 / 拨号与联系人 / 即时消息 / 网络诊断与信令 / 账号与 NAT 设置，默认浅色主题并支持深色切换）、`resources/`、`scripts/build_windows.ps1`；macOS 本地已编译为 `client/build/BUPT-SipPhone` |
| [`release-windows/`](release-windows/) | **Windows x64 MSVC 便携包**（GitHub Actions Run `#51811342241`，提交 `a42af1d`，耗时 `4m 51s`）：`BUPT-SipPhone-win64/`（77 MB，含 `BUPT-SipPhone.exe` 7.83 MiB + 30 个 Qt6/SDL2/OpenH264/Opus/MSVC CRT DLL + `README_Windows使用说明.txt`）、`BUPT-SipPhone-win64.zip`（34.34 MiB，已验证 ZIP UTF-8 `0x800` 标志位）及 [`BUILD_VERIFICATION.txt`](release-windows/BUILD_VERIFICATION.txt)（含 SHA-256 与隔离 `PATH` 下的 Windows `--self-test` 日志） |
| [`release-macos/`](release-macos/) | **macOS ARM64 独立便携 `.app` 包**：`BUPT-SipPhone.app`（116 MB，已内置 Qt 6、SDL2/SDL3、OpenH264、libvpx、Opus、OpenSSL 3 与 FFmpeg 依赖；73 个 Mach-O 文件经 `otool -L` / `LC_RPATH` 检查均无 `/opt/homebrew` 或 `/usr/local` 外部引用，完成 Ad-Hoc 签名并通过隔离 `PATH` 自检）、`BUPT-SipPhone-macos-arm64.zip`（48.91 MiB，`ditto` 保留符号链接与签名）及 [`README_macOS使用说明.txt`](release-macos/README_macOS使用说明.txt) |
| [`server/`](server/) | **RFC 3261 SIP 服务端与 STUN/TURN 环境**：纯标准库 asyncio [`sip_server/bupt_sip_server.py`](server/sip_server/bupt_sip_server.py)（Digest MD5 401 鉴权、状态代理、`Via rport/received` 对称路由、`OPTIONS` 保活、`MESSAGE` IM、`SUBSCRIBE/NOTIFY`、内置 `12345` PCMU RTP IVR）、[`turn_server/turnserver.conf`](server/turn_server/turnserver.conf)（`coturn 4.19.2`）、启停脚本 [`start_testbed.sh`](server/start_testbed.sh) / [`stop_testbed.sh`](server/stop_testbed.sh)、Docker 配置及单元测试 [`tests/test_sip_server.py`](server/tests/test_sip_server.py)（6/6 通过） |
| [`captures/`](captures/) | **4 组 Wireshark 抓包与实测记录**（共 **3,417** 帧）：`01_register_digest_md5.pcapng`（20 帧）、`02_p2p_av_call.pcapng`（1,225 帧）、`03_proxy_av_hold_im_dtmf.pcapng`（1,936 帧）、`04_nat_stun_ice_turn.pcapng`（236 帧，含 172 帧 STUN/TURN）、双向混音 WAV 录音 `call_recording_3001_3002.wav`（16 kHz / 16-bit mono，13.54 s，433,324 B）与统计结果 [`analysis_summary.json`](captures/analysis_summary.json) |
| [`docs/`](docs/) | **高分辨率配图**：`diagrams/` 下 **6 张 450 DPI 学术风格架构与协议图**（`3240×1890`，`01_system_architecture.png` ~ `06_dev_gitflow_cicd.png`）与 **1 张 450 DPI 黑白打印友好 QoS 统计图**（`3420×2070`，`07_pcap_rtp_qos_analysis.png`）；`screenshots/` 下 **6 张 5 页面 Retina 界面截图**（`2160×1360 @ 300 DPI`，`01_page_call_video.png` ~ `06_page_p2p_dark_mode.png`）与 **4 张 450 DPI 浅色两栏 Wireshark 抓包图**（`3420×2070`，`wireshark_01_register.png` ~ `wireshark_04_nat_stun_ice.png`） |
| [`report/`](report/) | **标准黑白格式课程实验报告（35 页 A4）**：Markdown 原文 [`实验报告_基于PJSIP的音视频SIP通信系统设计与实现.md`](report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.md)、构建脚本 [`build_report.py`](report/build_report.py)（宋体小四首行缩进、黑体标题、标准三线表、纯黑墨白底排版）、Word 文档 `.docx`（7.89 MiB）与无损 `.pdf`（8.14 MiB，17 张原分辨率插图无损嵌入） |
| [`presentation/`](presentation/) | **验收答辩汇报 PPT（21 页 16:9，按 5 步验收流程编排）**：构建脚本 [`build_ppt.py`](presentation/build_ppt.py)、成品 `BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx`（7.90 MB，原生矢量语法高亮代码块、4 页独立 8.4" 宽幅抓包与 QoS 图）与无损 `.pdf` |
| [`scripts/`](scripts/) | **一键搭建与自动化脚本**：[`setup_macos.sh`](scripts/setup_macos.sh)（macOS Apple Silicon / Intel 队友一键安装依赖、编译 PJSIP 2.18 与客户端并自检）、[`generate_diagrams.py`](scripts/generate_diagrams.py)（450 DPI 学术图渲染）、[`run_e2e_capture.py`](scripts/run_e2e_capture.py)（双端自动化呼叫、截图与抓包）、[`analyze_pcaps.py`](scripts/analyze_pcaps.py)（`tshark` 解析、两栏抓包图与 QoS 图绘制） |
| [`.github/workflows/`](.github/workflows/) | **Windows x64 自动构建配置**：[`build-windows.yml`](.github/workflows/build-windows.yml)（`windows-latest` MSVC + Qt 6.8.3 + vcpkg + PJSIP 2.18 + `windeployqt` + 隔离 `PATH` 自检与产物归档） |

---

## 主要功能与实测数据

- **音视频通话与多模式接入**：支持本地 SIP 呼叫中心（默认账号 `3001`/`3002`/`3003` 及内置 `12345` IVR）、无代理 P2P 直连，以及一键切换北邮校内 Freeiris2 平台（`10.105.240.15:5060`）。视频采用 **H.264（OpenH264 / Apple VideoToolbox）** 与 **VP8（libvpx）**，通过 PJSIP 2.18 Video Conference Bridge 与自定义无头 `QtSink Renderer` 将远端画面和本地画中画直接绘制在 Qt 窗口内；同时内置 24fps 流光动画虚拟测试源 **`BUPT Studio Cam`**（640×480 I420），方便无摄像头环境下的端到端视频编码测试。
- **扩展通信与诊断功能**：支持通话保持/恢复（`re-INVITE` `a=sendonly`/`a=sendrecv`）、RFC 3428 UTF-8 中文 SIP `MESSAGE` 即时消息、RFC 2833 拨号盘 DTMF、双向混音 WAV 录音、500 ms 刷新实时 QoS 折线图，以及基于 `pjsip_module`（`mod-bupt-sniffer`）的内置 SIP/SDP 信令监视器。
- **信令层 + 媒体层内网穿透**：信令层启用 RFC 3581 `Via rport/received`、Contact 重写与 UDP Keep-Alive；媒体层基于 PJNATH ICE（RFC 8445）配合 `coturn` 采集 `host`/`srflx`/`relay` 候选并在连通性检查后补充 `prflx` 候选，客户端设置页内置 RFC 5389 STUN NAT 类型探测。
- **4 场景抓包实测结果**：总计捕获 `3,417` 帧（SIP/SDP `136`、语音 RTP `483`、视频 H.264 RTP `2,486`、DTMF/RTCP `140`、STUN/TURN `172`），RTP 丢包率 `0.00%`，P2P 场景视频码率 `1,068.94 kbps`（平均抖动 `1.784 ms`），代理综合场景语音码率 `24.17 kbps`（平均抖动 `0.775 ms`）、视频码率 `827.64 kbps`（平均抖动 `0.609 ms`）；合并平均信令时延：`REGISTER->200` `2.75 ms`、`OPTIONS->200` `4.80 ms`、`MESSAGE->200` `2.91 ms`、`BYE->200` `10.37 ms`。

---

## 队友快速上手与复现命令

### 1. 启停与测试本地 SIP + STUN/TURN 服务端

```bash
# 启动 SIP 服务器 (UDP/TCP 5060) 与 coturn (UDP/TCP 3478)
./server/start_testbed.sh

# 运行服务端单元测试 (6/6 通过)
python3 server/tests/test_sip_server.py

# 停止服务端
./server/stop_testbed.sh
```

默认 SIP 账号（`realm=bupt-voip`）：`3001/bupt3001`、`3002/bupt3002`、`3003/bupt3003`、`alice/bupt1234`、`bob/bupt1234`；测试 IVR：`sip:12345@127.0.0.1:5060`；STUN/TURN 账号：`bupt / bupt2026`。

### 2. 运行客户端（macOS 与 Windows 队友交付方式）

**macOS Apple Silicon 便携版（免安装 Homebrew）：**

```bash
# 解压 release-macos/BUPT-SipPhone-macos-arm64.zip 后，如遇 Gatekeeper 拦截可执行：
xattr -cr BUPT-SipPhone.app
open BUPT-SipPhone.app

# 命令行自检：
./BUPT-SipPhone.app/Contents/MacOS/BUPT-SipPhone --self-test --null-audio
```

**macOS 从源码一键构建（兼容 Apple Silicon 与 Intel Mac）：**

```bash
./scripts/setup_macos.sh
```

**macOS 本地双端演示示例：**

```bash
./client/build/BUPT-SipPhone --profile alice --user 3001 --password bupt3001 --server 127.0.0.1 --port 5062 --studio-cam
./client/build/BUPT-SipPhone --profile bob   --user 3002 --password bupt3002 --server 127.0.0.1 --port 5064 --studio-cam --null-audio
```

**Windows x64 便携版：**

- 解压 `release-windows/BUPT-SipPhone-win64.zip`（或直接使用 `release-windows/BUPT-SipPhone-win64/`），双击 `BUPT-SipPhone.exe` 运行；所有 Qt6、SDL2、OpenH264、Opus 与 MSVC 运行库 DLL 均已打包在同一目录下。
- 命令行自检：`.\BUPT-SipPhone.exe --self-test --null-audio`
- 本地 Windows 重新构建可运行 `.\client\scripts\build_windows.ps1`，或在 GitHub Actions 手动触发 `build-windows.yml`。

### 3. 复现架构图、E2E 抓包与分析图表

```bash
# 1) 重新生成 6 张 450 DPI 学术架构图
.venv/bin/python scripts/generate_diagrams.py

# 2) 运行双端 E2E 场景（生成 4 份 .pcapng、WAV 录音及 6 张 5 页面界面截图）
.venv/bin/python scripts/run_e2e_capture.py --binary client/build/BUPT-SipPhone

# 3) 运行 tshark 解析（生成 analysis_summary.json、4 张 450 DPI 两栏抓包图及 QoS 统计图）
.venv/bin/python scripts/analyze_pcaps.py
```

### 4. 修改占位符后重新导出报告与 PPT（无损原图 PDF）

```bash
# 重新生成 35 页标准黑白实验报告 DOCX 与无损 PDF
.venv/bin/python report/build_report.py
FONTCONFIG_FILE=/opt/homebrew/etc/fonts/fonts.conf /opt/homebrew/bin/soffice --headless \
  --convert-to 'pdf:writer_pdf_Export:{"UseLosslessCompression":{"type":"boolean","value":"true"},"ReduceImageResolution":{"type":"boolean","value":"false"}}' \
  --outdir report "report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.docx"

# 重新生成 21 页汇报 PPTX 与无损 PDF
.venv/bin/python presentation/build_ppt.py
FONTCONFIG_FILE=/opt/homebrew/etc/fonts/fonts.conf /opt/homebrew/bin/soffice --headless \
  --convert-to 'pdf:impress_pdf_Export:{"UseLosslessCompression":{"type":"boolean","value":"true"},"ReduceImageResolution":{"type":"boolean","value":"false"}}' \
  --outdir presentation "presentation/BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx"
```
