# 測試 4：兩顆伺服馬達都轉到 90 度（裝雲台支架前先置中）
from machine import Pin, PWM
import time

pan_servo = PWM(Pin(13), freq=50)    # 水平
tilt_servo = PWM(Pin(14), freq=50)   # 俯仰
servo_min = 26
servo_max = 123

def set_servo(servo, a):
    servo.duty(int(servo_min + a * (servo_max - servo_min) / 180))

set_servo(pan_servo, 90)
print("水平轉到 90 度")
time.sleep(1)
set_servo(tilt_servo, 90)
print("俯仰轉到 90 度")
time.sleep(1)
print("center done")
