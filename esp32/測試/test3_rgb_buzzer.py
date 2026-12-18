# 測試 3：全彩 LED（GPIO23/22/21）＋ 無源蜂鳴器（GPIO25）
from machine import Pin, PWM
import time

r = Pin(23, Pin.OUT)  # 紅色
g = Pin(22, Pin.OUT)  # 綠色
b = Pin(21, Pin.OUT)  # 藍色
buzzer = PWM(Pin(25))
buzzer.duty(0)

def set_color(red, green, blue):
    r.value(red)
    g.value(green)
    b.value(blue)

for name, c in [("紅", (1, 0, 0)), ("綠", (0, 1, 0)), ("藍", (0, 0, 1)), ("黃", (1, 1, 0)), ("白", (1, 1, 1))]:
    print("亮", name)
    set_color(*c)
    time.sleep(1)
set_color(0, 0, 0)
print("燈全關")

for f in [500, 1000, 1500, 2000]:
    print("蜂鳴器", f, "Hz")
    buzzer.freq(f)
    buzzer.duty(512)
    time.sleep(0.4)
buzzer.duty(0)
buzzer.deinit()
print("rgb buzzer test done")
