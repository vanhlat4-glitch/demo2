"""Các hàm truy vấn SQL phân tích dùng chung cho Dashboard, Jupyter Notebook và Airflow.

Tương thích đồng thời với SQLite, Microsoft SQL Server và PostgreSQL.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy import bindparam, text
from sqlalchemy.engine import Engine

from xu_ly_du_lieu.database import is_mssql
from xu_ly_du_lieu.transform import get_vn_now


def _cutoff_date_str(days: int) -> str:
    """Tính ngày bắt đầu (YYYY-MM-DD) cho khoảng thời gian phân tích gần nhất."""
    return (get_vn_now() - timedelta(days=max(days - 1, 0))).strftime("%Y-%m-%d")


def normalize_time_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Chuẩn hóa các cột thời gian sang chuỗi `YYYY-MM-DD HH:MM:SS` / `YYYY-MM-DD`.

    Giúp kết quả từ SQL Server (DATETIME2/DATE) đồng nhất 100% với SQLite (TEXT).
    """
    if df.empty:
        return df
    out = df.copy()
    for col in ("timestamp", "started_at", "finished_at", "created_at", "last_login_at", "last_logout_at"):
        if col in out.columns and out[col].notna().any():
            out[col] = pd.to_datetime(out[col], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S")
    if "obs_date" in out.columns and out["obs_date"].notna().any():
        out["obs_date"] = pd.to_datetime(out["obs_date"], errors="coerce").dt.strftime("%Y-%m-%d")
    return out


def get_cities(engine: Engine) -> pd.DataFrame:
    """Lấy danh sách các thành phố được theo dõi, sắp xếp từ Bắc vào Nam."""
    query = text(
        """
        SELECT city_id, name, name_en, region, latitude, longitude
        FROM cities
        ORDER BY latitude DESC
        """
    )
    with engine.connect() as conn:
        return pd.read_sql_query(query, conn)


def get_latest_snapshot(engine: Engine) -> pd.DataFrame:
    """Lấy bản ghi quan trắc Thời tiết + AQI mới nhất của từng thành phố."""
    query = text(
        """
        WITH ranked AS (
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
            city_id, city_name, name_en, region, latitude, longitude,
            timestamp, obs_date, obs_hour,
            temperature_2m, apparent_temperature, relative_humidity_2m,
            precipitation, rain, weather_code, weather_desc, weather_icon,
            surface_pressure, cloud_cover, wind_speed_10m,
            us_aqi, european_aqi, aqi_level, aqi_category,
            pm2_5, pm10, nitrogen_dioxide, ozone, carbon_monoxide,
            sulphur_dioxide, uv_index
        FROM ranked
        WHERE rn = 1
        ORDER BY latitude DESC
        """
    )
    with engine.connect() as conn:
        return normalize_time_columns(pd.read_sql_query(query, conn))


def get_city_pollution_ranking(engine: Engine, days: int = 14) -> pd.DataFrame:
    """Xếp hạng các thành phố theo mức độ ô nhiễm (US AQI, PM2.5, số giờ vượt ngưỡng)."""
    cutoff = _cutoff_date_str(days)
    query = text(
        """
        SELECT
            city_id,
            city_name,
            region,
            COUNT(*) AS total_hours,
            ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
            ROUND(MAX(us_aqi), 1) AS max_us_aqi,
            ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
            ROUND(MAX(pm2_5), 1) AS max_pm2_5,
            ROUND(AVG(pm10), 1) AS avg_pm10,
            ROUND(AVG(temperature_2m), 1) AS avg_temp_c,
            ROUND(AVG(relative_humidity_2m), 1) AS avg_humidity_pct,
            SUM(CASE WHEN us_aqi > 100 THEN 1 ELSE 0 END) AS unhealthy_hours,
            ROUND(
                100.0 * SUM(CASE WHEN us_aqi > 100 THEN 1 ELSE 0 END) / COUNT(*),
                1
            ) AS unhealthy_pct
        FROM v_city_hourly_metrics
        WHERE is_forecast = 0
          AND obs_date >= :cutoff_date
          AND us_aqi IS NOT NULL
        GROUP BY city_id, city_name, region
        ORDER BY avg_us_aqi DESC
        """
    )
    with engine.connect() as conn:
        return pd.read_sql_query(query, conn, params={"cutoff_date": cutoff})


def get_daily_summary(
    engine: Engine,
    days: int = 14,
    city_ids: Optional[List[str]] = None,
) -> pd.DataFrame:
    """Tính trung bình theo ngày cho AQI, PM2.5, nhiệt độ, độ ẩm và tổng lượng mưa."""
    cutoff = _cutoff_date_str(days)
    if city_ids:
        query = text(
            """
            SELECT
                obs_date,
                city_id,
                city_name,
                region,
                ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
                ROUND(MAX(us_aqi), 1) AS max_us_aqi,
                ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
                ROUND(AVG(pm10), 1) AS avg_pm10,
                ROUND(AVG(temperature_2m), 1) AS avg_temp_c,
                ROUND(MIN(temperature_2m), 1) AS min_temp_c,
                ROUND(MAX(temperature_2m), 1) AS max_temp_c,
                ROUND(AVG(relative_humidity_2m), 1) AS avg_humidity_pct,
                ROUND(SUM(COALESCE(precipitation, 0)), 1) AS total_precip_mm,
                ROUND(AVG(wind_speed_10m), 1) AS avg_wind_kmh
            FROM v_city_hourly_metrics
            WHERE is_forecast = 0
              AND obs_date >= :cutoff_date
              AND city_id IN :city_ids
            GROUP BY obs_date, city_id, city_name, region
            ORDER BY obs_date ASC, city_name ASC
            """
        ).bindparams(bindparam("city_ids", expanding=True))
        params: Dict[str, Any] = {"cutoff_date": cutoff, "city_ids": city_ids}
    else:
        query = text(
            """
            SELECT
                obs_date,
                city_id,
                city_name,
                region,
                ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
                ROUND(MAX(us_aqi), 1) AS max_us_aqi,
                ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
                ROUND(AVG(pm10), 1) AS avg_pm10,
                ROUND(AVG(temperature_2m), 1) AS avg_temp_c,
                ROUND(MIN(temperature_2m), 1) AS min_temp_c,
                ROUND(MAX(temperature_2m), 1) AS max_temp_c,
                ROUND(AVG(relative_humidity_2m), 1) AS avg_humidity_pct,
                ROUND(SUM(COALESCE(precipitation, 0)), 1) AS total_precip_mm,
                ROUND(AVG(wind_speed_10m), 1) AS avg_wind_kmh
            FROM v_city_hourly_metrics
            WHERE is_forecast = 0
              AND obs_date >= :cutoff_date
            GROUP BY obs_date, city_id, city_name, region
            ORDER BY obs_date ASC, city_name ASC
            """
        )
        params = {"cutoff_date": cutoff}

    with engine.connect() as conn:
        return normalize_time_columns(pd.read_sql_query(query, conn, params=params))


def get_hourly_aqi_pattern(
    engine: Engine,
    days: int = 14,
    city_ids: Optional[List[str]] = None,
) -> pd.DataFrame:
    """Phân tích chu kỳ ô nhiễm theo từng khung giờ trong ngày (0h - 23h) của mỗi thành phố."""
    cutoff = _cutoff_date_str(days)
    if city_ids:
        query = text(
            """
            SELECT
                obs_hour,
                city_id,
                city_name,
                ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
                ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
                ROUND(AVG(pm10), 1) AS avg_pm10,
                ROUND(AVG(temperature_2m), 1) AS avg_temp_c,
                ROUND(AVG(wind_speed_10m), 1) AS avg_wind_kmh
            FROM v_city_hourly_metrics
            WHERE is_forecast = 0
              AND obs_date >= :cutoff_date
              AND us_aqi IS NOT NULL
              AND city_id IN :city_ids
            GROUP BY obs_hour, city_id, city_name
            ORDER BY obs_hour ASC, city_name ASC
            """
        ).bindparams(bindparam("city_ids", expanding=True))
        params: Dict[str, Any] = {"cutoff_date": cutoff, "city_ids": city_ids}
    else:
        query = text(
            """
            SELECT
                obs_hour,
                city_id,
                city_name,
                ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
                ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
                ROUND(AVG(pm10), 1) AS avg_pm10,
                ROUND(AVG(temperature_2m), 1) AS avg_temp_c,
                ROUND(AVG(wind_speed_10m), 1) AS avg_wind_kmh
            FROM v_city_hourly_metrics
            WHERE is_forecast = 0
              AND obs_date >= :cutoff_date
              AND us_aqi IS NOT NULL
            GROUP BY obs_hour, city_id, city_name
            ORDER BY obs_hour ASC, city_name ASC
            """
        )
        params = {"cutoff_date": cutoff}

    with engine.connect() as conn:
        return pd.read_sql_query(query, conn, params=params)


def get_worst_hours_overall(
    engine: Engine,
    days: int = 14,
    city_ids: Optional[List[str]] = None,
) -> pd.DataFrame:
    """Tổng hợp AQI & PM2.5 theo 24 khung giờ để tìm giờ ô nhiễm tệ nhất trong ngày."""
    cutoff = _cutoff_date_str(days)
    if city_ids:
        query = text(
            """
            SELECT
                obs_hour,
                ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
                ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
                ROUND(AVG(wind_speed_10m), 1) AS avg_wind_kmh,
                COUNT(*) AS samples
            FROM v_city_hourly_metrics
            WHERE is_forecast = 0
              AND obs_date >= :cutoff_date
              AND us_aqi IS NOT NULL
              AND city_id IN :city_ids
            GROUP BY obs_hour
            ORDER BY avg_us_aqi DESC
            """
        ).bindparams(bindparam("city_ids", expanding=True))
        params: Dict[str, Any] = {"cutoff_date": cutoff, "city_ids": city_ids}
    else:
        query = text(
            """
            SELECT
                obs_hour,
                ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
                ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
                ROUND(AVG(wind_speed_10m), 1) AS avg_wind_kmh,
                COUNT(*) AS samples
            FROM v_city_hourly_metrics
            WHERE is_forecast = 0
              AND obs_date >= :cutoff_date
              AND us_aqi IS NOT NULL
            GROUP BY obs_hour
            ORDER BY avg_us_aqi DESC
            """
        )
        params = {"cutoff_date": cutoff}

    with engine.connect() as conn:
        return pd.read_sql_query(query, conn, params=params)


def get_hourly_timeseries(
    engine: Engine,
    days: int = 14,
    city_ids: Optional[List[str]] = None,
    include_forecast: bool = True,
) -> pd.DataFrame:
    """Lấy chuỗi thời gian theo giờ (gồm dữ liệu quan trắc và tùy chọn dự báo 3 ngày)."""
    cutoff = _cutoff_date_str(days)
    forecast_clause = "" if include_forecast else "AND is_forecast = 0"
    if city_ids:
        query = text(
            f"""
            SELECT
                city_id, city_name, region, timestamp, obs_date, obs_hour, is_forecast,
                temperature_2m, apparent_temperature, relative_humidity_2m,
                precipitation, rain, weather_desc, weather_icon,
                surface_pressure, cloud_cover, wind_speed_10m,
                us_aqi, european_aqi, aqi_level, aqi_category,
                pm2_5, pm10, nitrogen_dioxide, ozone, carbon_monoxide,
                sulphur_dioxide, uv_index
            FROM v_city_hourly_metrics
            WHERE obs_date >= :cutoff_date
              {forecast_clause}
              AND city_id IN :city_ids
            ORDER BY timestamp ASC, city_name ASC
            """
        ).bindparams(bindparam("city_ids", expanding=True))
        params: Dict[str, Any] = {"cutoff_date": cutoff, "city_ids": city_ids}
    else:
        query = text(
            f"""
            SELECT
                city_id, city_name, region, timestamp, obs_date, obs_hour, is_forecast,
                temperature_2m, apparent_temperature, relative_humidity_2m,
                precipitation, rain, weather_desc, weather_icon,
                surface_pressure, cloud_cover, wind_speed_10m,
                us_aqi, european_aqi, aqi_level, aqi_category,
                pm2_5, pm10, nitrogen_dioxide, ozone, carbon_monoxide,
                sulphur_dioxide, uv_index
            FROM v_city_hourly_metrics
            WHERE obs_date >= :cutoff_date
              {forecast_clause}
            ORDER BY timestamp ASC, city_name ASC
            """
        )
        params = {"cutoff_date": cutoff}

    with engine.connect() as conn:
        return normalize_time_columns(pd.read_sql_query(query, conn, params=params))


def get_aqi_category_distribution(
    engine: Engine,
    days: int = 14,
    city_ids: Optional[List[str]] = None,
) -> pd.DataFrame:
    """Thống kê số giờ rơi vào từng mức phân loại US AQI của mỗi thành phố."""
    cutoff = _cutoff_date_str(days)
    if city_ids:
        query = text(
            """
            SELECT
                city_id,
                city_name,
                aqi_level,
                aqi_category,
                COUNT(*) AS hours_count
            FROM v_city_hourly_metrics
            WHERE is_forecast = 0
              AND obs_date >= :cutoff_date
              AND aqi_category IS NOT NULL
              AND city_id IN :city_ids
            GROUP BY city_id, city_name, aqi_level, aqi_category
            ORDER BY city_name ASC, aqi_level ASC
            """
        ).bindparams(bindparam("city_ids", expanding=True))
        params: Dict[str, Any] = {"cutoff_date": cutoff, "city_ids": city_ids}
    else:
        query = text(
            """
            SELECT
                city_id,
                city_name,
                aqi_level,
                aqi_category,
                COUNT(*) AS hours_count
            FROM v_city_hourly_metrics
            WHERE is_forecast = 0
              AND obs_date >= :cutoff_date
              AND aqi_category IS NOT NULL
            GROUP BY city_id, city_name, aqi_level, aqi_category
            ORDER BY city_name ASC, aqi_level ASC
            """
        )
        params = {"cutoff_date": cutoff}

    with engine.connect() as conn:
        return pd.read_sql_query(query, conn, params=params)


def get_pipeline_runs(engine: Engine, limit: int = 20) -> pd.DataFrame:
    """Lấy lịch sử các lần chạy ETL gần nhất từ bảng pipeline_runs."""
    if is_mssql(engine):
        query = text(
            """
            SELECT TOP (:limit)
                run_id, started_at, finished_at, duration_sec, status,
                cities_processed, weather_rows, aqi_rows, error_message
            FROM pipeline_runs
            ORDER BY started_at DESC
            """
        )
    else:
        query = text(
            """
            SELECT
                run_id, started_at, finished_at, duration_sec, status,
                cities_processed, weather_rows, aqi_rows, error_message
            FROM pipeline_runs
            ORDER BY started_at DESC
            LIMIT :limit
            """
        )
    with engine.connect() as conn:
        return normalize_time_columns(pd.read_sql_query(query, conn, params={"limit": limit}))


def get_user_activity_logs(engine: Engine, limit: int = 30) -> pd.DataFrame:
    """Lấy lịch sử đăng ký, đăng nhập, đăng xuất và thay đổi cài đặt gần nhất."""
    if is_mssql(engine):
        query = text(
            """
            SELECT TOP (:limit)
                log_id, username, action, details, created_at
            FROM user_activity_logs
            ORDER BY created_at DESC
            """
        )
    else:
        query = text(
            """
            SELECT
                log_id, username, action, details, created_at
            FROM user_activity_logs
            ORDER BY created_at DESC
            LIMIT :limit
            """
        )
    with engine.connect() as conn:
        return normalize_time_columns(pd.read_sql_query(query, conn, params={"limit": limit}))


def get_database_stats(engine: Engine) -> Dict[str, Any]:
    """Lấy thống kê tổng quan về số lượng bản ghi và phạm vi thời gian trong CSDL."""
    query = text(
        """
        SELECT
            (SELECT COUNT(*) FROM cities) AS total_cities,
            (SELECT COUNT(*) FROM weather_hourly) AS weather_rows,
            (SELECT COUNT(*) FROM air_quality_hourly) AS aqi_rows,
            (SELECT MIN(timestamp) FROM weather_hourly WHERE is_forecast = 0) AS min_obs_ts,
            (SELECT MAX(timestamp) FROM weather_hourly WHERE is_forecast = 0) AS max_obs_ts,
            (SELECT MAX(timestamp) FROM weather_hourly WHERE is_forecast = 1) AS max_forecast_ts,
            (SELECT COUNT(*) FROM pipeline_runs) AS total_runs,
            (SELECT COUNT(*) FROM users) AS total_users
        """
    )
    with engine.connect() as conn:
        row = conn.execute(query).mappings().first()
        if not row:
            return {}
        result = dict(row)
        for k in ("min_obs_ts", "max_obs_ts", "max_forecast_ts"):
            if result.get(k) is not None:
                result[k] = str(result[k])[:19]
        return result
