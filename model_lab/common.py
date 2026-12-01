#!/usr/bin/env python3
"""
common.py — model_lab 所有脚本共用的路径、常量、读取函数、画图设置。

model_lab 是"假数据演练室"：用 01 脚本造一份和真实实验 1 一模一样格式的假数据，
再把 检查数据 → 检验假说 → 训练模型 → 验证模型 → 导出给游戏 整条流程走一遍。
假数据的"标准答案"写在 fake_data/_TRUTH.md，可以拿来核对我们的分析有没有找对。
"""
import pathlib
import sys

import numpy as np
import pandas as pd

if hasattr(sys.stdout, "reconfigure"):  # Windows 控制台默认编码可能打不出中文
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

LAB = pathlib.Path(__file__).resolve().parent
DATA = LAB / "fake_data"                 # 01 生成；结构仿照 experiment/data_gathering/
SESSIONS_DIR = DATA / "sessions"
OUT = LAB / "outputs"                    # 02–06 的图和表都写这里，随时可删掉重跑

FS = 10              # bio.csv 是 10 Hz
CALIB_S = 30         # 每场开头 30 秒静坐校准
LEVELS = [1, 3, 5]   # 实验 1 的三个固定档位（条件 A / B / C）

# 每个受试者固定一个颜色（所有图里同一个人永远同一个颜色）
PERSON_COLOR = {"P01": "#2a78d6", "P02": "#eb6834", "P03": "#1baf7a",
                "P04": "#eda100", "P05": "#e87ba4"}
# 档位是有顺序的量：同一个蓝色由浅到深
LEVEL_COLOR = {0: "#b7d3f6", 1: "#86b6ef", 3: "#2a78d6", 5: "#104281"}
CALM_COLOR, TENSE_COLOR, MUTED = "#2a78d6", "#eb6834", "#8a8984"

CJK_FONT_CANDIDATES = ["PingFang SC", "Hiragino Sans GB", "Heiti SC", "Arial Unicode MS",
                       "Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "WenQuanYi Micro Hei"]


def setup_plot_style():
    import logging
    import matplotlib
    matplotlib.use("Agg")
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)   # 不打印找字体的警告                # 只存图不弹窗，命令行里跑最稳
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    installed = {f.name for f in font_manager.fontManager.ttflist}
    plt.rcParams["font.sans-serif"] = [n for n in CJK_FONT_CANDIDATES if n in installed] + ["DejaVu Sans"]
    plt.rcParams.update({"font.family": "sans-serif", "axes.unicode_minus": False,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.alpha": 0.25, "lines.linewidth": 1.4,
                         "figure.dpi": 110, "savefig.bbox": "tight"})
    return plt


def need_data():
    if not (DATA / "sessions.csv").exists():
        sys.exit("还没有假数据：先运行  python model_lab/01_make_fake_data.py")
    OUT.mkdir(exist_ok=True)


def load_tables():
    """读三张表：sessions.csv（10 列标签）、questionnaire.csv（每场问卷）、participants.csv。"""
    sessions = pd.read_csv(DATA / "sessions.csv")
    quest = pd.read_csv(DATA / "questionnaire.csv")
    people = pd.read_csv(DATA / "participants.csv")
    return sessions, quest, people


def load_bio(session_id: str) -> pd.DataFrame:
    """读一场 bio.csv；加 t_s（从这场开始算的秒数）；-1 无效值换成 NaN。"""
    bio = pd.read_csv(SESSIONS_DIR / session_id / "bio.csv")
    for col in ["hr", "hr_p", "hr_e", "hr_m", "rmssd_p", "rmssd_e"]:
        bio[col] = bio[col].where(bio[col] >= 0, np.nan)
    bio["t_s"] = (bio["t"] - bio["t"].iloc[0]) / 1000.0
    return bio


def play_part(bio: pd.DataFrame) -> pd.DataFrame:
    """只要校准完成之后的部分（quality 的 bit2 = 1）。校准失败的场次会返回空表。"""
    return bio[(bio["quality"] & 4) > 0].copy()


def load_game_log(file_name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / "game_logs" / file_name)


# ---------------------------------------------------------------------------
# 特征：把一长段 10 Hz 数据切成"窗口"，每个窗口算几个数字（04 / 05 / 06 共用）
# ---------------------------------------------------------------------------
PHYSIO_FEATURES = ["gsr_delta_mean", "gsr_slope_mean", "gsr_delta_std", "scr_count",
                   "hr_delta_mean", "rmssd_mean"]
PERF_FEATURES = ["miss_per_s"]           # 表现特征：来自游戏日志（只用生理 vs 生理 + 表现）


