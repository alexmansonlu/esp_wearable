#!/usr/bin/env python3
"""
03_check_hypotheses.py — 检验实验前写下的假说（L4 实验方案模板第 1、10 节）。

做法是"数人头"：5 个人里有几个人符合假说？（5 个人做统计检验，检验力很低，只作参考）
  H1  难度越高，gsr_delta 均值越高               每人算一次难度和 gsr_delta 的方向
  H2  难度越高，主观紧张（Q1）越高              同上
  H3  放弃效应：5 档的后段反而不紧张了          5 档那场：后 1/3 vs 中 1/3
  H4  每次 miss 之后 1–5 秒，皮肤电会起一个小浪  事件相关平均（和"随机时间点"对照比）
  H5  顺序效应：越后面的场次，gsr_delta 越低    去掉难度的影响后，按第几场比

判断规则（写在这里，先定规则再看结果，事后不改）：
  ≥ 80% 的人同方向（5 人里 ≥ 4 人）→ 支持；≤ 25%（5 人里 ≤ 1 人）→ 不支持；其余 → 不确定
  H4 是"很多次 miss"的比较，用 t 检验：miss 后 2–5 秒 vs 随机时间点后 2–5 秒，p < 0.05 → 支持

输出：outputs/03_hypotheses.png（五个小图）、03_hypotheses.csv、03_hypotheses.md（可以直接贴进报告）
用法：python model_lab/03_check_hypotheses.py
"""
import numpy as np
import pandas as pd
from scipy.stats import friedmanchisquare, spearmanr, ttest_ind

from common import (MUTED, OUT, PERSON_COLOR, TENSE_COLOR, CALM_COLOR, load_bio, load_game_log, load_tables,
                    need_data, play_part, read_excluded, scr_peaks, setup_plot_style)


def verdict(n_yes, n_total):
    if n_total == 0:
        return "没有数据"
    if n_yes >= max(1, round(n_total * 0.8)):
        return "支持"
    if n_yes <= n_total * 0.25:
        return "不支持"
    return "不确定"


def summarize_sessions(excluded):
    """每场一行：生理均值 + 问卷 + 前/中/后三段的皮肤电。"""
    _, quest, _ = load_tables()
    rows = []
    for _, q in quest.iterrows():
        if q.session_id in excluded:
            continue
        bio = play_part(load_bio(q.session_id))
        thirds = [seg.mean() for seg in np.array_split(bio["gsr_delta"].to_numpy(), 3)]
        minutes = (bio["t_s"].iloc[-1] - bio["t_s"].iloc[0]) / 60
        rows.append(dict(session_id=q.session_id, pid=q.participant_id, level=q.level, block=q.block,
                         q1=q.q1_tension, q6_mid=q.q6_mid, q6_late=q.q6_late,
                         gsr_delta=bio["gsr_delta"].mean(), hr_delta=bio["hr_delta"].mean(),
                         rmssd=bio["rmssd_p"].mean(), scr_per_min=len(scr_peaks(bio["gsr_delta"].to_numpy())) / minutes,
                         gsr_mid=thirds[1], gsr_late=thirds[2], log_file=q.game_log_file,
                         song_start_unix=bio["host_ts"].iloc[0]))
    return pd.DataFrame(rows)


def per_person_direction(df, col):
    """每个人：难度和这个指标的 Spearman 相关 > 0 就算"上升"。"""
    out = {}
    for pid, g in df.groupby("pid"):
        if g["level"].nunique() >= 2:
            out[pid] = spearmanr(g["level"], g[col]).statistic
    return out


