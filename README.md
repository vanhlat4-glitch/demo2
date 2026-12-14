# 🌤️ Vietnam Weather & Air Quality (AQI) Data Pipeline & Dashboard

Dự án Data Engineering end-to-end thu thập, làm sạch, lưu trữ và trực quan hóa dữ liệu **Thời tiết & Chất lượng không khí (US AQI, PM2.5, PM10, NO₂, O₃)** theo thời gian thực và **dự báo 3 ngày tới** cho 6 thành phố lớn đại diện 3 miền Việt Nam (**Hà Nội, Hải Phòng, Huế, Đà Nẵng, TP. Hồ Chí Minh, Cần Thơ**).

---

## 🏗️ Kiến trúc hệ thống

```mermaid
flowchart LR
    API["Open-Meteo API<br/>(Weather + Air Quality)"] --> EXT["Extract<br/>src/extract.py<br/>(Retry + Backoff)"]
    EXT --> TRF["Transform<br/>src/transform.py<br/>(Pandas + EPA AQI + WMO)"]
    TRF --> DB[("SQLite (mặc định)<br/>hoặc PostgreSQL<br/>(UPSERT Idempotent)")]
    DB --> SQL["Analytical SQL<br/>sql/analytics_queries.sql"]
    DB --> APP["Streamlit Dashboard<br/>dashboard/app.py<br/>(Plotly + Bản đồ VN)"]
    AF["Apache Airflow DAG<br/>(Hourly Schedule)"] -.-> EXT
```

---

## ✨ Tính năng nổi bật

- **ETL Pipeline hoàn chỉnh & Idempotent (`src/`)**:
  - Gọi miễn phí **Open-Meteo Weather & Air Quality API** (không cần API key), tự động retry với exponential backoff khi mạng chập chờn.
  - Làm sạch dữ liệu bằng **Pandas**: khử trùng lặp, ràng buộc biên vật lý (độ ẩm 0–100%, PM2.5 ≥ 0), tách rõ dữ liệu **quan trắc (`is_forecast=0`)** và **dự báo (`is_forecast=1`)**.
  - Gắn nhãn phân loại **US EPA AQI** (6 cấp độ tiếng Việt + khuyến nghị sức khỏe) và giải mã **WMO Weather Code** kèm biểu tượng.
  - Nạp dữ liệu bằng **UPSERT (`ON CONFLICT DO UPDATE`)**, chạy lại nhiều lần không sinh trùng lặp và ghi nhật ký vào bảng `pipeline_runs`.
- **Cơ sở dữ liệu linh hoạt (`sql/schema.sql`)**:
  - Mặc định chạy **SQLite** siêu nhẹ (`data/vn_weather_aqi.db`) không cần cài server.
  - Tương thích 100% với **PostgreSQL** chỉ bằng cách đổi biến môi trường `DATABASE_URL`.
- **Phân tích SQL chuyên sâu (`sql/analytics_queries.sql`)**:
  - Xếp hạng thành phố ô nhiễm nhất, tìm khung giờ xấu nhất trong ngày (0h–23h), trung bình theo ngày, so sánh AQI ngày mưa vs không mưa, tổng hợp dự báo 3 ngày.
- **Dashboard Streamlit hiện đại (`dashboard/app.py`)**:
  - 5 tab tương tác: **Bản đồ Việt Nam**, **Phân tích AQI & Chu kỳ giờ**, **Thời tiết + Dự báo 3 ngày + Tương quan PM2.5**, **SQL Explorer trực tiếp**, và **Giám sát ETL Pipeline**.
- **Sẵn sàng nâng cấp Production**:
  - **Jupyter Notebook EDA** (`notebooks/01_eda_open_meteo.ipynb`) để khám phá và tự học.
  - **Apache Airflow DAG** (`airflow/dags/vn_weather_aqi_dag.py`) đặt lịch chạy hàng giờ kèm bước **Data Quality Check**.
  - **Docker & Docker Compose** hỗ trợ cả chế độ nhẹ (SQLite) lẫn chế độ nâng cao (PostgreSQL + Airflow).

---

## 📁 Cấu trúc thư mục (100% tiếng Việt dễ hiểu)

