# MQTT Topic 規劃

- Broker：`mqtt.clearsky.idv.tw:1883`（課堂 Broker，要帳號密碼；帳密放在不上傳的 `wifi_config.py`／`mqtt_secret.py`）
- 課堂 Broker 的權限規則（實測得知）：
  - **每條連線的 client ID 不能重複**（同一個 ID 第二條連線會把第一條踢掉）
  - **只能發布到 `client ID/aita/esp32/...` 底下**，其他 topic 雖然回 PUBACK 但訊息會被丟掉；訂閱（讀）不限制
- 所以三個程式各用一個 client ID：

| 程式 | client ID | 可以發布的 topic |
|---|---|---|
| ESP32 | `D1567523` | `D1567523/aita/esp32/desk/status`、`/alert`、`/online` |
| Node-RED | `D1567523-nr` | `D1567523-nr/aita/esp32/desk/cmd` |
| 電腦端 Python | `D1567523-pc` | `D1567523-pc/aita/esp32/desk/cmd` |

| Topic | 方向 | 內容（Payload） | QoS | Retain | 為什麼這樣設 |
|---|---|---|---|---|---|
| `D1567523/…/desk/status` | ESP32 → Node-RED、電腦 | JSON，每秒 1 次：`{"mode","dist","angle","tilt","locked","laser","armed","muted","lock_dist","intrusions","temp","hum"}`（溫溼度讀取失敗時是 null） | 0 | 否 | 每秒都會送新的，掉一筆下一秒就補上，不需要重送；不 retain 是因為舊的距離沒有意義 |
| `D1567523/…/desk/alert` | ESP32 → Node-RED、電腦 | JSON，鎖定目標時送 1 次：`{"angle","dist","count"}` | 1 | 否 | 入侵事件是重點紀錄，不能掉，所以用 QoS 1（至少送到一次）；但它是「當下發生的事」，不 retain，免得 Dashboard 一打開就跳出舊的通知 |
| `D1567523/…/desk/online` | ESP32 → Node-RED、電腦 | 文字 `online` / `offline` | 1 | 是 | 連線時送 `online`；同時設成 **LWT 遺囑訊息**，ESP32 斷電或斷線時 Broker 自動送 `offline`。用 retain，Dashboard 晚一點才打開也能馬上知道砲台在不在線 |
| `D1567523-nr/…/desk/cmd`、`D1567523-pc/…/desk/cmd` | Node-RED、電腦 → ESP32（ESP32 兩個都訂閱） | 文字，跟手機網頁一樣的格式：`mode=track`、`mute=1`、`lock=30` | 1 | 否 | 指令不能掉，用 QoS 1；**不 retain**，否則 ESP32 每次重開都會再執行一次舊指令 |

（`…` = `aita/esp32`）

## 指令列表（cmd）

| 指令 | 作用 |
|---|---|
| `mode=scan` / `mode=track` / `mode=manual` / `mode=stop` | 切換模式（換模式時雷射保險自動上鎖） |
| `mute=1` / `mute=0` | 靜音／開聲音 |
| `lock=10~80` | 改警戒距離（公分），超出範圍會自動夾在 10~80 |
| `arm=…`、`fire=…` | **遠端一律忽略**：雷射只能在現場用手機網頁解除保險（安全設計） |

## 失敗處理

| 狀況 | 處理方式 |
|---|---|
| ESP32 連不到 WiFi | 改開熱點 `ESP32-Turret`，手機網頁照常控制（只是沒有 MQTT） |
| ESP32 連不到 Broker／中途斷線 | `connect_mqtt()`、`mqtt_step()` 用 `try/except mqtt_errors` 接住（斷線、Broker 拒絕登入都算），`mqtt_client = None`，10 秒後自動重連；砲台掃描不受影響 |
| ESP32 斷電、當機 | Broker 等不到心跳（keepalive 30 秒）就發 LWT `offline`，Dashboard 顯示 🔴 離線 |
| 收到格式錯誤的指令（例如 `lock=abc`） | `on_message()` 接住 `ValueError`，印出「指令格式錯誤」後忽略 |
| 電腦端連不到 Broker | `connect_with_retry()` 遞迴重試，等待 1、2、4、8 秒，5 次都失敗才放棄 |
| 電腦端收到壞掉的 JSON | `parse_payload()` 回傳 `None`，略過這筆並提示 |
| csv 檔被 Excel 鎖住寫不進去 | `append_csv()` 接住 `OSError`，回傳 `False` 並提示，監看繼續 |
| Node-RED 收到不是 JSON 的資料 | function 節點先檢查 `typeof msg.payload === 'object'`，不是就 `return null` |

## 萬用字元（Wildcard）

電腦端除錯時可以用 `D1567523/aita/esp32/desk/#` 一次訂閱全部 topic；
`+` 可以換掉一層，例如 `+/aita/esp32/#` 可以同時看全班每個人的裝置（課堂 Broker 上大家都用 `學號/aita/esp32/...` 格式）。