def scr_peaks(gsr_delta: np.ndarray, min_rise: float = 0.015) -> np.ndarray:
    """找皮肤电的"小浪"（SCR）：先 1 秒平滑，再找比两边高出 min_rise 以上的峰。返回峰所在的下标。"""
    from scipy.signal import find_peaks
    smooth = pd.Series(gsr_delta).rolling(FS, center=True, min_periods=1).mean().to_numpy()
    peaks, _ = find_peaks(smooth, prominence=min_rise, distance=FS)
    return peaks


def make_windows(bio: pd.DataFrame, misses_s: np.ndarray, win_s: float = 10, step_s: float = 2) -> pd.DataFrame:
    """滑动窗口：窗口 win_s 秒，每次往前挪 step_s 秒。bio 只放校准完成后的部分。
    misses_s = 这场所有 miss 的时间（秒，和 bio 的 t_s 同一个时间轴）。"""
    t = bio["t_s"].to_numpy()
    peak_t = t[scr_peaks(bio["gsr_delta"].to_numpy())]
    rows = []
    for start in np.arange(t[0], t[-1] - win_s, step_s):
        w = bio[(t >= start) & (t < start + win_s)]
        rows.append({
            "t_start": start, "t_center": start + win_s / 2,
            "gsr_delta_mean": w["gsr_delta"].mean(), "gsr_slope_mean": w["gsr_slope"].mean(),
            "gsr_delta_std": w["gsr_delta"].std(),
            "scr_count": int(((peak_t >= start) & (peak_t < start + win_s)).sum()),
            "hr_delta_mean": w["hr_delta"].where(w["hr"].notna()).mean(),
            "rmssd_mean": w["rmssd_p"].mean(), "acc_max": w["acc"].max(),
            "miss_per_s": ((misses_s >= start) & (misses_s < start + win_s)).sum() / win_s,
        })
    return pd.DataFrame(rows)


def build_window_table(excluded: set[str], win_s: float = 10, step_s: float = 2) -> pd.DataFrame:
    """把所有合格场次切成窗口，并贴上标签：
    - 游戏场：按窗口落在歌的前/中/后哪一段，取问卷 q6 那一段的紧张分（1–5）
    - 静坐场：紧张分记 1
    - label：≥4 → 1（紧张），≤2 → 0（不紧张），3 分的窗口不要（太模糊）"""
    sessions, quest, _ = load_tables()
    quest = quest.set_index("session_id")
    all_rows = []
    for sid in sessions["session_id"]:
        if sid in excluded:
            continue
        bio = play_part(load_bio(sid))
        if bio.empty:
            continue
        song_start = bio["t_s"].iloc[0]
        misses = np.array([])
        if sid in quest.index:
            log = load_game_log(quest.loc[sid, "game_log_file"])
            misses = log.loc[log.event_type == "miss", "game_time_ms"].to_numpy() / 1000 + song_start
        win = make_windows(bio, misses, win_s, step_s)
        win["session_id"] = sid
        win["participant_id"] = sid.split("_")[3]
        if sid in quest.index:
            q = quest.loc[sid]
            song_len = bio["t_s"].iloc[-1] - song_start
            third = np.clip(((win["t_center"] - song_start) / song_len * 3).astype(int), 0, 2)
            win["tension_seg"] = np.choose(third, [q["q6_early"], q["q6_mid"], q["q6_late"]])
            win["level"], win["block"] = q["level"], q["block"]
        else:
            win["tension_seg"], win["level"], win["block"] = 1, 0, 0
        all_rows.append(win)
    df = pd.concat(all_rows, ignore_index=True)
    df = df[df["acc_max"] <= 0.8]                     # 运动闸门：手在动的窗口不判断
    df = df.dropna(subset=PHYSIO_FEATURES)
    df["label"] = np.where(df["tension_seg"] >= 4, 1, np.where(df["tension_seg"] <= 2, 0, -1))
    return df[df["label"] >= 0].reset_index(drop=True)


def personal_normalize(df: pd.DataFrame, features: list[str]) -> pd.DataFrame:
    """个人标准化：每个人的每个特征，都减去"他自己全部数据"的均值、除以他自己的标准差。
    结果的意思变成"比他自己平时高了几个标准差"——反应大的人和反应小的人从此可以放在一起比。
    代价：要先有这个人的一段数据（不需要标签）。放进游戏里 = 新玩家先玩一两首歌"热身"，攒够数据再开始判断。"""
    out = df.copy()
    out[features] = out[features].astype(float)        # scr_count 是整数，标准化后变小数
    for pid, rows in df.groupby("participant_id"):
        mu, sd = rows[features].mean(), rows[features].std().replace(0, np.nan).fillna(1.0)
        out.loc[rows.index, features] = (rows[features] - mu) / sd
    return out


def read_excluded() -> set[str]:
    path = OUT / "excluded.txt"
    if not path.exists():
        sys.exit("还没有排除名单：先运行  python model_lab/02_check_quality.py")
    return {line.split()[0] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}
