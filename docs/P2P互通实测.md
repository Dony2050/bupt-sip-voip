# Mac 和 Windows 虚拟机的 P2P 直连实测

**任一端都可以先拨。** 本次用 `529ffc6` 在两端启动「P2P 直连」，均未打开本地服务或 3002。Mac 先拨 Windows，收到 SIP 180，Windows 显示来电，接听后语音双向收发。挂断后 Windows 回拨视频，双方均解码出画面。[查看本版两通实测](p2p-interop/desktop.json) · [两端抓包核对](抓包实测.json) · [Windows 报文界面](acceptance/capture-windows.png)

**历史防火墙对照使用 5f54b9f。** 2026 年 12 月 28 日，在同一台 Windows 11 虚拟机上，用同一版发行程序复现了两次入站拦截。改用已有入站许可的固定目录后，Mac 主叫 **14 次全部接通**，包括 Windows 客户端 4 次独立启动后的第一通。语音和视频各 7 次。

## 两台设备怎么配

1. 双方各自打开客户端，在右上角选择「P2P 直连」。Windows 双击 `release-windows/BUPT-SipPhone.exe`。客户端只配置本机，无需另开注册服务器。
2. 点「切换网卡」，选双方能互通的本机 IPv4。使用虚拟机共享网络时，Mac 选共享网络网卡，Windows 选虚拟机自己的网卡。两端协议都选 UDP。
3. 一端可用 `3001` 和端口 `5062`，另一端可用 `3004` 和 `5068`。端口占用时填 `0`，点「保存并应用」。回到通话页，右侧「通话配置」会显示实际监听地址、另一台设备的参数和拨号方法。底部列出默认值。
4. 双方点左侧「复制」交换完整 SIP 地址，或点右侧「复制给对方」附带配置说明。粘贴对方发来的地址后，点击「语音呼叫」或「视频呼叫」。自动分配的端口可能随重启变化，每次以当前页面为准。

[查看 Mac 配置页](p2p-interop/video/mac-setup.png) · [查看 Windows 配置页](p2p-interop/video/win-setup.png)

**这台演示虚拟机**已更新到 `529ffc6`。按 Win + R，粘贴下方路径并回车。启动器会直接使用旁边完整匹配的便携目录，保持实际客户端路径不变。若将单文件版单独复制到其他电脑，启动器会在当前用户的本地应用数据目录展开组件，换版后需核对实际客户端的入站权限。

```text
C:\BUPT-SipPhone\BUPT-SipPhone.exe
```

## 如果 Windows 没有响铃

1. **先看地址。** 两端选 UDP，确认 Windows 通话页显示的分机、IP 和实际监听端口与 Mac 的拨号地址一致。重启或切换网卡后重新复制完整地址。
2. **再查入站权限。** 如果 Windows 的「诊断」里没有收到 INVITE，在任务管理器中右键客户端，选「打开文件所在的位置」。用 `Win + R` 打开 `wf.msc`，在「入站规则」里核对这一份 EXE 的完整路径、当前网络配置和协议。即使文件名相同，其他目录的许可也可能不匹配。
3. **只授权可信的演示环境。** 首次出现系统提示时，确认程序路径和网络。若已有针对该路径的阻止规则，请由有权限的管理员核对并处理冲突，把许可限制到演示所需的程序、网络和对端地址。Windows [显式阻止规则优先于冲突的允许规则](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/rules)。不要关闭防火墙或给所有程序开放端口。若已经能接听却没有声音或画面，再检查协商的 UDP 媒体端口和设备权限。
4. **验证首拨。** 两端重新启动客户端，Windows 保持待机，由 Mac 直接拨号。Mac 应显示「对方振铃中」，Windows 应出现来电条和接听按钮。接通后确认双方的音频包计数增长，视频通话还需确认双方有画面。仅回拨成功无法验证首次呼入。

## 如何定位这次问题

[最初的失败记录](p2p-interop/voice/first-attempt.json)中，Mac 自动分配到 `59542`，Windows 监听 `5068`，25 秒内未收到来电。该次未采集 Windows 丢弃事件，因此不能逐包追认。随后用相同的发行程序、网卡和目标地址做了下列对照。两端的程序摘要与[桌面发行校验清单](桌面发行校验.json)一致。

| Windows 程序位置 | Mac → Windows 的 UDP 端口 | Windows 实测 | Mac 实测 |
|---|---|---|---|
| 临时解压目录 | `59542 → 5068` | 5 次发送均被拦，SIP 计数保持 0 | 未收到响应 |
| 临时解压目录 | `5062 → 5068` | 5 次发送均被拦，SIP 计数保持 0 | 未收到响应 |
| 已获准的固定目录 | `59542 → 5068` | 对应丢弃事件为 0，显示语音来电 | 收到 180，接通语音 |
| 已获准的固定目录 | `5062 → 5068` | 对应丢弃事件为 0，显示视频来电 | 收到 180，接通视频 |

两次失败各观察约 8 秒。Windows 安全日志的 [5152 和 5157 事件](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/filter-origin-documentation)同时匹配客户端进程、UDP、源和目的 IP 及端口。`FilterOrigin` 指向同一条适用于公用网络的 `UDP Query User` 入站阻止规则，程序路径正是临时副本。每组 5 条丢包事件和 5 条连接阻止事件对应同一组 5 次发送。数据包在进入客户端前就被系统丢弃，应用没有机会[响应 180](../client/src/core/SipEngine.cpp)或[显示来电](../client/src/ui/MainWindow.cpp)。

