# 書桌入侵警戒砲台：ESP32 端主程式（MicroPython）
# 整體流程：開機 → 連 WiFi → 連 MQTT → 開手機網頁 → 進入 while True 主迴圈
# 主迴圈每一圈：轉馬達量距離 → 決定雷射 → 燈號聲音 → 讀溫溼度 → 處理手機網頁 → 收送 MQTT
#
# --- 匯入模組 ---
# Pin = 控制腳位高低電位、PWM = 用脈波控制馬達角度和蜂鳴器音調
from machine import Pin, PWM
import network  # WiFi 連線
import socket  # 做手機網頁用的網路連線
import json  # dict 和 JSON 文字互相轉換
import time  # 計時、等待
import dht  # DHT11 溫溼度感測器
from umqtt.simple import MQTTClient, MQTTException  # MQTT 收發訊息、Broker 拒絕時的錯誤

print("System starting...")

# === WiFi / MQTT 設定（帳密放在 wifi_config.py，不上傳 GitHub）===
# try：設定檔存在就用裡面的帳密；不存在時跳到 except，程式不會當掉
try:
    import wifi_config
    wifi_stations = wifi_config.wifi_stations  # WiFi 清單，每一筆是 {SSID, PASSWD}
    broker_addr = wifi_config.broker_addr  # MQTT Broker 的位址
    broker_port = wifi_config.broker_port  # MQTT Broker 的 port（1883）
    mqtt_user = wifi_config.mqtt_user  # Broker 帳號
    mqtt_pw = wifi_config.mqtt_pw  # Broker 密碼
    student_id = wifi_config.student_id  # 學號，用來組出 client ID 和 topic
except ImportError:
    print("找不到 wifi_config.py，只開熱點模式（沒有 MQTT）")
    # 空的 list：下面的主程式看到沒有 WiFi 可連，就會改開熱點
    wifi_stations = []
    broker_addr = None
    student_id = "D0000000"

# 連不到 WiFi 時，ESP32 自己開熱點，手機網頁一樣能控制（發表現場的備案）
ap_ssid = "ESP32-Turret"       # ESP32 熱點名稱
ap_password = "12345678"       # 熱點密碼（至少 8 碼）

# MQTT Topic 規劃（詳見 docs/topics.md）
# 課堂 Broker 的規定：client ID 用學號，而且只能發布到「client ID/aita/esp32/...」底下
mqtt_client_id = student_id  # ESP32 連 Broker 用的名字，不能和別人重複
topic_base = student_id + "/aita/esp32/desk"  # 下面三個 topic 共用的開頭
# .encode() 把字串轉成 bytes，因為 umqtt 傳送時用的是 bytes
topic_status = (topic_base + "/status").encode()   # ESP32 → 每秒狀態
topic_alert = (topic_base + "/alert").encode()     # ESP32 → 入侵事件
topic_online = (topic_base + "/online").encode()   # ESP32 → 上線／離線（LWT）
# 指令由 Node-RED（學號-nr）和電腦端（學號-pc）各自發布，ESP32 兩個都訂閱
topic_cmds = [(student_id + "-nr/aita/esp32/desk/cmd").encode(),
              (student_id + "-pc/aita/esp32/desk/cmd").encode()]
status_interval = 1000         # ms，多久送一次狀態
mqtt_retry = 10000             # ms，MQTT 斷線後多久重連一次
# MQTT 可能發生的錯誤，全部接住才不會讓砲台停掉：
# OSError = 網路斷線、MQTTException = Broker 拒絕（例如帳密錯誤）
# IndexError、AssertionError = Broker 沒回應就關閉連線，或回應的內容不對
mqtt_errors = (OSError, MQTTException, IndexError, AssertionError)

# === Pin 定義 ===
# 超音波 HC-SR04（Echo 經 10KΩ/20KΩ 分壓，同講義 p.81）
# Trig 由 ESP32 送出訊號（輸出）；Echo 由感測器回傳訊號（輸入）
trig = Pin(18, Pin.OUT)
echo = Pin(32, Pin.IN)

# 兩顆 SG90 伺服馬達：水平轉向(pan) + 上下俯仰(tilt)
# 伺服馬達固定用 50Hz（每 20ms 一個脈波），用脈波的寬度決定轉到幾度
pan_servo = PWM(Pin(13), freq=50)
tilt_servo = PWM(Pin(14), freq=50)

