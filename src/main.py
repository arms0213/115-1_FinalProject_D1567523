"""main.py：書桌入侵警戒砲台 — 電腦端主程式（文字選單）。

執行方式：
    cd src
    uv sync
    uv run main.py
"""

import random
import sys
from datetime import datetime, timedelta

import config
import mqtt_link
import report
import storage


def ask_int(prompt, low, high):
    """請使用者輸入 low~high 之間的整數，輸入錯誤就一直重問。回傳輸入的整數。"""
    # 一直問，直到輸入正確才 return 離開
    while True:
        # .strip() 去掉前後的空白
        text = input(prompt).strip()
        try:
            # 輸入 abc 這類文字時，int() 會發生 ValueError
            value = int(text)
        except ValueError:
            print(f"  請輸入數字（{low}~{high}）")
            # 回到迴圈開頭，重新問一次
            continue
        # 是數字，還要在範圍內才算對
        if low <= value <= high:
            return value
        print(f"  超出範圍，請輸入 {low}~{high}")


def show_menu():
    """印出主選單。"""
    print()
    # "=" * 40 就是把等號重複 40 次
    print("=" * 40)
    print("   書桌入侵警戒砲台　電腦端")
    print(f"   Broker：{config.BROKER}")
    print("=" * 40)
    print(" 1. 開始監看並記錄")
    print(" 2. 查看入侵統計")
    print(" 3. 遠端指令（切模式／靜音／警戒距離）")
    print(" 4. 產生統計圖")
    print(" 5. 產生示範資料（沒有硬體時測試用）")
    print(" 0. 離開")


def do_monitor():
    """選單 1：監看幾秒，並把資料寫進 csv。"""
    # 先問秒數，再交給 mqtt_link 監看，回傳存了幾筆
    seconds = ask_int("要監看幾秒？(10~3600)：", 10, 3600)
    saved = mqtt_link.monitor(seconds)
    print(f"這次共記錄 {saved} 筆狀態，存在 {config.STATUS_CSV}")


def do_summary():
    """選單 2：讀 csv，印出入侵統計。"""
    # 先讀檔，再統計；讀檔和計算都在 storage.py
    alerts = storage.load_csv(config.ALERT_CSV)
    summary = storage.summarize_alerts(alerts)
    print(f"\n入侵總次數：{summary['total']} 次")
    # 沒有資料就不往下算
    if summary["total"] == 0:
        return
    # :.1f = 顯示到小數第 1 位，:.2f = 第 2 位
    print(f"最近距離：{summary['nearest']:.1f} cm")
    print(f"平均距離：{summary['avg_dist']:.2f} cm")
    print("\n每天次數：")
    # sorted 讓日期由早到晚；:3d = 數字佔 3 格，對齊比較好看
    for day in sorted(summary["by_day"]):
        print(f"  {day}：{summary['by_day'][day]:3d} 次")
    # 在 by_hour 裡，找出「次數」最多的那個小時
    busiest = max(summary["by_hour"], key=summary["by_hour"].get)
    print(f"最常被入侵的時段：{busiest:02d}:00~{busiest:02d}:59"
          f"（{summary['by_hour'][busiest]} 次）")

    # 遞迴二分搜尋：今天開始的第一筆在哪裡 → 算出今天有幾次
    today = datetime.now().strftime("%Y-%m-%d")
    # 總筆數 - 今天第一筆的位置 = 今天的次數
    first = storage.find_first_after(alerts, today)
    print(f"今天（{today}）的入侵：{len(alerts) - first} 次")

    statuses = storage.load_csv(config.STATUS_CSV)
    stats = storage.daily_distance_stats(statuses)
    if len(stats) > 0:
        print("\n每日偵測距離（平均／最近／最遠）：")
        for day in sorted(stats):
            s = stats[day]
            print(f"  {day}：{s['mean']:6.2f} / {s['min']:5.1f} / {s['max']:5.1f} cm"
                  f"（{s['n']} 筆）")


