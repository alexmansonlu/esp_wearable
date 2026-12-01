#!/usr/bin/env python3
"""
01_make_fake_data.py — 造一份"假的实验 1 数据"，格式和真实采集一模一样。

为什么要假数据：真实数据里"真相"是不知道的；假数据里真相是我们自己埋进去的，
所以可以检验"我们的分析流程能不能把埋进去的东西找出来"。流程在假数据上找对了，
再用到真数据上才放心。埋了什么，见生成后的 fake_data/_TRUTH.md（先别看，跑完 03 再对答案）。

生成的结构（仿照 experiment/data_gathering/，再加实验 1 的两张表和游戏日志）：
    fake_data/sessions.csv              每场一行，10 列，和真实的一样
    fake_data/participants.csv          受试者信息（L4 实验方案模板 7.1）
    fake_data/questionnaire.csv         每场问卷（模板 7.2，含前/中/后三段紧张）
    fake_data/sessions/<session_id>/    bio.csv（10 Hz）、beats.csv、log.txt（省略 raw.csv）
    fake_data/game_logs/log_*.csv       游戏逐音符日志（L4 提示词 B5 的列）

用法：python model_lab/01_make_fake_data.py            （--seed 换一个数字 = 换一批"受试者"）
"""
import argparse
import datetime as dt
import shutil

import numpy as np
import pandas as pd

from common import CALIB_S, DATA, FS, SESSIONS_DIR

SONG_S, REST_S, TAIL_S = 120, 180, 2

# 每个人的"体质"：基线皮肤电（ADC counts）、基线心率、皮肤电反应强弱、心率反应强弱、打分习惯（偏高/偏低）
PEOPLE = {
    "P01": dict(age=16, gender="F", gsr_base=1650, hr_base=72, gsr_gain=1.0, hr_gain=1.0, bias=0.0, order="ABC", day="2026-10-24", start="14:30"),
    "P02": dict(age=17, gender="M", gsr_base=1900, hr_base=80, gsr_gain=0.8, hr_gain=1.5, bias=0.8, order="BCA", day="2026-10-24", start="16:00"),
    "P03": dict(age=16, gender="F", gsr_base=1400, hr_base=68, gsr_gain=1.4, hr_gain=0.9, bias=-0.3, order="CAB", day="2026-10-25", start="14:30"),
    "P04": dict(age=17, gender="F", gsr_base=2100, hr_base=75, gsr_gain=0.3, hr_gain=0.4, bias=-0.6, order="ACB", day="2026-10-25", start="16:00"),
    "P05": dict(age=16, gender="M", gsr_base=1550, hr_base=85, gsr_gain=0.9, hr_gain=0.8, bias=0.4, order="BAC", day="2026-10-26", start="14:30"),
}
CONDITION_LEVEL = {"A": 1, "B": 3, "C": 5}
# 每个档位：目标紧张程度（0–1）、每秒音符数、每个音符 miss 的概率
LEVEL = {1: (0.20, 1.2, 0.03), 3: (0.50, 2.0, 0.10), 5: (0.85, 3.0, 0.24)}
BAD_SESSIONS = {("P02", 2): "motion", ("P05", 1): "calib_fail"}   # 埋两场坏数据
GIVE_UP = {("P03", 5)}                                            # 埋一个"放弃效应"


def smooth(x, tau_s):
    """一阶低通（指数平滑）：tau 越大，变化越慢。皮肤电和心率都比"紧张"本身慢半拍。"""
    a, y = 1.0 / (tau_s * FS), np.empty_like(x)
    y[0] = x[0]
    for i in range(1, len(x)):
        y[i] = y[i - 1] + a * (x[i] - y[i - 1])
    return y


def scr_kernel(t_rel):
    """一次皮肤电反应（SCR，"小浪"）的形状：约 1 秒爬升，约 4 秒回落，峰值约为 1。"""
    k = np.where(t_rel > 0, (1 - np.exp(-t_rel / 0.7)) * np.exp(-t_rel / 4.0), 0.0)
    return k / 0.62


