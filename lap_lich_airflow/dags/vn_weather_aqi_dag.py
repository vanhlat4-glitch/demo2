"""DAG Apache Airflow tự động chạy quy trình ETL Thời tiết & AQI Việt Nam theo lịch.

Lịch chạy: Mỗi giờ một lần (`0 * * * *`), cập nhật dữ liệu an toàn bằng UPSERT (không trùng lặp).
Thứ tự các bước (tasks):
    1. init_database       -> Đảm bảo các bảng, chỉ mục (index), view và danh sách thành phố đã tồn tại.
    2. run_open_meteo_etl  -> Tải, làm sạch và nạp dữ liệu 3 ngày gần nhất + dự báo 3 ngày tới.
    3. data_quality_check  -> Kiểm tra chất lượng dữ liệu sau khi nạp (không rỗng, giá trị hợp lệ).
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict

from airflow import DAG
from airflow.operators.python import PythonOperator
from sqlalchemy import text

# Thêm thư mục gốc dự án vào sys.path để Airflow import được gói `src`
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from xu_ly_du_lieu.analytics import get_city_pollution_ranking
from xu_ly_du_lieu.config import CITIES
from xu_ly_du_lieu.database import get_engine, init_db, seed_cities
from xu_ly_du_lieu.etl import run_etl

logger = logging.getLogger(__name__)

# Cấu hình mặc định cho tất cả các task trong DAG
DEFAULT_ARGS = {
    "owner": "nhom-du-lieu",
    "depends_on_past": False,
    "retries": 2,                              # Tự động thử lại tối đa 2 lần nếu lỗi
    "retry_delay": timedelta(minutes=5),       # Chờ 5 phút giữa mỗi lần thử lại
    "execution_timeout": timedelta(minutes=10),
}


def task_init_database() -> None:
    """Bước 1: Khởi tạo cấu trúc bảng và danh mục các thành phố Việt Nam."""
    engine = get_engine()
    init_db(engine)
    count = seed_cities(engine, CITIES)
    logger.info("Cơ sở dữ liệu đã sẵn sàng với %d thành phố.", count)


def task_run_etl(**context: Any) -> Dict[str, Any]:
    """Bước 2: Chạy ETL cập nhật dữ liệu (3 ngày lịch sử + 3 ngày dự báo) dạng UPSERT."""
    summary = run_etl(past_days=3, forecast_days=3)
    logger.info("Kết quả chạy ETL trong Airflow: %s", summary)
    return summary


def task_data_quality_check(**context: Any) -> None:
    """Bước 3: Kiểm tra tính toàn vẹn và hợp lệ của dữ liệu sau khi nạp vào CSDL."""
    engine = get_engine()
    with engine.connect() as conn:
        weather_count = conn.execute(text("SELECT COUNT(*) FROM weather_hourly")).scalar_one()
        aqi_count = conn.execute(text("SELECT COUNT(*) FROM air_quality_hourly")).scalar_one()
        invalid_humidity = conn.execute(
            text(
                """
                SELECT COUNT(*)
                FROM weather_hourly
                WHERE relative_humidity_2m < 0 OR relative_humidity_2m > 100
                """
            )
        ).scalar_one()
        negative_pm25 = conn.execute(
            text("SELECT COUNT(*) FROM air_quality_hourly WHERE pm2_5 < 0")
        ).scalar_one()

    if weather_count == 0 or aqi_count == 0:
        raise ValueError(
            f"Lỗi chất lượng dữ liệu: bảng đang rỗng (thời tiết={weather_count}, AQI={aqi_count})"
        )
    if invalid_humidity > 0:
        raise ValueError(f"Lỗi chất lượng dữ liệu: có {invalid_humidity} dòng độ ẩm ngoài khoảng 0-100%")
    if negative_pm25 > 0:
        raise ValueError(f"Lỗi chất lượng dữ liệu: có {negative_pm25} dòng PM2.5 bị âm")

    ranking = get_city_pollution_ranking(engine, days=3)
    if not ranking.empty:
        top_city = ranking.iloc[0]
        logger.info(
            "KIỂM TRA DỮ LIỆU ĐẠT | thời tiết=%d dòng, AQI=%d dòng | Ô nhiễm nhất 3 ngày qua: %s (US AQI TB=%.1f)",
            weather_count,
            aqi_count,
            top_city["city_name"],
            top_city["avg_us_aqi"],
        )


with DAG(
    dag_id="vn_weather_aqi_hourly",
    description="Pipeline ETL tự động hàng giờ lấy dữ liệu Thời tiết & AQI Việt Nam từ Open-Meteo",
    default_args=DEFAULT_ARGS,
    start_date=datetime(2026, 1, 1),
    schedule="0 * * * *",      # Chạy vào phút 0 mỗi giờ
    catchup=False,             # Không chạy bù các lịch cũ trong quá khứ
    max_active_runs=1,         # Chỉ cho phép 1 lượt chạy tại một thời điểm
    tags=["viet-nam", "thoi-tiet", "aqi", "open-meteo", "etl"],
) as dag:
    t_init = PythonOperator(
        task_id="init_database",
        python_callable=task_init_database,
    )

    t_etl = PythonOperator(
        task_id="run_open_meteo_etl",
        python_callable=task_run_etl,
    )

    t_dq = PythonOperator(
        task_id="data_quality_check",
        python_callable=task_data_quality_check,
    )

    # Định nghĩa thứ tự thực thi: Khởi tạo DB -> Chạy ETL -> Kiểm tra chất lượng dữ liệu
    t_init >> t_etl >> t_dq
