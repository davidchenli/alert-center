# Audit Monitor Alert

一個 Python 服務，訂閱 GCP Pub/Sub，根據可配置的規則處理日誌條目，並發送通知到 Telegram 和 JSM 和 Google Chat。

## 架構設計

本專案採用分層架構，將職責明確分離，以提高模組化和可維護性。

```
src/audit_monitor_alert/
├── domain/         # 核心領域模型，定義業務實體與規則，不依賴任何外部框架。
│   ├── models.py
│   └── enums.py
│
├── repositories/   # 數據倉儲層，負責抽象化數據的來源與儲存。
│   ├── gateways/   #   - 存取外部數據服務，如 BigQuery。
│   └── message_sources/ #   - 訂閱訊息來源，如 Pub/Sub。
│
├── services/       # 服務與應用邏輯層，負責編排業務流程。
│   ├── process.py  #   - 核心處理流程，串連各個服務。
│   ├── rule_handlers/ #   - 根據不同規則執行特定邏輯。
│   ├── notifications/ #   - 處理通知發送的適配器（Telegram, JSM, Google Chat）。
│   └── automation/    #   - 執行自動化任務（如子流程）。
│
└── common/         # 共用工具，提供配置、日誌等跨層共享的功能。
```

## 功能特色

- ✅ 從 GCP Pub/Sub 拉取訊息
- ✅ 基於規則的日誌處理
- ✅ YAML 配置通知規則
- ✅ 多目標通知（Telegram、JSM、Google Chat）
- ✅ 可擴展的 handler 系統支援自訂規則
- ✅ 使用 structlog 的結構化日誌
- ✅ Async/await 高效 I/O 處理
- ✅ 完整的型別提示

## 監控列表

| 監控名稱                         | 監控內容                    | 監控頻率        |
|------------------------------|-------------------------|-------------|
| Debezium-server-behind-alert | 檢查 Debezium 是否落後        | 每六分鐘會執行一次   |
| GKE lost connection          | 偵測 GKE 節點是否失去連線         | 事件觸發        |
| gke_container_restart        | 偵測 GKE 容器是否頻繁重啟         | 事件觸發        |
| gke-memory-util              | 監控 GKE 記憶體使用率           | 事件觸發        |
| BigQuery-execution time      | 監控 BigQuery 查詢執行時間      | 事件觸發        |
| bigquery-pending-job-count   | 監控 BigQuery 等待中的工作數量    | 事件觸發        |
| pubsub-delay                 | 檢查 Pub/Sub 延遲時間         | 事件觸發        |
| BigQuery-Job-Error           | 偵測 BigQuery 工作錯誤        | 事件觸發        |
| bigquery-sa-job-errors       | 檢查 Service Account 查詢錯誤 | 事件觸發        |
| dataform-job-errors          | 檢查 Dataform 工作是否有錯誤     | 事件觸發        |
| ai-tag-job-error             | 檢查 機器標執行 是否有錯誤          | 事件觸發 |

## 環境需求

