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

# 開機後先印一行，在 Thonny 看到就知道程式有開始跑
print("System starting...")

# === WiFi / MQTT 設定（帳密放在 wifi_config.py，不上傳 GitHub）===
# 讀進 wifi_config.py，裡面放 WiFi 和 Broker 的帳密
import wifi_config
# Broker 的網址
broker_addr = wifi_config.broker_addr
# Broker 的 port，課堂用 1883
broker_port = wifi_config.broker_port
# 登入 Broker 的帳號
mqtt_user = wifi_config.mqtt_user
# 登入 Broker 的密碼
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
    # STA_IF = 讓 ESP32 當「用戶端」，去連別人的 WiFi
    station = network.WLAN(network.STA_IF)
    # 先關掉再打開，清掉上一次殘留的連線
    station.active(False)
    # 等 1 秒，讓 WiFi 晶片真的關好
    time.sleep(1)
    # 打開 WiFi 功能
    station.active(True)
    # 一組一組試，wifi 是一個 dict，裡面有 SSID 和 PASSWD
    for wifi in wifi_config.wifi_stations:
        # end="" 表示印完不換行，後面的點才會接在同一行
        print("Connect to", wifi["SSID"], end="")
        # 開始連線；這行不會等，所以下面要用迴圈檢查
        station.connect(wifi["SSID"], wifi["PASSWD"])
        for i in range(20):                # 最多等 20 次 × 0.5 秒 = 10 秒
            # isconnected() 是 True，代表連上了
            if station.isconnected():
                # 連上就印成功
                print(" 成功")
                # 連上就直接結束函式，不用再試下一組
                return True
            # 還沒連上，印一個點，看得出來還在等
            print(".", end="")
            # 等 0.5 秒再檢查一次
            time.sleep(0.5)
        # 10 秒都沒連上，這一組失敗
        print(" 失敗")
        # 取消這次連線，才能換下一組
        station.disconnect()
    # 每一組都試過了還是失敗
    return False

# === 超音波距離測量（同講義 p.83）===
# 回傳：距離（cm），量不到回傳 999
def get_distance():
    # 先把 Trig 拉低，確保訊號從 0 開始
    trig.value(0)
    # 等 2 微秒讓電位穩定
    time.sleep_us(2)
    trig.value(1)                          # 送出 10 微秒的訊號，感測器就會發出超音波
    # 維持 10 微秒，這是 HC-SR04 規定的長度
    time.sleep_us(10)
    # 拉回低電位，訊號送完
    trig.value(0)
    timeout = time.ticks_add(time.ticks_us(), 30000)   # 最多等 30000 微秒，避免卡住
    # 等 Echo 變成 1，代表聲波送出去了
    while echo.value() == 0:
        # 現在時間已經超過期限，就不要再等
        if time.ticks_diff(time.ticks_us(), timeout) > 0:
            # 999 代表量不到
            return 999
    # 記下 Echo 變成 1 的時間，開始計時
    start = time.ticks_us()
    # 先給 end 一個初始值，避免下面的迴圈一次都沒跑時出錯
    end = start
    while echo.value() == 1:               # Echo 是 1 的時間 = 聲音來回的時間
        # 一直更新時間，直到 Echo 變回 0
        end = time.ticks_us()
        # 超過 30000 微秒還沒有回音，代表前面沒有東西
        if time.ticks_diff(end, start) > 30000:
            # 一樣回傳 999
            return 999
    # 結束減開始 = 聲音來回花了幾微秒。用 ticks_diff 才不會在計時器歸零時算錯
    duration = time.ticks_diff(end, start)
    distance = (duration / 2) / 29.1       # 除以 2 是因為來回；聲音走 1 cm 約 29.1 微秒
    # 小於 2 公分超過感測器的能力，不可信
    if distance < 2:
        return 999                         # 太近是雜訊
    # 回傳算好的距離
    return distance