固定目录原本已有本程序的入站许可。本次备份旧版后更新了该目录中的完整便携包，未新增放行规则、改变网络类型或调整呼叫顺序。仅在表中四次对照时短暂启用丢包和连接失败审计。测试后恢复原审计设置，清理临时目录及本轮专属的临时规则。三种网络配置的防火墙均保持开启。

## Mac 主叫复测

下表包括上面两次成功的对照。每通重新启动 Mac 客户端，每组独立启动 Windows 客户端并使用新测试配置。四组首通拨号前，Windows 的 SIP 计数均为 0。全程没有从 Windows 拨出电话。

| 组别 | Windows 监听端口 | Mac 实际端口，按拨号顺序 | 接通次数 |
|---|---|---|---|
| 1 | `5068` | 59542、5062、62024、57157 | 4 / 4 |
| 2 | `5068` | 56697、53423、52683、52868 | 4 / 4 |
| 3 | 自动分配的 `56948` | 5062、50886、60550、59542 | 4 / 4 |
| 4 | `5068` | 5062、57227 | 2 / 2 |

14 次均在接听前观察到 Mac 收到 SIP `180 Ringing` 和 Windows 出现待接来电。拨号到测试工具读到 180 的用时为 134–505 毫秒，包含控制和轮询开销。接听后每通的两端 Call-ID 相同，14 个通话标识互不重复。双方 Opus 收发计数持续增长，7 次视频中双方均解码出 640 × 480 画面。每通挂断后双方恢复空闲。

[语音来电](p2p-interop/mac-first/voice-ring-win.png) · [视频来电](p2p-interop/mac-first/video-ring-win.png) · [视频接通](p2p-interop/mac-first/video-connected-win.png) · [语音录音](p2p-interop/mac-first/voice.wav) · [视频通话录音](p2p-interop/mac-first/video.wav) · [脱敏事件与逐通采样](p2p-interop/mac-first/interop.json)

## 早期双向互拨和消息测试

此前两端用同一版发行包拨打 5 次，接通 4 次。上文的原始失败属于这一批。视频与语音均完成 Windows 首拨、Mac 回拨，双方各发送并收到一条中文消息。

| 设备 | 视频测试 | 纯语音测试 |
|---|---|---|
| Apple Silicon Mac，Cocoa | `sip:3001@10.211.55.2:5062` | `sip:3001@10.211.55.2:58199` |
| Windows 11 ARM64 虚拟机，x64 发行程序 | `sip:3004@10.211.55.3:5068` | `sip:3004@10.211.55.3:5068` |

视频测试使用默认分机和端口，启动时两端拨号框都为空。纯语音测试将 Mac 本机端口改为 `0`，由系统重新分配，Windows 依照新的实际地址先拨，Mac 随后回拨。表中的 IP 仅用于复核本次测试，现场请按各自网卡选择。

下表取挂断前最后一次采样，列内数值依次为 Mac 和 Windows。视频采用 H.264，双方均解码出 640 × 480 画面。四通电话均使用 Opus 音频，接收端的混音录音均检出了 Mac 的 440 Hz 和 Windows 的 660 Hz 测试音。

| 呼叫方向 | 收到的音频包 | 收到的视频包 | 解码对端帧数 | 实测文件 |
|---|---:|---:|---:|---|
| Windows → Mac 视频 | 398 / 506 | 115 / 478 | 48 / 59 | [Mac 画面](p2p-interop/video/win-to-mac-mac.png) · [Windows 画面](p2p-interop/video/win-to-mac-win.png) · [录音](p2p-interop/video/win-to-mac.wav) |
| Mac → Windows 视频 | 431 / 438 | 146 / 480 | 122 / 103 | [Mac 画面](p2p-interop/video/mac-to-win-mac.png) · [Windows 画面](p2p-interop/video/mac-to-win-win.png) · [录音](p2p-interop/video/mac-to-win.wav) |
| Windows → Mac 语音 | 308 / 291 | 0 / 0 | 0 / 0 | [录音](p2p-interop/voice/win-to-mac.wav) |
| Mac → Windows 语音 | 321 / 341 | 0 / 0 | 0 / 0 | [录音](p2p-interop/voice/mac-to-win.wav) |

四通电话在上述采样时，两端音视频丢包计数均为 0。两端消息统计均为送达 1、收到 1、失败 0。

## 如何复核

两个客户端分别从发行 ZIP 解压启动，测试控制接口各自只监听回环地址。测试工具读取双方的实际 SIP 地址并执行拨号、接听、录音、挂断和发消息。信令和媒体通过共享网络直连。双方均未注册，未启用 ICE。通话数据来自客户端采样，使用 Studio Cam、彩条和合成音，未验证实体摄像头、麦克风、扬声器或跨公网通话。

[音视频与消息采样](p2p-interop/video/interop.json) · [语音采样](p2p-interop/voice/interop.json) · [发行程序与 ZIP 摘要](桌面发行校验.json)

单文件 EXE 和两个 ZIP 均在发行目录时，从仓库根目录执行 `python3 scripts/verify_desktop.py`，离线核对发行包、回归记录、拦截与同址复测记录、14 次主叫的来电状态、两端通话标识、媒体计数、截图和录音。该命令不启动客户端或虚拟机。
