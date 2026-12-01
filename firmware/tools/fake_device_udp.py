#!/usr/bin/env python3
"""
fake_device_udp.py — 假的"游戏版固件"：在电脑上模拟 ESP32，按 BioLink v1 协议（见 WIRELESS.md）用 UDP 发数据。

用途：
  1. 没有硬件、或固件还没写好时，Unity 的 LOCALHOST 模式和 udp_probe.py 都能先连它测试；
  2. 它就是协议的"可运行说明书"——真固件的行为应该和它一模一样（写固件时让 Codex 对照它）。

只用 Python 标准库，不需要 pip install。
用法：
  python firmware/tools/fake_device_udp.py                     # 监听 0.0.0.0:4210
  python firmware/tools/fake_device_udp.py --loss 0.05         # 故意丢 5% 的包，测接收端的丢包统计
  运行中在终端按 回车 = 切换"紧张"模式（皮肤电和心率会慢慢升高），输入 q 回车 = 退出
"""
import argparse
import json
import math
import random
import socket
import sys
import threading
import time

if hasattr(sys.stdout, "reconfigure"):          # 中文不乱码（Windows）+ 每行立刻输出（重定向到文件时也看得到）
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

PROTO = 1
FW = "0.3.0-play-fake"
CLIENT_TIMEOUT_S = 5.0          # 5 秒没收到客户端任何消息 → 认为客户端走了，停止发送


class FakeBody:
    """一个会"紧张"的假身体：心率、皮肤电跟着 stress 慢慢变化。"""

    def __init__(self):
        self.stress, self.target = 0.0, 0.0
        self.hr_base, self.gsr_base = 75.0, 1700.0
        self.t0 = time.monotonic()
        self.gsr_hist = []
        self.next_beat = 0.0

    def step(self, dt):
        self.stress += (self.target - self.stress) * min(1.0, dt / 8.0)          # 8 秒慢慢跟上
        t = time.monotonic() - self.t0
        hr = self.hr_base + 18 * self.stress + 2 * math.sin(2 * math.pi * t / 5) + random.gauss(0, 0.8)
        gsr = self.gsr_base * (1 + 0.45 * self.stress + 0.01 * math.sin(t / 7)) + random.gauss(0, 3)
        self.gsr_hist = (self.gsr_hist + [(t, gsr)])[-150:]                       # 最近 15 秒
        slope = (self.gsr_hist[-1][1] - self.gsr_hist[0][1]) / max(1e-3, self.gsr_hist[-1][0] - self.gsr_hist[0][0])
        rmssd = 45 * (1 - 0.45 * self.stress) + random.gauss(0, 3)
        return hr, gsr, slope, rmssd