# === DHT11 溫溼度，每 2 秒讀一次 ===
def read_dht():
    # 要修改函式外面的變數，必須先寫 global
    global temperature, humidity, last_dht
    # ticks_diff(現在, 上次) = 過了幾毫秒
    if time.ticks_diff(time.ticks_ms(), last_dht) < 2000:
        return                             # 還沒到 2 秒，先不讀
    # 記下這次讀的時間，下次才知道隔了多久
    last_dht = time.ticks_ms()
    # 感測器可能讀取失敗，所以用 try 包起來
    try:
        # 叫感測器量一次
        dht_sensor.measure()
        # 取出溫度（°C）
        temperature = dht_sensor.temperature()
        # 取出濕度（%）
        humidity = dht_sensor.humidity()
    except OSError:                        # 感測器沒接好
        # 讀不到就設成 None，不要留著舊的數字
        temperature = None
        # 濕度也一樣
        humidity = None
        # 印出來方便除錯，程式會繼續跑
        print("DHT11 讀取失敗")

# === 馬達轉到指定角度 ===
# 參數：servo = 哪一顆馬達、a = 角度（0~180）。把角度按比例換算成 duty
def set_servo(servo, a):
    # 0 度 → 26，180 度 → 123，中間按比例算；int() 是因為 duty 要整數
    duty = int(servo_min + a * (servo_max - servo_min) / 180)
    # 送出訊號，馬達就會轉到那個角度
    servo.duty(duty)

# === 全彩 LED 顏色，1 = 亮、0 = 不亮 ===
def set_color(red, green, blue):
    # 1 就亮紅色，0 就不亮
    r.value(red)
    # 綠色
    g.value(green)
    # 藍色；紅＋綠 = 黃，紅＋藍 = 紫
    b.value(blue)

# === 水平馬達慢慢轉到角度 a，一次 1 度，架子才不會晃 ===
def move_pan(a):
    # 要改外面的 pan_now
    global pan_now
    # 還沒轉到目標角度，就一直做
    while pan_now != a:
        # 目前角度比目標小
        if pan_now < a:
            # 往大的方向轉 1 度
            pan_now = pan_now + 1
        else:
            # 目前角度比目標大，往小的方向轉 1 度
            pan_now = pan_now - 1
        # 真的把馬達轉過去
        set_servo(pan_servo, pan_now)
        # 每轉 1 度停一下，數字越大轉得越慢
        time.sleep_ms(turn_delay)

# === 水平馬達轉到角度 a，再量距離 ===
# 回傳：距離（cm）
def measure_at(a):
    # 先慢慢轉到角度 a
    move_pan(a)
    time.sleep_ms(50)                      # 等馬達停穩，也避免收到上一次的回音
    # 轉到之後量距離，直接回傳結果
    return get_distance()

# === 掃描：量一次，再把角度移到下一格 ===
# 回傳：這次的距離（cm）
def scan_step():
    # angle 和 direction 都會被修改
    global angle, direction
    # 在目前的角度量一次
    dist = measure_at(angle)
    # 算出下一格：direction 是 1 就加 3 度，是 -1 就減 3 度
    angle = angle + step * direction
    if angle >= pan_max:                   # 碰到邊界就往回轉
        # 把角度固定在邊界，不要超過
        angle = pan_max
        # 改成往小的方向轉
        direction = -1
    # 碰到另一邊的邊界
    elif angle <= pan_min:
        # 固定在最小角度
        angle = pan_min
        # 改成往大的方向轉
        direction = 1
    # 回傳這次量到的距離
    return dist

