-- ============================================================================
-- Bộ câu truy vấn T-SQL phân tích Thời tiết & AQI Việt Nam trên SSMS
-- Cách dùng: Mở file này trong SQL Server Management Studio rồi nhấn F5
-- ============================================================================
USE VN_Weather_AQI;
GO

-- 1. Tình trạng Thời tiết & AQI mới nhất của 6 thành phố Việt Nam
WITH latest_obs AS (
    SELECT
        v.*,
        ROW_NUMBER() OVER (PARTITION BY v.city_id ORDER BY v.[timestamp] DESC) AS rn
    FROM dbo.v_city_hourly_metrics AS v
    WHERE v.is_forecast = 0
      AND v.us_aqi IS NOT NULL
)
SELECT
    city_name          AS [Thành phố],
    region             AS [Khu vực],
    [timestamp]        AS [Thời điểm quan trắc],
    temperature_2m     AS [Nhiệt độ (°C)],
    relative_humidity_2m AS [Độ ẩm (%)],
    weather_desc       AS [Thời tiết],
    us_aqi             AS [US AQI],
    aqi_category       AS [Mức độ AQI],
    pm2_5              AS [PM2.5 (µg/m³)],
    pm10               AS [PM10 (µg/m³)]
FROM latest_obs
WHERE rn = 1
ORDER BY us_aqi DESC;
GO

-- 2. Xếp hạng thành phố ô nhiễm nhất (14 ngày quan trắc)
SELECT
    RANK() OVER (ORDER BY AVG(us_aqi) DESC) AS [Hạng],
    city_name                               AS [Thành phố],
    region                                  AS [Khu vực],
    COUNT(*)                                AS [Số giờ quan trắc],
    ROUND(AVG(us_aqi), 1)                   AS [US AQI trung bình],
    ROUND(MAX(us_aqi), 1)                   AS [US AQI đỉnh],
    ROUND(AVG(pm2_5), 1)                    AS [PM2.5 TB (µg/m³)],
    SUM(CASE WHEN us_aqi > 100 THEN 1 ELSE 0 END) AS [Số giờ AQI > 100],
    ROUND(100.0 * SUM(CASE WHEN us_aqi > 100 THEN 1 ELSE 0 END) / COUNT(*), 1) AS [% Giờ vượt ngưỡng]
FROM dbo.v_city_hourly_metrics
WHERE is_forecast = 0
  AND us_aqi IS NOT NULL
GROUP BY city_name, region
ORDER BY [US AQI trung bình] DESC;
GO

-- 3. Khung giờ nào trong ngày ô nhiễm tệ nhất? (0h - 23h)
SELECT
    obs_hour                    AS [Giờ trong ngày],
    COUNT(*)                    AS [Số mẫu],
    ROUND(AVG(us_aqi), 1)       AS [US AQI trung bình],
    ROUND(AVG(pm2_5), 1)        AS [PM2.5 TB (µg/m³)],
    ROUND(AVG(wind_speed_10m), 1) AS [Tốc độ gió TB (km/h)]
FROM dbo.v_city_hourly_metrics
WHERE is_forecast = 0
  AND us_aqi IS NOT NULL
GROUP BY obs_hour
ORDER BY [US AQI trung bình] DESC;
GO

-- 4. Trung bình Thời tiết & AQI theo ngày của từng thành phố
SELECT
    obs_date                          AS [Ngày],
    city_name                         AS [Thành phố],
    ROUND(AVG(us_aqi), 1)             AS [US AQI TB],
    ROUND(MAX(us_aqi), 1)             AS [US AQI Đỉnh],
    ROUND(AVG(pm2_5), 1)              AS [PM2.5 TB],
    ROUND(AVG(temperature_2m), 1)     AS [Nhiệt độ TB (°C)],
    ROUND(SUM(ISNULL(precipitation, 0)), 1) AS [Tổng mưa (mm)]
FROM dbo.v_city_hourly_metrics
WHERE is_forecast = 0
GROUP BY obs_date, city_name
ORDER BY obs_date DESC, [US AQI TB] DESC;
GO

-- 5. Tóm tắt dự báo 3 ngày tới
SELECT
    obs_date                          AS [Ngày dự báo],
    city_name                         AS [Thành phố],
    ROUND(MIN(temperature_2m), 1)     AS [Nhiệt độ thấp nhất (°C)],
    ROUND(MAX(temperature_2m), 1)     AS [Nhiệt độ cao nhất (°C)],
    ROUND(SUM(ISNULL(precipitation, 0)), 1) AS [Tổng lượng mưa dự báo (mm)],
    ROUND(AVG(us_aqi), 1)             AS [Dự báo US AQI TB]
FROM dbo.v_city_hourly_metrics
WHERE is_forecast = 1
GROUP BY obs_date, city_name
ORDER BY obs_date ASC, city_name ASC;
GO

-- 6. Xem danh sách tài khoản & trạng thái đang online trực tiếp từ Web
SELECT
    username            AS [Tài khoản],
    display_name        AS [Tên hiển thị],
    home_city_id        AS [Thành phố chính],
    alert_aqi_threshold AS [Ngưỡng AQI nhắc],
    CASE WHEN is_online = 1 THEN N'Đang online' ELSE N'Offline' END AS [Trạng thái],
    last_login_at       AS [Đăng nhập gần nhất],
    last_logout_at      AS [Đăng xuất gần nhất]
FROM dbo.users
ORDER BY last_login_at DESC;
GO

-- 7. Xem nhật ký Đăng ký / Đăng nhập / Đăng xuất / Đổi cài đặt theo thời gian thực
SELECT TOP 30
    created_at AS [Thời điểm],
    username   AS [Tài khoản],
    action     AS [Hành động],
    details    AS [Chi tiết thay đổi]
FROM dbo.user_activity_logs
ORDER BY created_at DESC;
GO
