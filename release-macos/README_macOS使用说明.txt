BUPT-SipPhone · Apple Silicon 便携版

使用访达或 ditto -x -k BUPT-SipPhone-macos-arm64.zip . 解压至本目录，保留框架符号链接。
打开 BUPT-SipPhone.app。无需安装 Qt、PJSIP 或 Homebrew。此包只适用于 Apple Silicon。
代码采用本地临时签名，未获 Apple 公证。校验来源，按系统策略处理首次打开提示。
若策略禁止打开，请用源码构建，不要关闭系统保护。实际运行系统为 macOS 27.0.1。
应用部署目标为 macOS 13.0，旧系统尚需实机确认。实体设备演示须授权麦克风与摄像头。
设置和记录保存在 ~/.bupt_sipphone。记住密码会在本机明文保存，仅建议使用测试凭据。

单机与课堂演示（回到源码根目录，需 Python 3，ICE 另需 coturn）
  ./demo/start_dual_demo.command --virtual --no-turn
  ./demo/start_classroom_demo.command
  ./demo/stop_demo.command
两端使用测试画面和空声卡，无真人声音。从 3001 拨 3002，另一窗口接听。
课堂多场景脚本会同时监听 0.0.0.0:5060 与本机局域网 IP:3478，可在界面右上角直接切换本机双端、局域网跨设备、P2P 与校内。
要看候选对，停止后用 ./demo/start_dual_demo.command --virtual --ice 重开。
移除 --virtual 可让 3001 使用真实设备，接入耳机拨 12345 检查回声。
同机两端不要共用个人数据目录和同一监听端口。跨设备步骤见根目录 README.md。

离线核验
  shasum -a 256 BUPT-SipPhone-macos-arm64.zip
  codesign --verify --deep --strict BUPT-SipPhone.app
  BUPT-SipPhone.app/Contents/MacOS/BUPT-SipPhone --self-test --null-audio --local-ip 127.0.0.1

应用源码    03b6aec2ca2b3f09145ae2d17aa7ee17f190db45
ZIP SHA-256
285de1bc4165405d11fba203cd8f035ebd18ca217aff0f04efeae27558827531
程序 SHA-256
6332d6c01ebb2cc975645452e5613b28c22f34d3c14052f86fc91453296f4cee

mach-o.json 列出 10 个 arm64 对象的最低系统版本及哈希。使用 Qt 6.8.3、PJSIP 2.18、
Opus 1.5.2、OpenH264 2.6.0、libvpx 1.15.2。包内 Resources/Notices 有依赖说明。
e2e_run_report.json 记录 9 个 offscreen 回归场景，ice_repeated.json 为 10 轮独立 ICE 摘要。
cocoa_direct.json 记录 Cocoa 插件下两个进程经本机非回环地址直连。本机地址已替换为编号。
注册场景还检查控制连接未断开与一行未收全时关闭窗口，退出码为零。
long-call 下为 633.243 秒中继通话的客户端采样、呼叫中心与 coturn 记录，未在 Mac 抓包。
recordings 下是本轮测试音通话、静音对照和录音中退出的原始 WAV。
测试使用虚拟音视频源。没有由此证明不同物理设备或校园网可达。