def game_events(level, block, give_up, rng):
    """生成一首歌的音符和判定。越往后的场次越熟练（miss 少一点）→ 这是埋的"练习效应"。"""
    _, rate, miss_p = LEVEL[level]
    miss_p *= 1 - 0.15 * (block - 1)
    grid = np.arange(2.0, SONG_S - 1, 1.0 / rate)
    times = grid + rng.normal(0, 0.03, len(grid))
    rows, combo = [], 0
    for t in times:
        p = 0.50 if (give_up and t > 70) else miss_p
        lane = int(rng.integers(0, 4))
        if rng.random() < p:
            combo = 0
            rows.append(dict(event_type="miss", lane=lane, expected_ms=int(t * 1000), actual_ms=None, offset_ms=None, judgement="miss", combo_after=0))
        else:
            off = rng.normal(0, 20 + 8 * level)
            combo += 1
            j = "perfect" if abs(off) <= 40 else "great" if abs(off) <= 80 else "good"
            rows.append(dict(event_type="hit", lane=lane, expected_ms=int(t * 1000), actual_ms=int(t * 1000 + off), offset_ms=int(off), judgement=j, combo_after=combo))
    return pd.DataFrame(rows)


def make_session(pid, p, block, level, start, rng):
    """生成一场：返回 bio、beats、log 行、游戏日志（rest 没有）、每秒紧张程度（给问卷用）。"""
    kind = BAD_SESSIONS.get((pid, block), "")
    give_up = (pid, level) in GIVE_UP
    main_s = REST_S if level == 0 else SONG_S
    n_cal, n = CALIB_S * FS, (CALIB_S + main_s + TAIL_S) * FS
    t = np.arange(n) / FS
    tp = t - CALIB_S                                       # 以"校准结束 = 歌开始"为 0

    # ---------- 1) 真正的"紧张程度"曲线 arousal(t)，0–1 ----------
    arousal = np.full(n, 0.05)
    log = None
    if level:
        target = LEVEL[level][0]
        ramp = np.clip(tp / 10, 0, 1)                      # 开头 10 秒慢慢进入状态
        arousal = np.where(tp > 0, 0.05 + (target - 0.05) * ramp, 0.05)
        if give_up:                                        # 70 秒后"算了不打了"：紧张度掉下来
            arousal = np.where(tp > 70, np.maximum(0.30, target - (tp - 70) / 15 * (target - 0.30)), arousal)
        log = game_events(level, block, give_up, rng)
        miss_t = log.loc[log.event_type == "miss", "expected_ms"].to_numpy() / 1000
        bump = np.zeros(n)
        for m in miss_t:                                   # 每次 miss 让人更紧张一点，10 秒内慢慢消退
            if give_up and m > 70:                         # 已经放弃了：miss 不再让人更紧张
                continue
            k = tp >= m
            bump[k] += 0.03 * np.exp(-(tp[k] - m) / 10)
        arousal = np.clip(arousal + np.where(tp > 0, np.minimum(bump, 0.15), 0), 0, 1)
    else:
        miss_t = np.array([])
    a_skin, a_heart = smooth(arousal, 15), smooth(arousal, 8)

    # ---------- 2) 皮肤电：慢水位（tonic）+ 小浪（phasic）+ 噪声 ----------
    g = p["gsr_gain"] * rng.lognormal(0, 0.25)           # 每场电极贴合度不一样 → 同一个人每场反应大小也不同
    carry = 0.04 * (block - 1) if level else 0.0          # 埋的"顺序效应"：上一场没完全平复，基线被抬高
    skin = carry * np.exp(-np.clip(tp, 0, None) / 60) + g * 0.45 * a_skin
    phasic = np.zeros(n)
    spont_rate = (1.5 + 3 * arousal.mean()) / 60           # 自发小浪：每分钟 1.5–4 个
    events = [(m, 0.02 if give_up and m > 70 else 0.12) for m in miss_t] + [(s, 0.04) for s in rng.uniform(-CALIB_S, main_s, rng.poisson(spont_rate * (CALIB_S + main_s)))]
    for te, amp in events:
        phasic += g * amp * scr_kernel(tp - te - rng.normal(1.8, 0.3))   # miss 之后约 1.5–2.5 秒才起浪
    skin = skin + phasic + rng.normal(0, 0.004 * g, n)
    gsr_true = p["gsr_base"] * (1 + skin)

    # ---------- 3) 心率与 HRV ----------
    hr_true = p["hr_base"] + p["hr_gain"] * 16 * a_heart + 2 * np.sin(2 * np.pi * t / 5) + smooth(rng.normal(0, 10, n), 4)
    rmssd = 45 * (1 - 0.45 * a_heart) * (p["hr_base"] / 75) ** -1 + smooth(rng.normal(0, 70, n), 5)   # 短窗口 HRV 本来就很吵
    acc = np.abs(rng.normal(0.015, 0.006, n))

    if kind == "motion":                                   # 坏数据 1：传感器那只手乱动
        for s in (25, 52, 78, 101):
            k = (tp >= s) & (tp < s + 4)
            acc[k] = rng.uniform(0.9, 1.6, k.sum())
            hr_true[k] = np.nan
            gsr_true[k] += rng.normal(0, 0.12, k.sum()) * p["gsr_base"]

    # ---------- 4) 按固件的方式算出 bio.csv 的每一列 ----------
    gsr = pd.Series(gsr_true).rolling(FS, min_periods=1).mean().to_numpy()      # 固件：1 秒滑动平均
    gsr_raw = (gsr_true + rng.normal(0, 3, n)).round().astype(int)
    hr_p = np.round(hr_true + rng.normal(0, 1.0, n), 1)
    calibrated = kind != "calib_fail"
    gsr_base_cal, hr_base_cal = gsr[:n_cal].mean(), np.nanmean(hr_p[:n_cal])
    after = (np.arange(n) >= n_cal) & calibrated
    gsr_delta = np.where(after, gsr / gsr_base_cal - 1, 0.0)
    hr_delta = np.where(after & ~np.isnan(hr_p), hr_p - hr_base_cal, 0.0)
    slope = np.zeros(n)
    slope[15 * FS:] = (gsr[15 * FS:] - gsr[:-15 * FS]) / 15                    # 15 秒斜率（counts/s）
    hr_ok = ~np.isnan(hr_p)
    quality = hr_ok.astype(int) * 1 + 2 + after.astype(int) * 4
    boot_ms = int(rng.integers(20_000, 90_000))
    bio = pd.DataFrame({
        "host_ts": np.round(start.timestamp() + t + rng.uniform(0, 0.004, n), 3),
        "seq": np.arange(n) + boot_ms // 100, "t": boot_ms + np.arange(n) * 100,
        "hr": np.where(hr_ok, hr_p, -1.0), "hr_delta": np.round(hr_delta, 2),
        "hr_p": np.where(hr_ok, hr_p, -1.0),
        "rmssd_p": np.where((t > 30) & hr_ok, np.round(rmssd, 1), -1.0),
        "hr_e": -1.0, "rmssd_e": -1.0, "lead_off": 1, "hr_m": -1.0,          # 实验 1 不贴心电
        "gsr": np.round(gsr, 1), "gsr_raw": gsr_raw, "gsr_delta": np.round(gsr_delta, 4),
        "gsr_slope": np.round(slope, 3), "acc": np.round(acc, 3), "quality": quality, "fw": "0.2.0",
    })

    beat_t, ts, beats = 0.0, [], []
    hr_fill = pd.Series(hr_p).ffill().bfill().to_numpy()
    while beat_t < t[-1]:
        ibi = 60.0 / hr_fill[min(int(beat_t * FS), n - 1)]
        beat_t += ibi
        if not np.isnan(hr_p[min(int(beat_t * FS), n - 1)]):
            beats.append((round(start.timestamp() + beat_t, 3), boot_ms + int(beat_t * 1000), "ppg", int(ibi * 1000)))
    beats = pd.DataFrame(beats, columns=["host_ts", "t", "src", "ibi"])

    lines = [f'{start.timestamp():.3f} {{"type":"boot","fw":"0.2.0","mpu6050":1,"max30100":0,"gsr":1,"pulse":1,"ecg":1}}',
             f'{start.timestamp():.3f} {{"type":"calib","started":1}}']
    if calibrated:
        lines.append(f'{start.timestamp() + CALIB_S:.3f} {{"type":"calib","done":1,"gsr_base":{gsr_base_cal:.1f},"hr_base":{hr_base_cal:.1f}}}')

    if log is not None:                                    # 游戏日志：歌在校准结束那一刻开始
        song_unix_ms = int((start.timestamp() + CALIB_S) * 1000)
        log["game_time_ms"] = log["actual_ms"].fillna(log["expected_ms"]).astype(int)
        head = pd.DataFrame([dict(event_type="song_start", game_time_ms=0)])
        tail = pd.DataFrame([dict(event_type="song_end", game_time_ms=SONG_S * 1000)])
        log = pd.concat([head, log, tail], ignore_index=True)
        log["unix_ms"] = song_unix_ms + log["game_time_ms"]
        for col in ["lane", "expected_ms", "actual_ms", "offset_ms", "combo_after"]:
            log[col] = log[col].astype("Int64")             # 空格子保持为空，其余是整数
        log["difficulty_level"], log["adaptive_mode"], log["strategy"], log["seed"] = level, "FIXED", "LAYER", 0
        log = log[["game_time_ms", "unix_ms", "event_type", "lane", "expected_ms", "actual_ms", "offset_ms",
                   "judgement", "combo_after", "difficulty_level", "adaptive_mode", "strategy", "seed"]]
    felt = arousal[(tp > 0) & (tp < main_s)]
    return bio, beats, lines, log, felt


