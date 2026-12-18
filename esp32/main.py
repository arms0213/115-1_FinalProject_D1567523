from machine import Pin, PWM
import network
import socket
import json
import time
import dht
from umqtt.simple import MQTTClient

print("System starting...")

# === WiFi / MQTT 設定（帳密放在 wifi_config.py，不上傳 GitHub）===
try:
    import wifi_config
    wifi_stations = wifi_config.wifi_stations
    broker_addr = wifi_config.broker_addr
    broker_port = wifi_config.broker_port
    mqtt_user = wifi_config.mqtt_user
    mqtt_pw = wifi_config.mqtt_pw
    student_id = wifi_config.student_id
except ImportError:
    print("找不到 wifi_config.py，只開熱點模式（沒有 MQTT）")
    wifi_stations = []
    broker_addr = None
    student_id = "D0000000"

# 連不到 WiFi 時，ESP32 自己開熱點，手機網頁一樣能控制（發表現場的備案）
ap_ssid = "ESP32-Turret"       # ESP32 熱點名稱
ap_password = "12345678"       # 熱點密碼（至少 8 碼）

# MQTT Topic 規劃（詳見 docs/topics.md）
# 課堂 Broker 的規定：client ID 用學號，而且只能發布到「client ID/aita/esp32/...」底下
mqtt_client_id = student_id
topic_base = student_id + "/aita/esp32/desk"
topic_status = (topic_base + "/status").encode()   # ESP32 → 每秒狀態
topic_alert = (topic_base + "/alert").encode()     # ESP32 → 入侵事件
topic_online = (topic_base + "/online").encode()   # ESP32 → 上線／離線（LWT）
# 指令由 Node-RED（學號-nr）和電腦端（學號-pc）各自發布，ESP32 兩個都訂閱
topic_cmds = [(student_id + "-nr/aita/esp32/desk/cmd").encode(),
              (student_id + "-pc/aita/esp32/desk/cmd").encode()]
status_interval = 1000         # ms，多久送一次狀態
mqtt_retry = 10000             # ms，MQTT 斷線後多久重連一次

# === Pin 定義 ===
# 超音波 HC-SR04（Echo 經 10KΩ/20KΩ 分壓，同講義 p.81）
trig = Pin(18, Pin.OUT)
echo = Pin(32, Pin.IN)

# 兩顆 SG90 伺服馬達：水平轉向(pan) + 上下俯仰(tilt)
pan_servo = PWM(Pin(13), freq=50)
tilt_servo = PWM(Pin(14), freq=50)

# 雷射模組（經 XY-MOS 觸發模組驅動，IO27 接 TRIG/PWM）
laser = Pin(27, Pin.OUT)
laser.value(0)

# 全彩 LED（各串 220Ω 電阻）
r = Pin(23, Pin.OUT)  # 紅色
g = Pin(22, Pin.OUT)  # 綠色
b = Pin(21, Pin.OUT)  # 藍色

# 無源蜂鳴器
buzzer = PWM(Pin(25))
buzzer.duty(0)

# DHT11 溫溼度感測器（DATA 接 GPIO4，同講義 09-1）
dht_sensor = dht.DHT11(Pin(4))

# 手動停止按鍵（GPIO 0 = BOOT 鍵）
stop_button = Pin(0, Pin.IN, Pin.PULL_UP)

# === 閾值設定 ===
max_range = 100       # cm，雷達最大顯示距離，超過視為沒有物體
lock_dist = 40        # cm，追蹤模式下物體比這個近就鎖定
step = 3              # 每次轉幾度
servo_min = 26        # 0 度時的 duty（SG90 約 0.5ms），轉不到底可微調
servo_max = 123       # 180 度時的 duty（SG90 約 2.4ms），轉不到底可微調
tilt_min = 60         # 俯仰角限制：雷射不要往上打到人眼的高度（手機「校正」可以改）
tilt_max = 100
tilt_trim = 0         # 俯仰中心校正：90 度時頂板不水平，就用手機 +1 / -1 調整
wide_min = 40         # 校正時「放寬範圍」用的暫時上下限
wide_max = 140
calib_file = "calib.json"   # 校正結果存在 ESP32 裡，重新開機也會記得
ping_gap = 50         # ms，超音波兩次量測至少間隔這麼久，避免收到上一次的回音
pan_speed = 6         # 手動/停止時，水平每圈最多轉幾度（慢慢轉，底座比較不會被甩動）
tilt_speed = 3        # 俯仰每圈最多轉幾度
relax_ms = 800        # 馬達停在同一個角度超過這麼久（ms）就放鬆，避免一直滋滋叫
dht_interval = 2000   # ms，DHT11 最快 1 秒讀一次，這裡 2 秒讀一次比較穩
relax_tilt = False    # 俯仰馬達要撐住頂板的重量，不放鬆（True = 停住後放鬆，會變得軟軟的）

