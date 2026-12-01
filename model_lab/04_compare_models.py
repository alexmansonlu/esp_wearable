#!/usr/bin/env python3
"""
04_compare_models.py — 同一份窗口数据，8 种模型，3 种验证方法，放在一张表里比。

数据：每 10 秒一个窗口（每 2 秒挪一格），每个窗口 6 个生理特征；
标签：问卷 Q6 前/中/后三段的紧张分，≥4 = 紧张(1)，≤2 = 不紧张(0)，3 分不用。
只用"游戏中"的窗口训练和打分——静坐时不紧张太好猜了，会把分数撑高；静坐窗口只拿来做个人标准化。

8 种模型（从"人定规则"到"电脑自己学"）：
  笨基线        永远猜人数最多的那一类——任何模型都必须打赢它
  M1 阈值       只看 gsr_delta_mean 一个数，超过某个值就算紧张（= 只有一层的决策树）
  M2 加权分数   人定权重：0.4×皮肤电 + 0.2×斜率 + 0.3×心率 − 0.1×HRV，阈值从训练数据里挑
  逻辑回归      电脑自己学"权重"——就是 M2，只是权重不是你拍脑袋定的
  决策树        电脑自己学"阈值规则"，最多 3 层，能打印成 if-else
  随机森林      很多棵决策树投票
  KNN           找最像的 15 个窗口，看它们多数是什么
  小神经网络    一层 16 个神经元的 MLP（ANN 最小的样子）

3 种验证方法：
  随机切分（错误示范）     同一个人、同一场、甚至重叠的窗口，一部分训练一部分测试 → 等于偷看答案
  留一人（原始特征）       用 4 个人训练，测第 5 个人，轮 5 次 → 这才是"换个新玩家还准不准"
  留一人（个人标准化）     同上，但每个人的特征先减去他自己静坐时的平均（common.personal_normalize）

指标：balanced accuracy（两类各自的准确率取平均；0.5 = 瞎猜）。
用法：python model_lab/04_compare_models.py              （--with-performance 加上游戏表现特征 miss_per_s）
"""
import argparse

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import LeaveOneGroupOut, StratifiedKFold, cross_val_predict
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from common import (CALM_COLOR, MUTED, OUT, PERF_FEATURES, PHYSIO_FEATURES, TENSE_COLOR, build_window_table,
                    need_data, personal_normalize, read_excluded, setup_plot_style)


class WeightedScore(BaseEstimator, ClassifierMixin):
    """M2：人定权重的加权分数。只从训练数据里学两样东西：每个特征的均值/标准差（做 z 分数）和阈值。"""
    WEIGHTS = {"gsr_delta_mean": 0.4, "gsr_slope_mean": 0.2, "hr_delta_mean": 0.3, "rmssd_mean": -0.1}

    def __init__(self, features=None):
        self.features = features

    def _score(self, X):
        X = pd.DataFrame(X, columns=self.features)
        return sum(w * (X[f] - self.mu_[f]) / self.sd_[f] for f, w in self.WEIGHTS.items())

    def fit(self, X, y):
        X = pd.DataFrame(X, columns=self.features)
        self.mu_, self.sd_ = X.mean(), X.std().replace(0, 1)
        self.classes_ = np.array([0, 1])
        s = self._score(X)
        cands = np.quantile(s, np.linspace(0.05, 0.95, 37))
        self.threshold_ = max(cands, key=lambda c: balanced_accuracy_score(y, (s > c).astype(int)))
        return self

    def predict(self, X):
        return (self._score(X) > self.threshold_).astype(int).to_numpy()


def make_models(features):
    only_gsr = ColumnTransformer([("gsr", "passthrough", [features.index("gsr_delta_mean")])])
    scaled = lambda m: make_pipeline(StandardScaler(), m)
    return {
        "笨基线（猜多数）": DummyClassifier(strategy="most_frequent"),
        "M1 阈值（只看皮肤电）": make_pipeline(only_gsr, DecisionTreeClassifier(max_depth=1)),
        "M2 加权分数（人定权重）": WeightedScore(features),
        "逻辑回归": scaled(LogisticRegression(class_weight="balanced", max_iter=1000)),
        "决策树（≤3 层）": DecisionTreeClassifier(max_depth=3, class_weight="balanced", random_state=0),
        "随机森林": RandomForestClassifier(n_estimators=200, max_depth=4, class_weight="balanced", random_state=0),
        "KNN（k=15）": scaled(KNeighborsClassifier(n_neighbors=15)),
        "小神经网络 MLP": scaled(MLPClassifier(hidden_layer_sizes=(16,), max_iter=3000, random_state=0)),
    }


