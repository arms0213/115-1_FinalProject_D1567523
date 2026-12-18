# 測試 2：HC-SR04 量距離 10 次（Trig GPIO18、Echo GPIO32 經 10K/20K 分壓）
from machine import Pin
import time

trig = Pin(18, Pin.OUT)
echo = Pin(32, Pin.IN)

def get_distance():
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
    return (time.ticks_diff(end, start) / 2) / 29.1

for i in range(10):
    d = get_distance()
    print("距離:", "量不到 (999)" if d >= 999 else "%.1f cm" % d)
    time.sleep(0.5)
print("hcsr04 test done")
