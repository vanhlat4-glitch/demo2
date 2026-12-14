"""Tầng quản lý Cơ sở dữ liệu bằng SQLAlchemy.

Hỗ trợ liền mạch 3 hệ quản trị CSDL:
  - Microsoft SQL Server (`mssql+pyodbc://...`) — ghi trực tiếp thời gian thực vào SSMS!
  - SQLite (`sqlite:///data/vn_weather_aqi.db`) — mặc định siêu nhẹ khi chưa cấu hình .env.
  - PostgreSQL (`postgresql+psycopg2://...`) — dùng khi triển khai Docker / Airflow.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine

from xu_ly_du_lieu.config import CITIES, CityConfig, SQL_DIR, get_database_url

logger = logging.getLogger(__name__)

MSSQL_VIEW_SQL = """
CREATE OR ALTER VIEW dbo.v_city_hourly_metrics AS
SELECT
    c.city_id,
    c.name AS city_name,
    c.name_en,
    c.region,
    c.latitude,
    c.longitude,
    w.[timestamp],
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
FROM dbo.weather_hourly AS w
INNER JOIN dbo.cities AS c
    ON w.city_id = c.city_id
LEFT JOIN dbo.air_quality_hourly AS a
    ON w.city_id = a.city_id
   AND w.[timestamp] = a.[timestamp];
"""


def is_mssql(engine: Engine) -> bool:
    """Kiểm tra Engine hiện tại có phải Microsoft SQL Server hay không."""
    return engine.url.drivername.startswith("mssql")


def is_sqlite(engine: Engine) -> bool:
    """Kiểm tra Engine hiện tại có phải SQLite hay không."""
    return engine.url.drivername.startswith("sqlite")


def _configure_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
    """Bật khóa ngoại (foreign keys) và chế độ WAL trên SQLite để đọc/ghi ổn định."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.close()


def get_engine(database_url: Optional[str] = None) -> Engine:
    """Khởi tạo SQLAlchemy Engine cho SQLite, SQL Server hoặc PostgreSQL."""
    url = get_database_url(database_url)
    if url.startswith("sqlite:///"):
        db_file = Path(url[len("sqlite:///") :])
        db_file.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(url, future=True)
        event.listen(engine, "connect", _configure_sqlite_pragmas)
        return engine

    if url.startswith("mssql"):
        return create_engine(url, future=True, pool_pre_ping=True, fast_executemany=True)

    return create_engine(url, future=True, pool_pre_ping=True)


def _split_sql_statements(sql_script: str) -> List[str]:
    """Tách file SQL thành từng câu lệnh riêng lẻ và bỏ qua các dòng chú thích."""
    cleaned_lines = [
        line for line in sql_script.splitlines() if not line.strip().startswith("--")
    ]
    joined = "\n".join(cleaned_lines)
    return [stmt.strip() for stmt in joined.split(";") if stmt.strip()]


def _ensure_sqlite_user_columns(engine: Engine) -> None:
    """Tự bổ sung các cột mới trên bảng users nếu file SQLite được tạo từ phiên bản cũ."""
    with engine.begin() as conn:
        cols = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()
        }
        if "is_online" not in cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN is_online INTEGER NOT NULL DEFAULT 0"))
        if "last_login_at" not in cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN last_login_at TEXT"))
        if "last_logout_at" not in cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN last_logout_at TEXT"))


def init_db(engine: Engine, schema_path: Optional[Path] = None) -> None:
    """Khởi tạo các bảng, chỉ mục (index) và khung nhìn (view) theo đúng loại CSDL."""
    if is_mssql(engine):
        path = schema_path or (SQL_DIR / "schema_sqlserver.sql")
        sql_script = path.read_text(encoding="utf-8")
        with engine.begin() as conn:
            conn.execute(text(sql_script))
            conn.execute(text(MSSQL_VIEW_SQL))
        logger.info("Đã khởi tạo/cập nhật lược đồ Microsoft SQL Server thành công.")
        return

    path = schema_path or (SQL_DIR / "schema.sql")
    sql_script = path.read_text(encoding="utf-8")
    statements = _split_sql_statements(sql_script)

    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))

    if is_sqlite(engine):
        _ensure_sqlite_user_columns(engine)

    logger.info("Đã khởi tạo lược đồ cơ sở dữ liệu thành công (%s).", engine.url.drivername)


