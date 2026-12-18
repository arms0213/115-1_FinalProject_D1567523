# 測試7：用 ESP32 量電池電壓（看馬達轉動時電壓會掉多少）
# 接法：電池＋ → 10KΩ → IO34 ← 10KΩ → GND（兩顆一樣的電阻，電壓剛好除以 2）
from machine import Pin, PWM, ADC
import time

adc = ADC(Pin(34))
adc.atten(ADC.ATTN_11DB)     # 量測範圍 0～約 3.3V

pan = PWM(Pin(13), freq=50)
tilt = PWM(Pin(14), freq=50)

def set_angle(servo, a):
    servo.duty(int(26 + a * 97 / 180))

def battery_volt():
    total = 0
    for i in range(16):      # 量 16 次取平均，比較穩
        total = total + adc.read_uv()
    return total / 16 / 1000000 * 2   # 乘 2 = 還原分壓前的電池電壓

# 1. 馬達不動時
set_angle(pan, 90)
set_angle(tilt, 90)
time.sleep(1)
idle = battery_volt()
print("不動時電池電壓: %.2f V" % idle)

# 2. 兩顆馬達一起來回轉，記錄最低電壓
low = idle
seq = list(range(90, 60, -3)) + list(range(60, 121, 3)) + list(range(120, 89, -3))
for r in range(2):
    for a in seq:
        set_angle(pan, a)
        set_angle(tilt, a)
        time.sleep(0.03)
        v = battery_volt()
        if v < low:
            low = v
print("轉動時最低電壓: %.2f V" % low)
print("電壓掉了:     %.2f V" % (idle - low))

# 3. 判斷
if idle < 5.0:
    print("結果：電池快沒電了，請換新電池")
elif low < 4.5:
    print("結果：一轉動電壓就掉太多，電池沒力了，請換新電池")
else:
    print("結果：電池正常，馬達很弱的話是馬達本身的問題")

pan.duty(0)
tilt.duty(0)
