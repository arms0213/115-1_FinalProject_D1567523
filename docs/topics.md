# MQTT Topic 規劃

- Broker：`broker.emqx.io:1883`（公用 Broker，不需要帳密；Week12 課堂也用這個）
- Topic 前綴：`course/115-1/D1567523/desk`（加上課程與學號，避免和別人撞名）

| Topic | 方向 | 內容（Payload） | QoS | Retain | 為什麼這樣設 |
|---|---|---|---|---|---|
| `…/desk/status` | ESP32 → Node-RED、電腦 | JSON，每秒 1 次：`{"mode","dist","angle","tilt","locked","laser","armed","muted","lock_dist","intrusions"}` | 0 | 否 | 每秒都會送新的，掉一筆下一秒就補上，不需要重送；不 retain 是因為舊的距離沒有意義 |
| `…/desk/alert` | ESP32 → Node-RED、電腦 | JSON，鎖定目標時送 1 次：`{"angle","dist","count"}` | 1 | 否 | 入侵事件是重點紀錄，不能掉，所以用 QoS 1（至少送到一次）；但它是「當下發生的事」，不 retain，免得 Dashboard 一打開就跳出舊的通知 |
| `…/desk/online` | ESP32 → Node-RED、電腦 | 文字 `online` / `offline` | 1 | 是 | 連線時送 `online`；同時設成 **LWT 遺囑訊息**，ESP32 斷電或斷線時 Broker 自動送 `offline`。用 retain，Dashboard 晚一點才打開也能馬上知道砲台在不在線 |
| `…/desk/cmd` | Node-RED、電腦 → ESP32 | 文字，跟手機網頁一樣的格式：`mode=track`、`mute=1`、`lock=30` | 1 | 否 | 指令不能掉，用 QoS 1；**不 retain**，否則 ESP32 每次重開都會再執行一次舊指令 |

（`…` = `course/115-1/D1567523`）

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
| ESP32 連不到 Broker／中途斷線 | `connect_mqtt()`、`mqtt_step()` 用 `try/except OSError` 接住，`mqtt_client = None`，10 秒後自動重連；砲台掃描不受影響 |
| ESP32 斷電、當機 | Broker 等不到心跳（keepalive 30 秒）就發 LWT `offline`，Dashboard 顯示 🔴 離線 |
| 收到格式錯誤的指令（例如 `lock=abc`） | `on_message()` 接住 `ValueError`，印出「指令格式錯誤」後忽略 |
| 電腦端連不到 Broker | `connect_with_retry()` 遞迴重試，等待 1、2、4、8 秒，5 次都失敗才放棄 |
| 電腦端收到壞掉的 JSON | `parse_payload()` 回傳 `None`，略過這筆並提示 |
| csv 檔被 Excel 鎖住寫不進去 | `append_csv()` 接住 `OSError`，回傳 `False` 並提示，監看繼續 |
| Node-RED 收到不是 JSON 的資料 | function 節點先檢查 `typeof msg.payload === 'object'`，不是就 `return null` |

## 萬用字元（Wildcard）

電腦端除錯時可以用 `course/115-1/D1567523/desk/#` 一次訂閱全部 topic；
`+` 可以換掉一層，例如 `course/115-1/+/desk/online` 可以看全班每個人的砲台在不在線。