def seed_cities(engine: Engine, cities: Optional[Iterable[CityConfig]] = None) -> int:
    """Nạp hoặc cập nhật danh mục các thành phố Việt Nam vào bảng cities (idempotent)."""
    target_cities = list(cities or CITIES)
    records = [
        {
            "city_id": c.city_id,
            "name": c.name,
            "name_en": c.name_en,
            "region": c.region,
            "latitude": c.latitude,
            "longitude": c.longitude,
        }
        for c in target_cities
    ]

    if is_mssql(engine):
        upsert_sql = text(
            """
            IF EXISTS (SELECT 1 FROM dbo.cities WHERE city_id = :city_id)
                UPDATE dbo.cities
                SET name = :name,
                    name_en = :name_en,
                    region = :region,
                    latitude = :latitude,
                    longitude = :longitude
                WHERE city_id = :city_id
            ELSE
                INSERT INTO dbo.cities (city_id, name, name_en, region, latitude, longitude)
                VALUES (:city_id, :name, :name_en, :region, :latitude, :longitude)
            """
        )
        with engine.begin() as conn:
            for rec in records:
                conn.execute(upsert_sql, rec)
        return len(records)

    sql = text(
        """
        INSERT INTO cities (city_id, name, name_en, region, latitude, longitude)
        VALUES (:city_id, :name, :name_en, :region, :latitude, :longitude)
        ON CONFLICT (city_id) DO UPDATE SET
            name = EXCLUDED.name,
            name_en = EXCLUDED.name_en,
            region = EXCLUDED.region,
            latitude = EXCLUDED.latitude,
            longitude = EXCLUDED.longitude
        """
    )
    with engine.begin() as conn:
        conn.execute(sql, records)
    return len(records)


