# BUPT-SipPhone

BUPT-SipPhone 是一款基于 Qt 6 和 PJSIP 2.18 的桌面 SIP 软电话，支持语音、视频和即时消息。项目配有 Python 呼叫中心，可以在一台电脑上模拟两个分机，也可以让多台设备通过局域网或 P2P 互拨。

**下载桌面版**　[Windows x64 单文件](https://github.com/Dony2050/bupt-sip-voip/releases/latest/download/BUPT-SipPhone.exe) · [macOS Apple Silicon](https://github.com/Dony2050/bupt-sip-voip/releases/latest/download/BUPT-SipPhone-macos-arm64.zip) · [全部发行文件](https://github.com/Dony2050/bupt-sip-voip/releases/latest)

[图文操作指南（PDF）](output/pdf/现场验收操作手册.pdf) · [实验报告](report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.pdf) · [答辩课件](presentation/BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx) · [抓包索引](docs/抓包索引.md)

![本地双端模式下的拨号界面和两端配置](docs/acceptance/local.png)

## 快速开始

从 [Releases](https://github.com/Dony2050/bupt-sip-voip/releases/latest) 下载对应平台的文件，首次启动只有一个窗口。

| 平台 | 启动文件 |
| --- | --- |
| macOS（Apple Silicon） | 用访达解压 `BUPT-SipPhone-macos-arm64.zip`，双击里面的 `BUPT-SipPhone.app` |
| Windows x64 | 双击 `BUPT-SipPhone.exe`。首次启动会自动解压组件，之后复用 |

Windows 另有[便携目录版](https://github.com/Dony2050/bupt-sip-voip/releases/latest/download/BUPT-SipPhone-win64.zip)，需完整解压并保留 EXE 旁的 DLL、插件和 `helpers`。Git 仓库和 GitHub 自动生成的 Source code 压缩包只提供源码与材料，开发者可[从源码构建](#构建)。

### 在一台电脑上打通第一通电话

1. 在右上角选择 **本地双端**，程序会启动本机呼叫服务并打开 **3002** 窗口。
2. 等两个窗口都显示 **已注册**。在 **3001** 窗口点 **分机 3002**，再点 **视频呼叫**。
3. 在 **3002** 窗口接听。副窗口默认使用虚拟音视频设备，避免与主窗口争用摄像头和麦克风。

关闭副窗口后，重新选择 **本地双端** 即可补开。切换到其他模式或退出主窗口时，程序会关闭自己启动的副窗口和服务。

## 连接模式

用右上角下拉框切换模式。右侧 **通话配置** 显示本机参数、对端设置和拨号方法。四种模式默认使用 UDP，本机端口填 `0` 表示自动分配。

| 模式 | 默认配置 | 如何呼叫 |
| --- | --- | --- |
| 本地双端 | 服务地址 `127.0.0.1:5060`，分机 `3001` 和 `3002` 自动注册。端口占用时自动换用可用端口 | 拨对方分机号，或拨 `12345` 试音 |
| 局域网 | 在一台电脑上[启动呼叫中心](server/README.md#启动与停止)。两端选择 **局域网跨设备**，开服务的电脑点 **主机 3001**，另一台点 **加入 3004** | 两端使用主机的局域网 IP、端口 `5060` 和 UDP。各点一次 **保存并应用**，等「已注册」后互拨分机号 |
| P2P 直连 | 无需服务器和密码。两端各选可互通的网卡，可用 `3001 / 5062` 和 `3004 / 5068`（用户名 / 端口） | 两端各点 **复制**，交换完整 SIP 地址，粘贴对方地址后呼叫 |
| 北邮校内 | 预设服务器 `10.105.240.15:5060`，`3005` 为占位符 | 按当期课程通知填写各自账号和密码，注册后拨对方校内分机 |

**另一台电脑注册 3004**　点 **加入 3004** 会填好演示账号和密码。只改「服务器 / 端口」里的地址，填运行 SIP 服务的电脑 IP。「本机 IP」留空，本机端口用 `0`。若显示「等待服务器」，核对主机地址、端口和服务是否已启动。改好直接保存。[看第 4 页图示](docs/现场验收操作手册.html#lan)

跨设备通话时，双方分别打开客户端。P2P 支持实体机和虚拟机，任一端都可以先拨。若 Windows 没有响铃，请按[跨设备实测与排查步骤](docs/P2P互通实测.md#如果-windows-没有响铃)核对网卡、监听端口和程序入站权限。

## 主要功能

- **通话控制**支持静音、保持、录音、DTMF 按键，以及语音通话中开启或暂停视频。
- **联系人与消息**支持查看通话历史、回拨和发送 SIP 文本消息。
- **网络诊断**显示 SIP 信令、SDP 协商结果和音视频收发统计，可观察 ICE 选路与 TURN 中继。

### 现场抓包

1. 先选通话模式，打开 **诊断 → 网络抓包 → 开始抓包**。客户端会按本机 SIP 地址和实际端口自动选卡。
2. 回 **通话** 拨号、接听、挂断。点顶部 **抓包中** 返回，再点 **停止抓包**。需要看注册时，在开始抓包后点 **重新注册**。P2P 无需注册。
3. 点任一箭头，同屏查看简短中文解释和脱敏报文。点 **定位 SDP** 查看音视频参数，点 **导出 pcapng** 保存文件。

![实测 SIP 呼叫时序与报文原文](docs/acceptance/capture.png)

macOS 抓取原始帧需要网卡读取权限，可安装 Wireshark 附带的 ChmodBPF。Windows 需要 Npcap。没有权限或驱动时，页面标明 **信令副本**，此时导出的 pcapng 只含脱敏应用层消息。原始抓包可能含认证和消息内容，请仅用于获准的实验，勿公开上传。

## 构建

在仓库根目录执行以下命令。客户端使用 C++17，开发环境运行本地呼叫服务需要 Python 3.9 或更高版本。

### macOS

准备 Xcode Command Line Tools、Git 和 Homebrew。构建脚本会安装缺少的依赖，编译 PJSIP 和客户端并运行自检。

```bash
./scripts/setup_macos.sh
ctest --test-dir client/build --output-on-failure
./client/build/BUPT-SipPhone
```

Apple Silicon 发行包可用 [build_macos_portable.sh](scripts/build_macos_portable.sh) 生成。该包使用本地临时签名，未经过 Apple 公证。

### Windows x64

打开 Visual Studio 2022 的 x64 开发者 PowerShell，准备 Git、CMake 3.24+、Ninja、Qt 6.8.3 MSVC、vcpkg 和 Python 3.12 x64。按实际安装目录调整路径。

```powershell
C:\vcpkg\vcpkg.exe install sdl2:x64-windows openh264:x64-windows libvpx:x64-windows opus:x64-windows
.\client\scripts\build_windows.ps1 -QtPrefix C:\Qt\6.8.3\msvc2022_64 -VcpkgPrefix C:\vcpkg\installed\x64-windows -Generator Ninja
.\client\dist\BUPT-SipPhone-win64\BUPT-SipPhone.exe
```

## 测试与复现

```bash
python3 server/tests/test_sip_server.py
python3 scripts/test_packet_analysis.py
python3 scripts/test_delivery.py
python3 scripts/verify_delivery.py --current
```

Windows 可将 `python3` 换成 `python`。以上检查可从源码运行。若本地备有两端完整发行包，可再运行 `python3 scripts/verify_desktop.py` 核对程序、录音和跨设备测试记录。

| 目录 | 内容 |
| --- | --- |
| [client/](client/) | Qt 客户端、PJSIP 集成和 C++ 测试 |
| [server/](server/) | SIP 注册、代理、语音回声和 STUN/TURN 实验环境 |
| [demo/](demo/) · [scripts/](scripts/) | 演示脚本、构建、打包和自动化测试 |
| [captures/](captures/) · [docs/](docs/) | 抓包样本、[系统架构](docs/diagrams/01_system_architecture.png)、[验收记录](docs/验收与验证.md)和[复现说明](docs/交付与复现.md) |
| [report/](report/) · [presentation/](presentation/) | 实验报告、答辩课件、源稿及 PDF |

## 项目成员

北京邮电大学《计算机网络实验》课程项目，指导教师为张海旸。

两人共同联调通话功能，核对界面显示、信令记录和实际音视频收发情况是否一致。

| 工作环节 | 李宇星（2026110864） | 林艺翔（2026110865） |
| --- | --- | --- |
| 功能开发 | 呼叫服务与音视频传输 | 终端交互与通话控制 |
| 系统联调 | 信令交互与网络连通性分析 | 通话状态与媒体质量分析 |
| 测试与交付 | 服务端测试与协议验证 | 端到端测试与跨平台部署 |

## 使用范围与第三方组件

项目用于受控教学网络。演示账号和口令公开，默认未启用 TLS 或 SRTP。勾选记住密码后，客户端会在本机明文保存密码，请使用测试账号。

第三方组件和素材的来源见[依赖声明](client/notices/THIRD_PARTY.txt)及发行包内的 `Notices` 目录。