# === 警戒追蹤：沒鎖定就掃描，鎖定後跟著目標轉 ===
# 回傳：這次的距離（cm）
def track_step():
    # 這些狀態都會在這個函式裡改變
    global angle, locked, miss, intrusions, alert
    # 還沒鎖定目標，就繼續掃描
    if not locked:
        found_angle = angle                # 先記下角度，scan_step() 做完會變成下一格
        # 掃一格，順便得到距離
        dist = scan_step()
        if dist < lock_dist:               # 有人進入警戒距離 → 鎖定，並記一次入侵
            # 標記成已鎖定
            locked = True
            # 剛找到目標，「找不到」的次數歸零
            miss = 0
            # 回到發現目標的那個角度
            angle = found_angle
            # 入侵次數加 1
            intrusions = intrusions + 1
            # 把事件先記成 dict，由 mqtt_step() 送出去
            alert = {"angle": angle, "dist": int(dist), "count": intrusions}
            # 印在 Thonny，方便觀察
            print("鎖定目標！角度", angle, "距離", int(dist), "cm")
        # 這一圈結束，回傳距離
        return dist

    # 已經鎖定：先量正前方，目標還在就不動
    # 在目前角度再量一次
    dist = measure_at(angle)
    # 還在警戒距離內，代表目標沒走
    if dist < lock_dist:
        # 有找到，次數歸零
        miss = 0
        # 馬達不動，直接回傳距離
        return dist

    # 正前方沒有了：往左右各找一次，找到就轉過去
    # 兩個要找的角度：左邊 15 度、右邊 15 度
    for a in [angle - find_step, angle + find_step]:
        # 角度不在 45~135 度之間
        if a < pan_min or a > pan_max:
            continue                       # 超出範圍就跳過
        # 轉過去量一次
        dist = measure_at(a)
        # 目標移到這邊了
        if dist < lock_dist:
            # 把目前角度改成新的位置
            angle = a
            # 找到了，次數歸零
            miss = 0
            # 找到就結束，不用再看另一邊
            return dist

    # 左右也沒有：連續 3 次找不到 → 回到掃描
    # 這一圈沒找到，次數加 1
    miss = miss + 1
    # 連續 3 次都沒有，才判定目標離開，避免量錯一次就放棄
    if miss >= 3:
        # 解除鎖定，下一圈會回到掃描
        locked = False
        # 印出來方便觀察
        print("目標消失，回到掃描")
    # 999 代表這次沒有量到目標
    return 999

# === 停止：慢慢轉回中間，到了就讓馬達休息 ===
# 回傳：固定 999，代表沒有物體
def stop_step():
    # 要改外面的 angle
    global angle
    # 角度太大，往小的方向轉
    if angle > 90:
        # 一次少 3 度
        angle = angle - step
        # 轉過去
        move_pan(angle)
    # 角度太小，往大的方向轉
    elif angle < 90:
        # 一次多 3 度
        angle = angle + step
        # 轉過去
        move_pan(angle)
    # 剛好 90 度，已經在正中間
    else:
        pan_servo.duty(0)                  # duty 0 = 不送訊號，馬達不會一直出聲
    # 停 0.05 秒，不用跑太快
    time.sleep_ms(50)
    # 停止時不量距離
    return 999

# === BOOT 鍵：切換雷射保險（只有在現場的人按得到）===
def check_button():
    # 要改外面的 armed
    global armed
    # BOOT 鍵按下時會讀到 0
    if boot_button.value() == 0:
        laser.value(0)                     # 按著的時候先關掉雷射
        armed = not armed                  # 上鎖變解除，解除變上鎖
        # 印出現在是不是解除狀態
        print("雷射保險解除：", armed)
        while boot_button.value() == 0:    # 等手放開，避免按一次切換很多次
            # 每 0.05 秒檢查一次手放開了沒
            time.sleep(0.05)

# === MQTT：收到指令，例如 mode=track、mute=1、lock=30 ===
# 參數：topic = 從哪裡來、msg = 指令內容（bytes）
def on_message(topic, msg):
    # 收到指令會改到這些變數
    global mode, locked, armed, muted, lock_dist
    # 先印出原本的內容，方便除錯
    print("收到指令:", msg)
    # 指令可能打錯，所以用 try 包起來
    try:
        key, value = msg.decode().split("=")       # "mode=track" → "mode" 和 "track"
        # 是切換模式，而且模式名稱正確
        if key == "mode" and value in ("scan", "track", "stop"):
            # 跟現在的模式不一樣才算真的切換
            if value != mode:
                armed = False                      # 換模式時雷射自動上鎖
            # 改成新的模式
            mode = value
            # 換模式後要重新找目標
            locked = False
        # 靜音指令
        elif key == "mute":
            # 收到 "1" 就是 True，其他都是 False
            muted = (value == "1")
        # 改警戒距離的指令
        elif key == "lock":
            lock_dist = max(10, min(80, int(value)))   # 限制在 10~80 cm
        # 以上都不是
        else:
            print("不認識的指令，已忽略")           # 沒有開雷射的指令，所以遠端不能開雷射
    # 拆不開或轉不成數字，會發生 ValueError
    except ValueError:
        print("指令格式錯誤，已忽略")               # 例如 lock=abc

