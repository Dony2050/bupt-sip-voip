#!/usr/bin/env python3
"""Build the lab's offline evidence viewer. All frame references come from the verified index."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from urllib.parse import quote

import media_timeline
from analyze_pcaps import NETWORK, SCENARIOS, digest, find_tshark, load_json, summarize, verify_wav

ROOT = Path(__file__).resolve().parents[1]
GUIDE = [
    ("注册、注销与重新注册", "对照同一 Call-ID 下的 401、携带鉴权头的下一次 REGISTER 和 200。Expires 为 0 时客户端正在移除绑定。"),
    ("无代理音视频直连", "先看音视频通话，再看第二通纯语音。按 Call-ID 区分两次呼叫，核对第一通的 Opus 和 VP8 载荷。"),
    ("代理呼叫、按键与保持", "观察代理两跳的不同 Via branch。保持与恢复沿用对话标签，媒体页可查看三个独立的电话事件。"),
    ("ICE 选择直达路径", "客户端获得了 TURN 分配，实际选中的地址对仍可直达。在路径页对比候选、提名和 RTP 端点。"),
    ("强制使用 TURN", "先看 ChannelBind，再看客户端选中的两对 relay 地址。接口上的 ChannelData 与中继间 RTP 可能承载相同内容。"),
    ("语音回声与视频拒绝", "在 200 应答中找出端口为 0 的视频行。媒体页对比提示音结束后的 G.711 输入与回声。"),
    ("撤销、拒接与忙线", "分别定位 487、603、486 和对应 ACK。CANCEL 的 200 只确认撤销请求，不代表原呼叫接通。"),
    ("TCP 信令与语音", "SIP 消息按字节流重组。检查代理与 IVR 的 Contact、ACK 和 BYE，语音仍使用 UDP 上的 RTP。"),
    ("从语音升级到视频", "先看 recvonly，再到媒体页选 3002 的视频。沿时间轴查停发前后的序号，同 14 的单向中断比较。"),
    ("虚拟局域网直连", "两个独立网络命名空间通过 veth 互连。对照两端地址、语音和视频的 SSRC，确认未经过注册服务器。"),
    ("双 NAT 的内侧接口", "观察 3001 私网侧的注册请求，按分支、Call-ID 和 CSeq 与 12 对照。中继传输封装在 ChannelData 内。"),
    ("双 NAT 的外侧接口", "观察两台网关转换后的源地址、401 回程及重发时的 Contact。按路径页核对 TURN 和两个媒体方向。"),
    ("单向中断的发送侧", "在 3002 所在接口观察发包。与 14 对照相同 SSRC 和完整 RTP 数据报，判断哪些包确实未到另一侧。"),
    ("单向中断的接收侧", "在 3001 所在接口观察收包。对比音视频缺口、反向流和恢复后的解码结果。两处观测不能直接相加。"),
]


def load_verified(folder: Path, recheck=False):
    data = json.loads((folder / "analysis_summary.json").read_text(encoding="utf-8"))
    expected = [*SCENARIOS.values(), *(name for group in NETWORK.values() for name in group)]
    if list(data["captures"]) != expected or len(GUIDE) != len(expected):
        raise ValueError("Complete ordered 14-file lab index required")
    manifests = [
        (load_json(folder / "e2e_run_report.json"), {k: (v,) for k, v in SCENARIOS.items()}, ""),
        (load_json(folder / "network/network_report.json"), NETWORK, "network/"),
    ]
    for log, groups, prefix in manifests:
        if log["capture"] != "dumpcap" or any(log[k] != data[k] for k in ("runId", "commit", "binarySha256", "system")):
            raise ValueError("Different experiment or missing interface capture")
        for key, names in groups.items():
            result = log["scenarios"][key]
            events = [e for e in result["events"] if e["event"] == "capture"]
            if result["passed"] is not True or len(events) != len(names):
                raise ValueError(f"Unverified scenario: {key}")
            by_file = {e["filename"]: e for e in events}
            for name in names:
                f = name + ".pcapng"
                event = by_file.get(f)
                item = data["captures"][name]
                if (not event or item["filename"] != prefix + f or item["scenario"] != key
                        or item["sha256"] != event.get("sha256", result.get("captureSha256"))
                        or set(item["interfaces"]) != {event["interface"]} or item["captureFilter"] != event["filter"]):
                    raise ValueError(f"Capture record mismatch: {name}")
    audio = [e for r in manifests[0][0]["scenarios"].values() for e in r["events"]]
    if verify_wav(folder, audio) != data["recordings"]:
        raise ValueError("Incorrect WAV evidence")
    for item in [*data["captures"].values(), *data["recordings"].values()]:
        path = (folder / item["filename"]).resolve()
        if folder.resolve() not in path.parents:
            raise ValueError("Evidence path escapes the capture directory")
        digest(path, item["sha256"])
    if recheck:
        rebuilt = json.loads(json.dumps(summarize(folder, find_tshark())))
        for key in set(data) | set(rebuilt):
            if key != "tshark" and data.get(key) != rebuilt.get(key):
                raise ValueError(f"Re-analysis differs from the stored {key} field")
    return data


def index(data, base):
    lines = [
        "# 音视频抓包复核索引",
        "",
        "在本地浏览器打开 [离线复核页](抓包复核.html)，选择场景、对话和报文。旁边的原始文件可在 Wireshark 中打开。"
        "帧号从每个文件的第一帧开始。表中 SIP 是重组后的消息数，RTP 只统计有 SDP 依据的裸包，RTCP 按数据报计。"
        "网络命名空间内的多个接口可能看到同一数据报，不能把整表相加当成端到端包数。",
        "",
        f"采集运行 [{data['runId']}](https://github.com/Dony2050/bupt-sip-voip/actions/runs/{data['runId']}) 使用提交 "
        f"\x60{data['commit']}\x60。采集系统为 {data['system']}，分析版本为 {data['tshark'].rstrip('.')}。",
        "",
        "| 现场问题与文件 | 接口 | 帧数 | SIP | RTP | RTCP | ChannelData |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for n, ((title, _), c) in enumerate(zip(GUIDE, data["captures"].values()), 1):
        lines.append(f"| [{n:02d} {title}]({base}/{c['filename']}) | {','.join(c['interfaces'])} | {c['frames']} | "
                     f"{len(c['sip'])} | {c['rtpPackets']} | {c['rtcpDatagrams']} | {c['channelData']} |")
    lines += ["", "## 用 Wireshark 独立复核", "",
              "先打开对应的 pcapng 文件。可直接用 \x60frame.number == 1\x60 一类过滤器定位接口帧。"
              "直连端点的 SIP 使用临时端口，未自动识别时在“分析 → 解码为”中将对应 UDP 端口指定为 SIP。"
              "在“电话 → RTP → RTP 流”查看双向 SSRC、序号与抖动。TCP 上一条消息可能跨帧或与另一条同帧，"
              "以下编号取重组完成帧。不要把媒体载荷、SIP 方法数和以太帧数混为一谈。", ""]
    for n, ((title, intro), c) in enumerate(zip(GUIDE, data["captures"].values()), 1):
        lines += [f"### [{n:02d}　{title}](抓包复核.html#{n:02d})", "", intro, ""]
        if c.get("registration"):
            reg = c["registration"][0]
            lines.append(f"- 第一组注册依次见 #{reg['initial']}、#{reg['challenge']}、#{reg['retry']}、#{reg['ok']}。")
        if c.get("dialogs"):
            d = c["dialogs"][0]
            lines.append(f"- 首个成功应答所在跳的 INVITE、200、ACK、BYE、200 分别在 "
                         f"#{d['invite']}、#{d['ok']}、#{d['ack']}、#{d['bye']}、#{d['byeOk']}。")
        if n == 7:
            lines.append("- 呼叫未接通的最终应答见 " + "、".join(
                f"{status} #{next(m['frame'] for m in c['sip'] if m['method']=='INVITE' and m['status']==status)}"
                for status in (487, 603, 486)) + "。")
        if c["echo"]["matched"]:
            e = c["echo"]
            lines.append(f"- 发现 {e['matched']} 组回声载荷对应，首组为 #{e['inbound']} 与 #{e['returned']}。周期音不能用于精确测时。")
        for stream in c["streams"]:
            fp = stream["firstPacket"]
            mapping = "，".join(f"PT {pt} {codec}" for pt, codec in stream["codecs"].items())
            lines.append(f"- #{fp['frame']} 起为 {stream['src']} 发往 {stream['dst']} 的 {mapping} 流。"
                         f"SSRC 为 0x{stream['ssrc']:08X}，首序号 {fp['seq']}，首时间戳 {fp['timestamp']}。"
                         f"共 {stream['packets']} 包，区间内缺 {stream['internalGaps']} 个序号。")
            for event in stream["events"]:
                lines.append(f"  - 按键 \x60{event['digit']}\x60 跨 #{event['first']} 至 #{event['last']}，"
                             f"时间戳 {event['timestamp']}，结束标志 E=1 的包有 {event['endPackets']} 个。")
        if c.get("firstChannel"):
            lines.append(f"- 第一条 ChannelData 见 #{c['firstChannel']}。")
        lines += [f"- 文件 SHA-256 为 \x60{c['sha256']}\x60。", ""]
    return "\n".join(lines)


def render(data, timeline, base="../captures"):
    """Return the exact offline documents without changing the source analysis."""
    series = json.dumps(timeline, separators=(",", ":"), ensure_ascii=False) + "\n"
    payload = json.dumps(dict(data, guide=GUIDE, base=base, timeline=timeline), separators=(",", ":"), ensure_ascii=False)
    payload = payload.replace("<", r"\u003c")
    template = Path(__file__).with_name("evidence_viewer.html").read_text(encoding="utf-8")
    if template.count("__VERIFIED_LAB_DATA__") != 1:
        raise ValueError("Missing data insertion point")
    return {"抓包索引.md": index(data, base), media_timeline.FILE: series,
            "抓包复核.html": template.replace("__VERIFIED_LAB_DATA__", payload)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, default=ROOT / "captures")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "docs")
    parser.add_argument("--recheck", action="store_true", help="Re-run TShark, then compare all analysis fields")
    args = parser.parse_args()
    data = load_verified(args.captures, args.recheck)
    out = args.output_dir
    out.mkdir(exist_ok=True, parents=True)
    base = quote(Path(os.path.relpath(args.captures, out)).as_posix())
    timeline = media_timeline.read_or_build(data, args.captures, out, args.recheck)
    for name, contents in render(data, timeline, base).items():
        (out / name).write_text(contents, encoding="utf-8")
    print(f"Built 14 scenarios in {out}")


if __name__ == "__main__":
    main()
