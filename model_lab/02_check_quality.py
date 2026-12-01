#!/usr/bin/env python3
"""
02_check_quality.py — 第 1 步永远是"数据能不能用"，不是"结果是什么"。

每场检查四件事（标准来自 L4 实验方案模板第 8 节）：
  1. 校准完成了吗？        quality 的 bit2 有没有变成 1
  2. 心率有效时间占比       ≥ 80%
  3. 手在动的时间占比       acc > 0.8g 的时间 ≤ 10%
  4. 皮肤电是不是全是 0     全 0 = 没校准或没接好

输出：
  outputs/02_quality.csv      每场一行的盘点表
  outputs/excluded.txt        排除名单（03–06 会自动读它）
  outputs/02_all_sessions.png 所有场次的 gsr_delta 曲线，一人一行，排除的场次标红

用法：python model_lab/02_check_quality.py
"""
from common import (CALIB_S, LEVEL_COLOR, MUTED, OUT, TENSE_COLOR, load_bio, load_tables, need_data,
                    play_part, setup_plot_style)

HR_VALID_MIN, MOTION_MAX = 0.80, 0.10


def check(sid):
    bio = load_bio(sid)
    play = play_part(bio)
    calib_ok = not play.empty
    part = play if calib_ok else bio[bio["t_s"] >= CALIB_S]       # 没校准就看校准段之后的
    hr_valid = part["hr"].notna().mean()
    motion = (part["acc"] > 0.8).mean()
    gsr_zero = (part["gsr_delta"] == 0).all()
    reasons = []
    if not calib_ok:
        reasons.append("校准没完成")
    if hr_valid < HR_VALID_MIN:
        reasons.append(f"心率有效只有 {hr_valid:.0%}")
    if motion > MOTION_MAX:
        reasons.append(f"手在动的时间 {motion:.0%}")
    if gsr_zero and calib_ok:
        reasons.append("gsr_delta 全是 0")
    return dict(session_id=sid, duration_s=round(bio["t_s"].iloc[-1]), calib_done=calib_ok,
                hr_valid=round(hr_valid, 3), motion=round(motion, 3), gsr_all_zero=gsr_zero,
                ok=not reasons, reason="；".join(reasons))


def main():
    need_data()
    sessions, _, _ = load_tables()
    table = sessions[["session_id", "game", "level_difficulty", "tension_self"]].merge(
        __import__("pandas").DataFrame([check(s) for s in sessions["session_id"]]), on="session_id")
    table.to_csv(OUT / "02_quality.csv", index=False)

    print("每场数据质量（✅ 合格 / ❌ 排除）")
    print(f"{'session_id':44s} {'难度':>4s} {'校准':>4s} {'心率有效':>8s} {'运动':>6s}  结论")
    for _, r in table.iterrows():
        lvl = "rest" if r.game == "rest" else f"L{int(r.level_difficulty)}"
        print(f"{r.session_id:44s} {lvl:>4s} {'是' if r.calib_done else '否':>4s} {r.hr_valid:>8.0%} {r.motion:>6.0%}  "
              f"{'✅' if r.ok else '❌ ' + r.reason}")

    bad = table[~table["ok"]]
    (OUT / "excluded.txt").write_text("".join(f"{r.session_id}  # {r.reason}\n" for _, r in bad.iterrows()), encoding="utf-8")
    good = table[table["ok"] & (table["game"] != "rest")]
    print(f"\n排除 {len(bad)} 场，写进 outputs/excluded.txt（不删原始数据，只是分析时跳过）")
    print("每个难度剩下几场合格：", good.groupby("level_difficulty").size().to_dict())

    # 一人一行、一场一格：看一眼曲线，比任何数字都快发现问题
    plt = setup_plot_style()
    table["pid"] = table["session_id"].str.split("_").str[3]
    people = sorted(table["pid"].unique())
    fig, axes = plt.subplots(len(people), 4, figsize=(13, 2.2 * len(people)), sharey=True, layout="constrained")
    for i, pid in enumerate(people):
        rows = table[table["pid"] == pid].reset_index(drop=True)
        for j, r in rows.iterrows():
            ax, bio = axes[i, j], load_bio(r.session_id)
            lvl = 0 if r.game == "rest" else int(r.level_difficulty)
            ax.plot(bio["t_s"], bio["gsr_delta"], color=LEVEL_COLOR[lvl] if r.ok else TENSE_COLOR, lw=1)
            ax.axvspan(0, CALIB_S, color=MUTED, alpha=0.12, lw=0)
            name = r.session_id.split("_", 3)[3]
            ax.set_title(name + ("" if r.ok else f"  【排除】{r.reason}"), fontsize=9,
                         color="black" if r.ok else TENSE_COLOR, loc="left")
            if j == 0:
                ax.set_ylabel("gsr_delta")
    for ax in axes[-1]:
        ax.set_xlabel("秒（灰色 = 30 秒校准）")
    fig.suptitle("所有场次的皮肤电变化（深蓝 = 难度高；红色 = 被排除）", x=0.01, ha="left")
    fig.savefig(OUT / "02_all_sessions.png")
    print("图：outputs/02_all_sessions.png")
    print("下一步：python model_lab/03_check_hypotheses.py")


if __name__ == "__main__":
    main()
