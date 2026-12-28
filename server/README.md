# SIP 呼叫中心与 STUN/TURN 实验环境

从仓库根目录执行以下命令。`sip_server/bupt_sip_server.py` 是 Python 3.9+ 标准库实现的单绑定注册器、状态代理和 12345 语音应答端。`coturn` 单独提供 UDP 上的 STUN 和 TURN。平台面向可信教学环境，凭据公开，默认限回环。SIP 未启用 TLS，媒体未启用 SRTP。请勿作为公网服务部署。

## 启动与停止

| 用途 | 命令 | 实际监听 |
|---|---|---|
| 只运行 SIP | `./server/start_testbed.sh --no-turn` | 127.0.0.1，UDP 和 TCP 5060 |
| 本机 SIP + coturn | `./server/start_testbed.sh` | 另启 UDP 3478 和 UDP 中继 49152–49301 |
| 局域网 | `./server/start_testbed.sh --lan-ip 192.168.1.20` | 两项服务均改为给定网卡地址。替换成本机真实 IPv4 |
| 停止本轮 | `./server/stop_testbed.sh` | 只处理对应目录记录的进程 |
| macOS 双开 | `./demo/start_dual_demo.command --virtual --ice` | 本机回环 127.0.0.1 的 5060、3478 和中继 49152–49301 |
| 课堂多场景 | `./demo/start_classroom_demo.command` | SIP 绑定 0.0.0.0:5060，TURN 绑定本机局域网 IP:3478，客户端顶栏一键切换本机/局域网/P2P |
| 结束双开 | `./demo/stop_demo.command` | 先停终端，再停服务 |

管理脚本适用于 macOS/Linux，使用 `fcntl` 文件锁。常规状态文件与日志在 `server/run/managed` 下，可用 `BUPT_RUN_DIR` 调整。双开目录默认 `~/.bupt_sipphone/demo`，可用 `BUPT_DEMO_DIR` 调整。启停需指定同一目录。启动器核对端口、进程身份、参数、带事务标识的 OPTIONS/Binding 响应和客户端注册记录。重复启动相同配置会复用实例，参数改变请先停止。只要一项启动失败，就回收此次新建的进程。

可用 `--sip-port`、`--turn-port` 自定义监听端口，用 `--no-tcp` 关闭 TCP。`--sip-host` 只改 SIP 监听地址，`--advertised-ip` 只改 SIP 对外通告地址。局域网联调请优先用 `--lan-ip`，服务端和客户端都须允许实际的 SIP 与 UDP 媒体流量。

### 前台运行与 Windows

```bash
python3 server/sip_server/bupt_sip_server.py --host 127.0.0.1 --port 5060
```

Windows 使用 `python` 或运行 `demo/win_start_server.bat`，按 Ctrl+C 结束。前台命令只启 SIP。可用 `--accounts-file server/sip_server/accounts.example.json` 叠加测试账号，JSON 同名项覆盖默认项，未给出的默认项仍存在。可用 `--help` 查看 IVR、日志和保活参数。

| 服务 | 实验取值 |
|---|---|
| SIP 域与账号 | `bupt-voip`。双端 3001/bupt3001、3002/bupt3002；手机端 3003/bupt3003；电脑端 3004/bupt3004；校内预留 3005/bupt3005；其他 3006/bupt3006。另有 alice、bob（bupt1234） |
| 回声分机 | 12345。先播放提示音，后返回协商的 G.711 音频 |
| TURN 长期凭据 | 域 `bupt-voip.local`，用户名 bupt，口令 bupt2026。普通 STUN Binding 探测无须此口令 |

## 实现边界与复核

- **REGISTER**　先返回 401，客户端根据挑战重发。服务端校验 Digest 用户、To 用户、请求 URI 和顺序。每个账号只维护一个当前 Contact，无 Contact 时查询，单条过期时间为 0 时只移除匹配绑定，`Contact: *` 需配合 `Expires: 0`。不同设备请用不同分机。这里的 Digest MD5 是课程兼容配置。
- **SIP 代理**　处理 UDP/TCP、Via 和 Record-Route、转发 INVITE / ACK / CANCEL / BYE、重邀请、UPDATE 和 MESSAGE。对话、事务、保活与 IVR 各有独立状态和定时器。SIP TCP 以头部和 Content-Length 分帧。UDP 注册记录包括观察到的来源地址，Via received 和 rport 用于响应路由。该服务器不解码普通分机之间的媒体。
- **语音测试端**　12345 依据 offer 的顺序保留每个媒体行，选择有交集的 G.711 格式，以端口 0 拒绝不支持的视频行。不能接受任何音频时回 488。保留会话标识，按重协商更新版本、方向与音频状态。提示音与回声是实际 RTP，端口由系统分配。它不提供视频回声、消息或按键菜单。
- **明确未实现**　不提供 Presence 订阅、多人会议、分叉呼叫和生产级身份服务。应用只维持一通活动电话。OPTIONS 仅检查信令路径。要证明媒体路径，联合查看 ICE 选定地址、SDP 端口、ChannelData 和实际双向解码。

## 测试

```bash
python3 server/tests/test_sip_server.py -v
python3 server/tests/test_testbed.py -v
```

前一组在临时端口运行 19 项注册、代理、事务、通告地址与 IVR 用例，后一组检查重复启动、PID 归属和端口冲突回滚。端到端界面测试见 [项目说明](../README.md)。[抓包索引](../docs/抓包索引.md) 中 01、03、06–08 适合逐帧核对。

### Linux Compose

使用独立的 Linux 运行环境并确认 5060 与 3478 空闲。此配置使用主机网络，服务只绑定回环，不假设 Docker Desktop 的主机网络与 Linux 相同。容器配置中 coturn 的中继端口为 49152–49300。运行测试还需已编译的 Linux 客户端。

```bash
docker compose -p buptci -f server/docker-compose.yml config --quiet
docker compose -p buptci -f server/docker-compose.yml up --build -d
python3 scripts/check_compose.py --project buptci --binary client/build/BUPT-SipPhone
docker compose -p buptci -f server/docker-compose.yml down --timeout 5
```

测试依次检查容器状态和协议响应，执行 TCP 代理与回声，以及强制中继通话。测试失败时也要执行最后一行。CI 使用退出处理保证清理。