# === 狀態變數 ===
distances = [-1] * (180 // step + 1)   # 每個角度最新量到的距離，-1 = 沒有物體
angle = 0             # 目前水平角度
direction = 1         # 1 = 往 180 度轉，-1 = 往 0 度轉
tilt = 90             # 目前俯仰角度
tilt_target = 90      # 手機滑桿設定的俯仰角度（馬達會慢慢轉過去）
mode = "scan"         # scan = 掃描、track = 自動追蹤、manual = 手機遙控、stop = 停止
armed = False         # 雷射保險：手機按「解除保險」後才可以發射
fire_until = 0        # 手動模式：按住發射鍵時，雷射亮到這個時間（ms）
manual_pan = 90       # 手動模式：手機滑桿設定的水平角度
muted = True          # 靜音開關：True = 蜂鳴器不叫（手機網頁上可以切換）

last_pan = -1         # 水平馬達上一次轉到的角度
pan_moved_at = 0      # 水平馬達上一次轉動的時間（ms）
pan_relaxed = False
tilt_moved_at = 0     # 俯仰馬達上一次轉動的時間（ms）
tilt_relaxed = False
last_ping = 0         # 上一次超音波量測的時間（ms）

locked = False        # 追蹤模式：是否鎖定目標
lock_angle = 0        # 鎖定目標的角度
offsets = [-step, 0, step]   # 鎖定後在目標左、中、右各量一次
probe = 0
probe_results = []
miss = 0              # 連續幾輪找不到目標

intrusions = 0        # 開機後偵測到幾次入侵
pending_alert = None  # 還沒送出去的入侵事件（dict）
wifi_ok = False       # 有沒有連上 WiFi 基地台
mqtt_client = None    # MQTT 連線，None = 還沒連上
last_status = 0       # 上一次送狀態的時間（ms）
last_mqtt_try = 0     # 上一次嘗試連 MQTT 的時間（ms）
temperature = None    # 最新溫度（°C），None = 還沒讀到或讀取失敗
humidity = None       # 最新濕度（%）
last_dht = 0          # 上一次讀 DHT11 的時間（ms）

# === 連上 WiFi ===
def start_ap():
    ap = network.WLAN(network.AP_IF)
    ap.active(True)
    ap.config(essid=ap_ssid, password=ap_password, authmode=network.AUTH_WPA_WPA2_PSK)
    while not ap.active():
        time.sleep(0.1)
    print("熱點已開啟:", ap_ssid)
    return ap.ifconfig()[0]

def connect_station():
    station = network.WLAN(network.STA_IF)
    station.active(False)    # 先停用ESP32的 wifi 功能
    time.sleep(1)
    station.active(True)     # 啟用ESP32的 wifi 功能
    for st in wifi_stations:
        print("Connect to", st["SSID"], end="")
        station.connect(st["SSID"], st["PASSWD"])
        for i in range(20):
            if station.isconnected():
                print(" 成功")
                return station.ifconfig()[0]
            print(".", end="")
            time.sleep(0.5)
        print(" 失敗")
        station.disconnect()
    return None

# === 超音波距離測量（同講義 p.83）===
def get_distance():
    global last_ping
    wait = ping_gap - time.ticks_diff(time.ticks_ms(), last_ping)
    if wait > 0:
        time.sleep_ms(wait)          # 跟上一次量測隔太近就先等一下
    last_ping = time.ticks_ms()
    trig.value(0)
    time.sleep_us(2)
    trig.value(1)
    time.sleep_us(10)
    trig.value(0)
    timeout = time.ticks_add(time.ticks_us(), 30000)
    while echo.value() == 0:
        if time.ticks_diff(time.ticks_us(), timeout) > 0:
            return 999
    start = time.ticks_us()
    end = start
    while echo.value() == 1:
        end = time.ticks_us()
        if time.ticks_diff(end, start) > 30000:
            break
    duration = time.ticks_diff(end, start)
    distance = (duration / 2) / 29.1   # cm
    if distance < 2:
        return 999                   # 小於 2 cm 是雜訊（HC-SR04 量不到這麼近）
    return distance

# === DHT11 溫溼度（每 2 秒讀一次；讀取失敗就設成 None，不讓程式當掉）===
def read_dht():
    global temperature, humidity, last_dht
    if time.ticks_diff(time.ticks_ms(), last_dht) < dht_interval:
        return
    last_dht = time.ticks_ms()
    try:
        dht_sensor.measure()
        temperature = dht_sensor.temperature()
        humidity = dht_sensor.humidity()
    except OSError:
        temperature = None           # 感測器沒接好、讀取逾時
        humidity = None
        print("DHT11 讀取失敗")

# === 伺服馬達轉到指定角度 ===
def set_servo(servo, a):
    duty = int(servo_min + a * (servo_max - servo_min) / 180)
    servo.duty(duty)

def clamp(v, low, high):
    if v < low:
        return low
    if v > high:
        return high
    return v

# 從 cur 往 target 前進，一次最多走 max_step 度
def toward(cur, target, max_step):
    if cur < target:
        return min(cur + max_step, target)
    if cur > target:
        return max(cur - max_step, target)
    return cur

# === 全彩 LED 顏色函式 ===
def set_color(red, green, blue):
    r.value(red)
    g.value(green)
    b.value(blue)

# === 轉到某個角度並量距離 ===
def measure_at(a):
    global angle, last_pan, pan_moved_at, pan_relaxed
    angle = a
    if a != last_pan:                # 角度有變才轉（停在同一角度時讓馬達休息）
        set_servo(pan_servo, a)
        last_pan = a
        pan_moved_at = time.ticks_ms()
        pan_relaxed = False
        time.sleep(0.04)             # 等伺服馬達轉到定位
    dist = get_distance()
    if dist >= max_range:
        distances[a // step] = -1
    else:
        distances[a // step] = int(dist)
    return dist

# === 掃描模式：來回掃一格 ===
def scan_step():
    global angle, direction
    dist = measure_at(angle)
    next_angle = angle + step * direction
    if next_angle >= 180:
        next_angle = 180
        direction = -1
    elif next_angle <= 0:
        next_angle = 0
        direction = 1
    angle = next_angle
    return dist

# === 追蹤模式：沒鎖定就掃描，鎖定後跟著目標轉 ===
def track_step():
    global locked, lock_angle, probe, probe_results, miss, angle
    if not locked:
        found_angle = angle
        dist = scan_step()
        if dist < lock_dist:
            locked = True
            lock_angle = found_angle
            probe = 0
            probe_results = []
            miss = 0
            print("鎖定目標！角度", lock_angle, "距離", int(dist), "cm")
            record_intrusion(lock_angle, dist)
        return dist

    # 已鎖定：在目標的左、中、右各量一次，往最近的那邊轉
    a = clamp(lock_angle + offsets[probe], 0, 180)
    dist = measure_at(a)
    probe_results.append((dist, a))
    probe = probe + 1

    if probe == 3:
        best = min(probe_results)    # 距離最近的 (距離, 角度)
        if best[0] < lock_dist:
            lock_angle = best[1]
            miss = 0
        else:
            miss = miss + 1
            if miss >= 3:
                locked = False
                angle = lock_angle
                print("目標消失，回到掃描")
        probe = 0
        probe_results = []
    return dist

# === 手動模式：照手機滑桿的角度慢慢轉過去 ===
def manual_step():
    return measure_at(toward(angle, manual_pan, pan_speed))

# === 停止模式：雷射關閉，慢慢轉回正中間後馬達放鬆 ===
def stop_step():
    global tilt_target
    tilt_target = clamp(90, tilt_min, tilt_max)
    if angle != 90:
        measure_at(toward(angle, 90, pan_speed))
    else:
        time.sleep_ms(50)            # 停止時不用一直量，讓迴圈慢一點
    return 999

# === 決定雷射要不要亮 ===
def laser_should_fire():
    if mode == "stop":
        return False                 # 停止模式一律不發射
    if not armed:
        return False                 # 沒解除保險，一律不發射
    if mode == "track" and locked:
        return True
    if mode == "manual" and time.ticks_diff(fire_until, time.ticks_ms()) > 0:
        return True
    return False

# === 馬達停住一陣子就放鬆（duty 0 = 不送訊號，馬達就不會硬撐）===
def relax_servos():
    global pan_relaxed, tilt_relaxed
    now = time.ticks_ms()
    if not pan_relaxed and time.ticks_diff(now, pan_moved_at) > relax_ms:
        pan_servo.duty(0)
        pan_relaxed = True
    if relax_tilt and not tilt_relaxed and time.ticks_diff(now, tilt_moved_at) > relax_ms:
        tilt_servo.duty(0)
        tilt_relaxed = True

def move_tilt(a):
    global tilt, tilt_moved_at, tilt_relaxed
    tilt = clamp(a, tilt_min, tilt_max)
    set_servo(tilt_servo, clamp(tilt + tilt_trim, 0, 180))   # 加上中心校正值
    tilt_moved_at = time.ticks_ms()
    tilt_relaxed = False

# 俯仰慢慢轉到滑桿設定的角度
def tilt_step():
    if tilt != tilt_target:
        move_tilt(toward(tilt, tilt_target, tilt_speed))

# === 讀取 / 儲存校正結果 ===
def load_calib():
    global tilt_trim, tilt_min, tilt_max
    try:
        with open(calib_file) as f:
            c = json.loads(f.read())
        tilt_trim = c["trim"]
        tilt_min = c["tmin"]
        tilt_max = c["tmax"]
        print("讀到校正: 中心", tilt_trim, "範圍", tilt_min, "~", tilt_max)
    except (OSError, ValueError, KeyError):
        print("沒有校正檔，使用預設值")

def save_calib():
    with open(calib_file, "w") as f:
        f.write(json.dumps({"trim": tilt_trim, "tmin": tilt_min, "tmax": tilt_max}))
    print("校正已儲存: 中心", tilt_trim, "範圍", tilt_min, "~", tilt_max)

# === 記下一次入侵事件，等一下由 MQTT 送出 ===
def record_intrusion(a, dist):
    global intrusions, pending_alert
    intrusions = intrusions + 1
    pending_alert = {"angle": a, "dist": int(dist), "count": intrusions}

# === 處理指令，例如 /cmd?mode=track 或 /cmd?tilt=80 ===
# from_mqtt = True 表示指令是從網路（Node-RED／電腦）來的
def do_command(path, from_mqtt=False):
    global mode, armed, fire_until, manual_pan, locked, muted, tilt_target
    global tilt_trim, tilt_min, tilt_max, lock_dist
    query = path.split("?")[1]
    for pair in query.split("&"):
        if "=" not in pair:
            continue
        key, value = pair.split("=")
        if from_mqtt and key in ("arm", "fire"):
            # 安全設計：雷射只能在現場用手機網頁解除保險，遠端不能開雷射
            print("遠端指令不能控制雷射，已忽略:", pair)
            continue
        if key == "lock":                    # 改警戒距離門檻（cm）
            lock_dist = clamp(int(value), 10, 80)
            print("警戒距離改成:", lock_dist, "cm")
        elif key == "mode" and value in ("scan", "track", "manual", "stop"):
            if value != mode:
                armed = False        # 換模式時雷射保險自動上鎖，比較安全
                fire_until = time.ticks_ms()
            mode = value
            locked = False
            if mode == "manual":
                manual_pan = angle // step * step   # 從目前的位置開始，不會突然轉一大圈
            print("切換模式:", mode)
        elif key == "arm":
            armed = (value == "1") and mode != "stop"
            print("雷射保險:", "解除" if armed else "上鎖")
        elif key == "fire":
            if value == "1":
                fire_until = time.ticks_add(time.ticks_ms(), 1000)   # 手機要一直送，放開 1 秒後自動熄滅
            else:
                fire_until = time.ticks_ms()
        elif key == "pan":
            manual_pan = clamp(int(value) // step * step, 0, 180)
        elif key == "tilt":
            tilt_target = clamp(int(value), tilt_min, tilt_max)
        elif key == "trim":                  # 中心校正 +1 / -1
            tilt_trim = clamp(tilt_trim + int(value), -30, 30)
            move_tilt(tilt)
            save_calib()
        elif key == "wide":                  # 暫時放寬範圍，方便量出會卡到的角度
            tilt_min = wide_min
            tilt_max = wide_max
            print("範圍暫時放寬:", tilt_min, "~", tilt_max)
        elif key == "setmin":                # 目前角度（往內縮 3 度）設為下限
            tilt_min = clamp(tilt + 3, wide_min, 90)
            tilt_target = clamp(tilt_target, tilt_min, tilt_max)
            save_calib()
        elif key == "setmax":                # 目前角度（往內縮 3 度）設為上限
            tilt_max = clamp(tilt - 3, 90, wide_max)
            tilt_target = clamp(tilt_target, tilt_min, tilt_max)
            save_calib()
        elif key == "mute":
            muted = (value == "1")
            if muted:
                buzzer.duty(0)
            print("靜音:", "開" if muted else "關")

# === 處理手機網頁的連線（不會卡住主迴圈）===
def handle_web():
    try:
        client, addr = server.accept()
    except OSError:
        return                       # 沒有人連線，直接回去掃描
    try:
        client.settimeout(1)
        request = b""
        while b"\r\n\r\n" not in request and len(request) < 4096:
            chunk = client.recv(1024)      # 標頭要整個讀完，否則關閉時手機會收到連線重置
            if not chunk:
                break
            request = request + chunk
        path = request.split(b" ")[1].decode()
        if path.startswith("/cmd?"):
            do_command(path)
            client.sendall("HTTP/1.1 200 OK\r\nConnection: close\r\n\r\nOK")
        elif path.startswith("/data"):
            body = json.dumps({"a": angle, "step": step, "d": distances, "max": max_range,
                               "alarm": lock_dist, "mode": mode, "armed": armed,
                               "locked": locked, "lock": lock_angle,
                               "laser": laser.value(), "tilt": tilt,
                               "tilt_t": tilt_target, "tmin": tilt_min, "tmax": tilt_max,
                               "muted": muted, "trim": tilt_trim,
                               "temp": temperature, "hum": humidity})
            client.sendall("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                           "Connection: close\r\n\r\n")
            client.sendall(body)
        else:
            client.sendall("HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n"
                           "Connection: close\r\n\r\n")
            client.sendall(page)
    except (OSError, IndexError, ValueError):
        pass
    client.close()

# === MQTT：收到 Dashboard 送來的指令 ===
def on_message(topic, msg):
    print("收到指令:", msg)
    try:
        do_command("/cmd?" + msg.decode(), True)
    except (ValueError, IndexError):
        print("指令格式錯誤，已忽略")     # 例如 lock=abc，不讓程式當掉

# === MQTT：連線（設定遺囑訊息 LWT，斷線時 Broker 自動發 offline）===
def connect_mqtt():
    global mqtt_client, last_mqtt_try
    last_mqtt_try = time.ticks_ms()
    try:
        client = MQTTClient(mqtt_client_id, broker_addr, port=broker_port,
                            user=mqtt_user, password=mqtt_pw, keepalive=30)
        client.set_callback(on_message)
        client.set_last_will(topic_online, b"offline", retain=True, qos=1)
        client.connect()
        for t in topic_cmds:
            client.subscribe(t, qos=1)
        client.publish(topic_online, b"online", retain=True, qos=1)
        mqtt_client = client
        print("MQTT 連線成功:", broker_addr)
    except OSError as e:
        mqtt_client = None
        print("MQTT 連線失敗，", mqtt_retry // 1000, "秒後重試:", e)

# === MQTT：每一圈收指令、送入侵事件、每秒送狀態 ===
def mqtt_step(dist):
    global mqtt_client, pending_alert, last_status
    if not wifi_ok:
        return                       # 熱點模式沒有網路，不用 MQTT
    if mqtt_client is None:
        if time.ticks_diff(time.ticks_ms(), last_mqtt_try) > mqtt_retry:
            connect_mqtt()
        return
    try:
        mqtt_client.check_msg()      # 有指令就會呼叫 on_message，沒有就馬上回來
        if pending_alert is not None:
            mqtt_client.publish(topic_alert, json.dumps(pending_alert), qos=1)
            pending_alert = None
        now = time.ticks_ms()
        if time.ticks_diff(now, last_status) > status_interval:
            last_status = now
            status = {"mode": mode, "dist": int(dist) if dist < max_range else -1,
                      "angle": angle, "tilt": tilt, "locked": locked,
                      "laser": laser.value(), "armed": armed, "muted": muted,
                      "lock_dist": lock_dist, "intrusions": intrusions,
                      "temp": temperature, "hum": humidity}
            mqtt_client.publish(topic_status, json.dumps(status))
    except OSError as e:
        print("MQTT 斷線:", e)
        mqtt_client = None           # 下一圈開始倒數重連，砲台照常運作

# === 主程式 ===
ip = None
if len(wifi_stations) > 0:
    ip = connect_station()
if ip is None:
    print("連不到 WiFi，改開熱點（只有手機網頁，沒有 MQTT）")
    ip = start_ap()
else:
    wifi_ok = True
    connect_mqtt()

# 讀入網頁檔（index.html 要一起上傳到 ESP32）
with open("index.html") as f:
    page = f.read()

server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("0.0.0.0", 80))
server.listen(4)
server.setblocking(False)            # 不等待連線，主迴圈才能一直掃描

load_calib()
move_tilt(tilt)
print("Turret ready.")
print("手機連上 WiFi 後打開瀏覽器輸入: http://" + ip)
print("按下 BOOT 鍵可中斷運作。")

try:
    while True:
        if stop_button.value() == 0:
            print("Manual stop detected, exiting loop...")
            break

        # --- 依模式轉動並量測 ---
        if mode == "scan":
            dist = scan_step()
        elif mode == "track":
            dist = track_step()
        elif mode == "manual":
            dist = manual_step()
        else:
            dist = stop_step()
        tilt_step()

        # --- 雷射 ---
        firing = laser_should_fire()
        laser.value(1 if firing else 0)

        # --- 燈號與聲音 ---
        if firing:
            set_color(1, 0, 0)                     # 發射中 = 紅燈
            if muted:
                buzzer.duty(0)
            else:
                buzzer.freq(int(2000 - min(dist, max_range) * 15))   # 越近越高音
                buzzer.duty(512)
        elif mode == "track" and locked:
            set_color(1, 1, 0)                     # 鎖定但保險未解除 = 黃燈
            buzzer.duty(0)
        elif mode == "manual":
            set_color(0, 0, 1)                     # 手動模式 = 藍燈
            buzzer.duty(0)
        elif mode == "stop":
            set_color(1, 0, 1)                     # 停止 = 紫燈
            buzzer.duty(0)
        else:
            set_color(0, 1, 0)                     # 掃描中 = 綠燈
            buzzer.duty(0)

        read_dht()
        relax_servos()
        handle_web()
        mqtt_step(dist)

except KeyboardInterrupt:
    print("Interrupted by user via REPL.")

finally:
    laser.value(0)
    buzzer.duty(0)
    set_color(0, 0, 0)
    set_servo(pan_servo, 90)         # 停止時轉回正中間
    server.close()
    if mqtt_client is not None:
        try:
            mqtt_client.publish(topic_online, b"offline", retain=True, qos=1)
            mqtt_client.disconnect()
        except OSError:
            pass
    print("System stopped safely.")
