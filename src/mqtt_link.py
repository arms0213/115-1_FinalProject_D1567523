"""mqtt_link.py：電腦端的 MQTT 連線、監看記錄、送指令。"""

# 等待和計時用
import time

# paho-mqtt 套件，電腦端用它連 MQTT；取短名 mqtt
import paho.mqtt.client as mqtt

# 自己寫的設定檔
import config
# 自己寫的存檔模組
import storage

# 監看時的即時資料（給畫面顯示用）
live = {"online": "未知", "status": None, "alerts": 0, "saved": 0}


def connect_with_retry(client, attempt=1, max_attempts=5, delay=1):
    """連線到 Broker，失敗就等一下再試，每次等待時間加倍（遞迴重試退避）。

    為什麼用遞迴：「第 n 次失敗後再試一次」跟「第一次連線」是同一件事，
    只是 attempt 加 1、delay 變 2 倍，用遞迴寫起來最直接。

    終止條件：連線成功回傳 True；試到 max_attempts 次還失敗回傳 False。
    """
    # 連線可能失敗，所以用 try 包起來
    try:
        # 連線失敗會發生 OSError，跳到下面的 except
        client.connect(config.BROKER, config.PORT, keepalive=60)
        # 能執行到這行，代表連上了
        print(f"✅ 已連上 Broker {config.BROKER}:{config.PORT}")
        # 終止條件 1：成功就回傳 True，不再呼叫自己
        return True
    except OSError as e:                       # 沒網路、DNS 查不到、被拒絕都是 OSError
        # 印出第幾次失敗和原因
        print(f"❌ 第 {attempt} 次連線失敗：{e}")
        if attempt >= max_attempts:            # 終止條件
            # 試滿 5 次了
            print("放棄連線，請檢查網路。")
            # 終止條件 2：回傳 False，不再呼叫自己
            return False
        # 告訴使用者要等幾秒
        print(f"   {delay} 秒後重試...")
        # 第 1、2、3、4 次失敗後，分別等 1、2、4、8 秒
        time.sleep(delay)
        # 遞迴：自己呼叫自己，次數加 1、等待時間加倍
        return connect_with_retry(client, attempt + 1, max_attempts, delay * 2)


def on_message(client, userdata, msg):
    """收到 ESP32 的訊息：狀態和入侵事件寫進 csv，online 更新顯示。"""
    # payload 是 bytes，先轉成文字；看不懂的字元用替代符號
    text = msg.payload.decode("utf-8", errors="replace")
    # online 只是文字（online / offline），不是 JSON，所以先處理
    if msg.topic == config.TOPIC_ONLINE:
        # 記住砲台現在在不在線
        live["online"] = text
        # 印出 online 或 offline
        print(f"\n📡 砲台狀態：{text}")
        # 處理完就結束，不用往下看
        return
    # 其他訊息都是 JSON，轉成 dict；格式錯誤會得到 None
    data = storage.parse_payload(text)
    # 資料壞掉
    if data is None:
        # [:40] 只印前 40 個字，避免洗版
        print(f"\n⚠ 收到看不懂的資料，已略過：{text[:40]}")
        # 略過這一筆
        return
    # 用 topic 分辨：每秒狀態寫 status.csv，入侵事件寫 alerts.csv
    if msg.topic == config.TOPIC_STATUS:
        # 記住最新狀態，monitor() 會拿去顯示
        live["status"] = data
        # 挑出要存的欄位並加上時間
        record = storage.make_record(data, config.STATUS_FIELDS)
        # 存檔成功會回傳 True
        if storage.append_csv(config.STATUS_CSV, record, config.STATUS_FIELDS):
            # 存檔筆數加 1
            live["saved"] += 1
    # 是入侵事件
    elif msg.topic == config.TOPIC_ALERT:
        # 入侵次數加 1
        live["alerts"] += 1
        # 挑出要存的欄位並加上時間
        record = storage.make_record(data, config.ALERT_FIELDS)
        # 存進入侵紀錄
        storage.append_csv(config.ALERT_CSV, record, config.ALERT_FIELDS)
        # 馬上在畫面上顯示
        print(f"\n🚨 入侵！角度 {data.get('angle')}°，距離 {data.get('dist')} cm（第 {data.get('count')} 次）")


def make_client():
    """建立 MQTT 客戶端（paho-mqtt 2.x 的寫法），用課堂規定的 client ID 和帳密。"""
    # VERSION2 是新版 paho 規定要寫的
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=config.CLIENT_ID)
    # 有設定帳號才需要登入
    if config.MQTT_USER is not None:
        # 設定帳號和密碼
        client.username_pw_set(config.MQTT_USER, config.MQTT_PW)
    # 指定事件發生時要呼叫哪個函式
    # 收到訊息時，呼叫 on_message
    client.on_message = on_message
    # 連線有結果時，呼叫 on_connect
    client.on_connect = on_connect
    # 回傳設定好的客戶端，還沒有連線
    return client


