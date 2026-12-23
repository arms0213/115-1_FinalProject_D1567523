"""main.py：書桌入侵警戒砲台 — 電腦端主程式（文字選單）。

執行方式：
    cd src
    uv sync
    uv run main.py
"""

# 產生亂數，只有示範資料會用到
import random
# 用來設定終端機的文字編碼
import sys
# datetime = 日期時間，timedelta = 時間差
from datetime import datetime, timedelta

# 以下 4 個是自己寫的模組：設定
import config
# MQTT 連線和收送
import mqtt_link
# 畫統計圖
import report
# 存檔、讀檔、統計
import storage


def ask_int(prompt, low, high):
    """請使用者輸入 low~high 之間的整數，輸入錯誤就一直重問。回傳輸入的整數。"""
    # 一直問，直到輸入正確才 return 離開
    while True:
        # .strip() 去掉前後的空白
        text = input(prompt).strip()
        # try 裡面的程式出錯，會跳到 except
        try:
            # 輸入 abc 這類文字時，int() 會發生 ValueError
            value = int(text)
        # 輸入的不是整數
        except ValueError:
            # 告訴使用者該輸入什麼
            print(f"  請輸入數字（{low}~{high}）")
            # 回到迴圈開頭，重新問一次
            continue
        # 是數字，還要在範圍內才算對
        # 剛好在範圍內
        if low <= value <= high:
            # 輸入正確，回傳並結束函式
            return value
        # 是數字但超出範圍，迴圈會再問一次
        print(f"  超出範圍，請輸入 {low}~{high}")


def show_menu():
    """印出主選單。"""
    # 空一行，選單比較清楚
    print()
    # "=" * 40 就是把等號重複 40 次
    print("=" * 40)
    # 標題
    print("   書桌入侵警戒砲台　電腦端")
    # f-string：{ } 裡面會換成變數的內容
    print(f"   Broker：{config.BROKER}")
    # 標題下面的分隔線
    print("=" * 40)
    # 以下是 6 個選項
    print(" 1. 開始監看並記錄")
    # 選項 2
    print(" 2. 查看入侵統計")
    # 選項 3
    print(" 3. 遠端指令（切模式／靜音／警戒距離）")
    # 選項 4
    print(" 4. 產生統計圖")
    # 選項 5
    print(" 5. 產生示範資料（沒有硬體時測試用）")
    # 選項 0
    print(" 0. 離開")


def do_monitor():
    """選單 1：監看幾秒，並把資料寫進 csv。"""
    # 先問秒數，再交給 mqtt_link 監看，回傳存了幾筆
    # 秒數限制在 10 到 3600
    seconds = ask_int("要監看幾秒？(10~3600)：", 10, 3600)
    # 監看結束後，會回傳存了幾筆
    saved = mqtt_link.monitor(seconds)
    # 告訴使用者結果和檔案位置
    print(f"這次共記錄 {saved} 筆狀態，存在 {config.STATUS_CSV}")


def do_summary():
    """選單 2：讀 csv，印出入侵統計。"""
    # 先讀檔，再統計；讀檔和計算都在 storage.py
    # 從 csv 讀出全部入侵事件
    alerts = storage.load_csv(config.ALERT_CSV)
    # 算出總次數、最近距離、平均距離等
    summary = storage.summarize_alerts(alerts)
    # \n = 先換一行再印
    print(f"\n入侵總次數：{summary['total']} 次")
    # 沒有資料就不往下算
    # 一次都沒有
    if summary["total"] == 0:
        # 直接結束函式
        return
    # :.1f = 顯示到小數第 1 位，:.2f = 第 2 位
    # 最近的一次入侵
    print(f"最近距離：{summary['nearest']:.1f} cm")
    # 平均距離
    print(f"平均距離：{summary['avg_dist']:.2f} cm")
    # 小標題
    print("\n每天次數：")
    # sorted 讓日期由早到晚；:3d = 數字佔 3 格，對齊比較好看
    for day in sorted(summary["by_day"]):
        # 一天印一行
        print(f"  {day}：{summary['by_day'][day]:3d} 次")
    # 在 by_hour 裡，找出「次數」最多的那個小時
    busiest = max(summary["by_hour"], key=summary["by_hour"].get)
    # :02d = 補成兩位數，例如 8 變成 08
    print(f"最常被入侵的時段：{busiest:02d}:00~{busiest:02d}:59"
          f"（{summary['by_hour'][busiest]} 次）")

    # 從每天次數裡查今天；今天還沒有入侵就用 0
    today = datetime.now().strftime("%Y-%m-%d")
    # .get(today, 0)：查不到今天就回傳 0
    print(f"今天（{today}）的入侵：{summary['by_day'].get(today, 0)} 次")

    # 讀出每秒狀態的紀錄
    statuses = storage.load_csv(config.STATUS_CSV)
    # 算出每天距離的平均、最小、最大
    stats = storage.daily_distance_stats(statuses)
    # 有資料才印
    if len(stats) > 0:
        # 小標題
        print("\n每日偵測距離（平均／最近／最遠）：")
        # 日期由早到晚
        for day in sorted(stats):
            # 取出那一天的統計，名字短一點比較好寫
            s = stats[day]
            # :6.2f = 總共 6 格、小數 2 位，讓數字對齊
            print(f"  {day}：{s['mean']:6.2f} / {s['min']:5.1f} / {s['max']:5.1f} cm"
                  f"（{s['n']} 筆）")


