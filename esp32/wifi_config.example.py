# wifi_config.example.py
# 複製這個檔案改名成 wifi_config.py，填入自己的 Wi-Fi，再一起上傳到 ESP32。
# wifi_config.py 已列入 .gitignore，真正的密碼不會被傳到 GitHub。

# 可以放好幾組，ESP32 會照順序一個一個試
wifi_stations = [ {"SSID": "你的WiFi名稱", "PASSWD": "你的WiFi密碼"},
                  {"SSID": "手機熱點名稱", "PASSWD": "手機熱點密碼"} ]

# MQTT Broker（課堂 Broker 的帳密請問老師；公用 Broker 不用帳密就填 None）
broker_addr = "mqtt.clearsky.idv.tw"
broker_port = 1883
mqtt_user = "課堂帳號"
mqtt_pw = "課堂密碼"

# 學號：當作 MQTT client ID 和 topic 開頭（D1234567/aita/esp32/desk/...）
student_id = "D1234567"
