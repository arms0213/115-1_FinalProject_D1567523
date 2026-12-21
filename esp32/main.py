# 書桌入侵警戒砲台：ESP32 端主程式（MicroPython）
# 整體流程：開機 → 連 WiFi → 連 MQTT → 進入 while True 主迴圈
# 主迴圈每一圈：檢查按鍵 → 轉馬達量距離 → 雷射 → 燈號聲音 → 讀溫溼度 → 收送 MQTT
#
# --- 匯入模組 ---
from machine import Pin, PWM           # Pin = 控制腳位，PWM = 控制馬達角度和蜂鳴器音調
import network                         # WiFi 連線
import json                            # dict 轉成 JSON 文字
import time                            # 計時、等待
import dht                             # DHT11 溫溼度感測器
from umqtt.simple import MQTTClient    # MQTT 收發訊息

print("System starting...")

# === WiFi / MQTT 設定（帳密放在 wifi_config.py，不上傳 GitHub）===
import wifi_config
broker_addr = wifi_config.broker_addr
broker_port = wifi_config.broker_port
mqtt_user = wifi_config.mqtt_user
mqtt_pw = wifi_config.mqtt_pw
student_id = wifi_config.student_id    # 學號，也是 MQTT 的 client ID

# === MQTT Topic（課堂 Broker 規定要用「client ID/aita/esp32/...」開頭）===
topic_status = student_id + "/aita/esp32/desk/status"       # 送出：每秒狀態
topic_alert = student_id + "/aita/esp32/desk/alert"         # 送出：入侵事件
topic_online = student_id + "/aita/esp32/desk/online"       # 送出：上線／離線
topic_cmd_nr = student_id + "-nr/aita/esp32/desk/cmd"       # 接收：Node-RED 的指令
topic_cmd_pc = student_id + "-pc/aita/esp32/desk/cmd"       # 接收：電腦端的指令

# === Pin 定義 ===
trig = Pin(18, Pin.OUT)                # 超音波 Trig（送出訊號）
echo = Pin(32, Pin.IN)                 # 超音波 Echo（接收訊號，經電阻分壓）
pan_servo = PWM(Pin(13), freq=50)      # 水平馬達，伺服馬達固定用 50Hz
tilt_servo = PWM(Pin(14), freq=50)     # 俯仰馬達
laser = Pin(27, Pin.OUT)               # 雷射（接 XY-MOS 模組）
laser.value(0)                         # 開機先關掉雷射
r = Pin(23, Pin.OUT)                   # 全彩 LED 紅
g = Pin(22, Pin.OUT)                   # 全彩 LED 綠
b = Pin(21, Pin.OUT)                   # 全彩 LED 藍
buzzer = PWM(Pin(25))                  # 無源蜂鳴器
buzzer.duty(0)                         # duty 0 = 不出聲
dht_sensor = dht.DHT11(Pin(4))         # DHT11 溫溼度
boot_button = Pin(0, Pin.IN, Pin.PULL_UP)   # BOOT 鍵：沒按是 1，按下是 0

# === 閾值設定 ===
max_range = 100        # cm，超過這個距離就當作沒有物體
step = 3               # 每轉幾度量一次距離
pan_min = 45           # 水平最小角度，範圍不要太大，架子才不會晃
pan_max = 135          # 水平最大角度
turn_delay = 30        # ms，每轉 1 度等多久，數字越大轉得越慢
find_step = 15         # 目標不見時，往左右各找幾度
tilt_angle = 69        # 俯仰固定角度，頂板不平時改這個數字
servo_min = 26         # 馬達 0 度時的 duty
servo_max = 123        # 馬達 180 度時的 duty

