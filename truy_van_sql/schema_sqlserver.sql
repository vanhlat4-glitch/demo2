-- ============================================================================
-- Lược đồ Cơ sở dữ liệu Thời tiết & AQI Việt Nam dành cho Microsoft SQL Server
-- Chuẩn T-SQL sử dụng NVARCHAR hỗ trợ đầy đủ tiếng Việt có dấu trên SSMS
-- ============================================================================

IF OBJECT_ID(N'dbo.cities', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.cities (
        city_id     NVARCHAR(32)  NOT NULL PRIMARY KEY,
        name        NVARCHAR(100) NOT NULL,
        name_en     NVARCHAR(100) NOT NULL,
        region      NVARCHAR(50)  NOT NULL,
        latitude    FLOAT         NOT NULL,
        longitude   FLOAT         NOT NULL
    );
END;

IF OBJECT_ID(N'dbo.weather_hourly', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.weather_hourly (
        city_id                 NVARCHAR(32)  NOT NULL,
        [timestamp]             DATETIME2(0)  NOT NULL,
        obs_date                DATE          NOT NULL,
        obs_hour                INT           NOT NULL,
        is_forecast             BIT           NOT NULL DEFAULT 0, -- 0: thực tế, 1: dự báo
        temperature_2m          FLOAT         NULL,
        apparent_temperature    FLOAT         NULL,
        relative_humidity_2m    FLOAT         NULL,
        precipitation           FLOAT         NULL,
        rain                    FLOAT         NULL,
        weather_code            FLOAT         NULL,
        weather_desc            NVARCHAR(120) NULL,
        weather_icon            NVARCHAR(16)  NULL,
        surface_pressure        FLOAT         NULL,
        cloud_cover             FLOAT         NULL,
        wind_speed_10m          FLOAT         NULL,
        wind_direction_10m      FLOAT         NULL,
        ingested_at             DATETIME2(0)  NOT NULL,
        CONSTRAINT PK_weather_hourly PRIMARY KEY (city_id, [timestamp]),
        CONSTRAINT FK_weather_city FOREIGN KEY (city_id) REFERENCES dbo.cities(city_id)
    );
END;

IF OBJECT_ID(N'dbo.air_quality_hourly', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.air_quality_hourly (
        city_id             NVARCHAR(32)  NOT NULL,
        [timestamp]         DATETIME2(0)  NOT NULL,
        obs_date            DATE          NOT NULL,
        obs_hour            INT           NOT NULL,
        is_forecast         BIT           NOT NULL DEFAULT 0, -- 0: thực tế, 1: dự báo
        us_aqi              FLOAT         NULL,
        european_aqi        FLOAT         NULL,
        aqi_level           INT           NULL,
        aqi_category        NVARCHAR(80)  NULL,
        pm2_5               FLOAT         NULL,
        pm10                FLOAT         NULL,
        carbon_monoxide     FLOAT         NULL,
        nitrogen_dioxide    FLOAT         NULL,
        sulphur_dioxide     FLOAT         NULL,
        ozone               FLOAT         NULL,
        uv_index            FLOAT         NULL,
        ingested_at         DATETIME2(0)  NOT NULL,
        CONSTRAINT PK_air_quality_hourly PRIMARY KEY (city_id, [timestamp]),
        CONSTRAINT FK_aqi_city FOREIGN KEY (city_id) REFERENCES dbo.cities(city_id)
    );
END;

IF OBJECT_ID(N'dbo.pipeline_runs', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.pipeline_runs (
        run_id              NVARCHAR(32)  NOT NULL PRIMARY KEY,
        started_at          DATETIME2(0)  NOT NULL,
        finished_at         DATETIME2(0)  NOT NULL,
        duration_sec        FLOAT         NOT NULL,
        status              NVARCHAR(20)  NOT NULL,
        cities_processed    INT           NOT NULL DEFAULT 0,
        weather_rows        INT           NOT NULL DEFAULT 0,
        aqi_rows            INT           NOT NULL DEFAULT 0,
        error_message       NVARCHAR(500) NULL
    );
END;

IF OBJECT_ID(N'dbo.users', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.users (
        username            NVARCHAR(64)  NOT NULL PRIMARY KEY,
        display_name        NVARCHAR(120) NOT NULL,
        password_hash       NVARCHAR(256) NOT NULL,
        home_city_id        NVARCHAR(32)  NOT NULL DEFAULT N'hanoi',
        alert_aqi_threshold INT           NOT NULL DEFAULT 100,
        alert_rain_enabled  BIT           NOT NULL DEFAULT 1,
        alert_uv_enabled    BIT           NOT NULL DEFAULT 1,
        alert_temp_enabled  BIT           NOT NULL DEFAULT 1,
        is_online           BIT           NOT NULL DEFAULT 0,
        last_login_at       DATETIME2(0)  NULL,
        last_logout_at      DATETIME2(0)  NULL,
        created_at          DATETIME2(0)  NOT NULL,
        CONSTRAINT FK_users_city FOREIGN KEY (home_city_id) REFERENCES dbo.cities(city_id)
    );
END;

-- Bổ sung cột trạng thái online / đăng nhập gần nhất nếu bảng dbo.users đã tồn tại từ trước
IF COL_LENGTH(N'dbo.users', N'is_online') IS NULL
    ALTER TABLE dbo.users ADD is_online BIT NOT NULL CONSTRAINT DF_users_is_online DEFAULT 0;

IF COL_LENGTH(N'dbo.users', N'last_login_at') IS NULL
    ALTER TABLE dbo.users ADD last_login_at DATETIME2(0) NULL;

IF COL_LENGTH(N'dbo.users', N'last_logout_at') IS NULL
    ALTER TABLE dbo.users ADD last_logout_at DATETIME2(0) NULL;

-- Bảng nhật ký hoạt động người dùng trực tiếp từ Web (Đăng ký, Đăng nhập, Đăng xuất, Đổi cài đặt...)
IF OBJECT_ID(N'dbo.user_activity_logs', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.user_activity_logs (
        log_id      NVARCHAR(36)  NOT NULL PRIMARY KEY,
        username    NVARCHAR(64)  NOT NULL,
        action      NVARCHAR(40)  NOT NULL,
        details     NVARCHAR(500) NULL,
        created_at  DATETIME2(0)  NOT NULL
    );
END;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_user_activity_created' AND object_id = OBJECT_ID(N'dbo.user_activity_logs'))
    CREATE INDEX IX_user_activity_created ON dbo.user_activity_logs (created_at DESC, username);

-- Chỉ mục (Index) tăng tốc truy vấn lọc theo ngày, thành phố và khung giờ
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_weather_date_city' AND object_id = OBJECT_ID(N'dbo.weather_hourly'))
    CREATE INDEX IX_weather_date_city ON dbo.weather_hourly (obs_date, city_id, is_forecast);

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_weather_hour' AND object_id = OBJECT_ID(N'dbo.weather_hourly'))
    CREATE INDEX IX_weather_hour ON dbo.weather_hourly (obs_hour, is_forecast);

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_aqi_date_city' AND object_id = OBJECT_ID(N'dbo.air_quality_hourly'))
    CREATE INDEX IX_aqi_date_city ON dbo.air_quality_hourly (obs_date, city_id, is_forecast);

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_aqi_hour' AND object_id = OBJECT_ID(N'dbo.air_quality_hourly'))
    CREATE INDEX IX_aqi_hour ON dbo.air_quality_hourly (obs_hour, is_forecast);