def questionnaire(felt, log, level, p, give_up, rng):
    """把"真实紧张程度"变成 1–5 分问卷——人打分有偏差、有噪声，就像真人一样。"""
    clip = lambda x: int(np.clip(round(x), 1, 5))
    thirds = [seg.mean() for seg in np.array_split(felt, 3)]
    q6 = [clip(1 + 4.2 * a + p["bias"] + rng.normal(0, 0.8)) for a in thirds]
    miss_rate = (log.event_type == "miss").mean()
    q1 = clip(np.mean(q6) + rng.normal(0, 0.3))
    q2 = clip(1 + 0.8 * level + rng.normal(0, 0.5))
    q3 = clip(1 + 9 * miss_rate + (1.5 if give_up else 0) + rng.normal(0, 0.4))
    q4 = clip(4.6 - 3.5 * abs(np.mean(thirds) - 0.5) - (1.5 if give_up else 0) + rng.normal(0, 0.4))
    q5 = clip(4.2 - 4 * max(0, miss_rate - 0.12) + rng.normal(0, 0.4))
    note = {1: "很轻松，有点无聊", 3: "中间那段连打有点慌", 5: "后半段太密了，手跟不上"}[level]
    if give_up:
        note = "后面实在打不过，干脆随便按了"
    return q1, q2, q3, q4, q5, q6, note