# === 狀態變數 ===
mode = "scan"          # scan = 掃描、track = 警戒追蹤、stop = 停止
lock_dist = 40         # cm，警戒距離，比這個近就鎖定
angle = 90             # 目前水平角度
pan_now = 90           # 水平馬達現在真正停在幾度
direction = 1          # 1 = 角度變大，-1 = 角度變小
locked = False         # 有沒有鎖定目標
miss = 0               # 鎖定後連續幾次找不到目標
armed = False          # 雷射保險：False = 上鎖，True = 解除
muted = True           # 靜音：True = 蜂鳴器不叫
intrusions = 0         # 開機後入侵幾次
alert = None           # 還沒送出去的入侵事件，None = 沒有
temperature = None     # 溫度，None = 讀不到
humidity = None        # 濕度，None = 讀不到
mqtt_client = None     # MQTT 連線，None = 沒連上
last_dht = 0           # 上次讀 DHT11 的時間（ms）
last_status = 0        # 上次送狀態的時間（ms）
last_try = 0           # 上次連 MQTT 的時間（ms）

# === 連上 WiFi ===
# 依序嘗試 wifi_config 裡的每一組 WiFi。回傳：True = 連上，False = 全部失敗
def connect_wifi():
    station = network.WLAN(network.STA_IF)
    station.active(False)
    time.sleep(1)
    station.active(True)
    for wifi in wifi_config.wifi_stations:
        print("Connect to", wifi["SSID"], end="")
        station.connect(wifi["SSID"], wifi["PASSWD"])
        for i in range(20):                # 最多等 20 次 × 0.5 秒 = 10 秒
            if station.isconnected():
                print(" 成功")
                return True
            print(".", end="")
            time.sleep(0.5)
        print(" 失敗")
        station.disconnect()
    return False

# === 超音波距離測量（同講義 p.83）===
# 回傳：距離（cm），量不到回傳 999
def get_distance():
    trig.value(0)
    time.sleep_us(2)
    trig.value(1)                          # 送出 10 微秒的訊號，感測器就會發出超音波
    time.sleep_us(10)
    trig.value(0)
    timeout = time.ticks_add(time.ticks_us(), 30000)   # 最多等 30000 微秒，避免卡住
    while echo.value() == 0:
        if time.ticks_diff(time.ticks_us(), timeout) > 0:
            return 999
    start = time.ticks_us()
    end = start
    while echo.value() == 1:               # Echo 是 1 的時間 = 聲音來回的時間
        end = time.ticks_us()
        if time.ticks_diff(end, start) > 30000:
            return 999
    duration = time.ticks_diff(end, start)
    distance = (duration / 2) / 29.1       # 除以 2 是因為來回；聲音走 1 cm 約 29.1 微秒
    if distance < 2:
        return 999                         # 太近是雜訊
    return distance

# === DHT11 溫溼度，每 2 秒讀一次 ===
def read_dht():
    global temperature, humidity, last_dht
    if time.ticks_diff(time.ticks_ms(), last_dht) < 2000:
        return                             # 還沒到 2 秒，先不讀
    last_dht = time.ticks_ms()
    try:
        dht_sensor.measure()
        temperature = dht_sensor.temperature()
        humidity = dht_sensor.humidity()
    except OSError:                        # 感測器沒接好
        temperature = None
        humidity = None
        print("DHT11 讀取失敗")

# === 馬達轉到指定角度 ===
# 參數：servo = 哪一顆馬達、a = 角度（0~180）。把角度按比例換算成 duty
def set_servo(servo, a):
    duty = int(servo_min + a * (servo_max - servo_min) / 180)
    servo.duty(duty)

# === 全彩 LED 顏色，1 = 亮、0 = 不亮 ===
def set_color(red, green, blue):
    r.value(red)
    g.value(green)
    b.value(blue)

# === 水平馬達慢慢轉到角度 a，一次 1 度，架子才不會晃 ===
def move_pan(a):
    global pan_now
    while pan_now != a:
        if pan_now < a:
            pan_now = pan_now + 1
        else:
            pan_now = pan_now - 1
        set_servo(pan_servo, pan_now)
        time.sleep_ms(turn_delay)

# === 水平馬達轉到角度 a，再量距離 ===
# 回傳：距離（cm）
def measure_at(a):
    move_pan(a)
    time.sleep_ms(50)                      # 等馬達停穩，也避免收到上一次的回音
    return get_distance()

