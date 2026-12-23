"""config.py：電腦端程式的設定（Broker、Topic、檔案位置）。

課堂 Broker 要帳密，帳密放在 mqtt_secret.py（已列入 .gitignore，不上傳 GitHub）。
"""

# Broker 的網址和 port（MQTT 預設是 1883）
BROKER = "mqtt.clearsky.idv.tw"
# 課堂 Broker 的 port
PORT = 1883

# 帳密放在另一個檔案；找不到時設成 None，程式不會直接當掉
try:
    # 讀進放帳密的檔案
    import mqtt_secret
    # 帳號
    MQTT_USER = mqtt_secret.MQTT_USER
    # 密碼
    MQTT_PW = mqtt_secret.MQTT_PW
# 檔案不存在
except ImportError:
    # 提醒使用者怎麼做
    print("⚠ 找不到 mqtt_secret.py：請把 mqtt_secret.example.py 複製成 mqtt_secret.py 並填入帳密")
    # 沒有帳號
    MQTT_USER = None
    # 沒有密碼；程式還是能用，只是連不上課堂 Broker
    MQTT_PW = None

# 學號，也是所有 topic 的開頭
STUDENT_ID = "D1567523"
# 課堂 Broker 規定：每個連線的 client ID 不能重複，而且只能發布到「client ID/aita/esp32/...」底下
CLIENT_ID = STUDENT_ID + "-pc"                     # ESP32 用 D1567523，Node-RED 用 D1567523-nr
# 砲台送出的 topic，前面都一樣，先組好
TOPIC_BASE = f"{STUDENT_ID}/aita/esp32/desk"
TOPIC_STATUS = TOPIC_BASE + "/status"     # ESP32 → 每秒狀態
TOPIC_ALERT = TOPIC_BASE + "/alert"       # ESP32 → 入侵事件
TOPIC_ONLINE = TOPIC_BASE + "/online"     # ESP32 → online / offline（LWT）
TOPIC_CMD = f"{CLIENT_ID}/aita/esp32/desk/cmd"     # 電腦 → ESP32

# 所有紀錄都放在這個資料夾
DATA_DIR = "data"
STATUS_CSV = DATA_DIR + "/status.csv"     # 每秒狀態紀錄
ALERT_CSV = DATA_DIR + "/alerts.csv"      # 入侵事件紀錄

# csv 的欄位順序，第一欄固定是時間
STATUS_FIELDS = ["time", "mode", "dist", "angle", "locked", "laser", "intrusions", "temp", "hum"]
# 入侵事件要存的欄位
ALERT_FIELDS = ["time", "angle", "dist", "count"]

# 選單數字 → 送給 ESP32 的模式名稱
MODES = {"1": "scan", "2": "track", "3": "stop"}
# 模式名稱 → 畫面上顯示的中文
MODE_NAMES = {"scan": "掃描", "track": "警戒追蹤", "stop": "停止"}
