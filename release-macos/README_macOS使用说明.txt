============================================================
BUPT-SipPhone · 北邮音视频 SIP 通信系统 (macOS ARM64 便携版)
============================================================

适用平台：Apple Silicon Mac (M1 / M2 / M3 / M4, macOS arm64)
依赖说明：本应用包 (BUPT-SipPhone.app) 已完整内置 Qt 6、OpenH264、
         libvpx、SDL2/SDL3、Opus、OpenSSL 3 及 FFmpeg 运行库，无需安装
         Homebrew 或任何第三方依赖即可直接运行。

1. 首次启动（macOS Gatekeeper 未公证应用放行）
   本应用使用本地 Ad-Hoc 签名，若从压缩包解压后双击提示“无法打开”
   或“已损坏”，请在终端中执行以下一条命令移除隔离属性后即可正常打开：

     xattr -cr BUPT-SipPhone.app
     open BUPT-SipPhone.app

2. 权限授权
   首次通话时 macOS 将请求摄像头、麦克风及本地网络访问权限，请选择“允许”。
   若当前设备无摄像头或需快速演示，可在“设置 -> 账号与媒体”中选用内置
   BUPT Studio Cam 虚拟测试视频源。

3. 命令行启动与双端演示示例
   # 引擎自检（验证 PJSIP 2.18 编解码器与视频设备）
   ./BUPT-SipPhone.app/Contents/MacOS/BUPT-SipPhone --self-test --null-audio

   # 本地 SIP 呼叫中心模式（需先在仓库根目录运行 ./server/start_testbed.sh）
   ./BUPT-SipPhone.app/Contents/MacOS/BUPT-SipPhone \
     --profile alice --user 3001 --password bupt3001 --server 127.0.0.1 --port 5062

   # 无代理 P2P 直连模式
   ./BUPT-SipPhone.app/Contents/MacOS/BUPT-SipPhone --p2p --port 5062

   # 北邮校内 Freeiris2 平台模式
   打开应用后在顶部快捷预设或“设置”页一键切换至 10.105.240.15:5060。