# === 掃描：量一次，再把角度移到下一格 ===
# 回傳：這次的距離（cm）
def scan_step():
    global angle, direction
    dist = measure_at(angle)
    angle = angle + step * direction
    if angle >= pan_max:                   # 碰到邊界就往回轉
        angle = pan_max
        direction = -1
    elif angle <= pan_min:
        angle = pan_min
        direction = 1
    return dist

# === 警戒追蹤：沒鎖定就掃描，鎖定後跟著目標轉 ===
# 回傳：這次的距離（cm）
def track_step():
    global angle, locked, miss, intrusions, alert
    if not locked:
        found_angle = angle                # 先記下角度，scan_step() 做完會變成下一格
        dist = scan_step()
        if dist < lock_dist:               # 有人進入警戒距離 → 鎖定，並記一次入侵
            locked = True
            miss = 0
            angle = found_angle
            intrusions = intrusions + 1
            alert = {"angle": angle, "dist": int(dist), "count": intrusions}
            print("鎖定目標！角度", angle, "距離", int(dist), "cm")
        return dist

    # 已經鎖定：先量正前方，目標還在就不動
    dist = measure_at(angle)
    if dist < lock_dist:
        miss = 0
        return dist

    # 正前方沒有了：往左右各找一次，找到就轉過去
    for a in [angle - find_step, angle + find_step]:
        if a < pan_min or a > pan_max:
            continue                       # 超出範圍就跳過
        dist = measure_at(a)
        if dist < lock_dist:
            angle = a
            miss = 0
            return dist

    # 左右也沒有：連續 3 次找不到 → 回到掃描
    miss = miss + 1
    if miss >= 3:
        locked = False
        print("目標消失，回到掃描")
    return 999

# === 停止：慢慢轉回中間，到了就讓馬達休息 ===
# 回傳：固定 999，代表沒有物體
def stop_step():
    global angle
    if angle > 90:
        angle = angle - step
        move_pan(angle)
    elif angle < 90:
        angle = angle + step
        move_pan(angle)
    else:
        pan_servo.duty(0)                  # duty 0 = 不送訊號，馬達不會一直出聲
    time.sleep_ms(50)
    return 999

# === BOOT 鍵：切換雷射保險（只有在現場的人按得到）===
def check_button():
    global armed
    if boot_button.value() == 0:
        laser.value(0)                     # 按著的時候先關掉雷射
        armed = not armed                  # 上鎖變解除，解除變上鎖
        print("雷射保險解除：", armed)
        while boot_button.value() == 0:    # 等手放開，避免按一次切換很多次
            time.sleep(0.05)

# === MQTT：收到指令，例如 mode=track、mute=1、lock=30 ===
# 參數：topic = 從哪裡來、msg = 指令內容（bytes）
def on_message(topic, msg):
    global mode, locked, armed, muted, lock_dist
    print("收到指令:", msg)
    try:
        key, value = msg.decode().split("=")       # "mode=track" → "mode" 和 "track"
        if key == "mode" and value in ("scan", "track", "stop"):
            if value != mode:
                armed = False                      # 換模式時雷射自動上鎖
            mode = value
            locked = False
        elif key == "mute":
            muted = (value == "1")
        elif key == "lock":
            lock_dist = max(10, min(80, int(value)))   # 限制在 10~80 cm
        else:
            print("不認識的指令，已忽略")           # 沒有開雷射的指令，所以遠端不能開雷射
    except ValueError:
        print("指令格式錯誤，已忽略")               # 例如 lock=abc

