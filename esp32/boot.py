# boot.py
# ESP32 上電後會先執行 boot.py，跑完再自動執行 main.py
import time
from machine import Pin

print("ESP32 Booting...")

# 選擇性：可用 LED 短暫閃爍確認上電
led = Pin(2, Pin.OUT)   # 板上藍燈 (某些板子是GPIO 2)
# 閃兩下，代表板子有正常開機
for i in range(2):
    led.value(1)
    time.sleep(0.2)
    led.value(0)
    time.sleep(0.2)

print("Boot complete. Launching main.py...")
