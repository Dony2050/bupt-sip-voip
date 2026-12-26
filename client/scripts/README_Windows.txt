BUPT-SipPhone · Windows x64 便携版

请完整解压文件夹，双击 BUPT-SipPhone.exe。请勿单独移动 exe。
建议在 Windows 10 1903 及以上或 Windows 11 x64 使用，以支持中文 WAV 路径。
请使用较短的录音目录。PJSIP 限制 WAV 完整路径的 UTF-8 编码长度小于 260 字节。
程序使用本机用户目录下的 .bupt_sipphone 存放设置、联系人、消息和录音。
测试密码是公开演示值。个人密码默认不保存，勾选记住密码将以明文保存在本机。
“已注册”只表示 SIP 注册成功。设备权限、媒体收发和跨网可达性需另行确认。

单机无代理演示
在包目录打开 PowerShell，在两个终端各运行一条命令。
.\BUPT-SipPhone.exe --profile direct-a --p2p --user 3001 --local-ip 127.0.0.1 --port 5062 --studio-cam --null-audio
.\BUPT-SipPhone.exe --profile direct-b --p2p --user 3002 --local-ip 127.0.0.1 --port 5064 --colorbar --null-audio
从 A 呼叫 sip:3002@127.0.0.1:5064。空音频只提供媒体时钟，真人语音请移除 --null-audio。
双机时选择双方互通的 IPv4 地址，使用对端“复制”得到的 URI。仅在受信任网络允许防火墙访问。
使用 TCP 时两端都选 TCP。音视频仍通过 UDP 传输。语音升级视频时，接收方自行决定是否发送画面。

有代理演示
先按源码包的 server/README.md 启动配套测试床。客户端不包含 SIP 服务器或 coturn。
设置中选择本地服务，填服务器实际地址和端口，再填分机和密码，例如 3001 / bupt3001 或 3002 / bupt3002。
保存后确认已注册。先拨 12345 测试提示音和回声，再拨另一分机。单机双开需使用不同的 --profile 和本地端口。
校内服务器 10.105.240.15 是讲义示例，按课程当期安排确认地址及凭据。
STUN 探测只显示该探测套接字的映射。请在诊断页打开媒体明细，查看各路实际选定的候选对和包计数。
只在测试环境使用 --control-port。程序未启用 TLS/SRTP，请勿用于敏感通信。