TRUTH = """# 假数据的"标准答案"（先跑完 02、03 再来对答案！）

> 由 01_make_fake_data.py 自动生成。下面每一条都是我们**故意埋进去**的。
> 好的分析流程应该把它们都找出来；找不出来或者"找到"了不存在的东西，说明流程有问题。

| # | 埋了什么 | 细节 | 应该在哪一步被发现 |
|---|---|---|---|
| T1 | 两场坏数据 | P02 第 2 场：传感器手乱动 4 次（acc > 0.8g，心率中断，皮肤电尖刺）；P05 第 1 场：校准没完成（quality bit2 一直是 0，gsr_delta 全是 0） | 02 质量检查 → 排除 |
| T2 | H1 难度越高皮肤电越高 | 所有人都是真的，但 **P04 皮肤电反应只有别人的 30%**（基线高、反应小的"低反应者"） | 03：方向上 5/5 成立，但 P04 的线几乎是平的 |
| T3 | H2 难度越高主观越紧张 | 所有人都成立；每个人打分习惯不同：P02 偏高 +0.8、P05 +0.4，P03 偏低 -0.3、P04 -0.6 | 03：5/5 成立 |
| T4 | H3 放弃效应 | **只有 P03** 在 5 档：70 秒后紧张度往下掉、miss 暴增、挫败感高 | 03：只有 1/5 人 → "不支持作为普遍规律"，但值得写进报告 |
| T5 | H4 失误后皮肤电起浪 | 每次 miss 之后约 1.5–2.5 秒开始起一个小浪，约 3–4 秒到峰（再叠加 10 秒的紧张度小抬升） | 03 事件相关平均：峰值在 miss 后 3–4 秒。孤立的 miss 只有二三十次，换个 --seed 有时会检测不出来（检验力不够）|
| T6 | 顺序效应 | 第 2、3 场开始时上一场的紧张还没完全平复 → 校准基线被抬高 → 后面场次的 gsr_delta **被低估**（每场约 -0.04）；同时越玩越熟练，miss 每场少约 15% | 03 按场次画图：后面场次偏低 |
| T7 | 个体差异 | 基线心率 68–85、皮肤电基线 1400–2100 各不相同；P04 皮肤电和心率反应都只有别人的 30–40%；每场电极贴合度也随机不同 | 04：留一人比随机切分低；个人标准化对最简单的 M1 阈值帮助最大。05：每个人的分数差别很大，平均分会把最差的人藏起来 |

生成参数：seed = {seed}
"""


