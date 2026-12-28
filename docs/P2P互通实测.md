# Mac 和 Windows 虚拟机的 P2P 直连实测

2026 年 12 月 28 日，使用同一份 [应用源码](../client/src/ui/MainWindow.cpp)（`11d14b5`）打出的两个发行包。**Mac 和 Windows 各发起一次视频呼叫、一次纯语音呼叫，共四通，全部接通并正常挂断。双方各发送并收到一条中文消息。**

## 两台设备怎么配

1. 双方各自打开客户端，在右上角选择「P2P 直连」。Windows 需完整解压便携包，运行其中的 `BUPT-SipPhone.exe`。客户端只配置本机，无需另开注册服务器。
2. 点「切换网卡」，选双方能互通的本机 IPv4。使用虚拟机共享网络时，Mac 选共享网络网卡，Windows 选虚拟机自己的网卡。两端协议都选 UDP。
3. 一端可用 `3001` 和端口 `5062`，另一端可用 `3004` 和 `5068`。端口占用时填 `0`，点「保存并应用」。回到通话页，右侧会显示实际监听地址和另一端的配置步骤。
4. 双方点「复制」交换完整 SIP 地址。粘贴对方发来的地址后，点击「语音呼叫」或「视频呼叫」。自动分配的端口可能随重启变化，每次以当前页面为准。

[查看 Mac 配置页](p2p-interop/video/mac-setup.png) · [查看 Windows 配置页](p2p-interop/video/win-setup.png)

## 本次使用的地址

| 设备 | 视频测试 | 纯语音测试 |
|---|---|---|
| Apple Silicon Mac，Cocoa | `sip:3001@10.211.55.2:5062` | `sip:3001@10.211.55.2:51291` |
| Windows 11 ARM64 虚拟机，x64 发行程序 | `sip:3004@10.211.55.3:59452` | `sip:3004@10.211.55.3:59452` |

Windows 上原有客户端已占用 `5068`，本次保留该进程，使用独立配置和系统分配的端口。表中地址仅用于复核这次实验。视频测试开始时两端拨号框都为空。纯语音复测复用了 Windows 客户端，Mac 重新启动后换了端口，Windows 按新的地址拨出。

## 通话和消息

下表取挂断前最后一次采样，列内数值依次为 Mac 和 Windows。视频采用 H.264，双方均解码出 640 × 480 画面。四通电话均使用 Opus 音频，接收端的混音录音均检出了 Mac 的 440 Hz 和 Windows 的 660 Hz 测试音。

| 呼叫方向 | 收到的音频包 | 收到的视频包 | 解码对端帧数 | 实测文件 |
|---|---:|---:|---:|---|
| Mac → Windows 视频 | 684 / 726 | 163 / 808 | 137 / 80 | [Mac 画面](p2p-interop/video/mac-to-win-mac.png) · [Windows 画面](p2p-interop/video/mac-to-win-win.png) · [录音](p2p-interop/video/mac-to-win.wav) |
| Windows → Mac 视频 | 500 / 572 | 149 / 644 | 111 / 66 | [Mac 画面](p2p-interop/video/win-to-mac-mac.png) · [Windows 画面](p2p-interop/video/win-to-mac-win.png) · [录音](p2p-interop/video/win-to-mac.wav) |
| Windows → Mac 语音 | 522 / 595 | 0 / 0 | 0 / 0 | [录音](p2p-interop/voice/win-to-mac.wav) |
| Mac → Windows 语音 | 267 / 300 | 0 / 0 | 0 / 0 | [录音](p2p-interop/voice/mac-to-win.wav) |

四通的两端音频丢包计数均为 0。Windows 主叫的视频通话中，Windows 接收端报告丢失 22 个视频包，双方视频解码帧数仍持续增加。两端消息统计均为送达 1、收到 1、失败 0。

准备阶段曾有一次 Mac 呼叫未在 Windows 响铃，另一次采集截图时测试控制连接超时。没有确定首次未响铃的原因。重新启动独立测试配置，截图先保存到 Windows 本地，再按上表顺序完整跑通。若收不到来电，先核对双方复制的地址、网卡和端口，再确认系统允许该程序在受信任的网络上接收数据。

## 如何复核

两个客户端分别从发行 ZIP 解压启动，测试控制接口各自只监听回环地址。测试工具读取双方的实际 SIP 地址并执行拨号、接听、录音、挂断和发消息。信令和媒体通过共享网络直连。双方均未注册，未启用 ICE。通话数据来自客户端采样，使用 Studio Cam、彩条和合成音，未验证实体摄像头、麦克风、扬声器或跨公网通话。

[音视频与消息采样](p2p-interop/video/interop.json) · [语音采样](p2p-interop/voice/interop.json) · [发行程序与 ZIP 摘要](桌面发行校验.json)

两个 ZIP 均在发行目录时，从仓库根目录执行 `python3 scripts/verify_desktop.py`，离线核对发行包、回归记录、两端通话标识、媒体计数、截图和录音。该命令不启动客户端或虚拟机。
