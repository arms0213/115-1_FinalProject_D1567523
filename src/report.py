"""report.py：把統計結果畫成圖（matplotlib），存成 png。"""

import os

import matplotlib
matplotlib.use("Agg")                          # 不開視窗，直接存檔
import matplotlib.pyplot as plt
import numpy as np
from pylab import mpl

mpl.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "SimHei"]   # 中文字型
mpl.rcParams["axes.unicode_minus"] = False


def plot_hourly(summary, path):
    """畫「每個小時的入侵次數」長條圖。回傳存檔路徑；沒有資料回傳 None。"""
    if summary["total"] == 0:
        return None
    hours = np.arange(24)
    counts = [summary["by_hour"].get(h, 0) for h in hours]
    plt.figure(figsize=(9, 4))
    plt.bar(hours, counts, 0.7, color="r")
    plt.xticks(hours)
    plt.title("每小時入侵次數")
    plt.xlabel("時（0~23）")
    plt.ylabel("次數")
    plt.grid(axis="y")
    return save(path)


def plot_daily(stats, path):
    """畫「每天距離的平均／最小／最大」折線圖。回傳存檔路徑；沒有資料回傳 None。"""
    if len(stats) == 0:
        return None
    days = sorted(stats)
    x = np.arange(len(days))
    means = [stats[d]["mean"] for d in days]
    mins = [stats[d]["min"] for d in days]
    maxs = [stats[d]["max"] for d in days]
    plt.figure(figsize=(9, 4))
    plt.plot(x, means, "-o", label="平均")
    plt.plot(x, mins, "g--", label="最近")
    plt.plot(x, maxs, "y:", label="最遠")
    plt.fill_between(x, mins, maxs, color="green", alpha=0.1)
    plt.xticks(x, days)
    plt.title("每日偵測距離統計")
    plt.ylabel("距離（cm）")
    plt.legend(loc="upper left", bbox_to_anchor=(1, 1))   # 圖例放到圖外，不擋到線
    plt.grid()
    return save(path)


def save(path):
    """把目前的圖存成 png 並關掉。回傳路徑；存檔失敗回傳 None。"""
    try:
        folder = os.path.dirname(path)
        if folder != "":
            os.makedirs(folder, exist_ok=True)
        plt.savefig(path, bbox_inches="tight")
        return path
    except OSError as e:
        print(f"⚠ 存圖失敗：{e}")
        return None
    finally:
        plt.close()
