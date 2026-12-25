# BUPT-SipPhone · 基于 PJSIP 2.18 的跨平台音视频 SIP 通信系统

北京邮电大学计算机学院（国家示范性软件学院）《计算机网络实验》课程项目。本项目基于开源协议栈 **PJSIP 2.18** 与 **Qt 6** 构建跨平台（macOS ARM64 & Windows x64）实时音视频 VoIP/SIP 通信终端，并配套自建 RFC 3261 SIP 呼叫中心 / IVR 服务器与 `coturn` STUN/TURN 内网穿透测试平台，完整交付源码、Windows 便携版可执行程序、Wireshark 真实抓包数据、54 页实验报告及 20 页验收汇报 PPT。

> **提交前占位符替换提醒**：在正式提交实验报告与验收汇报前，请务必将以下文件中的成员占位符替换为真实信息（其余指标与技术内容均已通过实测验证）：
> - `report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.md`（随后运行 `build_report.py` 与 LibreOffice 重新导出 `.docx`/`.pdf`）
> - `presentation/build_ppt.py`（随后重新运行生成 `.pptx`/`.pdf`）
> - 需替换字段：`[成员1姓名]`、`[成员1学号]`、`[成员2姓名]`、`[成员2学号]`、`[班级]`（指导教师已填为 `张海旸`）。

---

## 目录与交付物总览

| 目录 / 文件 | 核心内容与状态 |
|---|---|
| [`client/`](client/) | **C++17 + Qt 6 + PJSIP 2.18 跨平台客户端**：`CMakeLists.txt`、`config/config_site.h`、`src/core/`（`SipEngine`、`SipPacketSniffer`、`VideoFrameSink`、`MediaStatsCollector`、`CallStorage`）、`src/ui/`（三栏式深/浅双主题界面、画中画视频舞台、拨号盘/DTMF、中文 IM、实时 QoS 图表、Wireshark 风格内置 SIP 监视器、NAT 探测对话框）、`resources/`、`scripts/build_windows.ps1`；本地 macOS ARM64 已零警告构建为 `client/build/BUPT-SipPhone` |
| [`release-windows/`](release-windows/) | **Windows x64 MSVC 便携交付包**（GitHub Actions Run `#51743236603` 一次通过，耗时 `16m 55s`）：`BUPT-SipPhone-win64/`（73 MB，含 `BUPT-SipPhone.exe` 4.30 MiB + 30 个 Qt6/SDL2/OpenH264/Opus/MSVC CRT DLL + `README_Windows使用说明.txt`）、`BUPT-SipPhone-win64.zip`（31.13 MiB，已验证 ZIP UTF-8 `0x800` 标志位）及 [`BUILD_VERIFICATION.txt`](release-windows/BUILD_VERIFICATION.txt)（含 SHA-256 与隔离 `PATH` 下 Windows `--self-test` 完整日志） |
| [`server/`](server/) | **RFC 3261 SIP 呼叫中心 & STUN/TURN 平台**：纯 Python 3 asyncio [`sip_server/bupt_sip_server.py`](server/sip_server/bupt_sip_server.py)（Digest MD5 401 鉴权、状态代理、`rport`/`received` 对称路由、`OPTIONS` 保活、`MESSAGE` IM、`SUBSCRIBE/NOTIFY`、内置 `12345` PCMU RTP IVR）、[`turn_server/turnserver.conf`](server/turn_server/turnserver.conf)（`coturn 4.19.2`）、一键启停脚本 [`start_testbed.sh`](server/start_testbed.sh) / [`stop_testbed.sh`](server/stop_testbed.sh)、Docker Compose 与单元测试 [`tests/test_sip_server.py`](server/tests/test_sip_server.py)（6/6 PASS） |
| [`captures/`](captures/) | **4 场景 Wireshark 真实抓包与实测数据**（总计 **1,917** 帧，`21/21` 协议断言全通过）：`01_register_digest_md5.pcapng`（20 帧）、`02_p2p_av_call.pcapng`（401 帧）、`03_proxy_av_hold_im_dtmf.pcapng`（970 帧）、`04_nat_stun_ice_turn.pcapng`（526 帧，含 172 帧 STUN/TURN）、实时双向混音 WAV 录音 `call_recording_3001_3002.wav`（16 kHz/16-bit mono，14.06 s，449,964 B）及定量汇总 [`analysis_summary.json`](captures/analysis_summary.json) |
| [`docs/`](docs/) | **高分辨率配图资源**：`diagrams/` 下 **7 张 300 DPI 工程架构与实测 QoS 图**（`01_system_architecture.png` ~ `07_pcap_rtp_qos_analysis.png`）；`screenshots/` 下 **8 张 Retina 真机运行截图**（`01_main_registered.png` ~ `08_light_theme.png`）与 **4 张 300 DPI Wireshark 三栏抓包分析图**（`wireshark_01_register.png` ~ `wireshark_04_nat_stun_ice.png`） |
| [`report/`](report/) | **完整课程实验报告（54 页 A4）**：Markdown 源码 [`实验报告_基于PJSIP的音视频SIP通信系统设计与实现.md`](report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.md)、可复现生成器 [`build_report.py`](report/build_report.py)、排版成品 `.docx`（10.9 MB）与嵌入 `PingFang SC`/`Menlo` 字体的 `.pdf`（6.0 MB） |
| [`presentation/`](presentation/) | **验收答辩汇报 PPT（20 页 16:9，严格对齐 5 步验收流程）**：生成器 [`build_ppt.py`](presentation/build_ppt.py)、成品 `BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx`（11.5 MB）与 `.pdf`（7.2 MB），图文与语法高亮代码卡片结合 |
| [`scripts/`](scripts/) | **自动化工具链**：[`generate_diagrams.py`](scripts/generate_diagrams.py)（架构图渲染）、[`run_e2e_capture.py`](scripts/run_e2e_capture.py)（双端自动化 E2E 呼叫+截图+抓包）、[`analyze_pcaps.py`](scripts/analyze_pcaps.py)（`tshark` 拆包断言+三栏分析图+QoS 统计图） |
| [`.github/workflows/`](.github/workflows/) | **Windows x64 CI/CD 流水线**：[`build-windows.yml`](.github/workflows/build-windows.yml)（`windows-latest` MSVC + Qt 6.8.3 + vcpkg + PJSIP 2.18 + `windeployqt` + 隔离 `PATH` `--self-test` 自动验证与产物上传） |

