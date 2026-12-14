"""Đồng bộ toàn bộ dữ liệu Thời tiết, AQI, Người dùng và Nhật ký ETL lên Microsoft SQL Server.

Cách chạy:
    python -m xu_ly_du_lieu.sync_sqlserver
    python -m xu_ly_du_lieu.sync_sqlserver --server "localhost\\SQLEXPRESS02" --database VN_Weather_AQI
    python -m xu_ly_du_lieu.sync_sqlserver --skip-etl   (chỉ đẩy dữ liệu hiện có trong SQLite lên SQL Server)
"""

from __future__ import annotations

import argparse
import logging
from typing import Any, List, Sequence

import pandas as pd
import pyodbc

from xu_ly_du_lieu.auth import ensure_default_user
from xu_ly_du_lieu.config import CITIES, SQL_DIR
from xu_ly_du_lieu.database import get_engine, init_db, seed_cities
from xu_ly_du_lieu.etl import configure_logging, run_etl

logger = logging.getLogger(__name__)

DEFAULT_SERVER = r"localhost\SQLEXPRESS02"
DEFAULT_DATABASE = "VN_Weather_AQI"

VIEW_SQL = """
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


def _pick_odbc_driver() -> str:
    """Tự động chọn ODBC Driver SQL Server mới nhất đã cài trên máy Windows."""
    installed = set(pyodbc.drivers())
    for candidate in (
        "ODBC Driver 18 for SQL Server",
        "ODBC Driver 17 for SQL Server",
        "SQL Server",
    ):
        if candidate in installed:
            return candidate
    raise RuntimeError(f"Không tìm thấy ODBC Driver cho SQL Server. Drivers hiện có: {sorted(installed)}")


def _connect_sqlserver(server: str, database: str, autocommit: bool = False) -> pyodbc.Connection:
    driver = _pick_odbc_driver()
    conn_str = (
        f"DRIVER={{{driver}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes;"
    )
    return pyodbc.connect(conn_str, autocommit=autocommit)


def _df_to_tuples(df: pd.DataFrame, columns: Sequence[str]) -> List[tuple[Any, ...]]:
    """Chuyển DataFrame thành danh sách tuple chuẩn cho pyodbc (NaN -> None)."""
    clean = df[list(columns)].astype(object).where(pd.notna(df[list(columns)]), None)
    return [tuple(row) for row in clean.itertuples(index=False, name=None)]


def ensure_database_and_schema(server: str, database: str) -> None:
    """Tạo CSDL trên SQL Server (nếu chưa có) và chạy lược đồ bảng + view T-SQL."""
    with _connect_sqlserver(server, "master", autocommit=True) as master_conn:
        cur = master_conn.cursor()
        cur.execute(
            f"IF DB_ID(N'{database}') IS NULL CREATE DATABASE [{database}];"
        )
        logger.info("Đã sẵn sàng cơ sở dữ liệu [%s] trên %s.", database, server)

    schema_sql = (SQL_DIR / "schema_sqlserver.sql").read_text(encoding="utf-8")
    with _connect_sqlserver(server, database, autocommit=False) as conn:
        cur = conn.cursor()
        cur.execute(schema_sql)
        cur.execute(VIEW_SQL)
        conn.commit()
        logger.info("Đã tạo/cập nhật toàn bộ bảng, chỉ mục và View trên [%s].", database)


def sync_sqlite_to_sqlserver(
    server: str = DEFAULT_SERVER,
    database: str = DEFAULT_DATABASE,
    refresh_etl: bool = True,
) -> dict[str, int]:
    """Đẩy toàn bộ dữ liệu từ SQLite sang SQL Server (idempotent, chạy lại không trùng lặp)."""
    if refresh_etl:
        logger.info("Đang chạy ETL kéo dữ liệu mới nhất từ Open-Meteo trước khi đẩy lên SQL Server...")
        run_etl(past_days=14, forecast_days=3)

    sqlite_engine = get_engine()
    init_db(sqlite_engine)
    seed_cities(sqlite_engine, CITIES)
    ensure_default_user(sqlite_engine)

    # Đọc toàn bộ 5 bảng từ SQLite
    with sqlite_engine.connect() as sconn:
        df_cities = pd.read_sql_query("SELECT * FROM cities", sconn)
        df_weather = pd.read_sql_query("SELECT * FROM weather_hourly", sconn)
        df_aqi = pd.read_sql_query("SELECT * FROM air_quality_hourly", sconn)
        df_runs = pd.read_sql_query("SELECT * FROM pipeline_runs", sconn)
        df_users = pd.read_sql_query("SELECT * FROM users", sconn)

    ensure_database_and_schema(server, database)

    with _connect_sqlserver(server, database, autocommit=False) as conn:
        cur = conn.cursor()
        cur.fast_executemany = True

        # Xóa dữ liệu cũ theo đúng thứ tự khóa ngoại rồi nạp sạch toàn bộ bản mới nhất
        cur.execute("DELETE FROM dbo.air_quality_hourly;")
        cur.execute("DELETE FROM dbo.weather_hourly;")
        cur.execute("DELETE FROM dbo.pipeline_runs;")
        cur.execute("DELETE FROM dbo.users;")
        cur.execute("DELETE FROM dbo.cities;")

        # 1. Nạp bảng cities
        city_cols = ["city_id", "name", "name_en", "region", "latitude", "longitude"]
        if not df_cities.empty:
            cur.executemany(
                "INSERT INTO dbo.cities (city_id, name, name_en, region, latitude, longitude) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                _df_to_tuples(df_cities, city_cols),
            )

        # 2. Nạp bảng weather_hourly
        weather_cols = [
            "city_id", "timestamp", "obs_date", "obs_hour", "is_forecast",
            "temperature_2m", "apparent_temperature", "relative_humidity_2m",
            "precipitation", "rain", "weather_code", "weather_desc", "weather_icon",
            "surface_pressure", "cloud_cover", "wind_speed_10m", "wind_direction_10m",
            "ingested_at",
        ]
        if not df_weather.empty:
            placeholders = ", ".join(["?"] * len(weather_cols))
            cur.executemany(
                f"INSERT INTO dbo.weather_hourly ("
                f"city_id, [timestamp], obs_date, obs_hour, is_forecast, "
                f"temperature_2m, apparent_temperature, relative_humidity_2m, "
                f"precipitation, rain, weather_code, weather_desc, weather_icon, "
                f"surface_pressure, cloud_cover, wind_speed_10m, wind_direction_10m, ingested_at"
                f") VALUES ({placeholders})",
                _df_to_tuples(df_weather, weather_cols),
            )

        # 3. Nạp bảng air_quality_hourly
        aqi_cols = [
            "city_id", "timestamp", "obs_date", "obs_hour", "is_forecast",
            "us_aqi", "european_aqi", "aqi_level", "aqi_category",
            "pm2_5", "pm10", "carbon_monoxide", "nitrogen_dioxide",
            "sulphur_dioxide", "ozone", "uv_index", "ingested_at",
        ]
        if not df_aqi.empty:
            placeholders = ", ".join(["?"] * len(aqi_cols))
            cur.executemany(
                f"INSERT INTO dbo.air_quality_hourly ("
                f"city_id, [timestamp], obs_date, obs_hour, is_forecast, "
                f"us_aqi, european_aqi, aqi_level, aqi_category, "
                f"pm2_5, pm10, carbon_monoxide, nitrogen_dioxide, "
                f"sulphur_dioxide, ozone, uv_index, ingested_at"
                f") VALUES ({placeholders})",
                _df_to_tuples(df_aqi, aqi_cols),
            )

        # 4. Nạp bảng pipeline_runs
        run_cols = [
            "run_id", "started_at", "finished_at", "duration_sec", "status",
            "cities_processed", "weather_rows", "aqi_rows", "error_message",
        ]
        if not df_runs.empty:
            placeholders = ", ".join(["?"] * len(run_cols))
            cur.executemany(
                f"INSERT INTO dbo.pipeline_runs ({', '.join(run_cols)}) VALUES ({placeholders})",
                _df_to_tuples(df_runs, run_cols),
            )

        # 5. Nạp bảng users
        user_cols = [
            "username", "display_name", "password_hash", "home_city_id",
            "alert_aqi_threshold", "alert_rain_enabled", "alert_uv_enabled",
            "alert_temp_enabled", "created_at",
        ]
        if not df_users.empty:
            placeholders = ", ".join(["?"] * len(user_cols))
            cur.executemany(
                f"INSERT INTO dbo.users ({', '.join(user_cols)}) VALUES ({placeholders})",
                _df_to_tuples(df_users, user_cols),
            )

        conn.commit()

        # Đếm xác nhận trực tiếp từ SQL Server
        counts: dict[str, int] = {}
        for tbl in ("cities", "weather_hourly", "air_quality_hourly", "pipeline_runs", "users"):
            cur.execute(f"SELECT COUNT(*) FROM dbo.{tbl};")
            counts[tbl] = int(cur.fetchone()[0])

    logger.info("ĐỒNG BỘ SQL SERVER THÀNH CÔNG! Số bản ghi tại [%s]: %s", database, counts)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Đồng bộ dữ liệu Thời tiết & AQI Việt Nam lên Microsoft SQL Server."
    )
    parser.add_argument(
        "--server",
        default=DEFAULT_SERVER,
        help=f"Tên SQL Server instance (mặc định: {DEFAULT_SERVER}).",
    )
    parser.add_argument(
        "--database",
        default=DEFAULT_DATABASE,
        help=f"Tên cơ sở dữ liệu đích trên SQL Server (mặc định: {DEFAULT_DATABASE}).",
    )
    parser.add_argument(
        "--skip-etl",
        action="store_true",
        help="Bỏ qua bước gọi Open-Meteo mới, chỉ đồng bộ dữ liệu đang có sẵn trong SQLite.",
    )
    args = parser.parse_args()
    configure_logging("INFO")
    counts = sync_sqlite_to_sqlserver(
        server=args.server,
        database=args.database,
        refresh_etl=not args.skip_etl,
    )
    print(f"Đồng bộ hoàn tất vào [{args.server}].[{args.database}]: {counts}")


if __name__ == "__main__":
    main()