def event_related(df, before=2.0, after=8.0, rng=np.random.default_rng(0)):
    """把每次"孤立的" miss（前后 5 秒没有别的 miss）前后的 gsr_delta 叠起来平均。
    对照组：同样数量的随机时间点。真有反应的话，miss 曲线应该明显高过随机曲线。"""
    grid = np.arange(-before, after + 1e-9, 0.1)
    real, fake = [], []
    for _, s in df.iterrows():
        bio = play_part(load_bio(s.session_id))
        t_unix, g = bio["host_ts"].to_numpy(), bio["gsr_delta"].to_numpy()
        log = load_game_log(s.log_file)
        miss = log.loc[log.event_type == "miss", "unix_ms"].to_numpy() / 1000    # 用 unix 时间对齐两台设备
        isolated = [m for m in miss if np.sum(np.abs(miss - m) < 5) == 1]
        for bucket, times in ((real, isolated), (fake, rng.uniform(t_unix[0] + before, t_unix[-1] - after, len(isolated)))):
            for m in times:
                if t_unix[0] + before <= m <= t_unix[-1] - after:
                    seg = np.interp(m + grid, t_unix, g)
                    bucket.append(seg - seg[grid < 0].mean())            # 以 miss 前 2 秒为零点
    return grid, np.array(real), np.array(fake)


