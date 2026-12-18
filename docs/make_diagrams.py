"""make_diagrams.py：用 matplotlib 畫出系統架構圖與爆炸圖（docs/*.png）。

執行方式（在 src 資料夾）：uv run ../docs/make_diagrams.py
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from pylab import mpl

mpl.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "SimHei"]
mpl.rcParams["axes.unicode_minus"] = False

HERE = os.path.dirname(os.path.abspath(__file__))


def box(ax, x, y, w, h, title, lines, color):
    """畫一個圓角方塊：粗體標題 + 下面幾行說明。"""
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.15",
                                fc=color, ec="#333333", lw=1.5))
    ax.text(x + w / 2, y + h - 0.32, title, ha="center", va="top", fontsize=13, weight="bold")
    for i, line in enumerate(lines):
        ax.text(x + w / 2, y + h - 0.85 - i * 0.38, line, ha="center", va="top", fontsize=9.5)


def arrow(ax, x1, y1, x2, y2, label, color="#333333", dy=0.18):
    """畫箭頭並在中間標文字。"""
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=18,
                                 lw=1.8, color=color))
    ax.text((x1 + x2) / 2, (y1 + y2) / 2 + dy, label, ha="center", va="bottom", fontsize=9, color=color)


def architecture():
    """圖 2：系統架構圖 ESP32 → WiFi → Broker:1883 → Node-RED:1880 / 電腦 Python。"""
    fig, ax = plt.subplots(figsize=(13, 6.2))
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 6.2)
    ax.axis("off")
    box(ax, 0.2, 2.2, 3.0, 3.4, "ESP32 砲台", ["MicroPython", "HC-SR04 超音波（感測）", "SG90 ×2 雲台（致動）",
        "雷射＋XY-MOS（致動）", "RGB 燈、蜂鳴器", "網頁伺服器 :80"], "#d9f2d9")
    box(ax, 4.6, 2.2, 3.0, 3.4, "MQTT Broker", ["mqtt.clearsky.idv.tw", "TCP 1883", "", "status  QoS0", "alert   QoS1",
        "online  QoS1 retain(LWT)", "cmd     QoS1"], "#fff2cc")
    box(ax, 9.4, 3.6, 3.4, 2.4, "Node-RED :1880", ["Dashboard /ui", "距離儀表、趨勢圖、", "入侵通知、遠端按鈕"], "#dae8fc")
    box(ax, 9.4, 0.3, 3.4, 2.6, "電腦 Python（uv）", ["src/main.py 文字選單", "記錄 csv、統計、", "matplotlib 統計圖"], "#e1d5e7")
    box(ax, 0.2, 0.2, 3.0, 1.4, "手機瀏覽器", ["連 ESP32 的 IP", "現場控制、解除雷射保險"], "#f8cecc")

    arrow(ax, 3.2, 4.4, 4.6, 4.4, "WiFi  publish\nstatus / alert / online")
    arrow(ax, 4.6, 3.2, 3.2, 3.2, "subscribe cmd", "#b85450", dy=-0.45)
    arrow(ax, 7.6, 4.8, 9.4, 5.0, "subscribe")
    arrow(ax, 9.4, 4.2, 7.6, 4.1, "publish cmd", "#b85450", dy=-0.45)
    arrow(ax, 7.6, 3.0, 9.4, 2.2, "subscribe")
    arrow(ax, 9.4, 1.2, 7.6, 2.5, "publish cmd", "#b85450", dy=-0.5)
    arrow(ax, 1.7, 1.6, 1.7, 2.2, "", "#b85450")
    ax.text(1.85, 1.85, "HTTP（區網）", fontsize=9, color="#b85450")
    ax.set_title("圖 2　系統架構圖", fontsize=15, weight="bold")
    fig.savefig(os.path.join(HERE, "architecture.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


def exploded():
    """圖 1：爆炸圖，由下往上拆開各層，標出零件、GPIO 與電壓。"""
    fig, ax = plt.subplots(figsize=(13, 9))
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 9)
    ax.axis("off")
    layers = [  # (y, 名稱, 顏色, 左側標籤, 右側接線)
        (0.4, "① 底座＋水平伺服馬達 SG90（pan）", "#cfe2f3", "左右轉 0~180°", "訊號 IO13｜電源 4×AA 6V｜GND 共地"),
        (2.0, "② 雲台支架 B／C（連接水平馬達擺臂）", "#d9d9d9", "塑膠支架", "—"),
        (3.6, "③ 俯仰伺服馬達 SG90（tilt）", "#cfe2f3", "上下 60~100°（可校正）", "訊號 IO14｜電源 4×AA 6V｜GND 共地"),
        (5.2, "④ 頂板 A（夾式平台）", "#d9d9d9", "塑膠頂板", "—"),
        (6.8, "⑤ HC-SR04 超音波＋雷射頭", "#d9ead3", "偵測 2~100 cm／紅點指示",
         "HC-SR04：Trig IO18｜Echo IO32（10K/20K 分壓 5V→3.3V）｜VCC 5V\n雷射：XY-MOS OUT+/OUT-｜TRIG IO27｜VIN 5V"),
    ]
    for y, name, color, left, right in layers:
        ax.add_patch(FancyBboxPatch((3.6, y), 4.6, 1.0, boxstyle="round,pad=0.02,rounding_size=0.1",
                                    fc=color, ec="#333333", lw=1.4))
        ax.text(5.9, y + 0.5, name, ha="center", va="center", fontsize=11, weight="bold")
        ax.text(3.4, y + 0.5, left, ha="right", va="center", fontsize=9.5, color="#555555")
        ax.text(8.4, y + 0.5, right, ha="left", va="center", fontsize=9)
        if y > 0.5:
            ax.annotate("", xy=(5.9, y - 0.6), xytext=(5.9, y), arrowprops=dict(arrowstyle="<->", ls="--", color="#999999"))
    # 旁邊的電路板
    ax.add_patch(FancyBboxPatch((0.2, 8.0), 12.6, 0.85, boxstyle="round,pad=0.02", fc="#fff2cc", ec="#333333"))
    ax.text(6.5, 8.42, "麵包板上：ESP32-WROOM-32E（USB 5V）｜RGB LED R23/G22/B21（各串 220Ω）｜蜂鳴器 IO25｜"
            "XY-MOS 模組｜左 + 軌 = 5V，右 + 軌 = 電池 6V，- 軌共地",
            ha="center", va="center", fontsize=9.5)
    ax.set_title("圖 1　雷射追蹤砲台爆炸圖（由下往上組裝）", fontsize=15, weight="bold", y=1.0)
    fig.savefig(os.path.join(HERE, "exploded_view.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    architecture()
    exploded()
    print("已產生 docs/architecture.png、docs/exploded_view.png")
