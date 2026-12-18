# wifi_config.example.py
# 複製這個檔案改名成 wifi_config.py，填入自己的 Wi-Fi，再一起上傳到 ESP32。
# wifi_config.py 已列入 .gitignore，真正的密碼不會被傳到 GitHub。

# 可以放好幾組，ESP32 會照順序一個一個試
wifi_stations = [ {"SSID": "你的WiFi名稱", "PASSWD": "你的WiFi密碼"},
                  {"SSID": "手機熱點名稱", "PASSWD": "手機熱點密碼"} ]

# MQTT Broker（公用 Broker 不用帳密，填 None）
broker_addr = "broker.emqx.io"
broker_port = 1883
mqtt_user = None
mqtt_pw = None

# Topic 前綴：course/115-1/學號/desk
topic_base = "course/115-1/D1234567/desk"
