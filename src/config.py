"""config.py：電腦端程式的設定（Broker、Topic、檔案位置）。

公用 Broker 不需要帳密，所以這裡沒有密碼。
如果改用有帳密的 Broker，請不要把密碼寫在這裡上傳 GitHub。
"""

BROKER = "broker.emqx.io"
PORT = 1883

STUDENT_ID = "D1567523"
TOPIC_BASE = f"course/115-1/{STUDENT_ID}/desk"
TOPIC_STATUS = TOPIC_BASE + "/status"     # ESP32 → 每秒狀態
TOPIC_ALERT = TOPIC_BASE + "/alert"       # ESP32 → 入侵事件
TOPIC_ONLINE = TOPIC_BASE + "/online"     # ESP32 → online / offline（LWT）
TOPIC_CMD = TOPIC_BASE + "/cmd"           # 電腦 / Dashboard → ESP32

DATA_DIR = "data"
STATUS_CSV = DATA_DIR + "/status.csv"     # 每秒狀態紀錄
ALERT_CSV = DATA_DIR + "/alerts.csv"      # 入侵事件紀錄

STATUS_FIELDS = ["time", "mode", "dist", "angle", "tilt", "locked", "laser", "intrusions", "temp", "hum"]
ALERT_FIELDS = ["time", "angle", "dist", "count"]

MODES = {"1": "scan", "2": "track", "3": "manual", "4": "stop"}
MODE_NAMES = {"scan": "掃描", "track": "警戒追蹤", "manual": "手動遙控", "stop": "停止"}