# === MQTT：連線 ===
def connect_mqtt():
    global mqtt_client, last_try
    laser.value(0)                                 # 連線可能要等幾秒，先關掉雷射
    last_try = time.ticks_ms()
    try:
        client = MQTTClient(student_id, broker_addr, port=broker_port,
                            user=mqtt_user, password=mqtt_pw, keepalive=30)
        client.set_callback(on_message)            # 收到訊息時呼叫 on_message
        # 遺囑（LWT）：ESP32 突然斷電時，由 Broker 幫忙發 offline
        client.set_last_will(topic_online, "offline", retain=True, qos=1)
        client.connect()
        client.subscribe(topic_cmd_nr, qos=1)
        client.subscribe(topic_cmd_pc, qos=1)
        client.publish(topic_online, "online", retain=True, qos=1)
        mqtt_client = client
        print("MQTT 連線成功")
    except Exception as e:                         # 斷線、帳密錯誤都接住，砲台繼續掃描
        mqtt_client = None
        print("MQTT 連線失敗，10 秒後重試:", repr(e))

# === MQTT：收指令、送入侵事件、每秒送狀態 ===
# 參數：dist = 這一圈量到的距離（cm）
def mqtt_step(dist):
    global mqtt_client, alert, last_status
    if mqtt_client is None:                        # 沒連上，每 10 秒重試一次
        if time.ticks_diff(time.ticks_ms(), last_try) > 10000:
            connect_mqtt()
        return
    try:
        mqtt_client.check_msg()                    # 有指令就會呼叫 on_message
        if alert is not None:                      # 入侵事件不能漏，用 QoS 1
            mqtt_client.publish(topic_alert, json.dumps(alert), qos=1)
            alert = None
        if time.ticks_diff(time.ticks_ms(), last_status) > 1000:   # 每 1 秒送一次狀態
            last_status = time.ticks_ms()
            if dist >= max_range:
                show_dist = -1                     # -1 = 前面沒有物體
            else:
                show_dist = int(dist)
            status = {"mode": mode, "dist": show_dist, "angle": angle,
                      "locked": locked, "laser": laser.value(), "armed": armed,
                      "muted": muted, "lock_dist": lock_dist, "intrusions": intrusions,
                      "temp": temperature, "hum": humidity}
            mqtt_client.publish(topic_status, json.dumps(status))
    except Exception as e:
        print("MQTT 斷線:", repr(e))
        mqtt_client = None                         # 之後會自動重連

# === 主程式 ===
wifi_ok = connect_wifi()
if wifi_ok:
    connect_mqtt()
else:
    print("連不到 WiFi，砲台照常掃描，但是沒有通知")

set_servo(tilt_servo, tilt_angle)          # 俯仰固定在這個角度
set_servo(pan_servo, pan_now)              # 水平先轉到中間
print("Turret ready. 按 BOOT 鍵可以切換雷射保險")

try:
    while True:
        check_button()

        # --- 依模式轉動並量距離 ---
        if mode == "scan":
            dist = scan_step()
        elif mode == "track":
            dist = track_step()
        else:
            dist = stop_step()

        # --- 雷射：追蹤中、已鎖定、保險已解除，三個都成立才亮 ---
        firing = mode == "track" and locked and armed
        if firing:
            laser.value(1)
        else:
            laser.value(0)

        # --- 燈號 ---
        if firing:
            set_color(1, 0, 0)             # 紅燈 = 雷射發射中
        elif locked:
            set_color(1, 1, 0)             # 黃燈 = 鎖定，但雷射上鎖
        elif mode == "stop":
            set_color(1, 0, 1)             # 紫燈 = 停止
        else:
            set_color(0, 1, 0)             # 綠燈 = 掃描中

        # --- 聲音：鎖定而且沒有靜音才叫 ---
        if locked and not muted:
            buzzer.freq(1000)
            buzzer.duty(512)
        else:
            buzzer.duty(0)

        read_dht()
        if wifi_ok:
            mqtt_step(dist)

except KeyboardInterrupt:                  # 在 Thonny 按停止
    print("Interrupted by user via REPL.")

finally:                                   # 不管怎麼結束，都把東西關掉
    laser.value(0)
    buzzer.duty(0)
    set_color(0, 0, 0)
    pan_servo.duty(0)
    if mqtt_client is not None:
        mqtt_client.publish(topic_online, "offline", retain=True, qos=1)
        mqtt_client.disconnect()
    print("System stopped safely.")