def do_command():
    """選單 3：選一個指令送給 ESP32。"""
    print(" 1. 掃描  2. 警戒追蹤  3. 手動遙控  4. 停止")
    print(" 5. 靜音  6. 開聲音    7. 改警戒距離")
    # 把選項轉成 ESP32 看得懂的指令文字
    choice = ask_int("請選擇 (1~7)：", 1, 7)
    # 1~4 都是切換模式，直接查 config.MODES
    if choice <= 4:
        command = "mode=" + config.MODES[str(choice)]
    elif choice == 5:
        command = "mute=1"
    elif choice == 6:
        command = "mute=0"
    else:
        cm = ask_int("警戒距離幾公分？(10~80)：", 10, 80)
        command = f"lock={cm}"
    # 送出成功會回傳 True
    if mqtt_link.send_command(command):
        print(f"✅ 已送出指令：{command}")
    else:
        print("❌ 指令送不出去，請檢查網路")


def do_report():
    """選單 4：畫統計圖存成 png。"""
    # 先算好統計，再交給 report 畫圖
    summary = storage.summarize_alerts(storage.load_csv(config.ALERT_CSV))
    stats = storage.daily_distance_stats(storage.load_csv(config.STATUS_CSV))
    files = [report.plot_hourly(summary, config.DATA_DIR + "/hourly.png"),
             report.plot_daily(stats, config.DATA_DIR + "/daily.png")]
    # 沒有資料的圖會回傳 None，要跳過
    for f in files:
        if f is not None:
            print(f"已存圖：{f}")
    if files == [None, None]:
        print("還沒有資料可以畫圖（可以先用選單 5 產生示範資料）")


def do_demo_data():
    """選單 5：產生 3 天份的假資料，沒有硬體時也能測試統計和畫圖。"""
    # random 產生的是假資料，只用來測試統計和畫圖
    days = ask_int("要產生幾天的資料？(1~7)：", 1, 7)
    # 往前推 days - 1 天，最後一天就是今天
    start = datetime.now() - timedelta(days=days - 1)
    count = 0
    # 外層：一天一天產生
    for d in range(days):
        day = (start + timedelta(days=d)).strftime("%Y-%m-%d")
        times = []
        # 內層：每天隨機 3~8 次入侵
        for i in range(random.randint(3, 8)):
            hour = random.choice([8, 12, 13, 18, 19, 20, 21, 22])
            times.append(f"{day} {hour:02d}:{random.randint(0, 59):02d}:{random.randint(0, 59):02d}")
        times.sort()                           # 依時間排好，二分搜尋才找得到
        for t in times:
            count += 1
            # 角度是 3 的倍數，距離 12~39 公分（小於警戒距離 40）
            alert = {"angle": random.randint(0, 60) * 3, "dist": random.randint(12, 39), "count": count}
            storage.append_csv(config.ALERT_CSV, storage.make_record(alert, config.ALERT_FIELDS, t),
                               config.ALERT_FIELDS)
        # 每天再產生 60 筆狀態紀錄
        for i in range(60):
            t = f"{day} {random.randint(0, 23):02d}:{random.randint(0, 59):02d}:00"
            status = {"mode": "track", "dist": random.randint(15, 99), "angle": 90, "tilt": 90,
                      "locked": False, "laser": 0, "intrusions": count}
            storage.append_csv(config.STATUS_CSV, storage.make_record(status, config.STATUS_FIELDS, t),
                               config.STATUS_FIELDS)
    print(f"已產生 {days} 天、{count} 筆入侵示範資料")
    print("⚠ 示範資料和真的紀錄混在同一個檔案，正式記錄前請刪掉 data 資料夾")


def main():
    """主程式：顯示選單、依照選擇執行。"""
    # 用 dict 把數字對應到函式，就不用寫一長串 if / elif
    actions = {1: do_monitor, 2: do_summary, 3: do_command, 4: do_report, 5: do_demo_data}
    while True:
        show_menu()
        choice = ask_int("請選擇 (0~5)：", 0, 5)
        if choice == 0:
            print("再見！")
            break
        try:
            # 取出對應的函式，加上 () 執行
            actions[choice]()
        # 按 Ctrl+C 只取消目前的功能，不會離開程式
        except KeyboardInterrupt:
            print("\n已取消，回到選單")


# 直接執行這個檔案才會跑 main()；被別的檔案 import 時不會跑
if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # Windows 終端機也能正常印中文和符號
    main()