---

## 核心特性与实测指标

- **全功能音视频通信**：支持本地 SIP 呼叫中心模式（默认 `3001`/`3002`/`3003` 与 `12345` IVR）、无代理 P2P 直连模式、以及一键切换北邮校内 Freeiris2 实验平台（`10.105.240.15:5060`）。视频支持 **H.264（OpenH264 + Apple VideoToolbox）** 与 **VP8（libvpx）**，采用 PJSIP 2.18 Video Conference Bridge + 自定义无头 `QtSink Renderer` 将远端视频与本地画中画直接嵌入 Qt 窗口（彻底规避外部 SDL 弹窗冲突），并提供内置 Colorbar 彩条测试源。
- **扩展工程能力**：Hold/Resume (`re-INVITE` `a=sendonly`/`a=sendrecv`)、RFC 3428 UTF-8 中文 SIP `MESSAGE` 即时消息、RFC 2833 拨号盘 DTMF、双向混音 WAV 通话录音、500 ms 刷新实时 QoS 折线仪表盘、基于 `pjsip_module`（`mod-bupt-sniffer`）的 Wireshark 风格内置 SIP/SDP 信令监视器、深/浅双主题一键切换。
- **双层内网穿透**：信令层采用 RFC 3581 `Via rport/received` 对称路由 + Contact 自动重写 + UDP Keep-Alive；媒体层采用 PJNATH ICE（RFC 8445）联合 `coturn 4.19.2` STUN/TURN 采集 `host`/`srflx`/`prflx`/`relay` 四类候选地址，内置 RFC 5389 STUN 一键 NAT 类型探测。
- **实测抓包性能**：4 场景实测 `0.00%` 丢包，语音平均抖动 `0.22–0.59 ms`，H.264 视频码率 `60.9–191.1 kbps`，平均信令时延 `REGISTER->200: 1.73 ms`、`OPTIONS->200: 1.23 ms`、`MESSAGE->200: 0.99 ms`、`BYE->200: 3.33 ms`。

