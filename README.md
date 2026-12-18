# 書桌入侵警戒砲台（ESP32 雷射追蹤砲台）

> 115-1 基礎程式設計 期末專題｜D1567523 魏楷秦

## 1. 專題簡介（Why）

**使用者故事**：我在宿舍的書桌常常放著筆電、耳機，室友或別人經過時會順手拿、亂動。
我希望書桌有一台「警衛」：有人靠近就轉過去對準、亮燈、發出警報，並把每次入侵記錄下來，
讓我不在座位上時也能從電腦或手機看到「幾點、從哪個方向、多近」有人靠近。

做法：ESP32 用超音波左右掃描書桌前方，發現 40 cm 內有東西就鎖定並追蹤，
雷射（需手動解除保險）指向目標；狀態與入侵事件透過 MQTT 傳到 Node-RED Dashboard 與電腦端 Python，
電腦端負責長期記錄、統計與畫圖。

## 2. 功能

| 功能 | 說明 |
|---|---|
| 掃描模式 | 水平馬達 0~180° 來回掃，畫出雷達圖 |
| 警戒追蹤模式 | 距離小於警戒距離（預設 40 cm）就鎖定，左右微調跟著目標走，送出入侵事件 |
| 手動遙控 | 手機滑桿控制水平／俯仰，按住發射雷射 |
| 停止 | 一鍵停止，馬達回正中間、雷射關閉、紫燈 |
| 安全設計 | 雷射有保險，只能在現場手機網頁解除；換模式自動上鎖；遠端 MQTT 指令不能開雷射 |
| 俯仰校正 | 手機上調整俯仰中心與上下限，存在 ESP32 的 `calib.json` |
| MQTT | 每秒狀態、入侵事件、LWT 在線／離線、遠端指令 |
| Node-RED Dashboard | 距離儀表、5 分鐘趨勢圖、入侵通知、模式按鈕、靜音、警戒距離滑桿 |
| 電腦端 Python | 監看並記錄 csv、入侵統計（每天／每小時／最近距離）、統計圖、遠端指令 |

## 3. 硬體與接線（What）

![圖 1 爆炸圖](docs/exploded_view.png)

| 零件 | 腳位 | 接到 ESP32 | 電壓 | 備註 |
|---|---|---|---|---|
| HC-SR04 超音波 | Trig | IO18 | 3.3V 訊號 | |
| | Echo | IO32 | 5V → **分壓成 3.3V** | 3 顆 10KΩ：10K 串、20K 接地 |
| | VCC / GND | 5V / GND | 5V | |
| SG90 水平（pan） | 訊號（橘） | IO13 | 3.3V PWM 50Hz | |
| SG90 俯仰（tilt） | 訊號（橘） | IO14 | 3.3V PWM 50Hz | |
| 兩顆 SG90 | 紅 / 棕 | 電池盒 + / − | 4×AA 約 6V | 電池 − 要和 ESP32 GND 接在一起（共地） |
| 雷射頭 | 紅 / 黑 | XY-MOS OUT+ / OUT− | 5V | |
| XY-MOS 觸發模組 | TRIG/PWM | IO27 | 3.3V 訊號 | |
| | VIN+ / VIN− | 5V / GND | 5V | |
| RGB LED（共陰） | R / G / B | IO23 / IO22 / IO21 | 3.3V | 各串 220Ω |
| 無源蜂鳴器 | + | IO25 | 3.3V PWM | |

> ⚠ 麵包板左邊 + 軌是 ESP32 的 5V，右邊 + 軌是電池 6V，**兩條 + 不能接在一起**，只有 − 軌相連。

## 4. 系統架構（Where）

![圖 2 系統架構圖](docs/architecture.png)

- ESP32 連 WiFi → 課堂 MQTT Broker `mqtt.clearsky.idv.tw:1883`（要帳密，client ID 與 topic 規則見 topics.md） → Node-RED `:1880` 與電腦端 Python
- 手機在同一個網路直接連 ESP32 的 IP（連不到 WiFi 時 ESP32 自己開熱點 `ESP32-Turret`）
- Topic、QoS、Retain 的設計原因與失敗處理：見 [docs/topics.md](docs/topics.md)

## 5. 資料夾結構

```
README.md
esp32/        ESP32 程式（main.py、index.html、boot.py、wifi_config.example.py）
src/          電腦端 Python（uv 專案：main.py、mqtt_link.py、storage.py、report.py、config.py）
tests/        storage.py 的 assert 測試
node-red/     flow.json（可直接匯入）
docs/         爆炸圖、架構圖、topics.md、畫圖程式
slides/       簡報（PDF + 原始檔）
video/        示範影片 demo.mp4（不上傳 GitHub，壓縮檔內才有）
```

## 6. 安裝與執行（How）

