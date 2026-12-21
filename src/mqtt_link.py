"""mqtt_link.py：電腦端的 MQTT 連線、監看記錄、送指令。"""

import time

import paho.mqtt.client as mqtt

import config
import storage

# 監看時的即時資料（給畫面顯示用）
live = {"online": "未知", "status": None, "alerts": 0, "saved": 0}


def connect_with_retry(client, attempt=1, max_attempts=5, delay=1):
    """連線到 Broker，失敗就等一下再試，每次等待時間加倍（遞迴重試退避）。

    為什麼用遞迴：「第 n 次失敗後再試一次」跟「第一次連線」是同一件事，
    只是 attempt 加 1、delay 變 2 倍，用遞迴寫起來最直接。

    終止條件：連線成功回傳 True；試到 max_attempts 次還失敗回傳 False。
    """
    try:
        # 連線失敗會發生 OSError，跳到下面的 except
        client.connect(config.BROKER, config.PORT, keepalive=60)
        print(f"✅ 已連上 Broker {config.BROKER}:{config.PORT}")
        return True
    except OSError as e:                       # 沒網路、DNS 查不到、被拒絕都是 OSError
        print(f"❌ 第 {attempt} 次連線失敗：{e}")
        if attempt >= max_attempts:            # 終止條件
            print("放棄連線，請檢查網路。")
            return False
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
        live["online"] = text
        print(f"\n📡 砲台狀態：{text}")
        return
    # 其他訊息都是 JSON，轉成 dict；格式錯誤會得到 None
    data = storage.parse_payload(text)
    if data is None:
        print(f"\n⚠ 收到看不懂的資料，已略過：{text[:40]}")
        return
    # 用 topic 分辨：每秒狀態寫 status.csv，入侵事件寫 alerts.csv
    if msg.topic == config.TOPIC_STATUS:
        live["status"] = data
        record = storage.make_record(data, config.STATUS_FIELDS)
        if storage.append_csv(config.STATUS_CSV, record, config.STATUS_FIELDS):
            live["saved"] += 1
    elif msg.topic == config.TOPIC_ALERT:
        live["alerts"] += 1
        record = storage.make_record(data, config.ALERT_FIELDS)
        storage.append_csv(config.ALERT_CSV, record, config.ALERT_FIELDS)
        print(f"\n🚨 入侵！角度 {data.get('angle')}°，距離 {data.get('dist')} cm（第 {data.get('count')} 次）")


def make_client():
    """建立 MQTT 客戶端（paho-mqtt 2.x 的寫法），用課堂規定的 client ID 和帳密。"""
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=config.CLIENT_ID)
    if config.MQTT_USER is not None:
        client.username_pw_set(config.MQTT_USER, config.MQTT_PW)
    # 指定事件發生時要呼叫哪個函式
    client.on_message = on_message
    client.on_connect = on_connect
    return client


def on_connect(client, userdata, flags, reason_code, properties=None):
    """Broker 回覆登入結果；帳密錯誤時印出原因（不然會以為有連上）。"""
    # client.connect() 成功只代表連到了，帳密對不對要看這裡的回覆
    if reason_code.is_failure:
        print(f"\n❌ Broker 拒絕登入：{reason_code}（請檢查 mqtt_secret.py 的帳密）")


def monitor(seconds):
    """監看並記錄 seconds 秒，每秒印一行目前狀態。回傳這次存了幾筆狀態。"""
    # 建立客戶端並連線，連不上就回傳 0 筆
    client = make_client()
    if not connect_with_retry(client):
        return 0
    # 數字是 QoS：狀態用 0，入侵和上線通知用 1
    client.subscribe([(config.TOPIC_STATUS, 0), (config.TOPIC_ALERT, 1), (config.TOPIC_ONLINE, 1)])
    client.loop_start()                        # 背景收訊息
    live["saved"] = 0
    try:
        # 每秒印一行；真正的收訊息是在背景由 on_message 處理
        for i in range(seconds):
            time.sleep(1)
            s = live["status"]
            if s is None:
                print(f"[{i + 1:3d}s] 等待砲台資料...（砲台：{live['online']}）")
                continue
            # .get(key, 預設值)：沒有這個欄位也不會出錯
            dist = s.get("dist", -1)
            dist_text = f"{dist:5.1f} cm" if dist >= 0 else "  --- cm"
            mode = config.MODE_NAMES.get(s.get("mode"), s.get("mode"))
            # DHT11 讀取失敗時是 None，不能直接用 :.1f 印，所以先判斷
            temp, hum = s.get("temp"), s.get("hum")
            env_text = f"{temp:4.1f}°C {hum:3.0f}%" if temp is not None and hum is not None else "溫溼度讀取失敗"
            print(f"[{i + 1:3d}s] 模式 {mode:<4}  角度 {s.get('angle'):3d}°  距離 {dist_text}"
                  f"  鎖定 {'是' if s.get('locked') else '否'}  入侵 {s.get('intrusions')} 次  {env_text}")
    except KeyboardInterrupt:
        print("\n手動停止監看。")
    # 不管正常結束或按 Ctrl+C，都要停止背景並斷線
    finally:
        client.loop_stop()
        client.disconnect()
    return live["saved"]


def send_command(command):
    """送一條指令給 ESP32，例如 "mode=track"、"mute=1"、"lock=30"。回傳 True / False。"""
    # 送一次指令就連一次線，送完就斷開，最多試 3 次
    client = make_client()
    if not connect_with_retry(client, max_attempts=3):
        return False
    client.loop_start()
    # QoS 1：Broker 會回覆確認
    info = client.publish(config.TOPIC_CMD, command, qos=1)
    try:
        # 最多等 5 秒，看 Broker 有沒有確認收到
        info.wait_for_publish(timeout=5)
        ok = info.is_published()
    except (RuntimeError, ValueError):
        ok = False
    client.loop_stop()
    client.disconnect()
    return ok
