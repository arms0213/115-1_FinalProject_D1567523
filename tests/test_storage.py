"""test_storage.py：用 assert 檢查 storage.py 的關鍵函式（不需要網路和硬體）。

執行方式（在 src 資料夾）：
    uv run ../tests/test_storage.py
"""

# 處理檔案路徑
import os
# 用來加入搜尋路徑
import sys
# 建立暫存資料夾
import tempfile

# 把 src 資料夾加入搜尋路徑，才能 import storage
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
# 要測試的模組
import storage


def test_parse_payload():
    """正確 JSON 轉成 dict；壞掉的資料回傳 None。"""
    # assert：後面的條件不成立，程式就會停下來
    assert storage.parse_payload('{"dist": 35}') == {"dist": 35}
    # 不是 JSON，要回傳 None
    assert storage.parse_payload("not json") is None
    assert storage.parse_payload("[1, 2]") is None       # 不是 dict
    # 連文字都不是，也不能當掉
    assert storage.parse_payload(None) is None


def test_make_record():
    """只留要的欄位、補上時間、缺的欄位填空字串。"""
    # 給 dist 和多餘的 extra，看結果對不對
    r = storage.make_record({"dist": 20, "extra": 1}, ["time", "dist", "angle"], "2026-12-18 10:00:00")
    # extra 被去掉、angle 補空字串
    assert r == {"time": "2026-12-18 10:00:00", "dist": 20, "angle": ""}


def test_csv_round_trip():
    """寫進 csv 再讀出來，內容要一樣；讀不存在的檔案回傳空 list。"""
    # 用暫存資料夾測試，不會動到真正的紀錄檔
    # 建立一個暫存資料夾
    folder = tempfile.mkdtemp()
    # 測試用的檔案路徑
    path = os.path.join(folder, "a.csv")
    # 只用兩個欄位
    fields = ["time", "dist"]
    # 寫第一筆，要回傳 True
    assert storage.append_csv(path, {"time": "t1", "dist": 10}, fields)
    # 寫第二筆
    assert storage.append_csv(path, {"time": "t2", "dist": 20}, fields)
    # 讀回來
    rows = storage.load_csv(path)
    # csv 讀出來都是文字，所以是 "20" 不是 20
    assert len(rows) == 2 and rows[1]["dist"] == "20"
    # 檔案不存在，要回傳空 list
    assert storage.load_csv(os.path.join(folder, "none.csv")) == []


def test_summarize_alerts():
    """總次數、每小時、每天、最近距離、平均距離。"""
    # 準備 3 筆假資料，最後一筆的距離故意寫壞
    alerts = [{"time": "2026-12-17 21:00:00", "dist": "30"},
              {"time": "2026-12-18 21:30:00", "dist": "10"},
              {"time": "2026-12-18 08:00:00", "dist": "bad"}]
    # 執行要測試的函式
    s = storage.summarize_alerts(alerts)
    # 總共 3 次
    assert s["total"] == 3
    # 21 點 2 次、8 點 1 次
    assert s["by_hour"] == {21: 2, 8: 1}
    # 17 日 1 次、18 日 2 次
    assert s["by_day"] == {"2026-12-17": 1, "2026-12-18": 2}
    # 最近是 10 公分
    assert s["nearest"] == 10
    assert s["avg_dist"] == 20                            # "bad" 不算
    # 沒有資料時，總次數是 0
    assert storage.summarize_alerts([])["total"] == 0


def test_daily_distance_stats():
    """dist = -1（沒有物體）不算進統計。"""
    # 3 筆資料，最後一筆是 -1
    rows = [{"time": "2026-12-18 10:00:00", "dist": "10"},
            {"time": "2026-12-18 11:00:00", "dist": "30"},
            {"time": "2026-12-18 12:00:00", "dist": "-1"}]
    # 執行要測試的函式
    s = storage.daily_distance_stats(rows)
    # 平均 (10+30)÷2 = 20，-1 沒有算進去
    assert s["2026-12-18"] == {"mean": 20, "min": 10, "max": 30, "n": 2}


# 直接執行這個檔案才會跑測試
if __name__ == "__main__":
    # assert 不成立時程式會停下來並顯示錯誤；全部通過才會印最後一行
    tests = [test_parse_payload, test_make_record, test_csv_round_trip,
             test_summarize_alerts, test_daily_distance_stats]
    # 一個一個執行
    for t in tests:
        # 執行測試
        t()
        # t.__name__ 是函式的名字
        print(f"✅ {t.__name__}")
    # 能印出這行，代表全部通過
    print(f"全部 {len(tests)} 項測試通過")
