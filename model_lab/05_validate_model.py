#!/usr/bin/env python3
"""
05_validate_model.py — 挑一个模型，认真"体检"：它对每个人都准吗？它学到了什么？传感器掉了还行不行？

四项检查：
  1. 每个人分开打分（留一人）：平均分会把"对某个人完全不准"藏起来
  2. 混淆矩阵：错的时候，是把紧张认成不紧张（漏报），还是反过来（误报）？
  3. 看懂模型：逻辑回归的权重、决策树的 if-else 规则——和 M1/M2 人定的规则比一比
  4. 鲁棒性：心率传感器掉了、只剩皮肤电、皮肤电噪声变大、加上游戏表现特征——分数掉多少？

用法：python model_lab/05_validate_model.py                    （默认：逻辑回归 + 个人标准化）
      python model_lab/05_validate_model.py --model tree --norm raw
"""
import argparse

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, confusion_matrix
from sklearn.model_selection import LeaveOneGroupOut, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text

from common import (CALM_COLOR, OUT, PERF_FEATURES, PERSON_COLOR, PHYSIO_FEATURES, TENSE_COLOR, build_window_table,
                    need_data, personal_normalize, read_excluded, setup_plot_style)

MODELS = {
    "logreg": lambda: make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000)),
    "tree": lambda: DecisionTreeClassifier(max_depth=3, class_weight="balanced", random_state=0),
}


def loso(model_name, X, y, groups):
    return cross_val_predict(MODELS[model_name](), X, y, cv=LeaveOneGroupOut(), groups=groups)


def per_person(y, pred, groups):
    return {g: balanced_accuracy_score(y[groups == g], pred[groups == g]) if len(set(y[groups == g])) > 1
            else (y[groups == g] == pred[groups == g]).mean() for g in sorted(set(groups))}