class Device:
    def __init__(self, sock, loss):
        self.sock, self.loss = sock, loss
        self.body = FakeBody()
        self.client, self.last_heard = None, 0.0
        self.seq, self.boot = 0, time.monotonic()
        self.calib_until, self.base = None, None          # base = (gsr_base, hr_base)，校准完成后才有

    def ms(self):
        return int((time.monotonic() - self.boot) * 1000)

    def send(self, obj, force=False):
        if self.client is None:
            return
        if not force and random.random() < self.loss:      # 模拟无线丢包（握手和回应不丢，方便测试）
            return
        self.sock.sendto(json.dumps(obj, separators=(",", ":")).encode(), self.client)

    def handle(self, data, addr):
        try:
            msg = json.loads(data.decode())
            cmd = msg.get("cmd")
        except (ValueError, AttributeError):
            cmd = data.decode(errors="replace").strip()       # 也接受串口那种纯文本指令
            msg = {}
        if cmd == "hello":
            if self.client and self.client != addr:
                print(f"[device] 新客户端 {addr} 接管（旧的 {self.client} 被替换）")
            self.client, self.last_heard = addr, time.monotonic()
            self.send({"type": "hello_ack", "proto": PROTO, "fw": FW, "device": "BioBand-FAKE",
                       "calib": int(self.base is not None), "hz": 10}, force=True)
            print(f"[device] hello ← {addr}，开始发送")
            return
        if addr != self.client:
            return                                            # 没 hello 过的人发来的指令一律忽略
        self.last_heard = time.monotonic()
        if cmd == "ping":
            self.send({"type": "pong", "c": msg.get("c"), "t": self.ms()}, force=True)
        elif cmd == "calibrate":
            self.calib_until = time.monotonic() + args.calib_s
            self.send({"type": "calib", "started": 1}, force=True)
            print(f"[device] 开始校准 {args.calib_s} 秒")
        elif cmd == "bye":
            print(f"[device] bye ← {addr}，停止发送")
            self.client = None
        else:
            self.send({"type": "err", "msg": "unknown cmd", "cmd": str(cmd)}, force=True)

    def tick(self, dt):
        hr, gsr, slope, rmssd = self.body.step(dt)
        if self.client and time.monotonic() - self.last_heard > CLIENT_TIMEOUT_S:
            print(f"[device] {CLIENT_TIMEOUT_S:.0f} 秒没收到 {self.client} 的消息，停止发送，等下一个 hello")
            self.client = None
        if self.calib_until and time.monotonic() >= self.calib_until:
            self.base, self.calib_until = (gsr, hr), None
            self.send({"type": "calib", "done": 1, "gsr_base": round(gsr, 1), "hr_base": round(hr, 1)}, force=True)
            print("[device] 校准完成")
        calibrated = self.base is not None
        pkt = {"type": "bio", "seq": self.seq, "t": self.ms(), "hr": round(hr, 1),
               "hr_delta": round(hr - self.base[1], 2) if calibrated else 0.0,
               "hr_p": round(hr, 1), "rmssd_p": round(rmssd, 1), "hr_e": -1.0, "rmssd_e": -1.0, "lead_off": 1,
               "gsr": round(gsr, 1), "gsr_delta": round(gsr / self.base[0] - 1, 4) if calibrated else 0.0,
               "gsr_slope": round(slope, 3), "acc": round(abs(random.gauss(0.015, 0.006)), 3),
               "quality": 3 | (4 if calibrated else 0)}
        self.seq += 1
        self.send(pkt)
        now = time.monotonic() - self.boot
        if now >= self.body.next_beat:                       # 每一跳发一条 beat
            ibi = 60000 / hr
            self.body.next_beat = now + ibi / 1000
            self.send({"type": "beat", "src": "ppg", "t": self.ms(), "ibi": int(ibi)})


def keyboard(dev):
    for line in sys.stdin:
        if line.strip().lower() == "q":
            print("[device] 退出")
            import os
            os._exit(0)
        dev.body.target = 0.0 if dev.body.target > 0.5 else 1.0
        print(f"[device] 紧张模式 {'开' if dev.body.target else '关'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="模拟 ESP32 游戏版固件（BioLink v1, UDP）")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=4210)
    ap.add_argument("--hz", type=float, default=10)
    ap.add_argument("--loss", type=float, default=0.0, help="模拟丢包率 0–1")
    ap.add_argument("--calib-s", type=float, default=30, help="校准时长（秒），测试时可以改短")
    args = ap.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((args.host, args.port))
    sock.settimeout(0.005)
    dev = Device(sock, args.loss)
    threading.Thread(target=keyboard, args=(dev,), daemon=True).start()
    print(f"[device] 假 ESP32 在 {args.host}:{args.port} 等待 hello（{args.hz:.0f} Hz，丢包 {args.loss:.0%}）。回车 = 切换紧张，q = 退出")

    period, next_t, last = 1.0 / args.hz, time.monotonic(), time.monotonic()
    while True:
        try:
            data, addr = sock.recvfrom(2048)
            dev.handle(data, addr)
        except socket.timeout:
            pass
        except ConnectionResetError:                          # Windows：对方端口关了会报这个，忽略
            pass
        now = time.monotonic()
        if now >= next_t:
            dev.tick(now - last)
            last, next_t = now, next_t + period