---

## 快速上手命令

### 1. 启动与测试本地 SIP + STUN/TURN 服务端

```bash
# 启动 SIP 呼叫中心 (UDP/TCP 5060) 与 coturn STUN/TURN (UDP/TCP 3478)
./server/start_testbed.sh

# 运行服务端单元测试 (6/6 PASS)
python3 server/tests/test_sip_server.py

# 停止服务端
./server/stop_testbed.sh
```

默认账号（`realm=bupt-voip`）：`3001/bupt3001`、`3002/bupt3002`、`3003/bupt3003`、`alice/bupt1234`、`bob/bupt1234`；内置测试 IVR：`sip:12345@127.0.0.1:5060`；STUN/TURN 凭证：`bupt / bupt2026`。

### 2. 运行客户端（macOS ARM64 与 Windows x64）

**macOS ARM64（本地已编译）：**

```bash
# 引擎自检（验证 PJSIP 2.18 编解码器与视频设备）
./client/build/BUPT-SipPhone --self-test --null-audio

# 启动双端演示（终端 1 与 终端 2）
./client/build/BUPT-SipPhone --profile alice --user 3001 --password bupt3001 --server 127.0.0.1 --port 5062
./client/build/BUPT-SipPhone --profile bob   --user 3002 --password bupt3002 --server 127.0.0.1 --port 5064 --colorbar --null-audio
```

**macOS 从源码重新编译：**

```bash
cmake -S client -B client/build -DCMAKE_BUILD_TYPE=Release -DPJSIP_PREFIX=client/third_party/pjsip-install
cmake --build client/build -j$(sysctl -n hw.ncpu)
```

**Windows x64（开箱即用便携版）：**

- 直接解压 `release-windows/BUPT-SipPhone-win64.zip`（或复制 `release-windows/BUPT-SipPhone-win64/` 目录），双击 `BUPT-SipPhone.exe` 即可运行，无需预先安装 Qt 或 Visual C++ 运行库。
- 命令行自检：`.\BUPT-SipPhone.exe --self-test --null-audio`
- 如需本地 Windows MSVC 重新编译，可运行 `.\client\scripts\build_windows.ps1` 或在 GitHub Actions 手动触发 `workflow_dispatch`。

### 3. 复现 E2E 抓包、截图与分析图表

```bash
# 1) 重新渲染 6 张工程架构图
.venv/bin/python scripts/generate_diagrams.py

# 2) 运行双端自动化 E2E 场景（生成 4 份 .pcapng、WAV 录音及 8 张 Retina 截图）
.venv/bin/python scripts/run_e2e_capture.py --binary client/build/BUPT-SipPhone

# 3) 运行 tshark 深度分析（生成 analysis_summary.json、4 张 Wireshark 三栏图及 QoS 统计图）
.venv/bin/python scripts/analyze_pcaps.py
```

### 4. 修改占位符后重新生成实验报告与汇报 PPT

```bash
# 重新生成实验报告 DOCX 与 PDF（带 PingFang SC 字体嵌入）
.venv/bin/python report/build_report.py
FONTCONFIG_FILE=/opt/homebrew/etc/fonts/fonts.conf /opt/homebrew/bin/soffice --headless --convert-to pdf \
  --outdir report "report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.docx"

# 重新生成 20 页汇报 PPTX 与 PDF
.venv/bin/python presentation/build_ppt.py
FONTCONFIG_FILE=/opt/homebrew/etc/fonts/fonts.conf /opt/homebrew/bin/soffice --headless --convert-to pdf \
  --outdir presentation "presentation/BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx"
```
