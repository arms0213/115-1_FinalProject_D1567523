# boot.py
# ESP32 上電後會先執行 boot.py，跑完再自動執行 main.py
# 等待用
import time
# 控制腳位
from machine import Pin

# 在 Thonny 看到這行，代表板子通電了
print("ESP32 Booting...")

# 選擇性：可用 LED 短暫閃爍確認上電
led = Pin(2, Pin.OUT)   # 板上藍燈 (某些板子是GPIO 2)
# 閃兩下，代表板子有正常開機
for i in range(2):
    # 亮
    led.value(1)
    # 等 0.2 秒
    time.sleep(0.2)
    # 暗
    led.value(0)
    # 等 0.2 秒
    time.sleep(0.2)

# 接下來會自動執行 main.py
print("Boot complete. Launching main.py...")
