# 測試 1：水平伺服馬達（GPIO13）來回轉
from machine import Pin, PWM
import time

servo = PWM(Pin(13), freq=50)
servo_min = 26      # 0 度
servo_max = 123     # 180 度

def set_angle(a):
    servo.duty(int(servo_min + a * (servo_max - servo_min) / 180))

for a in [90, 0, 45, 90, 135, 180, 90]:
    print("轉到", a, "度")
    set_angle(a)
    time.sleep(1)

servo.deinit()
print("servo test done")