def evaluate(model, X, y, groups, how):
    if how == "random":
        cv = StratifiedKFold(5, shuffle=True, random_state=0)
        pred = cross_val_predict(model, X, y, cv=cv)
    else:
        pred = cross_val_predict(model, X, y, cv=LeaveOneGroupOut(), groups=groups)
    return balanced_accuracy_score(y, pred)


def main():
    ap = argparse.ArgumentParser(description="8 种模型 × 3 种验证方法")
    ap.add_argument("--with-performance", action="store_true", help="加上游戏表现特征 miss_per_s（生理 + 表现）")
    args = ap.parse_args()
    need_data()
    features = PHYSIO_FEATURES + (PERF_FEATURES if args.with_performance else [])

    df = build_window_table(read_excluded())
    df.to_csv(OUT / "04_windows.csv", index=False)
    norm = personal_normalize(df, features)[df["level"] > 0].reset_index(drop=True)   # 先用全部数据标准化，再去掉静坐窗口
    df = df[df["level"] > 0].reset_index(drop=True)
    y, groups = df["label"].to_numpy(), df["participant_id"].to_numpy()
    print(f"窗口数：{len(df)}（紧张 {int(y.sum())} / 不紧张 {int((1 - y).sum())}），来自 {df['session_id'].nunique()} 场、"
          f"{df['participant_id'].nunique()} 人；特征：{', '.join(features)}")
    print("每一行要跑 3 次交叉验证，稍等几秒……\n")

    rows = []
    for name, model in make_models(features).items():
        r = dict(model=name,
                 random=evaluate(model, df[features].to_numpy(), y, groups, "random"),
                 loso_raw=evaluate(model, df[features].to_numpy(), y, groups, "loso"),
                 loso_norm=evaluate(model, norm[features].to_numpy(), y, groups, "loso"))
        rows.append(r)
        print(f"{name:16s}  随机切分 {r['random']:.2f}   留一人 {r['loso_raw']:.2f}   留一人+个人标准化 {r['loso_norm']:.2f}")
    res = pd.DataFrame(rows)
    suffix = "_perf" if args.with_performance else ""
    res.to_csv(OUT / f"04_model_comparison{suffix}.csv", index=False)

    plt = setup_plot_style()
    fig, ax = plt.subplots(figsize=(10, 6.5), layout="constrained")
    yy = np.arange(len(res))[::-1]
    for k, (col, color, label) in enumerate((("random", MUTED, "随机切分（偷看答案，虚高）"),
                                             ("loso_raw", CALM_COLOR, "留一人（原始特征）"),
                                             ("loso_norm", TENSE_COLOR, "留一人（个人标准化）"))):
        ax.barh(yy + (1 - k) * 0.27, res[col], height=0.25, color=color, label=label)
        for yi, v in zip(yy + (1 - k) * 0.27, res[col]):
            ax.text(v + 0.005, yi, f"{v:.2f}", va="center", fontsize=8, color="#52514e")
    ax.axvline(0.5, color="black", lw=0.8, ls="--")
    ax.text(0.5, yy[0] + 0.6, " 0.5 = 瞎猜", fontsize=9)
    ax.set_yticks(yy, res["model"])
    ax.set(xlim=(0.3, 1.05), xlabel="balanced accuracy", title="同一份数据，8 种模型 × 3 种验证方法" + ("（生理 + 表现）" if suffix else "（只用生理）"))
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.09), ncols=3)
    fig.savefig(OUT / f"04_model_comparison{suffix}.png")
    print(f"\n图：outputs/04_model_comparison{suffix}.png")
    print("看图回答三个问题：① 哪种验证方法的数字最高？为什么它是假的？② 个人标准化帮了谁？③ 复杂模型一定赢吗？")
    print("下一步：python model_lab/05_validate_model.py")


if __name__ == "__main__":
    main()
