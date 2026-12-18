# 測試5：雲台小角度測試（組好雲台後確認不會卡住）
# 水平 IO13、俯仰 IO14，都從 90 度慢慢動 ±15 度再回 90 度
from machine import Pin, PWM
import time

pan = PWM(Pin(13), freq=50)
tilt = PWM(Pin(14), freq=50)

def set_angle(servo, angle):
    duty = int(26 + angle * (123 - 26) / 180)
    servo.duty(duty)

def move(servo, start, end, name):
    step = 1 if end > start else -1
    for a in range(start, end + step, step):
        set_angle(servo, a)
        time.sleep(0.03)
    print(name, "到", end, "度")
    time.sleep(0.5)

set_angle(pan, 90)
set_angle(tilt, 90)
time.sleep(1)

move(pan, 90, 75, "水平")
move(pan, 75, 105, "水平")
move(pan, 105, 90, "水平")

move(tilt, 90, 75, "俯仰")
move(tilt, 75, 105, "俯仰")
move(tilt, 105, 90, "俯仰")

print("small test done")
