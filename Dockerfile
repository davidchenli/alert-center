# 階段 1: 建立包含完整原始碼和依賴的建置環境
FROM asia-docker.pkg.dev/gcp-20240315-004/bi-data/image-python:latest AS builder

# 安裝 uv
RUN pip install uv

# 設定工作目錄
WORKDIR /app

# 複製專案的原始碼與設定檔
COPY pyproject.toml ./
COPY src/ ./src

# 建立虛擬環境並安裝依賴
RUN python -m venv .venv && . .venv/bin/activate && uv pip install -e .

# 階段 2: 建立最終的執行環境
# 使用您預先建置好的基礎映像檔
FROM asia-docker.pkg.dev/gcp-20240315-004/bi-data/base-audit-monitor-alert:base-v3

# 從建置環境中複製包含所有依賴的虛擬環境
COPY --from=builder /app/.venv /.venv

# 從建置環境中複製原始碼
COPY --from=builder /app/src ./src

# 設定工作目錄
WORKDIR /src

# 將 venv 的路徑加入到 PATH 中，這樣可以直接執行 python
ENV PATH="/.venv/bin:$PATH"
