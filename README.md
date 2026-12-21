# 書桌入侵警戒砲台

> 有人靠近書桌 40 公分內，砲台就會轉過去鎖定、亮燈，並透過 MQTT 發出通知、留下紀錄。

115-1 基礎程式設計（一）期末專題｜D1567523 魏楷秦

**目錄**：[1 專題說明](#1-專題名稱與一句話說明)｜[2 情境](#2-解決的情境使用者故事)｜[3 硬體與接線](#3-硬體清單與接線表)｜[4 架構圖與爆炸圖](#4-系統架構圖與裝置爆炸圖)｜[5 MQTT Topic](#5-mqtt-topic-規劃表)｜[6 安裝與執行](#6-安裝與執行步驟)｜[7 測試、已知問題與未來工作](#7-測試已知問題與未來工作)｜[8 參考資料與 AI 聲明](#8-參考資料與-ai-使用聲明)

## 1. 專題名稱與一句話說明

**書桌入侵警戒砲台**：用 ESP32、MQTT、Node-RED 和 Python 做的書桌警衛，負責發現、通知和記錄靠近書桌的人。

| 功能 | 說明 |
|---|---|
| 掃描 | 水平馬達 0~180° 來回轉，用超音波量距離 |
| 警戒追蹤 | 距離小於警戒距離（預設 40 cm）就鎖定並跟著目標轉，送出一次入侵通知 |
| 停止 | 馬達回到中間、雷射關閉、亮紫燈 |
| 溫溼度 | DHT11 每 2 秒讀一次，顯示在 Dashboard |
| Node-RED Dashboard | 距離儀表、趨勢圖、溫溼度、入侵通知、在線／離線、遠端按鈕 |
| 電腦端 Python | 把資料寫進 csv、統計每天和每小時的入侵次數、畫統計圖、送遠端指令 |
| 雷射保險 | 只能在現場按板子上的 BOOT 鍵解除，再按一次上鎖；換模式自動上鎖；沒有開雷射的遠端指令 |

## 2. 解決的情境（使用者故事）

> 身為〔住宿生〕，我希望〔有人靠近書桌 40 公分內時收到通知並留下紀錄〕，因為〔我離開座位時，筆電和耳機沒有人看著〕。

- **現在怎麼處理**：每次離開都把東西收起來，或請室友幫忙看。
- **為什麼不夠好**：每次收很麻煩，室友也不一定在；東西被動過，只能事後才發現，也不知道是幾點發生的。
- **這次做到（MVP）**：發現、記錄、通知。
- **先不做**：手機推播、相機辨識和外殼，理由見[未來工作](#未來工作)。

## 3. 硬體清單與接線表

### 硬體清單（Bill of Materials）

| 零件 | 數量 | 用途 |
|---|---|---|
| ESP32-WROOM-32E 開發板 | 1 | 主控制板，由 USB 供電 |
| HC-SR04 超音波感測器 | 1 | 量距離（感測） |
| DHT11 溫溼度感測器 | 1 | 量溫度和濕度（感測） |
| 9g 伺服馬達 | 2 | 水平、俯仰轉動（致動） |
| 雙軸雲台支架（含頂板） | 1 組 | 固定馬達、超音波和雷射 |
| 5V 點狀雷射頭 | 1 | 指示目標位置（致動） |
| XY-MOS 觸發模組 | 1 | 當作雷射的開關 |
| RGB LED（共陰） | 1 | 顯示目前狀態（致動） |
| 無源蜂鳴器 | 1 | 警報聲（致動） |
| 220Ω 電阻 | 3 | RGB LED 限流 |
| 10kΩ 電阻 | 3 | 把 Echo 的 5V 分壓成 3.3V |
| 4×AA 電池盒（含電池） | 1 | 只供電給兩顆馬達，約 6V |
| 麵包板 | 1 | 連接各元件 |
| 杜邦線、橡皮筋、USB 傳輸線 | 若干 | 接線與固定 |

### 接線表

| 元件 | 元件腳位 | ESP32 腳位 | 電壓 | 備註 |
|---|---|---|---|---|
| HC-SR04 | Trig | GPIO18 | 3.3V 訊號 | |
| | Echo | GPIO32 | 5V → 3.3V | 用 10kΩ + 20kΩ（兩顆 10kΩ 串聯）分壓 |
| | VCC / GND | 5V / GND | 5V | |
| DHT11 | DATA | GPIO4 | 3.3V | VCC 接 3.3V、GND 接 GND |
| 水平馬達（pan） | 訊號線 | GPIO13 | 3.3V 訊號 | PWM 50Hz |
| 俯仰馬達（tilt） | 訊號線 | GPIO14 | 3.3V 訊號 | PWM 50Hz |
| 兩顆馬達 | 紅 / 棕 | 不接 ESP32 供電 | 約 6V | 紅接電池盒 +，棕接電池盒 −；**電池 − 要接 ESP32 GND（共地）** |
| XY-MOS 模組 | TRIG/PWM | GPIO27 | 3.3V 訊號 | VIN+ 接 5V、VIN− 接 GND |
| 雷射頭 | 紅 / 黑 | XY-MOS OUT+ / OUT− | 5V | 不直接接 GPIO |
| RGB LED | R / G / B | GPIO23 / 22 / 21 | 3.3V | 各串一顆 220Ω，共陰腳接 GND |
| 無源蜂鳴器 | + | GPIO25 | 3.3V | PWM 控制音調，− 接 GND |
| BOOT 鍵 | 板子內建 | GPIO0 | 3.3V | 不用接線，按一下切換雷射保險 |

> ⚠ 電池的 6V 和 ESP32 的 5V **不能接在一起**，只有 GND 相連。雷射不要照眼睛。

## 4. 系統架構圖與裝置爆炸圖

圖號和投影片相同。

![圖 5-1 系統與網路架構圖](docs/architecture.png)

![圖 6-1 書桌警戒砲台爆炸圖](docs/exploded_view.png)

**資料流**：超音波、DHT11 量測 → ESP32 判斷有沒有入侵 → MQTT Broker 轉送 → Node-RED 顯示和通知、電腦端 Python 存成 csv。

### 資料夾結構

```
README.md
esp32/        ESP32 程式：main.py、boot.py、wifi_config.example.py
  測試/       各零件單獨的測試程式
src/          電腦端 Python（uv 專案）
  main.py       文字選單、檢查輸入
  mqtt_link.py  MQTT 連線、收發（遞迴重試連線）
  storage.py    csv 讀寫、統計
  report.py     畫統計圖
  config.py     Broker、Topic、檔案位置
tests/        test_storage.py（assert 自動測試）
node-red/     flow.json（可直接匯入）
docs/         架構圖、爆炸圖、topics.md
slides/       投影片（PDF、pptx）
video/        demo.mp4（檔案太大不放 GitHub，只在壓縮檔裡）
```

## 5. MQTT Topic 規劃表

Broker 是課堂的 `mqtt.clearsky.idv.tw:1883`，需要帳號密碼。

| Topic | 方向 | Payload 範例 | QoS | Retain | 選擇理由 |
|---|---|---|---|---|---|
| `D1567523/aita/esp32/desk/status` | ESP32 → Broker | `{"mode":"track","dist":35,"temp":25.4,"hum":60, …}` | 0 | 否 | 每秒都有新的，掉一筆下一秒就補上 |
| `D1567523/aita/esp32/desk/alert` | ESP32 → Broker | `{"angle":90,"dist":28,"count":3}` | 1 | 否 | 入侵事件不能掉；不保留，免得一打開 Dashboard 就跳出舊通知 |
| `D1567523/aita/esp32/desk/online` | ESP32 → Broker | `online`／`offline` | 1 | 是 | 晚一點打開 Dashboard 也知道在不在線；同時是遺囑訊息（LWT） |
| `D1567523-nr/aita/esp32/desk/cmd` | Node-RED → ESP32 | `mode=track`、`mute=1` | 1 | 否 | 指令不能掉；不保留，避免 ESP32 重開後又執行舊指令 |
| `D1567523-pc/aita/esp32/desk/cmd` | 電腦端 → ESP32 | `lock=30` | 1 | 否 | 同上 |

課堂 Broker 只允許發布到「自己的 client ID/aita/esp32/...」底下，而且 client ID 不能重複，所以 ESP32、Node-RED 和電腦端用三個不同的 ID，指令也分成兩個 topic。

### 斷線與錯誤時怎麼辦

| 狀況 | 處理方式 |
|---|---|
| Wi-Fi 連不上 | 砲台照常掃描，只是沒有通知；重新開機會再連一次 |
| Broker 連不上或拒絕登入 | 接住錯誤，砲台繼續掃描，每 10 秒重連一次 |
| 感測器讀不到 | DHT11 送出 `null`；超音波當作沒有物體，程式不會停 |
| ESP32 斷電 | Broker 代發 `offline`，Dashboard 顯示離線 |
| 電腦端連不上 Broker | 遞迴重試，間隔 1、2、4、8 秒，5 次都失敗才放棄 |

完整的指令列表和說明在 [docs/topics.md](docs/topics.md)。

## 6. 安裝與執行步驟

### 6.1 下載專案

```bash
git clone https://github.com/arms0213/115-1_FinalProject_D1567523.git
cd 115-1_FinalProject_D1567523
```

### 6.2 電腦端 Python

1. 安裝 [uv](https://docs.astral.sh/uv/)。
2. 把 `src/mqtt_secret.example.py` 複製成 `src/mqtt_secret.py`，填入課堂 Broker 的帳密。
3. 執行：

```bash
cd src
uv sync                           # 依照 uv.lock 安裝套件
uv run main.py                    # 打開文字選單
uv run ../tests/test_storage.py   # 自動測試
```

> `pyproject.toml` 放在 `src/`，所以要先 `cd src`。

**沒有硬體也能試**：選單 5 產生示範資料，再用選單 2 看統計、選單 4 畫圖。示範資料是隨機產生的，正式記錄前請先刪掉 `src/data/`。

### 6.3 ESP32

1. 把 `esp32/wifi_config.example.py` 複製成 `esp32/wifi_config.py`，填入 Wi-Fi、Broker 帳密和學號。
2. 用 Thonny 把 `main.py`、`boot.py`、`wifi_config.py` 上傳到板子（MicroPython 韌體要有 `umqtt.simple`）。
3. 重新開機，Thonny 會印出 `MQTT 連線成功` 和 `Turret ready`，砲台開始掃描。
4. 用 Dashboard 切換模式；按板子上的 BOOT 鍵切換雷射保險。

> 頂板不平時，改 `main.py` 裡的 `tilt_angle`。

### 6.4 Node-RED Dashboard

1. 在 `~/.node-red` 資料夾執行 `npm install node-red-dashboard`。
2. 執行 `node-red`，打開 `http://127.0.0.1:1880`。
3. 右上角選單 → **匯入** → 選 `node-red/flow.json`。
4. 雙擊任一個 MQTT 節點 → 編輯 Broker「課堂 Broker（clearsky）」→ **安全性** 填入帳密 → **部署**。
5. 打開 `http://127.0.0.1:1880/ui` 看 Dashboard。

> `wifi_config.py` 和 `mqtt_secret.py` 已列入 `.gitignore`，`flow.json` 也不含帳密。

## 7. 測試、已知問題與未來工作

### 測試案例

「模擬」是用電腦程式代替 ESP32 送資料。T1~T9 的編號和投影片相同。

| 編號 | 輸入／情境 | 預期輸出 | 實際輸出 | 結果 |
|---|---|---|---|---|
| T1 | 兩顆馬達各轉 ±15° | 水平、俯仰都轉動 | 相同 | ✅ 實機 |
| T2 | 雷射開關 3 次 | 紅點閃 3 次 | 相同 | ✅ 實機 |
| T3 | 追蹤模式，手伸到 30 cm | 亮黃燈、Dashboard 跳通知 | （待填） | ⏳ 待實機 |
| T4 | 拔掉 DHT11 | 顯示讀取失敗，程式不停 | （待填） | ⏳ 待實機 |
| T5 | 拔掉 ESP32 電源 | 約 45 秒內顯示離線 | （待填） | ⏳ 待實機 |
| T6 | Dashboard 按「掃描」 | ESP32 收到 `mode=scan` | 收到 `mode=scan` | ✅ 模擬 |
| T7 | 每秒送 1 筆，共 60 筆 | 全部收到 | 收到 60 筆 | ✅ 模擬 |
| T8 | 選單輸入 `abc`、`9`、`200` | 提示重新輸入 | 相同 | ✅ 電腦端 |
| T9 | 執行 `test_storage.py` | 5 項 assert 通過 | 5 項通過 | ✅ 電腦端 |
| T10 | Dashboard 按「停止」 | 馬達回中間、雷射關、紫燈 | 收到 `mode=stop`，回到中間 | ✅ 模擬，⏳ 待實機 |
| T11 | 鎖定後按 BOOT 鍵 | 按之前雷射不亮，按之後才亮 | 相同 | ✅ 模擬，⏳ 待實機 |
| T12 | 用 MQTT 送 `arm=1` | 印出「已忽略」，保險不解除 | 相同 | ✅ 模擬，⏳ 待實機 |
| T13 | Wi-Fi 密碼填錯 | 砲台照常掃描，沒有通知 | 相同 | ✅ 模擬，⏳ 待實機 |
| T14 | Broker 密碼填錯 | 印出錯誤，砲台繼續掃描 | 接住錯誤並等待重連 | ✅ 模擬，⏳ 待實機 |

### 遇到的問題與解決

| 問題 | 原因 | 解決 |
|---|---|---|
| 雲台組裝花了 3 小時 | 單手很難同時按住零件又鎖螺絲，官方圖也對不上 | 比對賣家的實品照片，確認馬達裝在哪一面 |
| ESP32 一直重開 | 馬達和 ESP32 共用 USB 電源，轉動時電壓下降 | 馬達改由電池盒供電，只共地 |
| 俯仰馬達只有聲音、轉不動 | 碳鋅電池的電流不夠 | 單獨測試馬達找出原因，要改用鹼性電池，擺臂也要固定好 |
| 轉到某些角度會卡住 | 頂板會撞到支架 | 俯仰改成固定一個角度，用 `tilt_angle` 微調 |
| Broker 回覆成功，另一端卻收不到 | topic 開頭必須等於自己的 client ID | 逐一測試後重新規劃 topic |

### 已知問題

- 加入 MQTT 和 DHT11 的簡化版 `main.py` 還沒在板子上完整測試，見上表「待實機」。
- 只有「警戒追蹤」模式會記錄入侵，「掃描」模式只量距離。
- 超音波只知道有東西靠近，分不出是誰；衣服這類柔軟或傾斜的表面可能量不準。
- 目標移動太快會跟丟，連續 3 輪沒找到就回到掃描。
- 模式只能從 Dashboard 或電腦端切換；沒有網路時只會停在「掃描」模式。
- 沒有網路時，ESP32 只保留最後一筆還沒送出的入侵事件。

### 未來工作

| 項目 | 為什麼這次先不做 |
|---|---|
| 手機推播通知 | 要另外申請外部服務 |
| 用相機辨識是誰 | ESP32 的算力不足 |
| 3D 列印底座和外殼 | 要先確認機構能穩定轉動 |
| 用長期紀錄找出最常被靠近的時段 | 需要先累積真實資料 |

## 8. 參考資料與 AI 使用聲明

### 參考資料

- 課程講義：ESP32、超音波、DHT11、MQTT
- [MicroPython 文件](https://docs.micropython.org/)
- [Node-RED 文件](https://nodered.org/docs/)
- [Eclipse Paho（Python MQTT）](https://eclipse.dev/paho/)
- [uv 文件](https://docs.astral.sh/uv/)
- 雙軸雲台商品頁（taiwaniot.com.tw）

### AI 使用聲明

使用工具：**Claude（Anthropic）**

| 項目 | 說明 |
|---|---|
| AI 用在哪一段 | ESP32、Python 程式與 Node-RED flow 的撰寫、註解和除錯；零件挑選與組裝步驟建議；README、投影片與講稿草稿 |
| 我自己做的 | 決定題目與功能；購買零件、組裝、接線、實機操作；錄影與口述 |
| 我要求的修改 | 實際操作後，要求加入靜音和停止按鈕；換成課堂的 Broker；把程式簡化到自己能說明 |
| 怎麼驗證 | 用單獨的測試程式確認馬達、雷射、燈和蜂鳴器；其他結果與還沒實機測試的項目都記在[測試案例](#測試案例) |