# === MQTT：連線 ===
def connect_mqtt():
    # 會改到連線和重試時間
    global mqtt_client, last_try
    laser.value(0)                                 # 連線可能要等幾秒，先關掉雷射
    # 記下這次嘗試的時間，10 秒後才會再試
    last_try = time.ticks_ms()
    # 連線可能失敗，所以用 try 包起來
    try:
        # 建立連線物件；keepalive=30 表示 30 秒內沒消息，Broker 會開始懷疑斷線
        client = MQTTClient(student_id, broker_addr, port=broker_port,
                            user=mqtt_user, password=mqtt_pw, keepalive=30)
        client.set_callback(on_message)            # 收到訊息時呼叫 on_message
        # 遺囑（LWT）：ESP32 突然斷電時，由 Broker 幫忙發 offline
        client.set_last_will(topic_online, "offline", retain=True, qos=1)
        # 真的去連 Broker 並登入
        client.connect()
        # 訂閱 Node-RED 送來的指令
        client.subscribe(topic_cmd_nr, qos=1)
        # 訂閱電腦端送來的指令
        client.subscribe(topic_cmd_pc, qos=1)
        # 通知大家砲台上線；retain=True 讓晚連上的人也看得到
        client.publish(topic_online, "online", retain=True, qos=1)
        # 連線成功才存到外面的變數
        mqtt_client = client
        # 印出成功訊息
        print("MQTT 連線成功")
    except Exception as e:                         # 斷線、帳密錯誤都接住，砲台繼續掃描
        # 設成 None，代表目前沒有連線
        mqtt_client = None
        # repr(e) 會印出錯誤的種類，比較好找原因
        print("MQTT 連線失敗，10 秒後重試:", repr(e))

# === MQTT：收指令、送入侵事件、每秒送狀態 ===
# 參數：dist = 這一圈量到的距離（cm）
def mqtt_step(dist):
    # 會改到連線、入侵事件和送出時間
    global mqtt_client, alert, last_status
    if mqtt_client is None:                        # 沒連上，每 10 秒重試一次
        # 距離上次嘗試超過 10 秒
        if time.ticks_diff(time.ticks_ms(), last_try) > 10000:
            # 再連一次
            connect_mqtt()
        # 沒連上就不用做下面的收送
        return
    # 收送途中可能斷線，所以用 try 包起來
    try:
        mqtt_client.check_msg()                    # 有指令就會呼叫 on_message
        if alert is not None:                      # 入侵事件不能漏，用 QoS 1
            # json.dumps 把 dict 變成文字才能傳送
            mqtt_client.publish(topic_alert, json.dumps(alert), qos=1)
            # 送出後清掉，才不會重複送；如果上一行失敗，事件會留著下次再送
            alert = None
        if time.ticks_diff(time.ticks_ms(), last_status) > 1000:   # 每 1 秒送一次狀態
            # 更新送出時間
            last_status = time.ticks_ms()
            # 超過 100 公分就當作沒有東西
            if dist >= max_range:
                show_dist = -1                     # -1 = 前面沒有物體
            # 100 公分以內，才顯示距離
            else:
                # 去掉小數
                show_dist = int(dist)
            # 把目前所有狀態放進一個 dict
            status = {"mode": mode, "dist": show_dist, "angle": angle,
                      "locked": locked, "laser": laser.value(), "armed": armed,
                      "muted": muted, "lock_dist": lock_dist, "intrusions": intrusions,
                      "temp": temperature, "hum": humidity}
            # 轉成文字送出，這個用預設的 QoS 0
            mqtt_client.publish(topic_status, json.dumps(status))
    # 任何錯誤都接住，砲台不會因為斷網就停下來
    except Exception as e:
        # 印出錯誤原因
        print("MQTT 斷線:", repr(e))
        mqtt_client = None                         # 之後會自動重連