def do_command():
    """選單 3：選一個指令送給 ESP32。"""
    # 印出 6 個指令
    print(" 1. 掃描  2. 警戒追蹤  3. 停止")
    # 第二行指令
    print(" 4. 靜音  5. 開聲音    6. 改警戒距離")
    # 把選項轉成 ESP32 看得懂的指令文字
    choice = ask_int("請選擇 (1~6)：", 1, 6)
    # 1~3 都是切換模式，直接查 config.MODES
    if choice <= 3:
        # str(choice) 把數字變成文字，才能查 dict
        command = "mode=" + config.MODES[str(choice)]
    # 選 4
    elif choice == 4:
        # 靜音
        command = "mute=1"
    # 選 5
    elif choice == 5:
        # 開聲音
        command = "mute=0"
    # 只剩選 6
    else:
        # 再問要改成幾公分
        cm = ask_int("警戒距離幾公分？(10~80)：", 10, 80)
        # 組成 lock=數字
        command = f"lock={cm}"
    # 送出成功會回傳 True
    if mqtt_link.send_command(command):
        # 印出送了什麼
        print(f"✅ 已送出指令：{command}")
    # 回傳 False，代表送不出去
    else:
        # 提示可能的原因
        print("❌ 指令送不出去，請檢查網路")


def do_report():
    """選單 4：畫統計圖存成 png。"""
    # 先算好統計，再交給 report 畫圖
    # 讀檔後馬上統計入侵事件
    summary = storage.summarize_alerts(storage.load_csv(config.ALERT_CSV))
    # 讀檔後馬上統計每天距離
    stats = storage.daily_distance_stats(storage.load_csv(config.STATUS_CSV))
    # 兩張圖的結果放進 list：第一張是每小時入侵次數
    files = [report.plot_hourly(summary, config.DATA_DIR + "/hourly.png"),
             # 第二張是每天的距離
             report.plot_daily(stats, config.DATA_DIR + "/daily.png")]
    # 沒有資料的圖會回傳 None，要跳過
    for f in files:
        # 有存成功的才印
        if f is not None:
            # 印出圖檔位置
            print(f"已存圖：{f}")
    # 兩張都沒有畫出來
    if files == [None, None]:
        # 提示先產生資料
        print("還沒有資料可以畫圖（可以先用選單 5 產生示範資料）")


def do_demo_data():
    """選單 5：產生 3 天份的假資料，沒有硬體時也能測試統計和畫圖。"""
    # random 產生的是假資料，只用來測試統計和畫圖
    days = ask_int("要產生幾天的資料？(1~7)：", 1, 7)
    # 往前推 days - 1 天，最後一天就是今天
    start = datetime.now() - timedelta(days=days - 1)
    # 目前總共產生幾筆入侵
    count = 0
    # 外層：一天一天產生
    # d 從 0 到 days-1
    for d in range(days):
        # 算出那一天的日期，轉成 2026-12-18 這種格式
        day = (start + timedelta(days=d)).strftime("%Y-%m-%d")
        # 先收集當天所有時間
        times = []
        # 內層：每天隨機 3~8 次入侵
        # randint(3, 8) = 3 到 8 之間的隨機整數
        for i in range(random.randint(3, 8)):
            # 從這幾個小時裡隨機挑一個
            hour = random.choice([8, 12, 13, 18, 19, 20, 21, 22])
            # 組成完整時間，分和秒也是隨機
            times.append(f"{day} {hour:02d}:{random.randint(0, 59):02d}:{random.randint(0, 59):02d}")
        times.sort()                           # 依時間排好
        # 照時間順序，一筆一筆存
        for t in times:
            # 總次數加 1
            count += 1
            # 角度是 3 的倍數，距離 12~39 公分（小於警戒距離 40）
            alert = {"angle": random.randint(0, 60) * 3, "dist": random.randint(12, 39), "count": count}
            # 跟真的事件用同一套函式存檔
            storage.append_csv(config.ALERT_CSV, storage.make_record(alert, config.ALERT_FIELDS, t),
                               config.ALERT_FIELDS)
        # 每天再產生 60 筆狀態紀錄
        for i in range(60):
            # 隨機的時間
            t = f"{day} {random.randint(0, 23):02d}:{random.randint(0, 59):02d}:00"
            # 隨機的狀態，距離 15~99 公分
            status = {"mode": "track", "dist": random.randint(15, 99), "angle": 90,
                      "locked": False, "laser": 0, "intrusions": count}
            # 存進狀態的 csv
            storage.append_csv(config.STATUS_CSV, storage.make_record(status, config.STATUS_FIELDS, t),
                               config.STATUS_FIELDS)
    # 告訴使用者產生了多少
    print(f"已產生 {days} 天、{count} 筆入侵示範資料")
    # 提醒假資料會混進真的紀錄
    print("⚠ 示範資料和真的紀錄混在同一個檔案，正式記錄前請刪掉 data 資料夾")


def main():
    """主程式：顯示選單、依照選擇執行。"""
    # 用 dict 把數字對應到函式，就不用寫一長串 if / elif
    actions = {1: do_monitor, 2: do_summary, 3: do_command, 4: do_report, 5: do_demo_data}
    # 一直重複顯示選單
    while True:
        # 印出選單
        show_menu()
        # 讓使用者選 0 到 5
        choice = ask_int("請選擇 (0~5)：", 0, 5)
        # 選 0
        if choice == 0:
            # 說再見
            print("再見！")
            # 跳出 while，程式結束
            break
        # 功能執行中可能被 Ctrl+C 中斷
        try:
            # 取出對應的函式，加上 () 執行
            actions[choice]()
        # 按 Ctrl+C 只取消目前的功能，不會離開程式
        except KeyboardInterrupt:
            # 印完會回到迴圈開頭，再顯示選單
            print("\n已取消，回到選單")


# 直接執行這個檔案才會跑 main()；被別的檔案 import 時不會跑
if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # Windows 終端機也能正常印中文和符號
    # 開始執行主程式
    main()