def main():
    ap = argparse.ArgumentParser(description="生成实验 1 格式的假数据")
    ap.add_argument("--seed", type=int, default=42, help="随机种子：同一个种子每次生成一模一样的数据")
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)

    if DATA.exists():
        shutil.rmtree(DATA)
    SESSIONS_DIR.mkdir(parents=True)
    (DATA / "game_logs").mkdir()
    tag_rows, q_rows, people_rows = [], [], []

    for pid, p in PEOPLE.items():
        t0 = dt.datetime.fromisoformat(f"{p['day']} {p['start']}")
        plan = [("rest", 0, 0, 13)] + [(c, CONDITION_LEVEL[c], b + 1, 21 + 7 * b) for b, c in enumerate(p["order"])]
        for cond, level, block, minute in plan:
            start = t0 + dt.timedelta(minutes=minute, seconds=int(rng.integers(0, 40)))
            tag = f"{pid}_rest" if level == 0 else f"{pid}_b{block}_L{level}"
            sid = f"session_{start:%Y%m%d_%H%M%S}_{tag}"
            bio, beats, lines, log, felt = make_session(pid, p, block, level, start, rng)
            folder = SESSIONS_DIR / sid
            folder.mkdir()
            bio.to_csv(folder / "bio.csv", index=False)
            beats.to_csv(folder / "beats.csv", index=False)
            (folder / "log.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

            if level == 0:
                tag_rows.append([sid, p["day"], "rest", "", "", "", 0, 0, 1, "静坐 3 分钟"])
                continue
            log_name = f"log_{start + dt.timedelta(seconds=CALIB_S):%Y%m%d_%H%M%S}.csv"
            log.to_csv(DATA / "game_logs" / log_name, index=False)
            give_up = (pid, level) in GIVE_UP
            q1, q2, q3, q4, q5, q6, note = questionnaire(felt, log, level, p, give_up, rng)
            hits = log[log.event_type.isin(["hit", "miss"])]
            misses = int((hits.event_type == "miss").sum())
            run, longest = 0, 0
            for e in hits.event_type:
                run = run + 1 if e == "miss" else 0
                longest = max(longest, run)
            score = round(100 * (1 - misses / len(hits)), 1)
            tag_rows.append([sid, p["day"], "rhythm", level, 128, score, int(longest >= 5), misses, q1, note])
            q_rows.append([sid, pid, block, p["order"], cond, level, q1, q2, q3, q4, q5, *q6, note, log_name])
        people_rows.append([pid, p["age"], p["gender"], "right", int(rng.integers(0, 6)), "no",
                            round(float(rng.uniform(6, 8.5)), 1), "no", p["order"], p["day"], p["start"], ""])

    pd.DataFrame(tag_rows, columns=["session_id", "date", "game", "level_difficulty", "bpm", "final_score",
                                    "big_mistake", "missed_beats", "tension_self", "notes"]).to_csv(DATA / "sessions.csv", index=False)
    pd.DataFrame(q_rows, columns=["session_id", "participant_id", "block", "order", "condition", "level",
                                  "q1_tension", "q2_difficulty", "q3_frustration", "q4_engagement", "q5_enjoyment",
                                  "q6_early", "q6_mid", "q6_late", "q7_note", "game_log_file"]).to_csv(DATA / "questionnaire.csv", index=False)
    pd.DataFrame(people_rows, columns=["participant_id", "age", "gender", "handedness", "rhythm_game_hours_per_week",
                                       "played_this_song_before", "sleep_hours_last_night", "caffeine_today", "order",
                                       "date", "start_time", "notes"]).to_csv(DATA / "participants.csv", index=False)
    (DATA / "_TRUTH.md").write_text(TRUTH.replace("{seed}", str(args.seed)), encoding="utf-8")

    print(f"✅ 假数据已生成：{DATA}")
    print(f"   {len(PEOPLE)} 位受试者 × (静坐 1 场 + 游戏 3 场) = {len(tag_rows)} 场")
    print("   sessions.csv / participants.csv / questionnaire.csv / sessions/ / game_logs/")
    print("   埋了哪些'真相'写在 fake_data/_TRUTH.md —— 先别看，跑完 03 再对答案。")
    print("下一步：python model_lab/02_check_quality.py")


if __name__ == "__main__":
    main()
