-- ============================================================================
-- Lược đồ Cơ sở dữ liệu Thời tiết & Chất lượng không khí (AQI) Việt Nam
-- Tương thích 100% với cả SQLite (>= 3.24) và PostgreSQL (>= 13)
-- ============================================================================

-- 1. Bảng danh mục các thành phố theo dõi
CREATE TABLE IF NOT EXISTS cities (
    city_id     TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    name_en     TEXT NOT NULL,
    region      TEXT NOT NULL,
    latitude    REAL NOT NULL,
    longitude   REAL NOT NULL
);

-- 2. Bảng dữ liệu thời tiết theo giờ (gồm quan trắc thực tế và dự báo 3 ngày)
CREATE TABLE IF NOT EXISTS weather_hourly (
    city_id                 TEXT NOT NULL,
    timestamp               TEXT NOT NULL,
    obs_date                TEXT NOT NULL,
    obs_hour                INTEGER NOT NULL,
    is_forecast             INTEGER NOT NULL DEFAULT 0, -- 0: thực tế, 1: dự báo
    temperature_2m          REAL,
    apparent_temperature    REAL,
    relative_humidity_2m    REAL,
    precipitation           REAL,
    rain                    REAL,
    weather_code            REAL,
    weather_desc            TEXT,
    weather_icon            TEXT,
    surface_pressure        REAL,
    cloud_cover             REAL,
    wind_speed_10m          REAL,
    wind_direction_10m      REAL,
    ingested_at             TEXT NOT NULL,
    PRIMARY KEY (city_id, timestamp),
    FOREIGN KEY (city_id) REFERENCES cities(city_id)
);

-- 3. Bảng dữ liệu chất lượng không khí & bụi mịn theo giờ
CREATE TABLE IF NOT EXISTS air_quality_hourly (
    city_id             TEXT NOT NULL,
    timestamp           TEXT NOT NULL,
    obs_date            TEXT NOT NULL,
    obs_hour            INTEGER NOT NULL,
    is_forecast         INTEGER NOT NULL DEFAULT 0, -- 0: thực tế, 1: dự báo
    us_aqi              REAL,
    european_aqi        REAL,
    aqi_level           INTEGER,
    aqi_category        TEXT,
    pm2_5               REAL,
    pm10                REAL,
    carbon_monoxide     REAL,
    nitrogen_dioxide    REAL,
    sulphur_dioxide     REAL,
    ozone               REAL,
    uv_index            REAL,
    ingested_at         TEXT NOT NULL,
    PRIMARY KEY (city_id, timestamp),
    FOREIGN KEY (city_id) REFERENCES cities(city_id)
);

-- 4. Bảng nhật ký giám sát các lần chạy ETL
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id              TEXT PRIMARY KEY,
    started_at          TEXT NOT NULL,
    finished_at         TEXT NOT NULL,
    duration_sec        REAL NOT NULL,
    status              TEXT NOT NULL,
    cities_processed    INTEGER NOT NULL DEFAULT 0,
    weather_rows        INTEGER NOT NULL DEFAULT 0,
    aqi_rows            INTEGER NOT NULL DEFAULT 0,
    error_message       TEXT
);

-- 5. Bảng tài khoản người dùng & cấu hình nhắc nhở cá nhân
CREATE TABLE IF NOT EXISTS users (
    username            TEXT PRIMARY KEY,
    display_name        TEXT NOT NULL,
    password_hash       TEXT NOT NULL,
    home_city_id        TEXT NOT NULL DEFAULT 'hanoi',
    alert_aqi_threshold INTEGER NOT NULL DEFAULT 100,
    alert_rain_enabled  INTEGER NOT NULL DEFAULT 1,
    alert_uv_enabled    INTEGER NOT NULL DEFAULT 1,
    alert_temp_enabled  INTEGER NOT NULL DEFAULT 1,
    is_online           INTEGER NOT NULL DEFAULT 0,
    last_login_at       TEXT,
    last_logout_at      TEXT,
    created_at          TEXT NOT NULL,
    FOREIGN KEY (home_city_id) REFERENCES cities(city_id)
);

-- 6. Bảng nhật ký hoạt động người dùng (Đăng ký, Đăng nhập, Đăng xuất, Đổi cài đặt, Cập nhật ETL)
CREATE TABLE IF NOT EXISTS user_activity_logs (
    log_id              TEXT PRIMARY KEY,
    username            TEXT NOT NULL,
    action              TEXT NOT NULL,
    details             TEXT,
    created_at          TEXT NOT NULL
);

-- Chỉ mục (Index) giúp tăng tốc các truy vấn lọc theo ngày, thành phố và khung giờ
CREATE INDEX IF NOT EXISTS idx_weather_date_city
    ON weather_hourly (obs_date, city_id, is_forecast);

CREATE INDEX IF NOT EXISTS idx_weather_hour
    ON weather_hourly (obs_hour, is_forecast);

CREATE INDEX IF NOT EXISTS idx_aqi_date_city
    ON air_quality_hourly (obs_date, city_id, is_forecast);

CREATE INDEX IF NOT EXISTS idx_aqi_hour
    ON air_quality_hourly (obs_hour, is_forecast);

-- Khung nhìn tổng hợp (View) ghép sẵn Thành phố + Thời tiết + AQI để truy vấn gọn gàng
DROP VIEW IF EXISTS v_city_hourly_metrics;
CREATE VIEW v_city_hourly_metrics AS
SELECT
    c.city_id,
    c.name AS city_name,
    c.name_en,
    c.region,
    c.latitude,
    c.longitude,
    w.timestamp,
    w.obs_date,
    w.obs_hour,
    w.is_forecast,
    w.temperature_2m,
    w.apparent_temperature,
    w.relative_humidity_2m,
    w.precipitation,
    w.rain,
    w.weather_code,
    w.weather_desc,
    w.weather_icon,
    w.surface_pressure,
    w.cloud_cover,
    w.wind_speed_10m,
    w.wind_direction_10m,
    a.us_aqi,
    a.european_aqi,
    a.aqi_level,
    a.aqi_category,
    a.pm2_5,
    a.pm10,
    a.carbon_monoxide,
    a.nitrogen_dioxide,
    a.sulphur_dioxide,
    a.ozone,
    a.uv_index
FROM weather_hourly AS w
INNER JOIN cities AS c
    ON w.city_id = c.city_id
LEFT JOIN air_quality_hourly AS a
    ON w.city_id = a.city_id
   AND w.timestamp = a.timestamp;