def main():
    need_data()
    plt = setup_plot_style()
    df = summarize_sessions(read_excluded())
    results = []

    # ---------- H1 / H2 ----------
    for name, col, text in (("H1", "gsr_delta", "难度越高，gsr_delta 越高"), ("H2", "q1", "难度越高，主观紧张越高")):
        d = per_person_direction(df, col)
        yes = [p for p, r in d.items() if r > 0]
        full = df.groupby("pid").filter(lambda g: g["level"].nunique() == 3)
        note = ""
        if full["pid"].nunique() >= 3:
            wide = full.pivot(index="pid", columns="level", values=col)
            note = f"；Friedman 检验 p = {friedmanchisquare(*[wide[c] for c in wide.columns]).pvalue:.3f}（{len(wide)} 人有完整 3 档，仅供参考）"
        results.append(dict(hypothesis=name, prediction=text, evidence=f"{len(yes)}/{len(d)} 人上升（{', '.join(yes)}）{note}",
                            verdict=verdict(len(yes), len(d))))

    # ---------- H3 放弃效应 ----------
    top = df[df["level"] == 5]
    gave_up = top[(top["gsr_late"] < top["gsr_mid"] - 0.05) & (top["q6_late"] < top["q6_mid"])]
    results.append(dict(hypothesis="H3", prediction="5 档后段紧张反而下降（放弃效应）",
                        evidence=f"{len(gave_up)}/{len(top)} 人后段皮肤电和自评都下降（{', '.join(gave_up['pid']) or '无'}）",
                        verdict=verdict(len(gave_up), len(top))))

    # ---------- H4 失误后起浪 ----------
    grid, real, fake = event_related(df)
    m_real, m_fake = real.mean(0), fake.mean(0)
    after_mask = (grid > 0) & (grid <= 6)
    peak_i = np.argmax(np.where(after_mask, m_real, -np.inf))
    win = (grid >= 2) & (grid <= 5)
    p_h4 = ttest_ind(real[:, win].mean(1), fake[:, win].mean(1), equal_var=False).pvalue
    results.append(dict(hypothesis="H4", prediction="miss 后 1–5 秒皮肤电起浪",
                        evidence=f"{len(real)} 次孤立 miss 平均：miss 后 {grid[peak_i]:.1f} 秒到峰（+{m_real[peak_i]:.3f}）；"
                                 f"2–5 秒窗口和随机时间点比 t 检验 p = {p_h4:.4f}",
                        verdict="支持" if p_h4 < 0.05 and 1 <= grid[peak_i] <= 5 else "不确定"))

    # ---------- H5 顺序效应：先减去"同一难度的平均"，再按第几场比 ----------
    df["gsr_resid"] = df["gsr_delta"] - df.groupby("level")["gsr_delta"].transform("mean")
    by_block = df.groupby("block")["gsr_resid"].mean()
    drop = by_block.iloc[-1] - by_block.iloc[0]
    results.append(dict(hypothesis="H5", prediction="越后面的场次 gsr_delta 越低（顺序效应）",
                        evidence="去掉难度影响后，第 1/2/3 场平均差：" + " / ".join(f"{v:+.3f}" for v in by_block) +
                                 "（5 人做不到完全平衡，只能看趋势）",
                        verdict="可能存在" if drop < -0.03 else "没看到"))

    res = pd.DataFrame(results)
    res.to_csv(OUT / "03_hypotheses.csv", index=False)
    md = ["| 假说 | 预测 | 证据 | 判断 |", "|---|---|---|---|"] + \
         [f"| {r.hypothesis} | {r.prediction} | {r.evidence} | **{r.verdict}** |" for r in res.itertuples()]
    (OUT / "03_hypotheses.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))

    # ---------- 图 ----------
    fig, axes = plt.subplots(2, 3, figsize=(14, 8), layout="constrained")
    for ax, col, title in ((axes[0, 0], "gsr_delta", "H1 难度 → 皮肤电（每人一条线）"),
                           (axes[0, 1], "q1", "H2 难度 → 主观紧张 Q1（每人一条线）")):
        for i, (pid, g) in enumerate(df.sort_values("level").groupby("pid")):
            y = g[col] + (i - 2) * 0.04 if col == "q1" else g[col]      # 分数是整数，稍微错开免得线叠在一起
            ax.plot(g["level"], y, "-o", color=PERSON_COLOR[pid], ms=6)
            ax.annotate(pid, (g["level"].iloc[-1], y.iloc[-1]), xytext=(6, 0), textcoords="offset points",
                        va="center", fontsize=9)
        ax.set(title=title, xlabel="难度档位", xticks=[1, 3, 5])
    ax = axes[0, 2]
    for pid, g in top.groupby("pid"):
        ax.plot([0, 1], [g["gsr_mid"].iloc[0], g["gsr_late"].iloc[0]], "-o", color=PERSON_COLOR[pid], ms=6)
        ax.annotate(pid, (1, g["gsr_late"].iloc[0]), xytext=(6, 0), textcoords="offset points", va="center", fontsize=9)
    ax.set(title="H3 5 档：中段 → 后段的皮肤电", xticks=[0, 1], xticklabels=["中段", "后段"], xlim=(-0.2, 1.3))
    ax = axes[1, 0]
    ax.plot(grid, m_fake, color=MUTED, label="随机时间点（对照）")
    ax.plot(grid, m_real, color=TENSE_COLOR, label=f"miss（{len(real)} 次）")
    ax.axvline(0, color="black", lw=0.8)
    ax.set(title="H4 miss 前后皮肤电的平均变化", xlabel="相对 miss 的秒数", ylabel="gsr_delta 变化")
    ax.legend(frameon=False)
    ax = axes[1, 1]
    ax.bar(by_block.index, by_block.values, color=CALM_COLOR, width=0.5)
    ax.axhline(0, color="black", lw=0.8)
    ax.set(title="H5 第几场（已去掉难度影响）", xlabel="第几场", ylabel="gsr_delta 比同难度平均高多少", xticks=[1, 2, 3])
    axes[1, 2].axis("off")
    axes[1, 2].text(0, 1, "结论（判断规则：≥80% 的人同方向 = 支持）\n\n" +
                    "\n".join(f"{r.hypothesis}  {r.verdict}" for r in res.itertuples()),
                    va="top", fontsize=12, transform=axes[1, 2].transAxes)
    fig.savefig(OUT / "03_hypotheses.png")
    print("\n图：outputs/03_hypotheses.png   表：03_hypotheses.csv / 03_hypotheses.md")
    print("现在可以打开 fake_data/_TRUTH.md 对答案了：流程找到的，和埋进去的一样吗？")
    print("下一步：python model_lab/04_compare_models.py")


if __name__ == "__main__":
    main()
