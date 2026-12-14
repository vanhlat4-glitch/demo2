-- ============================================================================
-- Vietnam Weather & AQI — Analytical SQL Queries (SQLite & PostgreSQL ready)
-- ============================================================================

-- 1. Snapshot hiện tại mới nhất của từng thành phố (Window Function)
WITH latest_obs AS (
    SELECT
        v.*,
        ROW_NUMBER() OVER (
            PARTITION BY v.city_id
            ORDER BY v.timestamp DESC
        ) AS rn
    FROM v_city_hourly_metrics AS v
    WHERE v.is_forecast = 0
      AND v.us_aqi IS NOT NULL
)
SELECT
    city_name,
    region,
    timestamp,
    temperature_2m AS temp_c,
    relative_humidity_2m AS humidity_pct,
    weather_desc,
    us_aqi,
    aqi_category,
    pm2_5,
    pm10
FROM latest_obs
WHERE rn = 1
ORDER BY us_aqi DESC;


-- 2. Thành phố nào ô nhiễm nhất? (Xếp hạng theo US AQI & PM2.5 trung bình)
SELECT
    RANK() OVER (ORDER BY AVG(us_aqi) DESC) AS pollution_rank,
    city_name,
    region,
    COUNT(*) AS observed_hours,
    ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
    ROUND(MAX(us_aqi), 1) AS max_us_aqi,
    ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
    ROUND(AVG(pm10), 1) AS avg_pm10,
    SUM(CASE WHEN us_aqi > 100 THEN 1 ELSE 0 END) AS unhealthy_hours,
    ROUND(
        100.0 * SUM(CASE WHEN us_aqi > 100 THEN 1 ELSE 0 END) / COUNT(*),
        1
    ) AS unhealthy_rate_pct
FROM v_city_hourly_metrics
WHERE is_forecast = 0
  AND us_aqi IS NOT NULL
GROUP BY city_name, region
ORDER BY avg_us_aqi DESC;


-- 3. Trung bình thời tiết & chất lượng không khí theo ngày của từng thành phố
SELECT
    obs_date,
    city_name,
    ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
    ROUND(MAX(us_aqi), 1) AS peak_us_aqi,
    ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
    ROUND(AVG(temperature_2m), 1) AS avg_temp_c,
    ROUND(MIN(temperature_2m), 1) AS min_temp_c,
    ROUND(MAX(temperature_2m), 1) AS max_temp_c,
    ROUND(AVG(relative_humidity_2m), 1) AS avg_humidity_pct,
    ROUND(SUM(COALESCE(precipitation, 0)), 1) AS total_precip_mm
FROM v_city_hourly_metrics
WHERE is_forecast = 0
GROUP BY obs_date, city_name
ORDER BY obs_date DESC, avg_us_aqi DESC;


-- 4. Giờ nào trong ngày ô nhiễm tệ nhất? (Diurnal pattern 00:00 - 23:00)
SELECT
    obs_hour,
    COUNT(*) AS sample_hours,
    ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
    ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
    ROUND(AVG(wind_speed_10m), 1) AS avg_wind_kmh,
    ROUND(AVG(temperature_2m), 1) AS avg_temp_c
FROM v_city_hourly_metrics
WHERE is_forecast = 0
  AND us_aqi IS NOT NULL
GROUP BY obs_hour
ORDER BY avg_us_aqi DESC;


-- 5. Giờ cao điểm ô nhiễm riêng theo từng thành phố (Top 1 giờ xấu nhất mỗi thành phố)
WITH hourly_city AS (
    SELECT
        city_name,
        obs_hour,
        ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
        ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
        ROW_NUMBER() OVER (
            PARTITION BY city_name
            ORDER BY AVG(us_aqi) DESC
        ) AS rn
    FROM v_city_hourly_metrics
    WHERE is_forecast = 0
      AND us_aqi IS NOT NULL
    GROUP BY city_name, obs_hour
)
SELECT
    city_name,
    obs_hour AS worst_hour_of_day,
    avg_us_aqi,
    avg_pm2_5
FROM hourly_city
WHERE rn = 1
ORDER BY avg_us_aqi DESC;


-- 6. So sánh mức độ ô nhiễm giữa ngày có mưa vs ngày không mưa
SELECT
    city_name,
    CASE WHEN COALESCE(precipitation, 0) > 0.1 THEN 'Có mưa' ELSE 'Không mưa' END AS rain_status,
    COUNT(*) AS hours_count,
    ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
    ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
    ROUND(AVG(wind_speed_10m), 1) AS avg_wind_kmh
FROM v_city_hourly_metrics
WHERE is_forecast = 0
  AND us_aqi IS NOT NULL
GROUP BY city_name, rain_status
ORDER BY city_name, rain_status;


-- 7. Tóm tắt dự báo 3 ngày tới theo thành phố
SELECT
    obs_date,
    city_name,
    ROUND(MIN(temperature_2m), 1) AS forecast_min_temp,
    ROUND(MAX(temperature_2m), 1) AS forecast_max_temp,
    ROUND(SUM(COALESCE(precipitation, 0)), 1) AS forecast_precip_mm,
    ROUND(AVG(us_aqi), 1) AS forecast_avg_aqi,
    ROUND(MAX(us_aqi), 1) AS forecast_max_aqi
FROM v_city_hourly_metrics
WHERE is_forecast = 1
GROUP BY obs_date, city_name
ORDER BY obs_date ASC, city_name ASC;
