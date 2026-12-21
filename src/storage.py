"""storage.py：把 MQTT 收到的資料整理成 dict、寫入 / 讀出 csv，並做統計。

這個模組不需要網路，也不需要硬體，可以單獨測試（見 tests/test_storage.py）。
"""

import csv
import json
import os
from datetime import datetime


def parse_payload(text):
    """把 MQTT 收到的 JSON 字串轉成 dict。

    參數 text：ESP32 送來的字串，例如 '{"dist": 35, "mode": "track"}'
    回傳：dict；格式錯誤時回傳 None（不讓程式當掉）
    """
    try:
        # 文字 → Python 資料；格式錯誤會跳到 except
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    # 是正確的 JSON 但不是 dict（例如 list），也當作錯誤
    if not isinstance(data, dict):
        return None
    return data


def make_record(data, fields, now=None):
    """從 ESP32 的資料挑出要存的欄位，加上時間，變成一筆紀錄。

    參數 data：parse_payload() 得到的 dict
    參數 fields：要留下的欄位名稱 list（第一個一定是 "time"）
    參數 now：時間字串，不給就用現在時間（測試時可以指定）
    回傳：一筆紀錄 dict，缺少的欄位填空字串
    """
    if now is None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # 先放時間，再把其他欄位一個一個放進去
    record = {"time": now}
    # [1:] = 從第二個開始，跳過 time
    for name in fields[1:]:
        record[name] = data.get(name, "")
    return record


def append_csv(path, record, fields):
    """把一筆紀錄加到 csv 最後面；檔案不存在就先寫標題列。

    回傳：True = 寫入成功，False = 寫入失敗（例如檔案被 Excel 打開鎖住）
    """
    try:
        folder = os.path.dirname(path)
        if folder != "":
            os.makedirs(folder, exist_ok=True)
        # 先檢查檔案在不在，決定要不要寫標題列
        new_file = not os.path.exists(path)
        # "a" = 加在最後面，不會蓋掉舊資料；with 會自動關檔
        with open(path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            if new_file:
                writer.writeheader()
            writer.writerow(record)
        return True
    except OSError as e:
        print(f"⚠ 寫入 {path} 失敗：{e}")
        return False


def load_csv(path):
    """讀取 csv，回傳 list（每一列是一個 dict）；檔案不存在就回傳空 list。"""
    # 先準備空 list，就算讀檔失敗也有東西可以回傳
    rows = []
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                rows.append(row)
    except FileNotFoundError:
        print(f"（還沒有紀錄檔 {path}）")
    except (OSError, csv.Error) as e:
        print(f"⚠ 讀取 {path} 失敗：{e}")
    return rows


def to_number(text):
    """把 csv 裡的文字轉成數字；轉不了（空白、None）就回傳 None。"""
    try:
        # 空字串或 None 會轉換失敗，回傳 None
        return float(text)
    except (TypeError, ValueError):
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
    summary = {"total": 0, "by_hour": {}, "by_day": {}, "nearest": None, "avg_dist": None}
    # 只收集有效的距離，最後用來算平均和最小值
    dists = []
    for row in alerts:
        summary["total"] += 1
        day = row["time"][:10]                 # "2026-12-18 21:05:33" → "2026-12-18"
        hour = int(row["time"][11:13])          # → 21
        # .get(day, 0)：第一次出現的日期從 0 開始，再加 1
        summary["by_day"][day] = summary["by_day"].get(day, 0) + 1
        summary["by_hour"][hour] = summary["by_hour"].get(hour, 0) + 1
        d = to_number(row.get("dist"))
        if d is not None:
            dists.append(d)
    # 避免沒有資料時除以 0
    if len(dists) > 0:
        summary["nearest"] = min(dists)
        summary["avg_dist"] = sum(dists) / len(dists)
    return summary


def daily_distance_stats(statuses):
    """每天的距離統計（只算有量到東西的筆數，dist = -1 代表沒有物體不算）。

    回傳：{"2026-12-18": {"mean": 平均, "min": 最小, "max": 最大, "n": 筆數}, ...}
    """
    # 第一步：把距離依照日期分組 {日期: [距離, 距離, ...]}
    groups = {}
    for row in statuses:
        d = to_number(row.get("dist"))
        if d is None or d < 0:
            continue
        day = row["time"][:10]
        if day not in groups:
            groups[day] = []
        groups[day].append(d)
    # 第二步：每一組各自算平均、最小、最大和筆數
    stats = {}
    for day in groups:
        values = groups[day]
        stats[day] = {"mean": sum(values) / len(values), "min": min(values),
                      "max": max(values), "n": len(values)}
    return stats


def find_first_after(alerts, target_time, low=0, high=None):
    """遞迴二分搜尋：在「依時間排序」的入侵紀錄裡，找第一筆時間 >= target_time 的位置。

    為什麼用遞迴：每次把搜尋範圍切一半，「在左半邊找」和「在右半邊找」
    跟原本的問題一模一樣，只是範圍變小，所以很適合用遞迴寫。

    終止條件：low >= high（範圍只剩 0 個），回傳 low。
    回傳：索引；如果全部都比 target_time 早，回傳 len(alerts)
    """
    # 第一次呼叫沒給 high，就從整個 list 開始找
    if high is None:
        high = len(alerts)
    if low >= high:                            # 終止條件
        return low
    # 看正中間那一筆，決定往哪一半找
    mid = (low + high) // 2
    if alerts[mid]["time"] < target_time:      # 時間字串格式固定，可以直接比大小
        # 中間那筆太早 → 答案在右半邊
        return find_first_after(alerts, target_time, mid + 1, high)
    # 中間那筆符合 → 答案是它，或在它左邊
    return find_first_after(alerts, target_time, low, mid)