def main():
    ap = argparse.ArgumentParser(description="一个模型的完整体检")
    ap.add_argument("--model", choices=MODELS, default="logreg")
    ap.add_argument("--norm", choices=["personal", "raw"], default="personal", help="是否做个人标准化")
    args = ap.parse_args()
    need_data()

    windows = build_window_table(read_excluded())
    all_feats = PHYSIO_FEATURES + PERF_FEATURES

    def table(features, norm=args.norm, transform=None):
        df = windows.copy()
        if transform:
            df = transform(df)
        if norm == "personal":
            df = personal_normalize(df, features)
        df = df[df["level"] > 0].reset_index(drop=True)
        return df[features].to_numpy(), df["label"].to_numpy(), df["participant_id"].to_numpy()

    # ---------- 1 & 2：每个人分开打分 + 混淆矩阵（原始 vs 个人标准化 都算，方便对比） ----------
    X, y, g = table(PHYSIO_FEATURES)
    pred = loso(args.model, X, y, g)
    Xr, yr, gr = table(PHYSIO_FEATURES, norm="raw")
    pred_raw = loso(args.model, Xr, yr, gr)
    pp, pp_raw = per_person(y, pred, g), per_person(yr, pred_raw, gr)
    print(f"模型：{args.model}   特征处理：{args.norm}   验证：留一人\n")
    print("1) 每个人的 balanced accuracy（这个人完全没参与训练）")
    print("   受试者   原始特征   个人标准化")
    for pid in pp:
        print(f"   {pid}      {pp_raw[pid]:.2f}       {pp[pid]:.2f}")
    print(f"   平均     {np.mean(list(pp_raw.values())):.2f}       {np.mean(list(pp.values())):.2f}")
    worst = min(pp, key=pp.get)
    print(f"   → 最难的是 {worst}。平均分看起来不错，但对 {worst} 这样的玩家，游戏会经常判断错。\n")

    cm = confusion_matrix(y, pred)
    print("2) 混淆矩阵（行 = 真实，列 = 模型判断）")
    print(f"               判不紧张  判紧张\n   真不紧张     {cm[0, 0]:5d}   {cm[0, 1]:5d}   ← 误报：没紧张却降难度\n"
          f"   真紧张       {cm[1, 0]:5d}   {cm[1, 1]:5d}   ← 漏报：紧张了却没反应\n"
          "   想一想：对游戏来说，误报和漏报哪个更糟？\n")

    # ---------- 3：看懂模型 ----------
    print("3) 模型学到了什么（用全部数据训练一次）")
    lr = MODELS["logreg"]().fit(X, y)
    coefs = sorted(zip(PHYSIO_FEATURES, lr[-1].coef_[0]), key=lambda kv: -abs(kv[1]))
    print("   逻辑回归的权重（已标准化，可以直接比大小；正 = 越大越紧张）：")
    for f, c in coefs:
        print(f"     {f:16s} {c:+.2f}")
    print("   对比 M2 人定权重：gsr_delta +0.4, gsr_slope +0.2, hr_delta +0.3, rmssd -0.1")
    tree = MODELS["tree"]().fit(X, y)
    print("   决策树的规则（class 1 = 紧张）：")
    print("     " + export_text(tree, feature_names=PHYSIO_FEATURES, decimals=2).replace("\n", "\n     "))

    # ---------- 4：鲁棒性 ----------
    noisy = lambda df: df.assign(**{c: df[c] + np.random.default_rng(0).normal(0, df[c].std(), len(df))
                                    for c in ["gsr_delta_mean", "gsr_slope_mean"]})
    checks = [("全部生理特征（对照）", PHYSIO_FEATURES, None),
              ("心率传感器掉了（去掉 hr / rmssd）", [f for f in PHYSIO_FEATURES if not f.startswith(("hr", "rmssd"))], None),
              ("只用心率和 HRV", ["hr_delta_mean", "rmssd_mean"], None),
              ("皮肤电噪声加倍", PHYSIO_FEATURES, noisy),
              ("生理 + 游戏表现（miss_per_s）", all_feats, None)]
    print("4) 鲁棒性（留一人 balanced accuracy）")
    rob = []
    for name, feats, tf in checks:
        Xc, yc, gc = table(feats, transform=tf)
        score = balanced_accuracy_score(yc, loso(args.model, Xc, yc, gc))
        rob.append((name, score))
        print(f"   {name:28s} {score:.2f}")

    # ---------- 图 ----------
    plt = setup_plot_style()
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), layout="constrained")
    ax = axes[0]
    pids = list(pp)
    x = np.arange(len(pids))
    ax.bar(x - 0.2, [pp_raw[p] for p in pids], 0.38, color=CALM_COLOR, label="原始特征")
    ax.bar(x + 0.2, [pp[p] for p in pids], 0.38, color=TENSE_COLOR, label="个人标准化")
    ax.axhline(0.5, color="black", lw=0.8, ls="--")
    ax.set(xticks=x, xticklabels=pids, ylim=(0, 1.05), ylabel="balanced accuracy",
           title=f"每个人分开打分（{args.model}，留一人）")
    for tick, pid in zip(ax.get_xticklabels(), pids):
        tick.set_color(PERSON_COLOR.get(pid, "black"))
    ax.legend(frameon=False, loc="lower right")
    ax = axes[1]
    names, scores = zip(*rob)
    ax.barh(np.arange(len(rob))[::-1], scores, color=[CALM_COLOR] + [TENSE_COLOR] * (len(rob) - 1), height=0.55)
    for yi, v in zip(np.arange(len(rob))[::-1], scores):
        ax.text(v + 0.01, yi, f"{v:.2f}", va="center", fontsize=9)
    ax.axvline(0.5, color="black", lw=0.8, ls="--")
    ax.set_yticks(np.arange(len(rob))[::-1], names)
    ax.set(xlim=(0.3, 1.05), xlabel="balanced accuracy", title="鲁棒性：传感器出问题时还剩多少")
    fig.savefig(OUT / f"05_validate_{args.model}_{args.norm}.png")
    pd.DataFrame(rob, columns=["check", "balanced_accuracy"]).to_csv(OUT / f"05_robustness_{args.model}_{args.norm}.csv", index=False)
    print(f"\n图：outputs/05_validate_{args.model}_{args.norm}.png")
    print("下一步：python model_lab/06_export_and_replay.py")


if __name__ == "__main__":
    main()