# 雷射模組（經 XY-MOS 觸發模組驅動，IO27 接 TRIG/PWM）
laser = Pin(27, Pin.OUT)
# 開機先關掉雷射，確保安全
laser.value(0)

# 全彩 LED（各串 220Ω 電阻）
r = Pin(23, Pin.OUT)  # 紅色
g = Pin(22, Pin.OUT)  # 綠色
b = Pin(21, Pin.OUT)  # 藍色

# 無源蜂鳴器
buzzer = PWM(Pin(25))
# duty(0) = 不出聲
buzzer.duty(0)

# DHT11 溫溼度感測器（DATA 接 GPIO4，同講義 09-1）
dht_sensor = dht.DHT11(Pin(4))

# 手動停止按鍵（GPIO 0 = BOOT 鍵）
# PULL_UP：沒按時讀到 1，按下時讀到 0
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
# 180 // 3 + 1 = 61 格，用 [-1] * 61 產生一個全部都是 -1 的 list
distances = [-1] * (180 // step + 1)   # 每個角度最新量到的距離，-1 = 沒有物體
angle = 0             # 目前水平角度
direction = 1         # 1 = 往 180 度轉，-1 = 往 0 度轉
tilt = 90             # 目前俯仰角度
tilt_target = 90      # 手機滑桿設定的俯仰角度（馬達會慢慢轉過去）
mode = "scan"         # scan = 掃描、track = 自動追蹤、manual = 手機遙控、stop = 停止
# armed 開機預設 False：一定要有人到手機網頁解除，雷射才可能亮
armed = False         # 雷射保險：手機按「解除保險」後才可以發射
fire_until = 0        # 手動模式：按住發射鍵時，雷射亮到這個時間（ms）
manual_pan = 90       # 手動模式：手機滑桿設定的水平角度
muted = True          # 靜音開關：True = 蜂鳴器不叫（手機網頁上可以切換）

last_pan = -1         # 水平馬達上一次轉到的角度
pan_moved_at = 0      # 水平馬達上一次轉動的時間（ms）
pan_relaxed = False   # 水平馬達現在是不是放鬆狀態（沒有送訊號）
tilt_moved_at = 0     # 俯仰馬達上一次轉動的時間（ms）
tilt_relaxed = False   # 俯仰馬達現在是不是放鬆狀態（沒有送訊號）
last_ping = 0         # 上一次超音波量測的時間（ms）

locked = False        # 追蹤模式：是否鎖定目標
lock_angle = 0        # 鎖定目標的角度
# step = 3，所以是 [-3, 0, 3]
offsets = [-step, 0, step]   # 鎖定後在目標左、中、右各量一次
probe = 0  # 目前量到左(0)、中(1)、右(2)的哪一個
probe_results = []  # 存這一輪三次的 (距離, 角度)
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
# 開啟 ESP32 自己的 WiFi 熱點
# 回傳：熱點的 IP 位址（字串）
def start_ap():
    # AP_IF = 熱點模式（讓別人連我）；STA_IF = 基地台模式（我去連別人）
    ap = network.WLAN(network.AP_IF)
    ap.active(True)
    ap.config(essid=ap_ssid, password=ap_password, authmode=network.AUTH_WPA_WPA2_PSK)
    # 等熱點真的啟動完成
    while not ap.active():
        time.sleep(0.1)
    print("熱點已開啟:", ap_ssid)
    return ap.ifconfig()[0]  # ifconfig() 的第 0 個是 IP 位址

# 依序嘗試連上 wifi_stations 裡的 WiFi
# 回傳：連上後的 IP 位址；全部失敗回傳 None
def connect_station():
    station = network.WLAN(network.STA_IF)
    station.active(False)    # 先停用ESP32的 wifi 功能
    time.sleep(1)
    station.active(True)     # 啟用ESP32的 wifi 功能
    # 照順序一組一組試，連上就 return，不會再試後面的
    for st in wifi_stations:
        print("Connect to", st["SSID"], end="")
        station.connect(st["SSID"], st["PASSWD"])
        # 每組最多等 20 次 × 0.5 秒 = 10 秒
        for i in range(20):
            if station.isconnected():
                print(" 成功")
                return station.ifconfig()[0]
            print(".", end="")
            time.sleep(0.5)
        print(" 失敗")
        station.disconnect()
    # 全部都連不上，回傳 None，主程式會改開熱點
    return None

# === 超音波距離測量（同講義 p.83）===
# 原理：發出超音波，算聲音來回花多久，再換算成距離。回傳公分，量不到回傳 999
# 用超音波量一次距離
# 變數：wait = 還要等幾毫秒、start／end = Echo 開始和結束的時間、duration = 聲音來回的時間（微秒）
# 回傳：距離（cm），量不到回傳 999
def get_distance():
    global last_ping
    # ticks_diff(現在, 上次) = 經過幾毫秒；用它相減，計時器歸零時也不會算錯
    wait = ping_gap - time.ticks_diff(time.ticks_ms(), last_ping)
    if wait > 0:
        time.sleep_ms(wait)          # 跟上一次量測隔太近就先等一下
    last_ping = time.ticks_ms()
    # 先拉低再送 10 微秒的高電位，HC-SR04 收到後就會發出超音波
    trig.value(0)
    time.sleep_us(2)
    trig.value(1)
    time.sleep_us(10)
    trig.value(0)
    # 最多等 30000 微秒，感測器沒接好時才不會永遠卡在 while
    timeout = time.ticks_add(time.ticks_us(), 30000)
    # 等 Echo 變成 1（開始計時）
    while echo.value() == 0:
        if time.ticks_diff(time.ticks_us(), timeout) > 0:
            return 999
    start = time.ticks_us()
    end = start
    # 等 Echo 變回 0（結束計時），Echo 維持 1 的時間就是聲音來回的時間
    while echo.value() == 1:
        end = time.ticks_us()
        if time.ticks_diff(end, start) > 30000:
            break
    duration = time.ticks_diff(end, start)
    # 除以 2 是因為聲音走了來回；聲音走 1 公分約 29.1 微秒
    distance = (duration / 2) / 29.1   # cm
    if distance < 2:
        return 999                   # 小於 2 cm 是雜訊（HC-SR04 量不到這麼近）
    return distance

# === DHT11 溫溼度（每 2 秒讀一次；讀取失敗就設成 None，不讓程式當掉）===
# 讀取溫溼度，存進 temperature 和 humidity
# 沒有回傳值
def read_dht():
    global temperature, humidity, last_dht
    # 還沒到 2 秒就直接 return，不重複讀
    if time.ticks_diff(time.ticks_ms(), last_dht) < dht_interval:
        return
    last_dht = time.ticks_ms()
    try:
        dht_sensor.measure()
        temperature = dht_sensor.temperature()
        humidity = dht_sensor.humidity()
    # 感測器沒接好會發生 OSError，接住它，程式繼續跑
    except OSError:
        temperature = None           # 感測器沒接好、讀取逾時
        humidity = None
        print("DHT11 讀取失敗")

# === 伺服馬達轉到指定角度 ===
# 把馬達轉到指定角度
# 參數：servo = 要轉哪一顆馬達、a = 角度（0~180）
def set_servo(servo, a):
    # 把 0~180 度按比例換算成 duty 26~123（例如 90 度 → 74）
    duty = int(servo_min + a * (servo_max - servo_min) / 180)
    servo.duty(duty)

# 把 v 限制在 low~high 之間：太小給 low，太大給 high，避免馬達轉過頭
# 參數：v = 要檢查的數字、low = 下限、high = 上限
def clamp(v, low, high):
    if v < low:
        return low
    if v > high:
        return high
    return v

# 從 cur 往 target 前進，一次最多走 max_step 度
# 用途：讓馬達慢慢轉，不會一次甩過去
# 參數：cur = 目前角度、target = 目標角度、max_step = 一次最多走幾度
# 回傳：下一步的角度
def toward(cur, target, max_step):
    # 目標比較大就加，但用 min 確保不會超過目標；目標比較小則相反
    if cur < target:
        return min(cur + max_step, target)
    if cur > target:
        return max(cur - max_step, target)
    return cur

# === 全彩 LED 顏色函式 ===
# 設定全彩 LED 的顏色
# 參數：red、green、blue 各填 1（亮）或 0（不亮）
def set_color(red, green, blue):
    # 1 = 亮、0 = 不亮，例如紅 + 綠 = 黃
    r.value(red)
    g.value(green)
    b.value(blue)

# === 轉到某個角度並量距離 ===
# 水平馬達轉到角度 a，量距離並存進 distances（給手機雷達圖用）
# 參數：a = 角度（0~180）　回傳：距離（cm）
def measure_at(a):
    # global：要在函式裡面「修改」外面的變數，就要先宣告
    global angle, last_pan, pan_moved_at, pan_relaxed
    angle = a
    if a != last_pan:                # 角度有變才轉（停在同一角度時讓馬達休息）
        set_servo(pan_servo, a)
        last_pan = a
        pan_moved_at = time.ticks_ms()
        pan_relaxed = False
        time.sleep(0.04)             # 等伺服馬達轉到定位
    dist = get_distance()
    # a // step 把角度換成 list 的第幾格，例如 90 度 → 第 30 格
    if dist >= max_range:
        distances[a // step] = -1
    else:
        distances[a // step] = int(dist)
    return dist

# === 掃描模式：來回掃一格 ===
# 掃描一格：量一次距離，再把 angle 移到下一格
# 變數：next_angle = 下一次要量的角度　回傳：這次的距離（cm）
def scan_step():
    global angle, direction
    # 先在目前角度量一次，再算出下一次要去的角度
    dist = measure_at(angle)
    next_angle = angle + step * direction
    # 碰到 180 度就改成往回轉，碰到 0 度就改成往前轉
    if next_angle >= 180:
        next_angle = 180
        direction = -1
    elif next_angle <= 0:
        next_angle = 0
        direction = 1
    angle = next_angle
    return dist

# === 追蹤模式：沒鎖定就掃描，鎖定後跟著目標轉 ===
# 追蹤一步：沒鎖定就掃描，鎖定後量左、中、右其中一格
# 變數：found_angle = 發現物體的角度、a = 這次要量的角度、best = 三次中最近的 (距離, 角度)
# 回傳：這次的距離（cm）
def track_step():
    global locked, lock_angle, probe, probe_results, miss, angle
    # 狀態一：還沒鎖定 → 照樣掃描，發現 40 公分內有東西就鎖定
    if not locked:
        # 先記下角度，因為 scan_step() 做完 angle 就變成下一格了
        found_angle = angle
        dist = scan_step()
        if dist < lock_dist:
            locked = True
            lock_angle = found_angle
            probe = 0
            probe_results = []
            miss = 0
            print("鎖定目標！角度", lock_angle, "距離", int(dist), "cm")
            # 記一次入侵，之後由 mqtt_step() 送出通知
            record_intrusion(lock_angle, dist)
        return dist

    # 狀態二：已鎖定
    # 已鎖定：在目標的左、中、右各量一次，往最近的那邊轉
    a = clamp(lock_angle + offsets[probe], 0, 180)
    dist = measure_at(a)
    probe_results.append((dist, a))
    probe = probe + 1

    # 三個方向都量完了，才判斷目標往哪邊移動
    if probe == 3:
        # tuple 比大小會先比第一個值（距離），所以 min 找到的就是最近的
        best = min(probe_results)    # 距離最近的 (距離, 角度)
        # 還在警戒距離內 → 跟著轉過去；不在 → 記一次「沒找到」
        if best[0] < lock_dist:
            lock_angle = best[1]
            miss = 0
        else:
            miss = miss + 1
            # 連續 3 輪都沒找到才放棄，避免一次量測失誤就跟丟
            if miss >= 3:
                locked = False
                angle = lock_angle
                print("目標消失，回到掃描")
        probe = 0
        probe_results = []
    return dist

# === 手動模式：照手機滑桿的角度慢慢轉過去 ===
# 手動模式一步：往手機設定的 manual_pan 轉
# 回傳：這次的距離（cm）
def manual_step():
    # toward 讓角度每圈最多走 6 度，再用 measure_at 轉過去並量距離
    return measure_at(toward(angle, manual_pan, pan_speed))

# === 停止模式：雷射關閉，慢慢轉回正中間後馬達放鬆 ===
# 停止模式一步：兩顆馬達慢慢回到中間，不做偵測
# 回傳：固定 999
def stop_step():
    global tilt_target
    tilt_target = clamp(90, tilt_min, tilt_max)
    if angle != 90:
        measure_at(toward(angle, 90, pan_speed))
    else:
        time.sleep_ms(50)            # 停止時不用一直量，讓迴圈慢一點
    # 回傳 999 代表「沒有物體」
    return 999

# === 決定雷射要不要亮 ===
# 只負責判斷，不直接控制雷射
# 回傳：True = 可以亮、False = 不可以亮
def laser_should_fire():
    # 安全檢查：前面的條件任何一個不符合，就直接 return False
    if mode == "stop":
        return False                 # 停止模式一律不發射
    if not armed:
        return False                 # 沒解除保險，一律不發射
    # 走到這裡代表保險已解除：追蹤模式有鎖定，或手動模式正在按發射鍵，才會亮
    if mode == "track" and locked:
        return True
    if mode == "manual" and time.ticks_diff(fire_until, time.ticks_ms()) > 0:
        return True
    return False

# === 馬達停住一陣子就放鬆（duty 0 = 不送訊號，馬達就不會硬撐）===
# 檢查馬達是否停很久了，是的話就停止送訊號，減少滋滋聲
# 變數：now = 現在的時間（ms）
def relax_servos():
    global pan_relaxed, tilt_relaxed
    now = time.ticks_ms()
    # 還沒放鬆，而且停住超過 800ms，才停止送訊號（俯仰還要 relax_tilt 是 True）
    if not pan_relaxed and time.ticks_diff(now, pan_moved_at) > relax_ms:
        pan_servo.duty(0)
        pan_relaxed = True
    if relax_tilt and not tilt_relaxed and time.ticks_diff(now, tilt_moved_at) > relax_ms:
        tilt_servo.duty(0)
        tilt_relaxed = True

# 俯仰馬達立刻轉到角度 a（會套用安全範圍和中心校正）
# 參數：a = 想要的俯仰角度
def move_tilt(a):
    global tilt, tilt_moved_at, tilt_relaxed
    # 先限制在安全範圍，再轉動
    tilt = clamp(a, tilt_min, tilt_max)
    set_servo(tilt_servo, clamp(tilt + tilt_trim, 0, 180))   # 加上中心校正值
    tilt_moved_at = time.ticks_ms()
    tilt_relaxed = False

# 俯仰慢慢轉到滑桿設定的角度
# 每圈最多走 tilt_speed 度，沒有回傳值
def tilt_step():
    if tilt != tilt_target:
        move_tilt(toward(tilt, tilt_target, tilt_speed))

# === 讀取 / 儲存校正結果 ===
# 開機時從 calib.json 讀回校正值；變數 c = 讀出來的 dict
def load_calib():
    global tilt_trim, tilt_min, tilt_max
    # 第一次開機還沒有校正檔，會發生 OSError，就用上面的預設值
    try:
        with open(calib_file) as f:
            # json.loads：文字 → dict
            c = json.loads(f.read())
        tilt_trim = c["trim"]
        tilt_min = c["tmin"]
        tilt_max = c["tmax"]
        print("讀到校正: 中心", tilt_trim, "範圍", tilt_min, "~", tilt_max)
    except (OSError, ValueError, KeyError):
        print("沒有校正檔，使用預設值")

# 把目前的中心校正和俯仰上下限存進 calib.json
def save_calib():
    with open(calib_file, "w") as f:
        # json.dumps：dict → 文字，寫進檔案，重開機也還在
        f.write(json.dumps({"trim": tilt_trim, "tmin": tilt_min, "tmax": tilt_max}))
    print("校正已儲存: 中心", tilt_trim, "範圍", tilt_min, "~", tilt_max)

# === 記下一次入侵事件，等一下由 MQTT 送出 ===
# 參數：a = 入侵的角度、dist = 入侵的距離（cm）
def record_intrusion(a, dist):
    global intrusions, pending_alert
    # 次數加 1，把事件存成 dict 先放著
    intrusions = intrusions + 1
    pending_alert = {"angle": a, "dist": int(dist), "count": intrusions}

# === 處理指令，例如 /cmd?mode=track 或 /cmd?tilt=80 ===
# from_mqtt = True 表示指令是從網路（Node-RED／電腦）來的
# 參數：path = 指令網址、from_mqtt = 是不是遠端送來的
# 變數：query = 問號後面的文字、pair = 一組「名稱=值」、key = 名稱、value = 值
def do_command(path, from_mqtt=False):
    global mode, armed, fire_until, manual_pan, locked, muted, tilt_target
    global tilt_trim, tilt_min, tilt_max, lock_dist
    # 用 "?" 切開，取後面那段，例如 "/cmd?mode=track" → "mode=track"
    query = path.split("?")[1]
    # 多個指令用 & 隔開，一個一個處理
    for pair in query.split("&"):
        if "=" not in pair:
            continue
        # "mode=track" 切成 key = "mode"、value = "track"
        key, value = pair.split("=")
        if from_mqtt and key in ("arm", "fire"):
            # 安全設計：雷射只能在現場用手機網頁解除保險，遠端不能開雷射
            print("遠端指令不能控制雷射，已忽略:", pair)
            continue
        # 依照 key 決定要做什麼；int(value) 把文字轉成數字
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
            # value 是 "1"，而且不是停止模式，才會解除保險
            armed = (value == "1") and mode != "stop"
            print("雷射保險:", "解除" if armed else "上鎖")
        elif key == "fire":
            if value == "1":
                fire_until = time.ticks_add(time.ticks_ms(), 1000)   # 手機要一直送，放開 1 秒後自動熄滅
            else:
                fire_until = time.ticks_ms()
        elif key == "pan":
            # // step * step：變成 3 的倍數，才對得上 distances 的格子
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
# 主迴圈每圈呼叫一次：有手機連進來就處理，沒有就馬上離開
# 變數：client = 手機的連線、request = 手機送來的內容、path = 要求的路徑、body = 回傳的 JSON
def handle_web():
    try:
        # server 設成不等待，沒有人連線時 accept() 會發生 OSError
        client, addr = server.accept()
    except OSError:
        return                       # 沒有人連線，直接回去掃描
    try:
        client.settimeout(1)
        request = b""
        # HTTP 標頭以空白行（\r\n\r\n）結束，一直讀到它出現為止
        while b"\r\n\r\n" not in request and len(request) < 4096:
            chunk = client.recv(1024)      # 標頭要整個讀完，否則關閉時手機會收到連線重置
            if not chunk:
                break
            request = request + chunk
        # 第一行像 "GET /data HTTP/1.1"，用空白切開後第 1 個就是路徑
        path = request.split(b" ")[1].decode()
        # 路徑一：/cmd? 是手機按了按鈕 → 執行指令
        if path.startswith("/cmd?"):
            do_command(path)
            client.sendall("HTTP/1.1 200 OK\r\nConnection: close\r\n\r\nOK")
        # 路徑二：/data 是網頁來要最新資料 → 回傳 JSON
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
        # 其他路徑：回傳網頁本身（index.html）
        else:
            client.sendall("HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n"
                           "Connection: close\r\n\r\n")
            client.sendall(page)
    # 手機突然斷線或格式不對，就放棄這次連線，不影響砲台
    except (OSError, IndexError, ValueError):
        pass
    client.close()

# === MQTT：收到 Dashboard 送來的指令 ===
# check_msg() 收到訊息時，會自動呼叫這個函式
# 參數：topic = 訊息從哪個 topic 來、msg = 指令內容（bytes），例如 b"mode=scan"
def on_message(topic, msg):
    print("收到指令:", msg)
    try:
        # 加上 "/cmd?" 後，就能和手機網頁共用同一個 do_command()；True = 來自遠端
        do_command("/cmd?" + msg.decode(), True)
    except (ValueError, IndexError):
        print("指令格式錯誤，已忽略")     # 例如 lock=abc，不讓程式當掉

# === MQTT：連線（設定遺囑訊息 LWT，斷線時 Broker 自動發 offline）===
# 連上 Broker、訂閱指令、發布 online，成功後把連線存進 mqtt_client
def connect_mqtt():
    global mqtt_client, last_mqtt_try
    last_mqtt_try = time.ticks_ms()
    try:
        # keepalive=30：30 秒內沒有任何往來，Broker 就會開始判斷是不是斷線
        client = MQTTClient(mqtt_client_id, broker_addr, port=broker_port,
                            user=mqtt_user, password=mqtt_pw, keepalive=30)
        # 指定收到訊息時要呼叫哪個函式
        client.set_callback(on_message)
        # 遺囑訊息：先交給 Broker 保管，ESP32 突然斷電時由 Broker 代發 offline
        # retain=True：Broker 保留最後一筆，晚點才打開 Dashboard 也看得到
        client.set_last_will(topic_online, b"offline", retain=True, qos=1)
        client.connect()
        # 訂閱兩個指令 topic（Node-RED 和電腦端）
        for t in topic_cmds:
            client.subscribe(t, qos=1)
        client.publish(topic_online, b"online", retain=True, qos=1)
        mqtt_client = client
        print("MQTT 連線成功:", broker_addr)
    except mqtt_errors as e:
        # 設成 None 代表沒連上，mqtt_step() 會在 10 秒後再試
        mqtt_client = None
        print("MQTT 連線失敗，", mqtt_retry // 1000, "秒後重試:", repr(e))

# === MQTT：每一圈收指令、送入侵事件、每秒送狀態 ===
# 參數：dist = 這一圈量到的距離（cm）
# 變數：now = 現在的時間（ms）、status = 要送出的狀態 dict
def mqtt_step(dist):
    global mqtt_client, pending_alert, last_status
    if not wifi_ok:
        return                       # 熱點模式沒有網路，不用 MQTT
    # 還沒連上：超過 10 秒才重試一次，其他時間直接 return，不影響掃描
    if mqtt_client is None:
        if time.ticks_diff(time.ticks_ms(), last_mqtt_try) > mqtt_retry:
            connect_mqtt()
        return
    try:
        mqtt_client.check_msg()      # 有指令就會呼叫 on_message，沒有就馬上回來
        # 有入侵事件還沒送 → 用 QoS 1 送出（至少送達一次），送完清空
        if pending_alert is not None:
            mqtt_client.publish(topic_alert, json.dumps(pending_alert), qos=1)
            pending_alert = None
        now = time.ticks_ms()
        # 狀態每 1 秒送一次，用預設的 QoS 0，因為掉一筆下一秒就補上
        if time.ticks_diff(now, last_status) > status_interval:
            last_status = now
            # 沒有物體時距離送 -1
            status = {"mode": mode, "dist": int(dist) if dist < max_range else -1,
                      "angle": angle, "tilt": tilt, "locked": locked,
                      "laser": laser.value(), "armed": armed, "muted": muted,
                      "lock_dist": lock_dist, "intrusions": intrusions,
                      "temp": temperature, "hum": humidity}
            mqtt_client.publish(topic_status, json.dumps(status))
    except mqtt_errors as e:
        print("MQTT 斷線:", repr(e))
        mqtt_client = None           # 下一圈開始倒數重連，砲台照常運作

# === 主程式 ===
ip = None
# 有設定 WiFi 才去連；連不上時 ip 是 None，就改開熱點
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

# 建立手機網頁的伺服器，使用 80 port（瀏覽器預設的 port）
server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
# "0.0.0.0" = 接受同一個網路裡任何裝置的連線
server.bind(("0.0.0.0", 80))
server.listen(4)
server.setblocking(False)            # 不等待連線，主迴圈才能一直掃描

# 讀校正檔，再把俯仰馬達轉到起始角度
load_calib()
move_tilt(tilt)
print("Turret ready.")
print("手機連上 WiFi 後打開瀏覽器輸入: http://" + ip)
print("按下 BOOT 鍵可中斷運作。")

try:
    # 主迴圈：一直重複，直到按 BOOT 鍵或中斷
    while True:
        if stop_button.value() == 0:
            print("Manual stop detected, exiting loop...")
            break

        # 每種模式呼叫不同的函式，每圈只做一小步，才能同時處理網頁和 MQTT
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
        # 所有條件都集中在 laser_should_fire()，這裡只負責開或關
        firing = laser_should_fire()
        laser.value(1 if firing else 0)

        # --- 燈號與聲音 ---
        # 依照目前狀態決定燈的顏色，由上往下，符合第一個就停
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

        # 其他工作每圈都做一次，每個函式都會很快結束，不會卡住掃描
        read_dht()
        relax_servos()
        handle_web()
        mqtt_step(dist)

# 在 Thonny 按停止（Ctrl+C）時會到這裡
except KeyboardInterrupt:
    print("Interrupted by user via REPL.")

# finally：不管怎麼結束都會執行，確保雷射、蜂鳴器和燈都關掉
finally:
    laser.value(0)
    buzzer.duty(0)
    set_color(0, 0, 0)
    set_servo(pan_servo, 90)         # 停止時轉回正中間
    server.close()
    # 正常結束時 Broker 不會發遺囑，所以自己送 offline
    if mqtt_client is not None:
        try:
            mqtt_client.publish(topic_online, b"offline", retain=True, qos=1)
            mqtt_client.disconnect()
        except OSError:
            pass
    print("System stopped safely.")
