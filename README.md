# Monitor Alert Center (SRE 監控告警中心)

整合 GCP Pub/Sub 事件消費、日誌/事件分流路由（Google Chat、Jira Service Management、Telegram）以及定時憑證效期巡檢（GCP Secret Manager）的 FastAPI 微服務。

---

## 核心功能與架構

1. **Pub/Sub 訊息消費與告警路由 (`ProcessMessage`)**
   * 背景持續監聽指定的 GCP Pub/Sub Subscription，自動解析 **GCP Cloud Monitoring Incident** 與 **自訂應用程式 Log**。
   * 依據 `vteam`、`department`、`severity` 動態映射告警優先級（P1–P4）、對應負責團隊標籤，並分發至 **Google Chat**、**JSM** 或 **Telegram**。
2. **日誌發布 API (`POST /publish`)**
   * 提供統一的 RESTful 介面，將結構化錯誤或告警事件發布至 GCP Pub/Sub Topic，進入統一的告警分發管線。
3. **Secret Manager 憑證定時巡檢 (`CertificateMonitor`)**
   * 透過 `APScheduler` 於每日 **台灣時間（Asia/Taipei）早上 10:00** 自動執行。
   * 掃描各目標 GCP 專案中名稱以 `-cert` 結尾的 Secret，檢查 X.509 憑證剩餘效期（預設門檻 `<= 60 天`）、無有效啟用版本（`NO_ENABLED_VERSION`）或解析異常（`PARSE_ERROR`），異常時自動發布 `CRITICAL` 告警至 Google Chat。

---

## 環境變數設定

請於專案根目錄建立 `.env` 檔案或透過容器環境變數注入以下參數：

| 變數名稱 | 必填 | 預設值 | 說明 |
| :--- | :---: | :--- | :--- |
| `ENV` | 是 | - | 執行環境 (`test` / `staging` / `prod`)，決定載入的憑證監控目標清單 |
| `PROJECT_ID` | 是 | - | 承載 Pub/Sub Topic 與 Subscription 的 GCP Project ID |
| `SUBSCRIPTION_ID` | 是 | - | 監聽告警訊息的 Pub/Sub Subscription ID |
| `TOPIC_ID` | 是 | - | 發布告警訊息的 Pub/Sub Topic ID |
| `SERVICE` | 否 | `SRE-監控告警` | 服務顯示名稱 |
| `LOG_LEVEL` | 否 | `INFO` | 日誌等級 (`DEBUG` / `INFO` / `WARNING` / `ERROR`) |
| `PUBSUB_MAX_MESSAGES` | 否 | `1` | 單次拉取 Pub/Sub 訊息的最大數量 |
| `TELEGRAM_BOT_TOKEN` | 否 | `None` | Telegram Bot Token（用於通知與未預期錯誤的 Fallback 告警） |
| `TELEGRAM_CHAT_ID` | 否 | `None` | Telegram Chat ID |
| `JSM_API_KEY` | 否 | `None` | Jira Service Management 整合 API Key |
| `GOOGLE_CHAT_WEBHOOK_URL` | 否 | `SRE_TEST` | 預設 Google Chat Webhook URL |

### 憑證巡檢目標設定 (`common/config.py`)
系統會依據 `ENV` 自動載入 `FULL_CERT_MONITOR_TARGETS` 中對應的目標清單，每個目標皆會建立獨立的排程任務（`job_id` 格式為 `cert_monitor_{product}`）：

```python
FULL_CERT_MONITOR_TARGETS = {
    "test": [
        {"product": "bbin-dev", "monitor_project_id": "gcp-20221207-004", "monitor_chat_target": "sre-test"}
    ],
    "staging": [],
    "prod": []
}
```

---

## 本地啟動與部署

### 1. 安裝依賴
```bash
pip install -r requirements.txt
```

### 2. 啟動服務
服務預設監聽 `0.0.0.0:80`（本機測試若無 root 權限可自行調整埠號或透過 Docker 映射）：
```bash
python main.py
```

### 3. GCP IAM 權限需求
執行此服務的 Service Account 需具備以下權限：
* **Pub/Sub**：`roles/pubsub.publisher`、`roles/pubsub.subscriber`
* **Secret Manager（針對所有受監控的專案）**：`roles/secretmanager.viewer`、`roles/secretmanager.secretAccessor`

---

## API 呼叫說明

### 1. 健康檢查
確認服務是否正常存活。

