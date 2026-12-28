BUPT-SipPhone · Apple Silicon 便携版

使用访达或 ditto -x -k BUPT-SipPhone-macos-arm64.zip . 解压至本目录，保留框架符号链接。
打开 BUPT-SipPhone.app。无需安装 Qt、PJSIP 或 Homebrew。此包只适用于 Apple Silicon。
代码采用本地临时签名，未获 Apple 公证。校验来源，按系统策略处理首次打开提示。
若策略禁止打开，请用源码构建，不要关闭系统保护。实际运行系统为 macOS 27.0.1。
应用部署目标为 macOS 13.0，旧系统尚需实机确认。实体设备演示须授权麦克风与摄像头。
设置和记录保存在 ~/.bupt_sipphone。记住密码会在本机明文保存，仅建议使用测试凭据。

两台设备 P2P 直连
  双方分别打开客户端并选择「P2P 直连」。无需启动服务器、虚拟机联动程序或计划任务。
  主端可用 SIP 用户名 3001 和端口 5062，另一端可用 3004 和 5068。端口填 0 可自动分配。
  「切换网卡」会打开「本机 IP / 端口」。选择自己的可达 IPv4，协议两端一致，点击「保存并应用」。
  回到通话页，复制各自实际显示的 SIP 地址并交换。左侧粘贴对方地址，点击语音或视频呼叫。
  虚拟机与实体机步骤一致。共享网络下，宿主机选择对应的共享网卡，虚拟机选自己的网卡。
  跨机请勿使用 127.0.0.1。仅在受信任网络上允许应用接收信令和媒体。

单机与课堂演示（回到源码根目录，需 Python 3，ICE 另需 coturn）
  ./demo/start_dual_demo.command --virtual --no-turn
  ./demo/start_classroom_demo.command
  ./demo/stop_demo.command
带 --virtual 时两端使用测试画面和空声卡，无真人声音。从 3001 拨 3002，另一窗口接听。
本地 SIP 服务运行时，3001 选择「本地双端」会补开缺少的 3002 窗口。其他模式只配置当前终端。
课堂多场景脚本监听 0.0.0.0:5060，启用 coturn 时还会监听本机局域网 IP:3478，可在界面右上角直接切换本机双端、局域网跨设备、P2P 与校内。
要看候选对，停止后用 ./demo/start_dual_demo.command --virtual --ice 重开。
移除 --virtual 可让 3001 使用真实设备，接入耳机拨 12345 检查回声。
同机两端不要共用个人数据目录和同一监听端口。跨设备步骤见根目录 README.md。

离线核验
  shasum -a 256 BUPT-SipPhone-macos-arm64.zip
  codesign --verify --deep --strict BUPT-SipPhone.app
  BUPT-SipPhone.app/Contents/MacOS/BUPT-SipPhone --self-test --null-audio --local-ip 127.0.0.1

应用源码    11d14b543c37e6c18b0edcfd5ddcb9e52c9e1b41
ZIP SHA-256
261077ce285120a0eb7269f741f31f48e67e5c1c38862614ef43e0db8e1b9268
程序 SHA-256
99838b18bd6860358075d6a4eb4d3423e01ba7d9dc5559dfe2c217926efecbd6

mach-o.json 列出 10 个 arm64 对象的最低系统版本及哈希。使用 Qt 6.8.3、PJSIP 2.18、
Opus 1.5.2、OpenH264 2.6.0、libvpx 1.15.2。包内 Resources/Notices 有依赖说明。
本次验证文件位于 verification 目录，其中包含新包的 9 个 offscreen 通信场景、三段测试音录音、
10 轮独立 ICE 测试和 Cocoa 插件下同机非回环直连结果。使用合成音和虚拟视频源。
本目录顶层的 e2e_run_report.json、ice_repeated.json、cocoa_direct.json 及 recordings、
long-call 为课程报告所引用的 03b6aec 版历史数据。本次桌面更新保留原始证据。

本次两个发行包已在 Mac 与 Windows 11 虚拟机间完成双向语音、视频和消息测试。
配置截图、录音、丢包统计及复核方法见项目 docs/P2P互通实测.md。
