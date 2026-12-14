"""Điều phối chính cho quy trình ETL (Extract -> Transform -> Load) qua dòng lệnh CLI.

Cách chạy:
    python -m xu_ly_du_lieu.etl
    python -m xu_ly_du_lieu.etl --past-days 14 --forecast-days 3
    python -m xu_ly_du_lieu.etl --cities hanoi danang hcm
"""

from __future__ import annotations

import argparse
import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from xu_ly_du_lieu.config import (
    CITIES,
    CITY_MAP,
    CityConfig,
    DEFAULT_FORECAST_DAYS,
    DEFAULT_PAST_DAYS,
    LOG_LEVEL,
)
from xu_ly_du_lieu.database import (
    get_engine,
    init_db,
    record_pipeline_run,
    seed_cities,
    upsert_air_quality,
    upsert_weather,
)
from xu_ly_du_lieu.extract import extract_all_cities
from xu_ly_du_lieu.transform import get_vn_now, transform_all

logger = logging.getLogger(__name__)


def configure_logging(level: str = LOG_LEVEL) -> None:
    """Cấu hình định dạng nhật ký (log) thống nhất cho CLI và Airflow."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def run_etl(
    past_days: int = DEFAULT_PAST_DAYS,
    forecast_days: int = DEFAULT_FORECAST_DAYS,
    city_ids: Optional[List[str]] = None,
    database_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Chạy toàn bộ quy trình Extract -> Transform -> Load và ghi lại nhật ký chạy."""
    run_id = str(uuid.uuid4())[:8]
    started_at = get_vn_now().strftime("%Y-%m-%d %H:%M:%S")
    t0 = time.perf_counter()

    if city_ids:
        unknown = [cid for cid in city_ids if cid not in CITY_MAP]
        if unknown:
            raise ValueError(
                f"Mã thành phố không hợp lệ: {unknown}. Các mã hợp lệ: {list(CITY_MAP.keys())}"
            )
        target_cities: List[CityConfig] = [CITY_MAP[cid] for cid in city_ids]
    else:
        target_cities = list(CITIES)

    engine = get_engine(database_url)
    init_db(engine)
    seed_cities(engine, target_cities)

    weather_rows = 0
    aqi_rows = 0

    try:
        logger.info(
            "[Lượt %s] Bắt đầu chạy ETL cho %d thành phố (lịch sử=%d ngày, dự báo=%d ngày)",
            run_id,
            len(target_cities),
            past_days,
            forecast_days,
        )
        raw_data = extract_all_cities(
            cities=target_cities,
            past_days=past_days,
            forecast_days=forecast_days,
        )
        weather_df, aqi_df = transform_all(raw_data)

        weather_rows = upsert_weather(engine, weather_df)
        aqi_rows = upsert_air_quality(engine, aqi_df)

        duration = time.perf_counter() - t0
        finished_at = get_vn_now().strftime("%Y-%m-%d %H:%M:%S")
        record_pipeline_run(
            engine=engine,
            run_id=run_id,
            started_at=started_at,
            finished_at=finished_at,
            duration_sec=duration,
            status="SUCCESS",
            cities_processed=len(target_cities),
            weather_rows=weather_rows,
            aqi_rows=aqi_rows,
        )
        logger.info(
            "[Lượt %s] Hoàn tất ETL THÀNH CÔNG trong %.2f giây (thời tiết=%d dòng, AQI=%d dòng)",
            run_id,
            duration,
            weather_rows,
            aqi_rows,
        )
        return {
            "run_id": run_id,
            "status": "SUCCESS",
            "duration_sec": round(duration, 2),
            "cities_processed": len(target_cities),
            "weather_rows": weather_rows,
            "aqi_rows": aqi_rows,
        }
    except Exception as exc:
        duration = time.perf_counter() - t0
        finished_at = get_vn_now().strftime("%Y-%m-%d %H:%M:%S")
        logger.exception("[Lượt %s] LỖI ETL: %s", run_id, exc)
        record_pipeline_run(
            engine=engine,
            run_id=run_id,
            started_at=started_at,
            finished_at=finished_at,
            duration_sec=duration,
            status="FAILED",
            cities_processed=len(target_cities),
            weather_rows=weather_rows,
            aqi_rows=aqi_rows,
            error_message=str(exc)[:500],
        )
        raise


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Chạy quy trình ETL thu thập Thời tiết & AQI Việt Nam từ Open-Meteo."
    )
    parser.add_argument(
        "--past-days",
        type=int,
        default=DEFAULT_PAST_DAYS,
        help=f"Số ngày dữ liệu lịch sử cần lấy (mặc định: {DEFAULT_PAST_DAYS}).",
    )
    parser.add_argument(
        "--forecast-days",
        type=int,
        default=DEFAULT_FORECAST_DAYS,
        help=f"Số ngày dự báo tương lai cần lấy (mặc định: {DEFAULT_FORECAST_DAYS}).",
    )
    parser.add_argument(
        "--cities",
        nargs="+",
        choices=list(CITY_MAP.keys()),
        default=None,
        help="Tùy chọn chỉ chạy cho một số thành phố nhất định (VD: hanoi danang hcm).",
    )
    parser.add_argument(
        "--db-url",
        type=str,
        default=None,
        help="Ghi đè chuỗi kết nối DATABASE_URL (VD: sqlite:///data/vn_weather_aqi.db).",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default=LOG_LEVEL,
        help="Mức chi tiết log (DEBUG, INFO, WARNING, ERROR).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    configure_logging(args.log_level)
    summary = run_etl(
        past_days=args.past_days,
        forecast_days=args.forecast_days,
        city_ids=args.cities,
        database_url=args.db_url,
    )
    print(f"Hoàn tất ETL: {summary}")


if __name__ == "__main__":
    main()
