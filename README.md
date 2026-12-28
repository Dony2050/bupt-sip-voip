# BUPT-SipPhone

北京邮电大学计算机学院《计算机网络实验》双人项目。客户端用 C++17 和 Qt Widgets 实现通话、拨号与联系人、即时消息、网络诊断和账号设置。PJSIP 2.18 处理信令、媒体和 ICE。配套 Python 呼叫中心支持注册、分机互拨、文字消息与 12345 语音回声。

**现场操作指南**　[打开看图操作](docs/现场验收操作手册.html) · [6 页打印版 PDF](output/pdf/现场验收操作手册.pdf) · [直接看局域网](docs/现场验收操作手册.html#lan) · [直接看 P2P](docs/现场验收操作手册.html#p2p)

网页版每项三步，点按钮特写可看整页位置。只下载一个文件时选 PDF。

**配套材料**　[交付与复现](docs/交付与复现.md) · [五环节验收与验证记录](docs/验收与验证.md) · [14 份抓包索引](docs/抓包索引.md) · [离线抓包复核页](docs/抓包复核.html) · [离线填写现场记录](docs/现场记录表.html) · [实施前审查](docs/全景审查报告.md)

**课程文稿** [报告 PDF](report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.pdf) · [Word](report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.docx) · [Markdown](report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.md) · [答辩 PPTX](presentation/BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx) · [投影 PDF](presentation/BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pdf)

![Windows 便携版实际通话，远端使用测试源](docs/screenshots/01_page_call_video.png)

## 从交付包启动

桌面程序的源码版本和校验值见各自发行说明。课程报告和原始抓包保留应用提交 `03b6aec` 的实验结果。Git 工作树不跟踪二进制发行包，课程交付 ZIP 包含程序。仅有源码时按下文编译。全程使用自己的设备与授权实验网，建议佩戴耳机。

| 环境 | 启动方法 | 已验证的范围 |
|---|---|---|
| Windows x64 | 双击 `release-windows/BUPT-SipPhone.exe`，可单独复制 | [构建与哈希](release-windows/BUILD_VERIFICATION.txt) · [windows 平台插件 7 场景](release-windows/verification/e2e_run_report.json) |
| macOS Apple Silicon | 双击 `release-macos/BUPT-SipPhone.app`。若手上只有 ZIP，用访达解压 | [使用说明](release-macos/README_macOS使用说明.txt) · [9 场景](release-macos/verification/e2e_run_report.json) · [10 轮 ICE](release-macos/verification/ice_repeated.json) · [同机 Cocoa 直连](release-macos/verification/cocoa_direct.json) |
| Ubuntu 24.04 | [隔离测试工作流](.github/workflows/verify-voip.yml) 从源码构建真实 Qt 客户端 | [9 个回环场景](captures/e2e_run_report.json) · [3 个独立网络拓扑](captures/network/network_report.json) · [TShark 分析](captures/analysis_summary.json) |

macOS 的 app 为本地临时签名，未做公证。部署目标为 13.0，本次在 27.0.1 实测。Windows CI 使用 Windows Server 2025。自动化使用空声卡、合成测试音和虚拟摄像头。现场请单独检查实体设备、两台电脑之间的连通性以及课程当期校内服务器。

两端客户端对应 `45ca6f7`。[Mac 自动双开](release-macos/verification/local_dual_cocoa.json) · [Windows 单文件实测](release-windows/verification/local_dual_vm.json) · [本版跨设备互拨](docs/p2p-interop/desktop.json)。[Mac 与 Windows 虚拟机实测](docs/P2P互通实测.md)包含双向语音、视频、消息和配置截图。保留两个 ZIP 后，执行 `python3 scripts/verify_desktop.py` 即可核对[桌面发行校验清单](docs/桌面发行校验.json)、平台回归和互通记录。

课程报告、课件、抓包及引用的旧版测试数据保持原样，[持续通话记录](docs/持续通话复验.md)也来自原课程实验。完整课程包的 `verify_delivery.py` 校验只适用于对应批次。

### 答辩前自检

完整解压课程包，在装有 Python 3.9+ 的电脑上双击 Windows 的 `demo/preflight.bat`，或在 Mac 解压 app 后执行 `./demo/preflight.command`。先检查程序指纹，再在独立的回环端口和临时配置中自动完成七项双端实验。等待窗口自行关闭。结束时可看到直连与代理的实际解码采样、静音前后的两个频率分量及本轮结果路径。运行过程中不占用真实采集设备。详见 [重跑软件实验](docs/交付与复现.md#重跑软件实验)。

### 一台电脑互拨

1. 双击 Mac 的 `BUPT-SipPhone.app` 或 Windows 单文件版 `BUPT-SipPhone.exe`，先打开一个主窗口。
2. 在右上角选 **本地双端**。程序自动启动本机服务并打开 3002。等两个窗口都显示「已注册」。
3. 在 3001 点 **分机 3002 → 语音呼叫**，在 3002 点 **语音接听**。[看图操作](docs/现场验收操作手册.html#call)

本地互拨无需另外安装 Python 或运行脚本。服务只监听本机，默认端口 5060 被占用时自动换端口。重选会唤回或补开 3002。退出主窗口或切到其他模式时，本次启动的副窗口和服务一起关闭。右侧标签只预览配置。

3002 使用 Studio Cam 和空声卡，避免争用硬件。用 3001 戴耳机拨 12345 可测试回声。

Windows 单文件版优先使用同目录中校验一致的便携包。单独复制 EXE 时，首次打开请稍候，组件会自动解压到当前用户的 `%LOCALAPPDATA%\BUPT-SipPhone\Packages` 下，同版后续复用。便携包子目录里的同名 EXE 需要保留旁边的文件。

#### 课堂服务与 ICE 实验

先退出本地双端，释放 5060。以下脚本需 Python 3.9+。

- 局域网主机启动 `demo/start_classroom_demo.command` 或 `demo/win_start_classroom.bat`，让服务监听 `0.0.0.0:5060`。其他设备连接同一网络后按[局域网接入](docs/现场验收操作手册.html#lan)设置。切换到局域网或 P2P 只配置当前客户端。
- Mac 演示 ICE 需另装 coturn，运行 `./demo/start_dual_demo.command --virtual --ice`。演示结束用 `./demo/stop_demo.command` 停止脚本启动的进程。只用测试音视频源时可用 `--virtual --no-turn` 跑回环实验。

**通话中**　先试语音，再发起视频或升级视频。接收方可只收画面，主动发送后对方才会看到本地视频。切换静音、保持与恢复，发送 `58#` 并查看收端按键，互发一条中文消息。经双方同意再录音。打开网络诊断，从媒体明细选中本通电话，查找 INVITE、SDP、ACK 和 BYE。记录来源是应用回调，导出文件为脱敏文本。完整接口数据见 `captures/`。

### 现场演示时怎么填

右侧「通话配置」按顺序列出本机、另一端和拨号方法。标签旁显示「预览 · 未切换」时，当前通话配置保持不变。底部「默认配置」用于核对初始值。切换后优先看步骤 1 的实际地址和协议，尤其是使用自动端口时。

| 模式 | 默认服务器与本机端口 | 两端怎么配 | 怎么拨 |
|---|---|---|---|
| 本地双端 | `127.0.0.1:5060`，本机端口 `0` | 主窗口 `3001 / bupt3001`，副窗口 `3002 / bupt3002` | 两端注册后拨另一个分机号 |
| 局域网 | 服务器所在电脑的局域网 IP，服务器端口 `5060`，本机端口 `0` | 主机 `3001`、手机端 `3003`、电脑端 `3004`、其他设备 `3006`。每台选不同账号，密码为 `bupt` 加分机号 | 在同一台服务器注册后拨对方分机号 |
| P2P 直连 | 无服务器。两端各选自己的网卡 | 账号 `3001` 监听 `5062`，`3004` 监听 `5068`，无需密码 | 交换完整 SIP 地址，粘贴对方地址拨号 |
| 北邮校内 | 预设 `10.105.240.15:5060`，本机端口 `0` | `3005` 仅为占位。两端各填自己的校内分机和密码，以课程通知为准 | 注册后拨对方校内分机号，可拨 `12345` 试音 |

四种模式默认均为 UDP。本机端口填 `0` 表示自动分配。局域网模式下，所有设备填同一台服务器的 IP 和端口，本机 IP 可以留空。P2P 模式下，双方只填写各自的 IP 和监听端口，端口可不同。电脑端指运行桌面客户端的另一台电脑，实体机和虚拟机操作相同。

### 无代理直连

**两台设备**可以是两台实体电脑，也可以是宿主机和虚拟机。两端分别打开客户端，在右上角选择「P2P 直连」。无需 SIP 服务器、密码、部署脚本或计划任务。切换模式不会启动或关闭对方的程序。可参考 [Mac 配置截图](docs/p2p-interop/video/mac-setup.png)和 [Windows 配置截图](docs/p2p-interop/video/win-setup.png)。

1. 主端可用 SIP 用户名 `3001`、本机端口 `5062`，另一端可用 `3004`、`5068`。在设置里填入，双方选相同的传输协议，默认 UDP。端口填 `0` 可由系统分配。
2. 点击「切换网卡」，在「本机 IP / 端口」选择各自能与对方互通的 IPv4 地址，再点「保存并应用」。实体机通常选同一局域网的网卡。虚拟机使用共享网络时，宿主机选共享网络对应的网卡，虚拟机选自己的虚拟网卡。跨机不能使用 `127.0.0.1`。
3. 返回通话页。左侧「复制」获取本机实际监听的 SIP 地址，右侧「复制给对方」同时附带另一台设备的设置说明。交换地址后，将对方的完整地址粘贴到拨号框，发起语音或视频呼叫。对方可用同样的方法回拨。

**任一端都可以先拨。** 演示虚拟机打开 `C:\BUPT-SipPhone\BUPT-SipPhone.exe`，自动使用旁边校验一致的便携目录。Windows 入站权限取决于实际运行的客户端路径，单文件版换版本后请重新核对。[来电排查与实测记录](docs/P2P互通实测.md#如果-windows-没有响铃)

同机测试时分配不同的 profile 和监听端口。以下命令用于两个独立终端，Windows 在程序目录将可执行路径换成 `.\BUPT-SipPhone.exe`。空声卡只提供媒体时钟。要测试有声输入可移除 `--null-audio`，或在 `--null-audio` 后加 `--audio-file` 并指定 PCM16 单声道 WAV。测试音和录音的完整路径在本构建中须小于 260 个 UTF-8 字节，重复启动录音和已存在的目标文件会被拒绝。

```bash
client/build/BUPT-SipPhone --profile direct-a --p2p --user 3001 --local-ip 127.0.0.1 --port 5062 --studio-cam --null-audio
client/build/BUPT-SipPhone --profile direct-b --p2p --user 3002 --local-ip 127.0.0.1 --port 5064 --colorbar --null-audio
```

A 输入 `sip:3002@127.0.0.1:5064`，B 可回拨 `sip:3001@127.0.0.1:5062`。选择 TCP 时两端一起改，媒体仍走 UDP。

### 跨机、校内平台与 NAT

1. **局域网代理**　选一台服务器，在可信网卡上执行 `./server/start_testbed.sh --lan-ip 192.168.1.20`（或直接运行 `./demo/start_classroom_demo.command`）。这里的 IP 须换成服务器地址。无 coturn 可加 `--no-turn`。统一按分机角色接入（端口 5060，口令 `bupt<分机号>`）：本机双端 `3001`/`3002`、手机端 `3003`、电脑端 `3004`、校内预留 `3005`、其他设备 `3006`。结束后 `./server/stop_testbed.sh` 或 `./demo/stop_demo.command`。更多参数见 [测试床](server/README.md)。
2. **校内呼叫中心**　讲义示例为 `10.105.240.15:5060` 和 `sip:12345@10.105.240.15`。先确认课程当期网段、分机、口令、传输和测试号码。选择校内预设，填本人获配账号。注册成功、拨号应答和双向声音分别验证。本轮没有使用校内凭据。
3. **NAT**　两端都填可达的 STUN/TURN 地址。先点「探测映射」，再开启 ICE 并通话，查看音频、视频各自选中的地址对。仅用中继需启用 TURN 并勾选「仅用中继（实验）」。无可用中继时会失败。STUN 显示探测端口的映射，不能推断所有 RTP 端口或 NAT 类型。仅有分配记录不能证明 RTP 经 TURN。
4. **网络排查**　先检查设备授权、VLAN/AP 客户端隔离和防火墙。允许本程序在可信网段接收所选 SIP 端口与 SDP 协商出的 UDP 媒体端口。客户端媒体端口起点 16000，随机范围 8000，留意相邻 RTCP 端口。检查本机地址、对方 SDP、两个方向的包数以及解码帧是否增长。注册和 SIP 响应成功并不保证媒体畅通。

## 构建

### macOS

开发版需要 Xcode Command Line Tools、Homebrew 和 Git。脚本检查并安装缺少的 qtbase、cmake、pkgconf、openh264、libvpx、opus 和 coturn，拉取固定版 pjproject，构建后自检。

```bash
./scripts/setup_macos.sh
ctest --test-dir client/build --output-on-failure
client/build/BUPT-SipPhone --self-test --null-audio --local-ip 127.0.0.1
```

独立发行版在 Apple Silicon 上运行 `./scripts/build_macos_portable.sh`。需 Git、CMake、pkg-config、make、支持 venv 和 pip 的 Python 3 及开发者工具。打包时用 PyInstaller 6.16.0 封装本地服务。默认使用新的临时目录，下载 Qt 6.8.3 并构建静态媒体依赖。已有该版 Qt 可设置 `BUPT_QT_ROOT`，重用依赖目录可设置不含空格的绝对路径 `BUPT_MAC_BUILD_DIR`。包可在含中文、空格的路径运行。脚本检查每个 Mach-O 的架构、系统版本、引用、签名和解压后的自检。

### Windows x64

使用 Visual Studio 2022 的 x64 开发者 PowerShell、CMake 3.24+、Ninja、Git、Qt 6.8.3 MSVC 64 位、vcpkg 和支持 venv、pip 的 Python 3.12 x64。按本机位置调整路径。脚本运行 CTest 后在 `client/dist/BUPT-SipPhone-win64` 部署并自检。要用 bat 演示，请将此目录放在 `release-windows` 下。

```powershell
C:\vcpkg\vcpkg.exe install sdl2:x64-windows openh264:x64-windows libvpx:x64-windows opus:x64-windows
.\client\scripts\build_windows.ps1 -QtPrefix C:\Qt\6.8.3\msvc2022_64 -VcpkgPrefix C:\vcpkg\installed\x64-windows -Generator Ninja
```

[Windows 工作流](.github/workflows/build-windows.yml) 使用 Ninja 和 MSVC。在精简 PATH 下加载便携目录的 Qt、平台插件和编解码器，驱动真实双端通信。PJSIP 2.18 固定到 `bd4a7189`。三平台均通过 [CMake 文件](client/config/pj_ice_update.cmake) 在构建目录对每轮 ICE 协商后的自动更新去重。复用自行编译的 PJSIP 时须核对该改动及 `config_site.h`。

## 复验与扩展

先在完整课程包根目录执行 `python3 scripts/verify_delivery.py --binaries --recheck`。没有 TShark 时去掉 `--recheck`，仅有源代码时去掉 `--binaries`。具体依赖、只读检查和各平台重跑方法见 [交付与复现](docs/交付与复现.md)。

```bash
python3 server/tests/test_sip_server.py -v
python3 server/tests/test_testbed.py -v
python3 scripts/test_packet_analysis.py -v
python3 scripts/test_evidence_integrity.py -v
python3 scripts/test_delivery.py -v
python3 scripts/run_e2e_capture.py --binary client/build/BUPT-SipPhone --no-capture --output-dir /tmp/bupt-new-run
python3 scripts/build_evidence.py --recheck
```

- 启动器测试用于 macOS/Linux，完整双端回归需要 coturn 且输出目录必须不存在。Windows 可以按工作流用 `--scenarios register,direct,proxy,ivr,lifecycle,tcp,upgrade --qt-platform windows --isolated-path`。`--no-capture` 仅产出运行结果，绝不创建 pcapng。
- `--recheck` 使用 TShark 复算全部原始文件，与已存结果逐项比较，成功才刷新媒体时间轴、离线复核页和索引。只读复算可执行 `python3 scripts/analyze_pcaps.py --output /tmp/bupt-analysis.json`。打开本地 HTML 即可离线筛选 Call-ID、关联 CSeq、定位 SSRC 和下载原始文件，保留 `docs/` 与 `captures/` 的相对位置。
- 在 [09 的视频](docs/抓包复核.html#09/media/3002/video) 查看暂停前后两帧，再在 [14 的音频](docs/抓包复核.html#14/media/3002/audio) 查看中断。每格 100 ms，按包头核对序号、时间戳、负载类型和标记位，再复制过滤条件到 Wireshark。
- 新取证仅在独立授权实验环境下进行。Linux 工作流将客户端、服务器、coturn 与 dumpcap 放入隔离网络，另测虚拟以太网、双 SNAT 和单向中断。Windows 与 Mac 的界面截图来自各自的便携包，两者均不冒充 Linux 抓包。
- Studio Cam 内置 640×480、24 帧/秒的循环测试片，实际网络帧率受协商与负载影响。自定义短片需 FFmpeg、NumPy 和 Pillow。用 `python3 scripts/make_studio_video.py --input movie.mp4 --seconds 5 --output custom.mjpg` 转码，令环境变量 `BUPT_STUDIO_VIDEO` 指向生成的绝对路径，再用 `--studio-cam` 启动。非法文件回退内置源。
- 用户数据默认在 `~/.bupt_sipphone`，同机用不同 `--profile`，演示脚本用独立目录。客户端一次接通一路，录音和历史保存在本机。记住密码时会以明文保存在本机。不要在命令行和演示截图中放真实口令。默认未启用 TLS/SRTP，控制口只供隔离自动化。原始实验包包含演示鉴权字段、消息和媒体，请勿将真实会话随作业分发。

## 实现与分工

[系统架构](docs/diagrams/01_system_architecture.png) · [信令分发](docs/diagrams/02_pjsip_message_dispatch.png) · [媒体链路](docs/diagrams/03_av_media_pipeline.png) · [依赖来源与声明](client/notices/THIRD_PARTY.txt)

| 成员 | 负责内容 | 交接依据 |
|---|---|---|
| 李宇星 2026110864 | SIP 引擎、媒体桥、Studio Cam、NAT、服务端、协议分析 | 配置与回调契约、实测 SDP / RTP / ICE、服务端测试 |
| 林艺翔 2026110865 | Qt 界面与主题、QoS 与信令监视器、双平台构建和打包 | 交互状态、端到端用例、可执行程序和界面证据 |

指导教师为张海旸。项目用于课程学习。参阅 [PJSIP 源码](https://github.com/pjsip/pjproject/tree/2.18)、[Qt 6](https://doc.qt.io/qt-6/) 和包内 Notices。课程讲义与课堂照片保留在原仓库，源码导出不包含课件、历史转发样本和个人配置。
