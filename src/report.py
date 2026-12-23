"""report.py：把統計結果畫成圖（matplotlib），存成 png。"""

# 處理資料夾
import os

# 畫圖套件
import matplotlib
matplotlib.use("Agg")                          # 不開視窗，直接存檔
# 真正用來畫圖的部分，取短名 plt
import matplotlib.pyplot as plt
# 數字陣列，取短名 np
import numpy as np
# 用來設定字型
from pylab import mpl

mpl.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "SimHei"]   # 中文字型
# 讓負號可以正常顯示
mpl.rcParams["axes.unicode_minus"] = False


def plot_hourly(summary, path):
    """畫「每個小時的入侵次數」長條圖。回傳存檔路徑；沒有資料回傳 None。"""
    # 沒有資料就不畫圖
    if summary["total"] == 0:
        # 回傳 None 代表沒有畫
        return None
    # 產生 0~23，沒有入侵的小時補 0
    hours = np.arange(24)
    # 0~23 每個小時各查一次次數，做成 list
    counts = [summary["by_hour"].get(h, 0) for h in hours]
    # 開一張新圖，寬 9 高 4 英寸
    plt.figure(figsize=(9, 4))
    # 0.7 是長條寬度，color="r" 是紅色
    plt.bar(hours, counts, 0.7, color="r")
    # x 軸每個小時都標出來
    plt.xticks(hours)
    # 圖的標題
    plt.title("每小時入侵次數")
    # x 軸說明
    plt.xlabel("時（0~23）")
    # y 軸說明
    plt.ylabel("次數")
    # 只畫水平格線，比較好對照
    plt.grid(axis="y")
    # 存檔，並把結果回傳
    return save(path)


def plot_daily(stats, path):
    """畫「每天距離的平均／最小／最大」折線圖。回傳存檔路徑；沒有資料回傳 None。"""
    # 沒有資料
    if len(stats) == 0:
        # 不畫圖
        return None
    # 日期由早到晚排好，再用 0、1、2... 當 x 座標
    days = sorted(stats)
    # 例如 3 天就是 0、1、2
    x = np.arange(len(days))
    # 把每天的平均、最小、最大各整理成一個 list
    means = [stats[d]["mean"] for d in days]
    # 每天的最小距離
    mins = [stats[d]["min"] for d in days]
    # 每天的最大距離
    maxs = [stats[d]["max"] for d in days]
    # 開一張新圖
    plt.figure(figsize=(9, 4))
    # "-o" 實線加圓點、"g--" 綠色虛線、"y:" 黃色點線
    plt.plot(x, means, "-o", label="平均")
    # 最近的距離
    plt.plot(x, mins, "g--", label="最近")
    # 最遠的距離
    plt.plot(x, maxs, "y:", label="最遠")
    # 把最小到最大之間塗上淡綠色
    plt.fill_between(x, mins, maxs, color="green", alpha=0.1)
    # x 軸的 0、1、2... 改成顯示日期
    plt.xticks(x, days)
    # 圖的標題
    plt.title("每日偵測距離統計")
    # y 軸說明
    plt.ylabel("距離（cm）")
    plt.legend(loc="upper left", bbox_to_anchor=(1, 1))   # 圖例放到圖外，不擋到線
    # 畫格線
    plt.grid()
    # 存檔，並把結果回傳
    return save(path)


def save(path):
    """把目前的圖存成 png 並關掉。回傳路徑；存檔失敗回傳 None。"""
    # 存檔可能失敗
    try:
        # 資料夾不存在就先建立
        folder = os.path.dirname(path)
        # 有資料夾才需要建立
        if folder != "":
            # 已經存在也不會出錯
            os.makedirs(folder, exist_ok=True)
        # bbox_inches="tight" 會把多餘的白邊去掉
        plt.savefig(path, bbox_inches="tight")
        # 成功就回傳檔案位置
        return path
    # 例如沒有權限或磁碟滿了
    except OSError as e:
        # 印出原因
        print(f"⚠ 存圖失敗：{e}")
        # 回傳 None 代表失敗
        return None
    # 不管有沒有存成功都關掉圖，避免佔用記憶體
    finally:
        # 關閉這張圖
        plt.close()