```text
├── .streamlit/config.toml              # Cấu hình mặc định của Streamlit
├── chay_dashboard.bat                  # File nhấn đúp mở nhanh Dashboard trên Windows
├── du_lieu/                            # Lưu file SQLite cục bộ (nếu không dùng SQL Server)
├── giao_dien/
│   └── ung_dung.py                     # Ứng dụng Streamlit Dashboard (7 tab, Việt/Anh, Sáng/Tối)
├── kiem_thu/
│   └── test_pipeline.py                # Bộ kiểm thử tự động (pytest)
├── lap_lich_airflow/dags/
│   └── vn_weather_aqi_dag.py           # Airflow DAG chạy ETL hàng giờ + kiểm tra dữ liệu
├── so_tay_phan_tich/
│   └── 01_eda_open_meteo.ipynb         # Jupyter Notebook khám phá API & EDA bằng Pandas
├── truy_van_sql/
│   ├── schema.sql                      # Lược đồ SQLite / PostgreSQL
│   ├── schema_sqlserver.sql            # Lược đồ Microsoft SQL Server (chuẩn NVARCHAR tiếng Việt)
│   ├── analytics_queries.sql           # Bộ truy vấn phân tích chuẩn ANSI SQL
│   └── analytics_queries_sqlserver.sql # Bộ truy vấn T-SQL mở chạy trực tiếp trên SSMS
├── xu_ly_du_lieu/
│   ├── config.py                       # Cấu hình 6 thành phố VN, mã thời tiết WMO, thang US AQI
│   ├── extract.py                      # Gọi Open-Meteo API với retry/timeout
│   ├── transform.py                    # Làm sạch & chuẩn hóa dữ liệu bằng Pandas
│   ├── database.py                     # SQLAlchemy hỗ trợ SQL Server, SQLite, PostgreSQL
│   ├── analytics.py                    # Các hàm truy vấn SQL phân tích
│   ├── auth.py                         # Đăng ký, Đăng nhập, Đăng xuất & Nhật ký hoạt động
│   ├── alerts.py                       # Hệ thống nhắc nhở thông minh (áo mưa, khẩu trang, UV...)
│   ├── indoor_model.py                 # Mô hình dự đoán Nhiệt độ & PM2.5 trong nhà + 4 trợ lý độc quyền
│   ├── ngon_ngu.py                     # Bộ đa ngôn ngữ (Tiếng Việt / English) & Giao diện Sáng / Tối
│   ├── etl.py                          # Entry point CLI chạy ETL
│   └── sync_sqlserver.py               # Đồng bộ dữ liệu lên SQL Server
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── requirements.txt
└── .env.example
```

---

## 🚀 Hướng dẫn cài đặt & chạy cục bộ (Local)

### 1. Tạo môi trường ảo & cài thư viện

Sử dụng `uv` (nhanh nhất) hoặc `pip`:

```powershell
# Cách 1: Dùng uv
uv venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt

# Cách 2: Dùng pip truyền thống
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Chạy ETL Pipeline lấy dữ liệu thực tế từ Open-Meteo

```powershell
# Lấy 14 ngày lịch sử + 3 ngày dự báo cho tất cả 6 thành phố
python -m src.etl

# Hoặc tùy chọn tham số (ví dụ chỉ lấy 3 thành phố chính trong 7 ngày):
python -m src.etl --cities hanoi danang hcm --past-days 7 --forecast-days 3
```

Dữ liệu sẽ tự động được tạo và lưu vào `data/vn_weather_aqi.db`.

### 3. Khởi chạy Dashboard Streamlit

```powershell
streamlit run dashboard/app.py
```

Mở trình duyệt tại **http://localhost:8501**.

### 4. Chạy bộ kiểm thử tự động (Pytest)

```powershell
pytest -v
```

### 5. Mở Notebook EDA (Jupyter)

```powershell
jupyter notebook notebooks/01_eda_open_meteo.ipynb
```

---

## 🐳 Chạy với Docker & Apache Airflow

### Chế độ cơ bản (SQLite + ETL + Streamlit Dashboard)

```bash
docker compose up --build
```
→ Truy cập Dashboard tại **http://localhost:8501**.

### Chế độ nâng cao (PostgreSQL + Apache Airflow + Dashboard)

```bash
docker compose --profile airflow up --build
```
- **Airflow UI**: http://localhost:8080 (DAG `vn_weather_aqi_hourly` chạy tự động mỗi giờ `0 * * * *`)
- **Streamlit Dashboard**: http://localhost:8501
- **PostgreSQL**: `localhost:5432` (db: `vn_weather_aqi`)

---

## 📊 Danh sách thành phố theo dõi

| Mã (`city_id`) | Thành phố | Khu vực | Tọa độ (Lat, Lon) |
| :--- | :--- | :--- | :--- |
| `hanoi` | Hà Nội | Miền Bắc | 21.0285, 105.8542 |
| `haiphong` | Hải Phòng | Miền Bắc | 20.8449, 106.6881 |
| `hue` | Huế | Miền Trung | 16.4637, 107.5909 |
| `danang` | Đà Nẵng | Miền Trung | 16.0544, 108.2022 |
| `hcm` | TP. Hồ Chí Minh | Miền Nam | 10.8231, 106.6297 |
| `cantho` | Cần Thơ | Miền Nam | 10.0452, 105.7469 |

---

## 🔮 Gợi ý nâng cấp tiếp theo

- Thêm cảnh báo Telegram / Discord tự động khi US AQI tại Hà Nội hoặc TP.HCM vượt ngưỡng 150.
- Tích hợp **dbt (data build tool)** cho tầng transform SQL (`staging` -> `marts`).
- Triển khai Dashboard miễn phí lên **Streamlit Community Cloud** hoặc **Render/Railway** kèm GitHub Actions chạy ETL định kỳ.
