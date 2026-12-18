# 測試6：雷射開關測試（IO27 → XY-MOS 模組 TRIG）
# 雷射亮 1 秒、滅 1 秒，重複 3 次
# ⚠️ 不要看雷射頭，不要對著人
from machine import Pin
import time

laser = Pin(27, Pin.OUT)
laser.value(0)

for i in range(3):
    laser.value(1)
    print("雷射 亮", i + 1)
    time.sleep(1)
    laser.value(0)
    print("雷射 滅", i + 1)
    time.sleep(1)

laser.value(0)
print("laser test done")