def on_connect(client, userdata, flags, reason_code, properties=None):
    """Broker 回覆登入結果；帳密錯誤時印出原因（不然會以為有連上）。"""
    # client.connect() 成功只代表連到了，帳密對不對要看這裡的回覆
    # 登入失敗
    if reason_code.is_failure:
        # 印出原因，提醒檢查帳密
        print(f"\n❌ Broker 拒絕登入：{reason_code}（請檢查 mqtt_secret.py 的帳密）")


def monitor(seconds):
    """監看並記錄 seconds 秒，每秒印一行目前狀態。回傳這次存了幾筆狀態。"""
    # 建立客戶端並連線，連不上就回傳 0 筆
    # 先建立客戶端
    client = make_client()
    # 連線，用上面的遞迴函式
    if not connect_with_retry(client):
        # 連不上，存了 0 筆
        return 0
    # 數字是 QoS：狀態用 0，入侵和上線通知用 1
    client.subscribe([(config.TOPIC_STATUS, 0), (config.TOPIC_ALERT, 1), (config.TOPIC_ONLINE, 1)])
    client.loop_start()                        # 背景收訊息
    # 從 0 開始算這次存了幾筆
    live["saved"] = 0
    # 按 Ctrl+C 會跳到 except
    try:
        # 每秒印一行；真正的收訊息是在背景由 on_message 處理
        for i in range(seconds):
            # 等 1 秒
            time.sleep(1)
            # 取出最新的狀態
            s = live["status"]
            # 還沒收到任何資料
            if s is None:
                # :3d = 佔 3 格，i 從 0 開始所以要加 1
                print(f"[{i + 1:3d}s] 等待砲台資料...（砲台：{live['online']}）")
                # 這一秒結束，回到迴圈開頭
                continue
            # .get(key, 預設值)：沒有這個欄位也不會出錯
            # 取出距離，沒有就當作 -1
            dist = s.get("dist", -1)
            # -1 代表前面沒有東西，顯示 ---
            dist_text = f"{dist:5.1f} cm" if dist >= 0 else "  --- cm"
            # 把 scan 換成「掃描」，查不到就用原本的文字
            mode = config.MODE_NAMES.get(s.get("mode"), s.get("mode"))
            # DHT11 讀取失敗時是 None，不能直接用 :.1f 印，所以先判斷
            # 取出溫度和濕度
            temp, hum = s.get("temp"), s.get("hum")
            # 兩個都有才顯示數字
            env_text = f"{temp:4.1f}°C {hum:3.0f}%" if temp is not None and hum is not None else "溫溼度讀取失敗"
            # 一行印出全部狀態；:<4 = 靠左、佔 4 格
            print(f"[{i + 1:3d}s] 模式 {mode:<4}  角度 {s.get('angle'):3d}°  距離 {dist_text}"
                  f"  鎖定 {'是' if s.get('locked') else '否'}  入侵 {s.get('intrusions')} 次  {env_text}")
    # 使用者按 Ctrl+C
    except KeyboardInterrupt:
        # 印出是手動停止的
        print("\n手動停止監看。")
    # 不管正常結束或按 Ctrl+C，都要停止背景並斷線
    finally:
        # 停止背景收訊息
        client.loop_stop()
        # 斷線
        client.disconnect()
    # 回傳存了幾筆
    return live["saved"]


def send_command(command):
    """送一條指令給 ESP32，例如 "mode=track"、"mute=1"、"lock=30"。回傳 True / False。"""
    # 送一次指令就連一次線，送完就斷開，最多試 3 次
    # 建立客戶端
    client = make_client()
    # 連不上就放棄
    if not connect_with_retry(client, max_attempts=3):
        # 回傳 False，代表沒送出去
        return False
    # 啟動背景處理，才收得到 Broker 的確認
    client.loop_start()
    # QoS 1：Broker 會回覆確認
    # 送出指令
    info = client.publish(config.TOPIC_CMD, command, qos=1)
    # 等待確認可能出錯
    try:
        # 最多等 5 秒，看 Broker 有沒有確認收到
        info.wait_for_publish(timeout=5)
        # True = Broker 確認收到了
        ok = info.is_published()
    # 例如中途斷線
    except (RuntimeError, ValueError):
        # 當作沒有送成功
        ok = False
    # 停止背景處理
    client.loop_stop()
    # 斷線
    client.disconnect()
    # 回傳有沒有成功
    return ok
