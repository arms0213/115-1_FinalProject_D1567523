"""config.py：電腦端程式的設定（Broker、Topic、檔案位置）。

課堂 Broker 要帳密，帳密放在 mqtt_secret.py（已列入 .gitignore，不上傳 GitHub）。
"""

# Broker 的網址和 port（MQTT 預設是 1883）
BROKER = "mqtt.clearsky.idv.tw"
PORT = 1883

# 帳密放在另一個檔案；找不到時設成 None，程式不會直接當掉
try:
    import mqtt_secret
    MQTT_USER = mqtt_secret.MQTT_USER
    MQTT_PW = mqtt_secret.MQTT_PW
except ImportError:
    print("⚠ 找不到 mqtt_secret.py：請把 mqtt_secret.example.py 複製成 mqtt_secret.py 並填入帳密")
    MQTT_USER = None
    MQTT_PW = None

STUDENT_ID = "D1567523"
# 課堂 Broker 規定：每個連線的 client ID 不能重複，而且只能發布到「client ID/aita/esp32/...」底下
CLIENT_ID = STUDENT_ID + "-pc"                     # ESP32 用 D1567523，Node-RED 用 D1567523-nr
TOPIC_BASE = f"{STUDENT_ID}/aita/esp32/desk"
TOPIC_STATUS = TOPIC_BASE + "/status"     # ESP32 → 每秒狀態
TOPIC_ALERT = TOPIC_BASE + "/alert"       # ESP32 → 入侵事件
TOPIC_ONLINE = TOPIC_BASE + "/online"     # ESP32 → online / offline（LWT）
TOPIC_CMD = f"{CLIENT_ID}/aita/esp32/desk/cmd"     # 電腦 → ESP32

DATA_DIR = "data"
STATUS_CSV = DATA_DIR + "/status.csv"     # 每秒狀態紀錄
ALERT_CSV = DATA_DIR + "/alerts.csv"      # 入侵事件紀錄

# csv 的欄位順序，第一欄固定是時間
STATUS_FIELDS = ["time", "mode", "dist", "angle", "tilt", "locked", "laser", "intrusions", "temp", "hum"]
ALERT_FIELDS = ["time", "angle", "dist", "count"]

# 選單數字 → 送給 ESP32 的模式名稱
MODES = {"1": "scan", "2": "track", "3": "manual", "4": "stop"}
# 模式名稱 → 畫面上顯示的中文
MODE_NAMES = {"scan": "掃描", "track": "警戒追蹤", "manual": "手動遙控", "stop": "停止"}
