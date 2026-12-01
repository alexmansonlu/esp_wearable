#!/usr/bin/env python3
"""
06_export_and_replay.py — 把模型"搬进游戏"之前的最后一步：导出 + 回放。

1. 回放：选一个人（默认 P03），用"其他 4 个人"训练逻辑回归——这个人完全没参与训练。
   然后像游戏一样，每 1 秒拿最近 10 秒的数据算一次"紧张概率"，再加上防抖动
   （ARCHITECTURE.md 5.3 节：连续 3 次命中才切换、迟滞 0.85、最短停留 8 秒），画出状态色带。
   这就是将来 Unity 里 BioStateEstimator 每秒做的事。
2. 导出：用全部 5 个人训练最终模型，写成 outputs/stress_model.json。
   逻辑回归导出来只是几个数字（均值、标准差、权重、截距），C# 里十几行就能算——这是选它的一大理由。

用法：python model_lab/06_export_and_replay.py                 （--person P04 --level 5 换一个人/一场看看）
"""
import argparse
import json

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from common import (CALM_COLOR, MUTED, OUT, PHYSIO_FEATURES, TENSE_COLOR, build_window_table, load_bio, load_game_log,
                    load_tables, make_windows, need_data, personal_normalize, play_part, read_excluded,
                    setup_plot_style)

ENTER, HYST, CONFIRM, MIN_STAY = 0.6, 0.85, 3, 8      # 进入阈值、迟滞系数、连续确认次数、最短停留秒数


def fit(df):
    """手动做标准化（而不是用 Pipeline），这样导出的数字和 C# 里要算的一模一样。"""
    X = df[PHYSIO_FEATURES]
    mu, sd = X.mean(), X.std()
    model = LogisticRegression(class_weight="balanced", max_iter=1000).fit((X - mu) / sd, df["label"])
    return dict(features=PHYSIO_FEATURES, mean=mu.round(6).tolist(), std=sd.round(6).tolist(),
                coef=model.coef_[0].round(6).tolist(), intercept=round(float(model.intercept_[0]), 6))


def predict_proba(m, row):
    z = (np.array([row[f] for f in m["features"]]) - np.array(m["mean"])) / np.array(m["std"])
    return 1 / (1 + np.exp(-(z @ np.array(m["coef"]) + m["intercept"])))      # sigmoid：把分数压到 0–1


def debounce(probs):
    """防抖动：概率不是直接变成状态，要过三道关。"""
    state, since, streak, out = 0, -999, 0, []
    for i, p in enumerate(probs):
        want = 1 if p > ENTER else (0 if p < ENTER * HYST else state)     # 迟滞：进门 0.6，出门要 < 0.51
        streak = streak + 1 if want != state else 0
        if streak >= CONFIRM and i - since >= MIN_STAY:                   # 连续 3 次 + 已停留 ≥ 8 秒
            state, since, streak = want, i, 0
        out.append(state)
    return np.array(out)