# === 主程式 ===
# 先連 WiFi，記住有沒有成功
wifi_ok = connect_wifi()
# WiFi 有連上，才需要連 MQTT
if wifi_ok:
    # 第一次連 MQTT
    connect_mqtt()
# WiFi 沒連上
else:
    # 只印出提示，程式繼續往下跑
    print("連不到 WiFi，砲台照常掃描，但是沒有通知")

set_servo(tilt_servo, tilt_angle)          # 俯仰固定在這個角度
set_servo(pan_servo, pan_now)              # 水平先轉到中間
# 準備完成，要進入主迴圈了
print("Turret ready. 按 BOOT 鍵可以切換雷射保險")

# 用 try 包住主迴圈，最後的 finally 才能保證關掉所有東西
try:
    # 一直重複，直到程式被停止
    while True:
        # 每一圈先看有沒有人按 BOOT 鍵
        check_button()

        # --- 依模式轉動並量距離 ---
        # 掃描模式
        if mode == "scan":
            # 左右轉，只量距離
            dist = scan_step()
        # 警戒追蹤模式
        elif mode == "track":
            # 找目標並鎖定
            dist = track_step()
        # 剩下的就是停止模式
        else:
            # 轉回中間
            dist = stop_step()

        # --- 雷射：追蹤中、已鎖定、保險已解除，三個都成立才亮 ---
        # and = 三個條件都要是 True，結果才是 True
        firing = mode == "track" and locked and armed
        # 條件都成立
        if firing:
            # 打開雷射
            laser.value(1)
        # 只要有一個條件不成立
        else:
            # 就關掉雷射
            laser.value(0)

        # --- 燈號 ---
        # 下面從上往下檢查，符合第一個就不看後面的
        if firing:
            set_color(1, 0, 0)             # 紅燈 = 雷射發射中
        # 鎖定了，但是保險沒有解除
        elif locked:
            set_color(1, 1, 0)             # 黃燈 = 鎖定，但雷射上鎖
        # 停止模式
        elif mode == "stop":
            set_color(1, 0, 1)             # 紫燈 = 停止
        # 以上都不是
        else:
            set_color(0, 1, 0)             # 綠燈 = 掃描中

        # --- 聲音：鎖定而且沒有靜音才叫 ---
        if locked and not muted:
            # 音調 1000Hz
            buzzer.freq(1000)
            # 512 大約是一半，聲音最明顯
            buzzer.duty(512)
        # 不用叫的時候
        else:
            # 關掉聲音
            buzzer.duty(0)

        # 讀溫溼度，函式裡會自己控制每 2 秒讀一次
        read_dht()
        # 有 WiFi 才處理 MQTT
        if wifi_ok:
            # 收指令、送事件和狀態
            mqtt_step(dist)

except KeyboardInterrupt:                  # 在 Thonny 按停止
    # 印出是使用者自己停止的
    print("Interrupted by user via REPL.")

finally:                                   # 不管怎麼結束，都把東西關掉
    # 關雷射，這個最重要
    laser.value(0)
    # 關蜂鳴器
    buzzer.duty(0)
    # 關燈
    set_color(0, 0, 0)
    # 馬達休息
    pan_servo.duty(0)
    # 還有連線的話，要好好跟 Broker 說再見
    if mqtt_client is not None:
        # 主動通知大家砲台離線了
        mqtt_client.publish(topic_online, "offline", retain=True, qos=1)
        # 正常斷線
        mqtt_client.disconnect()
    # 全部關好了
    print("System stopped safely.")