### ESP32
1. 把 `esp32/wifi_config.example.py` 複製成 `wifi_config.py`，填入自己的 WiFi（**這個檔案不會上傳 GitHub**）
2. 用 Thonny 把 `main.py`、`index.html`、`boot.py`、`wifi_config.py` 上傳到 ESP32（板子要有 `umqtt.simple`）
3. 重開 ESP32，Thonny 會印出 IP，手機瀏覽器打開 `http://那個IP`

### 電腦端 Python（需要先安裝 [uv](https://docs.astral.sh/uv/)）
先把 `src/mqtt_secret.example.py` 複製成 `src/mqtt_secret.py`，填入課堂 Broker 帳密（不會上傳 GitHub）。
```bash
cd src
uv sync            # 依照 uv.lock 安裝 paho-mqtt、numpy、matplotlib
uv run main.py     # 文字選單
uv run ../tests/test_storage.py   # 自動化測試
```
沒有硬體時可以先用選單 5 產生示範資料，再用選單 2、4 看統計和圖。

### Node-RED
1. 安裝 Dashboard：在 `~/.node-red` 執行 `npm install node-red-dashboard`
2. `node-red` 啟動 → 打開 `http://127.0.0.1:1880` → 右上選單 **匯入** → 選 `node-red/flow.json`
3. 雙擊任一個 MQTT 節點 → Broker「課堂 Broker（clearsky）」的鉛筆 → **安全性** 填入帳密 → **部署**（flow.json 不含密碼）
4. 打開 `http://127.0.0.1:1880/ui` 看 Dashboard

## 7. 測試（Proof）

| 編號 | 測試項目 | 步驟 | 預期結果 | 結果 |
|---|---|---|---|---|
| T1 | 伺服馬達 | 執行 `esp32/測試/test5_pantilt_small.py` | 水平、俯仰各轉 ±15° | ✅ 通過 |
| T2 | 雷射 | 執行 `esp32/測試/test6_laser.py` | 紅點閃 3 次 | ✅ 通過 |
| T3 | 掃描與鎖定 | 手放在 30 cm 處 | 黃燈、網頁顯示鎖定、Dashboard 跳出入侵通知 | |
| T4 | 雷射保險 | 鎖定後未解除保險 | 雷射不亮；解除後才亮 | |
| T5 | 停止按鈕 | 網頁按 ⏹ 停止 | 馬達回中、雷射關、紫燈 | ✅ 通過 |
| T6 | MQTT 指令 | Dashboard 按「警戒追蹤」、開靜音 | ESP32 切換模式、蜂鳴器不響 | ✅（模擬 ESP32 收到 `mode=track`、`mute=1`） |
| T7 | 遠端不能開雷射 | 用 MQTT 送 `arm=1` | ESP32 印出「已忽略」，保險不解除 | |
| T8 | LWT 離線 | 拔掉 ESP32 電源 | 約 30~45 秒後 Dashboard 顯示 🔴 離線 | ✅（模擬） |
| T9 | WiFi 失敗備案 | wifi_config 填錯密碼 | ESP32 改開熱點，手機網頁仍可控制 | |
| T10 | 電腦端輸入驗證 | 選單輸入 `abc`、`9`、`200` | 提示重新輸入，不會當掉 | ✅ 通過 |
| T11 | 電腦端記錄 | 選單 1 監看 15 秒 | `data/status.csv` 多 15 筆、入侵寫進 `alerts.csv` | ✅ 通過 |
| T12 | 自動化測試 | `uv run ../tests/test_storage.py` | 6 項全部通過 | ✅ 通過 |

## 8. 遇到的問題與解決、AI 使用聲明

| 問題 | 原因 | 解決 |
|---|---|---|
| ESP32 一直重開（brownout） | 伺服馬達和 ESP32 共用 USB 電源，轉動時電壓掉下去 | 馬達改用 4×AA 電池盒獨立供電，只共地 |
| 俯仰馬達沒力、空轉 | 電池是碳鋅電池（電流不夠）；擺臂沒鎖螺絲會打滑 | 換鹼性電池；擺臂用膠固定 |
| 俯仰轉到底會卡到 | 頂板和支架在某些角度會撞到 | 限制 60~100°，並做手機校正面板 |
| 雷射電流不能直接由 GPIO 推 | GPIO 只有 3.3V、電流小 | 用 XY-MOS 模組當開關，5V 供雷射 |
| Echo 是 5V 會傷 ESP32 | ESP32 腳位只能 3.3V | 10K/20K 電阻分壓 |
| 密碼不能上傳 GitHub | 安全 | 帳密放 `wifi_config.py` 並列入 `.gitignore`，只上傳 example |

**AI 使用聲明**：本專題使用 Claude（Anthropic）協助：零件挑選、組裝步驟說明、程式撰寫與除錯、
Node-RED flow、文件與簡報架構。所有程式我都在硬體上實際跑過，並能說明每一段的作用；
組裝、接線、測試與影片錄製由我本人完成。