def main():
    ap = argparse.ArgumentParser(description="回放 + 导出")
    ap.add_argument("--person", default="P03")
    ap.add_argument("--level", type=int, default=5, choices=[1, 3, 5])
    args = ap.parse_args()
    need_data()
    excluded = read_excluded()
    windows = personal_normalize(build_window_table(excluded), PHYSIO_FEATURES)
    game = windows[windows["level"] > 0]

    # ---------- 回放：用其他人训练，在这个人身上一秒一秒地跑 ----------
    model = fit(game[game["participant_id"] != args.person])
    _, quest, _ = load_tables()
    pick = quest[(quest.participant_id == args.person) & (quest.level == args.level) & ~quest.session_id.isin(excluded)]
    if pick.empty:
        raise SystemExit(f"{args.person} 没有合格的 {args.level} 档数据（可能被 02 排除了），换一个 --person / --level")
    q = pick.iloc[0]
    bio = play_part(load_bio(q.session_id))
    log = load_game_log(q.game_log_file)
    song0 = bio["t_s"].iloc[0]
    miss_s = log.loc[log.event_type == "miss", "game_time_ms"].to_numpy() / 1000 + song0
    live = make_windows(bio, miss_s, win_s=10, step_s=1)              # 每 1 秒一个窗口 = 游戏里每秒判断一次
    # 个人标准化用的均值/标准差：来自这个人之前攒下的数据（这里直接拿他全部窗口，和 04/05 一致）
    person_raw = build_window_table(excluded)
    person_raw = person_raw[person_raw["participant_id"] == args.person]
    mu, sd = person_raw[PHYSIO_FEATURES].mean(), person_raw[PHYSIO_FEATURES].std()
    live[PHYSIO_FEATURES] = (live[PHYSIO_FEATURES] - mu) / sd
    live = live.dropna(subset=PHYSIO_FEATURES)
    probs = np.array([predict_proba(model, r) for _, r in live.iterrows()])
    states = debounce(probs)
    t_song = live["t_start"].to_numpy() + 10 - song0                 # 判断的时刻 = 窗口结束的时刻

    changes = np.flatnonzero(np.diff(states)) + 1
    print(f"回放 {q.session_id}（{args.person} 没参与训练）")
    print(f"  每秒判断一次，共 {len(states)} 次；原始概率越过 0.6 的次数：{int(np.sum(np.diff((probs > ENTER).astype(int)) != 0))}，"
          f"防抖之后真正切换状态：{len(changes)} 次")
    for i in changes:
        print(f"  第 {t_song[i]:5.1f} 秒 → {'紧张' if states[i] else '平静'}   （游戏会在下一个小节边界调整难度）")
    print(f"  问卷：前/中/后 = {q.q6_early} / {q.q6_mid} / {q.q6_late}")

    plt = setup_plot_style()
    fig, axes = plt.subplots(3, 1, figsize=(12, 7), sharex=True, layout="constrained",
                             gridspec_kw={"height_ratios": [2, 2, 0.6]})
    ax = axes[0]
    ax.plot(bio["t_s"] - song0, bio["gsr_delta"], color=CALM_COLOR, label="gsr_delta")
    ax.plot(miss_s - song0, np.full(len(miss_s), ax.get_ylim()[0]), "|", color=TENSE_COLOR, ms=10, label="miss")
    ax.set(ylabel="皮肤电", title=f"回放：{q.session_id.split('_', 3)[3]}（模型没见过这个人）")
    ax.legend(frameon=False, loc="upper left")
    ax = axes[1]
    ax.plot(t_song, probs, color="black", lw=1.2, label="模型给出的紧张概率")
    ax.axhline(ENTER, color=TENSE_COLOR, ls="--", lw=1, label=f"进入阈值 {ENTER}")
    ax.axhline(ENTER * HYST, color=CALM_COLOR, ls="--", lw=1, label=f"离开阈值 {ENTER * HYST:.2f}")
    ax.set(ylabel="概率", ylim=(-0.02, 1.02))
    ax.legend(frameon=False, loc="upper left", ncols=3)
    ax = axes[2]
    for i in range(len(states)):
        ax.axvspan(t_song[i] - 0.5, t_song[i] + 0.5, color=TENSE_COLOR if states[i] else CALM_COLOR, lw=0)
    ax.set(yticks=[], xlabel="歌曲时间（秒）", ylabel="状态")
    ax.text(1.0, -1.1, "橙 = 紧张　蓝 = 平静（防抖之后）", transform=ax.transAxes, ha="right", fontsize=9, color=MUTED)
    fig.savefig(OUT / f"06_replay_{args.person}_L{args.level}.png")

    # ---------- 导出：全部人训练的最终模型 ----------
    final = fit(game)
    final.update(model="logistic_regression", window_s=10, step_s=1, label="tension_seg>=4",
                 how_to_use=["第 1 步 个人标准化：每个特征先减去这个玩家自己的均值、除以他自己的标准差（要先攒一段他的数据）",
                             "第 2 步 模型标准化：z = (第 1 步结果 - mean) / std（用本文件的 mean / std）",
                             "第 3 步 p = 1 / (1 + exp(-(z·coef + intercept)))，再按 debounce 防抖"],
                 debounce=dict(enter=ENTER, exit=round(ENTER * HYST, 3), confirm=CONFIRM, min_stay_s=MIN_STAY),
                 trained_on=sorted(game["participant_id"].unique()), n_windows=int(len(game)))
    (OUT / "stress_model.json").write_text(json.dumps(final, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n图：outputs/06_replay_{args.person}_L{args.level}.png")
    print("导出：outputs/stress_model.json —— 打开看看，整个模型就是这几十个数字。")
    print("C# 里的算法（每秒一次）：z = (x - mean) / std；score = z·coef + intercept；p = 1 / (1 + e^(-score))；再过防抖。")


if __name__ == "__main__":
    main()