- Python 3.11+
- [uv](https://github.com/astral-sh/uv)（推薦）或 pip
- 已啟用 Pub/Sub 的 GCP 專案
- Telegram bot token
- JSM API key

## 安裝方式

### 使用 uv（推薦）

```bash
# 安裝 uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# 建立虛擬環境並安裝依賴
uv venv
source .venv/bin/activate
uv pip install -e .

# 執行應用程式
uv run python -m src.audit_monitor_alert.main
```

### 使用 pip

```bash
# 建立虛擬環境
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 安裝依賴
pip install -e .

# 執行應用程式
python -m src.audit_monitor_alert.main
```

## 配置設定

### 1. 環境變數

在專案根目錄下複製 `.env.local` 建立 `.env`。

### 2. 規則定義

通知規則定義在 Helm values 檔案中，例如 `helm_values/bbin_dev.yml`。

### 3. 日誌標籤

你的 GCP 日誌必須包含 `policy_name` 標籤才會觸發處理 (針對 Incident 類型)：

```json
{
  "incident": {
    "severity": "ERROR",
    "summary": "API timeout after 30s",
    "policy_user_labels": {
      "policy_name": "api_timeout"
    }
  }
}
```

## 新增自訂規則

本系統支援兩種主要的規則類型：`Incident` 和 `Log`。您可以針對不同類型擴充自訂的處理邏輯。

1.  **建立自訂 Handler**

    首先，在對應的目錄下建立您的 Handler 檔案。
    - `Incident`-based handlers: `src/audit_monitor_alert/services/rule_handlers/incident/`
    - `Log`-based handlers: `src/audit_monitor_alert/services/rule_handlers/log/`

    建議您的 Handler 繼承自對應的 Base class (`BaseIncidentHandler` 或 `BaseLogHandler`)，以重用共通邏輯。

    *範例：一個自訂的 Incident Handler*
    ```python
    # src/audit_monitor_alert/services/rule_handlers/incident/my_custom_handler.py
    from .base import BaseIncidentHandler
    from ....domain.models import BaseData, IncidentData, Notification

    class MyCustomIncidentHandler(BaseIncidentHandler):
        def can_handle(self, data: BaseData) -> bool:
            # 判斷此 Handler 是否處理此規則
            return isinstance(data, IncidentData) and data.rule_name == "my_custom_incident"

        def build_notifications(self, data: IncidentData) -> list[Notification]:
            # 您的自訂邏輯
            # 例如：查詢外部資料、建立特定的通知格式等
            # 您可以重寫父類別的方法來自訂標題、優先級等
            title = f"Custom Alert: {data.rule_name}"
            
            # 使用父類別的預設邏輯來建立通知主體
            primary_parts = self._get_default_message_parts(data)

            return [Notification(title=title, primary_parts=primary_parts)]
    ```

2.  **註冊您的 Handler**

    建立 Handler 後，您需要在對應的 Registry 中進行註冊。

    -   **對於 Incident 規則**：
        前往 `src/audit_monitor_alert/services/rule_handlers/incident/registry.py`，匯入您的 Handler 並將其實例化後加入 `handlers` 列表中。

        ```python
        # src/audit_monitor_alert/services/rule_handlers/incident/registry.py
        from . import my_custom_handler # 匯入您的 handler
        # ... 其他 import

        class IncidentRegistry(RuleRegistry):
            def __init__(self, ...):
                default_handler = default.DefaultIncidentHandler()
                handlers = [
                    # ... 其他 handlers
                    my_custom_handler.MyCustomIncidentHandler(), # 加入您的 handler
                ]
                super().__init__(default_handler, handlers)
        ```

    -   **對於 Log 規則**：
        同樣地，前往 `src/audit_monitor_alert/services/rule_handlers/log/registry.py`，匯入您的 Handler 並將其實例化後加入 `handlers_list` 中。

        ```python
        # src/audit_monitor_alert/services/rule_handlers/log/registry.py
        from . import my_custom_log_handler # 匯入您的 handler
        # ... 其他 import

        class LogRegistry(RuleRegistry):
            def __init__(self, ...):
                # ...
                handlers_list = [
                    # ... 其他 handlers
                    my_custom_log_handler.MyCustomLogHandler(...), # 加入您的 handler
                ]
                super().__init__(default_handler, handlers_list)
        ```

透過這個機制，您可以輕鬆地為新的日誌或事件類型擴充客製化的處理與通知邏輯，而無需修改核心處理流程。

## 開發指令

### 執行測試

```bash
uv run pytest
```

### 程式碼檢查

```bash
uv run ruff check .
uv run ruff format .
```

### 型別檢查

```bash
uv run mypy src/
```

## 專案結構

```
audit-monitor-alert/
├── .venv/                  # 虛擬環境
├── helm_values/            # Helm 配置檔案
├── src/                    # 原始碼
│   └── audit_monitor_alert/
├── tests/                  # 測試
├── .env                    # 環境變數
├── .gitignore              # Git 忽略檔案
├── .python-version         # Python 版本
├── pyproject.toml          # 專案設定與依賴
├── uv.lock                 # 依賴版本鎖定
└── README.md
```

## 詳細文件

- 完整安裝教學請參考 [SETUP.md](SETUP.md)
- 包含 GCP Pub/Sub 設定、Telegram/JSM/Google Chat 配置等詳細步驟

## 授權

MIT
