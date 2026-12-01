#!/usr/bin/env python3
"""
udp_probe.py — 假的"游戏端"：按 BioLink v1 协议（见 WIRELESS.md）连 ESP32，测连接质量，给出 PASS / FAIL。

它做的事和将来 Unity 里的 BioLink 一模一样：发 hello → 等 hello_ack → 每秒 ping → 收 bio 包 →
2 秒没收到包就判"断线"并自动重新 hello。所以：
  - 固件写好后，先用它测固件（不用开 Unity）；
  - Unity 写好后，Unity 的连接指示应该和它看到的一致。

只用 Python 标准库。
用法：
  python firmware/tools/udp_probe.py --host 127.0.0.1 --seconds 20          # 测本机的 fake_device_udp.py
  python firmware/tools/udp_probe.py --seconds 60 --calibrate               # 电脑连上 BioBand Wi-Fi 后测真 ESP32
  python firmware/tools/udp_probe.py --seconds 300 --csv probe.csv          # 5 分钟验收 + 把收到的包存下来
"""
import argparse
import csv
import json
import socket
import statistics
import sys
import time

if hasattr(sys.stdout, "reconfigure"):          # 中文不乱码（Windows）+ 每行立刻输出（重定向到文件时也看得到）
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

LOST_AFTER_S = 2.0      # 2 秒没收到任何包 → 断线
RETRY_S = 1.0           # 断线/未连接时每 1 秒重发 hello
PING_S = 1.0            # 连接中每 1 秒 ping 一次


def now_ms():
    return int(time.time() * 1000)


def main():
    ap = argparse.ArgumentParser(description="BioLink v1 连接测试（模拟游戏端）")
    ap.add_argument("--host", default="192.168.4.1", help="ESP32 的 IP（SoftAP 模式默认 192.168.4.1；测假设备用 127.0.0.1）")
    ap.add_argument("--port", type=int, default=4210)
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--calibrate", action="store_true", help="连上后发 calibrate 指令")
    ap.add_argument("--csv", help="把收到的 bio 包存成 CSV（多一列 rx_unix_ms = 收到的时间）")
    args = ap.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.05)
    dev = (args.host, args.port)
    send = lambda obj: sock.sendto(json.dumps(obj).encode(), dev)

    state, last_rx, last_hello, last_ping = "SEARCHING", 0.0, 0.0, 0.0
    first_seq, last_seq, received, gaps = None, None, 0, 0
    rtts, connects, lost_events, sec_count, last_print = [], 0, 0, 0, time.monotonic()
    calib_sent, latest = False, {}
    rows, writer, fh = [], None, None
    if args.csv:
        fh = open(args.csv, "w", newline="", encoding="utf-8")
    t_end = time.monotonic() + args.seconds
    print(f"[probe] 连接 {args.host}:{args.port}，测 {args.seconds:.0f} 秒 …")

    while time.monotonic() < t_end:
        t = time.monotonic()
        if state != "CONNECTED" and t - last_hello >= RETRY_S:
            send({"cmd": "hello", "app": "udp_probe", "proto": 1})
            last_hello = t
        if state == "CONNECTED" and t - last_ping >= PING_S:
            send({"cmd": "ping", "c": now_ms()})
            last_ping = t
        if state == "CONNECTED" and t - last_rx > LOST_AFTER_S:
            state, lost_events = "LOST", lost_events + 1
            print(f"[probe] ⚠️  {LOST_AFTER_S:.0f} 秒没收到包 → LOST，每秒重发 hello")
        try:
            data, _ = sock.recvfrom(2048)
        except (socket.timeout, ConnectionResetError):
            data = None
        if data:
            last_rx = time.monotonic()
            try:
                msg = json.loads(data)
            except ValueError:
                print(f"[probe] 坏包：{data[:60]!r}")
                continue
            kind = msg.get("type")
            if kind == "hello_ack":
                if state != "CONNECTED":
                    connects += 1
                    print(f"[probe] ✅ CONNECTED  设备 {msg.get('device')}  固件 {msg.get('fw')}  协议 v{msg.get('proto')}  已校准={msg.get('calib')}")
                state, last_ping = "CONNECTED", 0.0
                if args.calibrate and not calib_sent:
                    send({"cmd": "calibrate"})
                    calib_sent = True
            elif kind == "pong" and msg.get("c") is not None:
                rtts.append(now_ms() - msg["c"])
            elif kind == "bio":
                if state != "CONNECTED":                     # 设备还在发（比如我们重启了），先补一次握手
                    continue
                seq = msg["seq"]
                if first_seq is None:
                    first_seq = seq
                elif seq > last_seq + 1:
                    gaps += seq - last_seq - 1
                elif seq <= last_seq:                        # 设备重启了，序号从头开始
                    first_seq, gaps, received = seq, 0, 0
                last_seq, received, sec_count, latest = seq, received + 1, sec_count + 1, msg
                if fh:
                    msg["rx_unix_ms"] = now_ms()
                    if writer is None:
                        writer = csv.DictWriter(fh, fieldnames=list(msg.keys()), extrasaction="ignore")
                        writer.writeheader()
                    writer.writerow(msg)
            elif kind in ("calib", "err"):
                print(f"[probe] 设备消息：{msg}")
        if time.monotonic() - last_print >= 1.0:
            rtt = f"{rtts[-1]:3d} ms" if rtts else "  — "
            print(f"[probe] {state:9s} {sec_count:2d} 包/秒  RTT {rtt}  hr={latest.get('hr', '—')}  "
                  f"gsr_delta={latest.get('gsr_delta', '—')}  quality={latest.get('quality', '—')}")
            sec_count, last_print = 0, time.monotonic()

    send({"cmd": "bye"})
    if fh:
        fh.close()

    expected = (last_seq - first_seq + 1) if first_seq is not None else 0
    loss = gaps / expected if expected else 1.0
    rate = received / args.seconds
    p95 = statistics.quantiles(rtts, n=20)[-1] if len(rtts) >= 20 else (max(rtts) if rtts else None)
    checks = [("连上过", connects >= 1, f"{connects} 次"),
              ("包率 ≥ 9 包/秒", rate >= 9, f"{rate:.1f} 包/秒（含连接前的等待时间）"),
              ("丢包 < 1%", loss < 0.01, f"{loss:.2%}（按 seq 缺号算，{gaps}/{expected}）"),
              ("RTT p95 < 100 ms", p95 is not None and p95 < 100, f"{p95} ms" if p95 is not None else "没有 pong")]
    print("\n[probe] ===== 结果 =====")
    for name, ok, detail in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name:16s} {detail}")
    print(f"  INFO  断线次数          {lost_events}（断线后自动重连 {max(0, connects - 1)} 次）")
    if args.csv:
        print(f"  INFO  收到的包已存到 {args.csv}")
    print("  总体：" + ("✅ PASS" if all(ok for _, ok, _ in checks) else "❌ FAIL"))


if __name__ == "__main__":
    main()
