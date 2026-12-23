"""storage.py：把 MQTT 收到的資料整理成 dict、寫入 / 讀出 csv，並做統計。

這個模組不需要網路，也不需要硬體，可以單獨測試（見 tests/test_storage.py）。
"""

# 讀寫 csv 檔
import csv
# JSON 文字和 dict 互相轉換
import json
# 處理資料夾和檔案路徑
import os
# 取得現在時間
from datetime import datetime


def parse_payload(text):
    """把 MQTT 收到的 JSON 字串轉成 dict。

    參數 text：ESP32 送來的字串，例如 '{"dist": 35, "mode": "track"}'
    回傳：dict；格式錯誤時回傳 None（不讓程式當掉）
    """
    # 文字可能不是 JSON，所以用 try 包起來
    try:
        # 文字 → Python 資料；格式錯誤會跳到 except
        data = json.loads(text)
    # 不是 JSON，或根本不是文字
    except (json.JSONDecodeError, TypeError):
        # 回傳 None，讓呼叫的人知道資料壞了
        return None
    # 是正確的 JSON 但不是 dict（例如 list），也當作錯誤
    if type(data) != dict:
        # 一樣當作壞資料
        return None
    # 格式正確，回傳 dict
    return data


def make_record(data, fields, now=None):
    """從 ESP32 的資料挑出要存的欄位，加上時間，變成一筆紀錄。

    參數 data：parse_payload() 得到的 dict
    參數 fields：要留下的欄位名稱 list（第一個一定是 "time"）
    參數 now：時間字串，不給就用現在時間（測試時可以指定）
    回傳：一筆紀錄 dict，缺少的欄位填空字串
    """
    # 沒有指定時間
    if now is None:
        # 用現在時間，格式像 2026-12-18 21:05:33
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # 先放時間，再把其他欄位一個一個放進去
    record = {"time": now}
    # [1:] = 從第二個開始，跳過 time
    for name in fields[1:]:
        # 有這個欄位就放進去，沒有就放空字串
        record[name] = data.get(name, "")
    # 回傳整理好的一筆紀錄
    return record


def append_csv(path, record, fields):
    """把一筆紀錄加到 csv 最後面；檔案不存在就先寫標題列。

    回傳：True = 寫入成功，False = 寫入失敗（例如檔案被 Excel 打開鎖住）
    """
    # 存檔可能失敗，所以用 try 包起來
    try:
        # 從路徑取出資料夾，例如 data/status.csv → data
        folder = os.path.dirname(path)
        # 有資料夾才需要建立
        if folder != "":
            # exist_ok=True：已經存在也不會出錯
            os.makedirs(folder, exist_ok=True)
        # 先檢查檔案在不在，決定要不要寫標題列
        new_file = not os.path.exists(path)
        # "a" = 加在最後面，不會蓋掉舊資料；with 會自動關檔
        with open(path, "a", newline="", encoding="utf-8") as f:
            # DictWriter 可以直接把 dict 寫成一列
            writer = csv.DictWriter(f, fieldnames=fields)
            # 新檔案
            if new_file:
                # 先寫第一列的欄位名稱
                writer.writeheader()
            # 寫入這一筆
            writer.writerow(record)
        # 成功
        return True
    # 例如檔案被 Excel 鎖住
    except OSError as e:
        # 印出原因
        print(f"⚠ 寫入 {path} 失敗：{e}")
        # 失敗，但程式不會當掉
        return False


def load_csv(path):
    """讀取 csv，回傳 list（每一列是一個 dict）；檔案不存在就回傳空 list。"""
    # 先準備空 list，就算讀檔失敗也有東西可以回傳
    rows = []
    # 讀檔可能失敗
    try:
        # 用 with 開檔，讀完會自動關閉
        with open(path, newline="", encoding="utf-8") as f:
            # DictReader 會把每一列變成 dict
            for row in csv.DictReader(f):
                # 加到 list 後面
                rows.append(row)
    # 檔案不存在
    except FileNotFoundError:
        # 第一次執行時很正常，只印提示
        print(f"（還沒有紀錄檔 {path}）")
    # 其他讀檔錯誤
    except (OSError, csv.Error) as e:
        # 印出原因
        print(f"⚠ 讀取 {path} 失敗：{e}")
    # 回傳全部資料，失敗時是空 list
    return rows


def to_number(text):
    """把 csv 裡的文字轉成數字；轉不了（空白、None）就回傳 None。"""
    # 文字可能不是數字
    try:
        # 空字串或 None 會轉換失敗，回傳 None
        return float(text)
    # None 是 TypeError，空字串或文字是 ValueError
    except (TypeError, ValueError):
        # 轉不了就回傳 None
        return None


def summarize_alerts(alerts):
    """統計入侵事件。

    參數 alerts：load_csv(ALERT_CSV) 讀到的 list
    回傳：dict，包含
        total     總次數
        by_hour   每個小時發生幾次 {小時: 次數}
        by_day    每天發生幾次 {"2026-12-18": 次數}
        nearest   最近的入侵距離（cm）
        avg_dist  平均入侵距離（cm）
    """
    # 先準備好結果的格式，之後一項一項填
    summary = {"total": 0, "by_hour": {}, "by_day": {}, "nearest": None, "avg_dist": None}
    # 只收集有效的距離，最後用來算平均和最小值
    dists = []
    # 一筆一筆看
    for row in alerts:
        # 總次數加 1
        summary["total"] += 1
        day = row["time"][:10]                 # "2026-12-18 21:05:33" → "2026-12-18"
        hour = int(row["time"][11:13])          # → 21
        # .get(day, 0)：第一次出現的日期從 0 開始，再加 1
        summary["by_day"][day] = summary["by_day"].get(day, 0) + 1
        # 小時的次數也是一樣的算法
        summary["by_hour"][hour] = summary["by_hour"].get(hour, 0) + 1
        # csv 讀出來是文字，要轉成數字
        d = to_number(row.get("dist"))
        # 轉成功才算
        if d is not None:
            # 收集起來
            dists.append(d)
    # 避免沒有資料時除以 0
    if len(dists) > 0:
        # 最小的距離 = 最近的一次
        summary["nearest"] = min(dists)
        # 平均 = 總和 ÷ 筆數
        summary["avg_dist"] = sum(dists) / len(dists)
    # 回傳統計結果
    return summary


def daily_distance_stats(statuses):
    """每天的距離統計（只算有量到東西的筆數，dist = -1 代表沒有物體不算）。

    回傳：{"2026-12-18": {"mean": 平均, "min": 最小, "max": 最大, "n": 筆數}, ...}
    """
    # 第一步：把距離依照日期分組 {日期: [距離, 距離, ...]}
    groups = {}
    # 一筆一筆看
    for row in statuses:
        # 把距離轉成數字
        d = to_number(row.get("dist"))
        # 壞資料，或前面沒有東西
        if d is None or d < 0:
            # 跳過這一筆
            continue
        # 前 10 個字就是日期
        day = row["time"][:10]
        # 這一天第一次出現
        if day not in groups:
            # 先給它一個空 list
            groups[day] = []
        # 把距離放進那一天
        groups[day].append(d)
    # 第二步：每一組各自算平均、最小、最大和筆數
    stats = {}
    # day 會依序是每一個日期
    for day in groups:
        # 取出那一天的全部距離
        values = groups[day]
        # 平均、最小、最大和筆數，放進一個 dict
        stats[day] = {"mean": sum(values) / len(values), "min": min(values),
                      "max": max(values), "n": len(values)}
    # 回傳每天的統計
    return stats
