"""test_storage.py：用 assert 檢查 storage.py 的關鍵函式（不需要網路和硬體）。

執行方式（在 src 資料夾）：
    uv run ../tests/test_storage.py
"""

import os
import sys
import tempfile

# 把 src 資料夾加入搜尋路徑，才能 import storage
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import storage


def test_parse_payload():
    """正確 JSON 轉成 dict；壞掉的資料回傳 None。"""
    assert storage.parse_payload('{"dist": 35}') == {"dist": 35}
    assert storage.parse_payload("not json") is None
    assert storage.parse_payload("[1, 2]") is None       # 不是 dict
    assert storage.parse_payload(None) is None


def test_make_record():
    """只留要的欄位、補上時間、缺的欄位填空字串。"""
    r = storage.make_record({"dist": 20, "extra": 1}, ["time", "dist", "angle"], "2026-12-18 10:00:00")
    assert r == {"time": "2026-12-18 10:00:00", "dist": 20, "angle": ""}


def test_csv_round_trip():
    """寫進 csv 再讀出來，內容要一樣；讀不存在的檔案回傳空 list。"""
    # 用暫存資料夾測試，不會動到真正的紀錄檔
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "a.csv")
    fields = ["time", "dist"]
    assert storage.append_csv(path, {"time": "t1", "dist": 10}, fields)
    assert storage.append_csv(path, {"time": "t2", "dist": 20}, fields)
    rows = storage.load_csv(path)
    # csv 讀出來都是文字，所以是 "20" 不是 20
    assert len(rows) == 2 and rows[1]["dist"] == "20"
    assert storage.load_csv(os.path.join(folder, "none.csv")) == []


def test_summarize_alerts():
    """總次數、每小時、每天、最近距離、平均距離。"""
    alerts = [{"time": "2026-12-17 21:00:00", "dist": "30"},
              {"time": "2026-12-18 21:30:00", "dist": "10"},
              {"time": "2026-12-18 08:00:00", "dist": "bad"}]
    s = storage.summarize_alerts(alerts)
    assert s["total"] == 3
    assert s["by_hour"] == {21: 2, 8: 1}
    assert s["by_day"] == {"2026-12-17": 1, "2026-12-18": 2}
    assert s["nearest"] == 10
    assert s["avg_dist"] == 20                            # "bad" 不算
    assert storage.summarize_alerts([])["total"] == 0


def test_daily_distance_stats():
    """dist = -1（沒有物體）不算進統計。"""
    rows = [{"time": "2026-12-18 10:00:00", "dist": "10"},
            {"time": "2026-12-18 11:00:00", "dist": "30"},
            {"time": "2026-12-18 12:00:00", "dist": "-1"}]
    s = storage.daily_distance_stats(rows)
    assert s["2026-12-18"] == {"mean": 20, "min": 10, "max": 30, "n": 2}


def test_find_first_after():
    """遞迴二分搜尋：結果要跟一個一個找的答案一樣。"""
    alerts = [{"time": f"2026-12-{d:02d} 12:00:00"} for d in [15, 16, 16, 18, 20]]
    # 測五種情況：比全部早、有重複、在中間、最後一筆、比全部晚
    for target in ["2026-12-14", "2026-12-16", "2026-12-17", "2026-12-20", "2026-12-21"]:
        answer = 0
        while answer < len(alerts) and alerts[answer]["time"] < target:
            answer += 1                                   # 一個一個找（對拍用）
        assert storage.find_first_after(alerts, target) == answer, target
    assert storage.find_first_after([], "2026-12-18") == 0


if __name__ == "__main__":
    # assert 不成立時程式會停下來並顯示錯誤；全部通過才會印最後一行
    tests = [test_parse_payload, test_make_record, test_csv_round_trip,
             test_summarize_alerts, test_daily_distance_stats, test_find_first_after]
    for t in tests:
        t()
        print(f"✅ {t.__name__}")
    print(f"全部 {len(tests)} 項測試通過")
