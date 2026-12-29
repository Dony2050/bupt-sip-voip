BUPT-SipPhone · Apple Silicon 便携版

使用访达或 ditto -x -k BUPT-SipPhone-macos-arm64.zip . 解压至本目录，保留框架符号链接。
打开 BUPT-SipPhone.app。无需安装 Qt、PJSIP 或 Homebrew。此包只适用于 Apple Silicon。
代码采用本地临时签名，未获 Apple 公证。校验来源，按系统策略处理首次打开提示。
若策略禁止打开，请用源码构建，不要关闭系统保护。实际运行系统为 macOS 27.0.1。
应用部署目标为 macOS 13.0，旧系统尚需实机确认。实体设备演示须授权麦克风与摄像头。
设置和记录保存在 ~/.bupt_sipphone。记住密码会在本机明文保存，仅建议使用测试凭据。

在一台 Mac 上互拨
  1. 双击 BUPT-SipPhone.app。启动时只有主窗口。
  2. 右上角选「本地双端」，自动打开 3002。等两个窗口都显示「已注册」。
  3. 3001 点「分机 3002」和「语音呼叫」，3002 点「语音接听」。
  本机服务内置，默认使用 127.0.0.1:5060。端口忙时自动更换，无需安装 Python 或启动脚本。
  重选可唤回或补开 3002。切换到其他模式或退出主窗口时，自动关闭本次启动的副窗口和服务。
  3002 用虚拟音视频设备。3001 戴耳机拨 12345 可试音。

通话配置
  右侧标签用于预览，点击右上角下拉框或右下角切换按钮才会切换模式。
  按步骤 1、2、3 核对本机参数、设置另一端和拨号。底部列出该模式的默认配置。
  演示分机 3003 用于手机端，3004 用于电脑端，虚拟机与实体电脑操作相同。
  「复制给对方」提供接入说明。预览或直连地址不可跨机使用时按钮不可用。

两台设备 P2P 直连
  双方分别打开客户端并选择「P2P 直连」。无需启动服务器、虚拟机联动程序或计划任务。
  主端可用 SIP 用户名 3001 和端口 5062，另一端可用 3004 和 5068。端口填 0 可自动分配。
  「切换网卡」会打开「本机 IP / 端口」。选择自己的可达 IPv4，协议两端一致，点击「保存并应用」。
  回到通话页，复制各自实际显示的 SIP 地址并交换。左侧粘贴对方地址，点击语音或视频呼叫。
  虚拟机与实体机步骤一致。共享网络下，宿主机选择对应的共享网卡，虚拟机选自己的网卡。
  跨机请勿使用 127.0.0.1。仅在受信任网络上允许应用接收信令和媒体。

课堂服务和 ICE 实验
  先退出本地双端。在源码目录运行 demo/start_classroom_demo.command 启动局域网服务。
  ICE 实验需 coturn，使用 ./demo/start_dual_demo.command --virtual --ice。
  脚本需要 Python。使用 ./demo/stop_demo.command 停止脚本启动的进程。

现场抓包
  安装 Wireshark 附带的 ChmodBPF，确认本机有抓包权限。
  进入「诊断」→「网络抓包」→「开始抓包」。拨号、接听、挂断后，点顶部「抓包中」返回。
  停止抓包，选一行看简短说明与脱敏原文，点「导出 pcapng」保存原始帧。
  若显示「信令副本」，导出文件只有脱敏的应用层消息。原始抓包请勿公开分享。

离线核验
  shasum -a 256 BUPT-SipPhone-macos-arm64.zip
  codesign --verify --deep --strict BUPT-SipPhone.app
  BUPT-SipPhone.app/Contents/MacOS/BUPT-SipPhone --self-test --null-audio --local-ip 127.0.0.1

应用源码    a99e25c814c9d32f4250b880403425c4f563a63a
ZIP SHA-256
b673a6e78ff41cbb351f94ec1ca6e1af5c6edb5e41914efcf417998ce909fd05
程序 SHA-256
a8dbb45a7f93bbeb378a76938e38ad0babdccbe3029147f8d96e42d3e8fc2b35
内置本地服务 SHA-256
d96fa7371c8b0cd1296d5015749efa3a24fb654274d03e5a0aa77b713721c486

mach-o.json 列出 11 个 arm64 对象的最低系统版本及摘要。依赖许可见 Resources/Notices。
verification 包含系统启动测试、本地双端、9 个通信场景、3 段录音、10 轮独立 ICE 和原生窗口网卡直连。
测试采用合成音或空声卡和虚拟视频源。本目录顶层的 JSON、recordings 和 long-call 为 03b6aec 版原始数据。
新版另测 Mac 先拨 Windows 语音、Windows 回拨视频。旧版 14 次入站对照详见 docs/P2P互通实测.md。