* **Endpoint**: `GET /`
* **cURL 範例**:
  ```bash
  curl -X GET http://localhost:80/
  ```
* **回應範例 (`200 OK`)**:
  ```json
  {
    "status": "OK"
  }
  ```

---

### 2. 發布告警日誌至 Pub/Sub
外部服務可透過此端點發送結構化告警日誌，經由 Pub/Sub 轉發至對應的通訊軟體與值班人員。

* **Endpoint**: `POST /publish`
* **Headers**: `Content-Type: application/json`
* **Request Body 欄位說明**:
  * `service` (`string`, 必填): 發送告警的服務名稱
  * `project_id` (`string`, 必填): 發生異常的 GCP Project ID
  * `message` (`string`, 必填): 告警摘要訊息
  * `severity` (`string`, 選填): 嚴重等級（`INFO` / `WARNING` / `ERROR` / `CRITICAL` 等）
  * `title` (`string`, 選填): 自訂告警卡片標題
  * `tags` (`list[string]`, 選填): 額外標籤（如產品線名稱）
  * `responders` (`list[string]`, 選填): 負責部門代碼（如 `sre-sysb`），會自動轉換為對應標籤
  * `log` (`object`, 選填): 詳細錯誤資訊。若包含 `error_detail` 欄位，Google Chat 卡片會自動以 `<pre><code>` 等寬區塊格式化顯示
  * `notification_targets` (`list[string]`, 選填): 指定發送管道（如 `["google_chat"]`、`["telegram"]`、`["jsm"]`）
  * `webhook` (`string`, 選填): 指定 Google Chat Webhook 目標名稱（如 `sre-test`）

* **cURL 範例**:
  ```bash
  curl -X POST http://localhost:80/publish \
    -H "Content-Type: application/json" \
    -d '{
      "service": "payment-api",
      "project_id": "gcp-20221207-004",
      "title": "資料庫連線逾時",
      "severity": "CRITICAL",
      "tags": ["bbin-dev"],
      "responders": ["sre-sysb"],
      "message": "連接主資料庫失敗，重試 3 次後逾時",
      "log": {
        "retry_count": 3,
        "error_detail": "psycopg2.OperationalError: connection to server at \"10.0.1.5\", port 5432 failed: timeout expired"
      },
      "notification_targets": ["google_chat"],
      "webhook": "sre-test"
    }'
  ```
* **成功回應 (`200 OK`)**:
  ```json
  {
    "status": "success",
    "message_id": "1234567890123456"
  }
  ```

---

### 3. 查詢所有排程任務狀態
檢視目前 `APScheduler` 運行狀態、所有已註冊的憑證巡檢任務、下次預計執行時間（台北時間），以及最近一次的執行結果。

* **Endpoint**: `GET /jobs/status`
* **cURL 範例**:
  ```bash
  curl -X GET http://localhost:80/jobs/status
  ```
* **回應範例 (`200 OK`)**:
  ```json
  {
    "scheduler_running": true,
    "jobs": [
      {
        "job_id": "cert_monitor_bbin-dev",
        "name": "Cert Monitor (gcp-20221207-004)",
        "next_run_time": "2026-11-18 10:00:00+08:00",
        "last_execution": {
          "last_run_at": "2026-11-17T10:00:00.128491+08:00",
          "status": "SUCCESS",
          "error": null
        }
      }
    ]
  }
  ```
  *(註：若服務剛啟動尚未執行過，該任務的 `last_execution` 會顯示 `{"status": "NEVER_RUN"}`。)*

---

### 4. 手動立即觸發指定排程任務
不需等待隔日早上 10:00，立即在背景執行一次指定的憑證巡檢任務（執行完畢後不影響原有的每日 10:00 排程）。

* **Endpoint**: `POST /jobs/{job_id}/trigger`
* **Path Parameter**:
  * `job_id`: 任務 ID，可透過 `GET /jobs/status` 查詢取得（格式為 `cert_monitor_{product}`，例如 `cert_monitor_bbin-dev`）。
* **cURL 範例**:
  ```bash
  curl -X POST http://localhost:80/jobs/cert_monitor_bbin-dev/trigger
  ```
* **成功回應 (`200 OK`)**:
  ```json
  {
    "status": "triggered",
    "job_id": "cert_monitor_bbin-dev"
  }
  ```
* **錯誤回應 (`404 Not Found`)**:
  ```json
  {
    "detail": "Job 'invalid_job_id' not found"
  }
  ```