def _df_to_records(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Chuyển DataFrame thành danh sách dict và đổi NaN sang None để SQL lưu thành NULL."""
    clean_df = df.astype(object).where(pd.notna(df), None)
    return clean_df.to_dict(orient="records")


def upsert_weather(engine: Engine, df: pd.DataFrame, batch_size: int = 500) -> int:
    """Nạp dữ liệu thời tiết theo giờ dạng UPSERT theo khóa (city_id, timestamp)."""
    if df.empty:
        return 0

    records = _df_to_records(df)

    if is_mssql(engine):
        delete_sql = text(
            """
            DELETE FROM dbo.weather_hourly
            WHERE city_id = :city_id
              AND [timestamp] >= :min_ts
              AND [timestamp] <= :max_ts
            """
        )
        insert_sql = text(
            """
            INSERT INTO dbo.weather_hourly (
                city_id, [timestamp], obs_date, obs_hour, is_forecast,
                temperature_2m, apparent_temperature, relative_humidity_2m,
                precipitation, rain, weather_code, weather_desc, weather_icon,
                surface_pressure, cloud_cover, wind_speed_10m, wind_direction_10m,
                ingested_at
            ) VALUES (
                :city_id, :timestamp, :obs_date, :obs_hour, :is_forecast,
                :temperature_2m, :apparent_temperature, :relative_humidity_2m,
                :precipitation, :rain, :weather_code, :weather_desc, :weather_icon,
                :surface_pressure, :cloud_cover, :wind_speed_10m, :wind_direction_10m,
                :ingested_at
            )
            """
        )
        with engine.begin() as conn:
            for city_id, grp in df.groupby("city_id"):
                conn.execute(
                    delete_sql,
                    {
                        "city_id": city_id,
                        "min_ts": str(grp["timestamp"].min()),
                        "max_ts": str(grp["timestamp"].max()),
                    },
                )
            for i in range(0, len(records), batch_size):
                conn.execute(insert_sql, records[i : i + batch_size])
        logger.info("Đã nạp/cập nhật %d dòng vào bảng dbo.weather_hourly (SQL Server).", len(records))
        return len(records)

    sql = text(
        """
        INSERT INTO weather_hourly (
            city_id, timestamp, obs_date, obs_hour, is_forecast,
            temperature_2m, apparent_temperature, relative_humidity_2m,
            precipitation, rain, weather_code, weather_desc, weather_icon,
            surface_pressure, cloud_cover, wind_speed_10m, wind_direction_10m,
            ingested_at
        ) VALUES (
            :city_id, :timestamp, :obs_date, :obs_hour, :is_forecast,
            :temperature_2m, :apparent_temperature, :relative_humidity_2m,
            :precipitation, :rain, :weather_code, :weather_desc, :weather_icon,
            :surface_pressure, :cloud_cover, :wind_speed_10m, :wind_direction_10m,
            :ingested_at
        )
        ON CONFLICT (city_id, timestamp) DO UPDATE SET
            obs_date = EXCLUDED.obs_date,
            obs_hour = EXCLUDED.obs_hour,
            is_forecast = EXCLUDED.is_forecast,
            temperature_2m = EXCLUDED.temperature_2m,
            apparent_temperature = EXCLUDED.apparent_temperature,
            relative_humidity_2m = EXCLUDED.relative_humidity_2m,
            precipitation = EXCLUDED.precipitation,
            rain = EXCLUDED.rain,
            weather_code = EXCLUDED.weather_code,
            weather_desc = EXCLUDED.weather_desc,
            weather_icon = EXCLUDED.weather_icon,
            surface_pressure = EXCLUDED.surface_pressure,
            cloud_cover = EXCLUDED.cloud_cover,
            wind_speed_10m = EXCLUDED.wind_speed_10m,
            wind_direction_10m = EXCLUDED.wind_direction_10m,
            ingested_at = EXCLUDED.ingested_at
        """
    )

    with engine.begin() as conn:
        for i in range(0, len(records), batch_size):
            conn.execute(sql, records[i : i + batch_size])

    logger.info("Đã nạp/cập nhật %d dòng vào bảng weather_hourly.", len(records))
    return len(records)


def upsert_air_quality(engine: Engine, df: pd.DataFrame, batch_size: int = 500) -> int:
    """Nạp dữ liệu chất lượng không khí theo giờ dạng UPSERT theo khóa (city_id, timestamp)."""
    if df.empty:
        return 0

    records = _df_to_records(df)

    if is_mssql(engine):
        delete_sql = text(
            """
            DELETE FROM dbo.air_quality_hourly
            WHERE city_id = :city_id
              AND [timestamp] >= :min_ts
              AND [timestamp] <= :max_ts
            """
        )
        insert_sql = text(
            """
            INSERT INTO dbo.air_quality_hourly (
                city_id, [timestamp], obs_date, obs_hour, is_forecast,
                us_aqi, european_aqi, aqi_level, aqi_category,
                pm2_5, pm10, carbon_monoxide, nitrogen_dioxide,
                sulphur_dioxide, ozone, uv_index, ingested_at
            ) VALUES (
                :city_id, :timestamp, :obs_date, :obs_hour, :is_forecast,
                :us_aqi, :european_aqi, :aqi_level, :aqi_category,
                :pm2_5, :pm10, :carbon_monoxide, :nitrogen_dioxide,
                :sulphur_dioxide, :ozone, :uv_index, :ingested_at
            )
            """
        )
        with engine.begin() as conn:
            for city_id, grp in df.groupby("city_id"):
                conn.execute(
                    delete_sql,
                    {
                        "city_id": city_id,
                        "min_ts": str(grp["timestamp"].min()),
                        "max_ts": str(grp["timestamp"].max()),
                    },
                )
            for i in range(0, len(records), batch_size):
                conn.execute(insert_sql, records[i : i + batch_size])
        logger.info("Đã nạp/cập nhật %d dòng vào bảng dbo.air_quality_hourly (SQL Server).", len(records))
        return len(records)

    sql = text(
        """
        INSERT INTO air_quality_hourly (
            city_id, timestamp, obs_date, obs_hour, is_forecast,
            us_aqi, european_aqi, aqi_level, aqi_category,
            pm2_5, pm10, carbon_monoxide, nitrogen_dioxide,
            sulphur_dioxide, ozone, uv_index, ingested_at
        ) VALUES (
            :city_id, :timestamp, :obs_date, :obs_hour, :is_forecast,
            :us_aqi, :european_aqi, :aqi_level, :aqi_category,
            :pm2_5, :pm10, :carbon_monoxide, :nitrogen_dioxide,
            :sulphur_dioxide, :ozone, :uv_index, :ingested_at
        )
        ON CONFLICT (city_id, timestamp) DO UPDATE SET
            obs_date = EXCLUDED.obs_date,
            obs_hour = EXCLUDED.obs_hour,
            is_forecast = EXCLUDED.is_forecast,
            us_aqi = EXCLUDED.us_aqi,
            european_aqi = EXCLUDED.european_aqi,
            aqi_level = EXCLUDED.aqi_level,
            aqi_category = EXCLUDED.aqi_category,
            pm2_5 = EXCLUDED.pm2_5,
            pm10 = EXCLUDED.pm10,
            carbon_monoxide = EXCLUDED.carbon_monoxide,
            nitrogen_dioxide = EXCLUDED.nitrogen_dioxide,
            sulphur_dioxide = EXCLUDED.sulphur_dioxide,
            ozone = EXCLUDED.ozone,
            uv_index = EXCLUDED.uv_index,
            ingested_at = EXCLUDED.ingested_at
        """
    )

    with engine.begin() as conn:
        for i in range(0, len(records), batch_size):
            conn.execute(sql, records[i : i + batch_size])

    logger.info("Đã nạp/cập nhật %d dòng vào bảng air_quality_hourly.", len(records))
    return len(records)


def record_pipeline_run(
    engine: Engine,
    run_id: str,
    started_at: str,
    finished_at: str,
    duration_sec: float,
    status: str,
    cities_processed: int,
    weather_rows: int,
    aqi_rows: int,
    error_message: Optional[str] = None,
) -> None:
    """Ghi lại nhật ký (audit log) của mỗi lần chạy ETL vào bảng pipeline_runs."""
    sql = text(
        """
        INSERT INTO pipeline_runs (
            run_id, started_at, finished_at, duration_sec, status,
            cities_processed, weather_rows, aqi_rows, error_message
        ) VALUES (
            :run_id, :started_at, :finished_at, :duration_sec, :status,
            :cities_processed, :weather_rows, :aqi_rows, :error_message
        )
        """
    )
    with engine.begin() as conn:
        conn.execute(
            sql,
            {
                "run_id": run_id,
                "started_at": started_at,
                "finished_at": finished_at,
                "duration_sec": round(duration_sec, 2),
                "status": status,
                "cities_processed": cities_processed,
                "weather_rows": weather_rows,
                "aqi_rows": aqi_rows,
                "error_message": error_message,
            },
        )
