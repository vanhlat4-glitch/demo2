"""Bước Extract (Trích xuất): Gọi API Open-Meteo để lấy dữ liệu Thời tiết và AQI theo giờ."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from xu_ly_du_lieu.config import (
    AIR_QUALITY_API_URL,
    AQI_HOURLY_VARS,
    CITIES,
    CityConfig,
    DEFAULT_FORECAST_DAYS,
    DEFAULT_PAST_DAYS,
    TIMEZONE,
    WEATHER_API_URL,
    WEATHER_HOURLY_VARS,
)

logger = logging.getLogger(__name__)


def build_http_session(retries: int = 3, backoff_factor: float = 0.8) -> requests.Session:
    """Tạo phiên HTTP có cơ chế tự động thử lại (retry) khi gặp lỗi mạng hoặc quá tải API."""
    session = requests.Session()
    retry_strategy = Retry(
        total=retries,
        backoff_factor=backoff_factor,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": "vn-weather-aqi-pipeline/1.0"})
    return session


def fetch_weather(
    city: CityConfig,
    past_days: int = DEFAULT_PAST_DAYS,
    forecast_days: int = DEFAULT_FORECAST_DAYS,
    session: Optional[requests.Session] = None,
    timeout: int = 20,
) -> Dict[str, Any]:
    """Lấy dữ liệu thời tiết theo giờ của 1 thành phố từ Open-Meteo Forecast API."""
    client = session or build_http_session()
    params = {
        "latitude": city.latitude,
        "longitude": city.longitude,
        "hourly": ",".join(WEATHER_HOURLY_VARS),
        "timezone": TIMEZONE,
        "past_days": past_days,
        "forecast_days": forecast_days,
    }
    logger.info("Đang tải dữ liệu thời tiết cho %s (%s)...", city.name, city.city_id)
    response = client.get(WEATHER_API_URL, params=params, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    if "hourly" not in payload or "time" not in payload["hourly"]:
        raise ValueError(f"Dữ liệu thời tiết của {city.city_id} không hợp lệ: thiếu 'hourly.time'")
    return payload


def fetch_air_quality(
    city: CityConfig,
    past_days: int = DEFAULT_PAST_DAYS,
    forecast_days: int = DEFAULT_FORECAST_DAYS,
    session: Optional[requests.Session] = None,
    timeout: int = 20,
) -> Dict[str, Any]:
    """Lấy dữ liệu chất lượng không khí (AQI, PM2.5, PM10, khí thải) của 1 thành phố."""
    client = session or build_http_session()
    params = {
        "latitude": city.latitude,
        "longitude": city.longitude,
        "hourly": ",".join(AQI_HOURLY_VARS),
        "timezone": TIMEZONE,
        "past_days": past_days,
        "forecast_days": forecast_days,
    }
    logger.info("Đang tải dữ liệu chất lượng không khí (AQI) cho %s (%s)...", city.name, city.city_id)
    response = client.get(AIR_QUALITY_API_URL, params=params, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    if "hourly" not in payload or "time" not in payload["hourly"]:
        raise ValueError(f"Dữ liệu AQI của {city.city_id} không hợp lệ: thiếu 'hourly.time'")
    return payload


def extract_all_cities(
    cities: Optional[List[CityConfig]] = None,
    past_days: int = DEFAULT_PAST_DAYS,
    forecast_days: int = DEFAULT_FORECAST_DAYS,
) -> Dict[str, Dict[str, Any]]:
    """Tải đồng thời dữ liệu thời tiết và AQI cho toàn bộ danh sách thành phố Việt Nam."""
    target_cities = cities or CITIES
    results: Dict[str, Dict[str, Any]] = {}

    with build_http_session() as session:
        for city in target_cities:
            weather_raw = fetch_weather(
                city=city,
                past_days=past_days,
                forecast_days=forecast_days,
                session=session,
            )
            aqi_raw = fetch_air_quality(
                city=city,
                past_days=past_days,
                forecast_days=forecast_days,
                session=session,
            )
            results[city.city_id] = {
                "weather": weather_raw,
                "air_quality": aqi_raw,
            }

    logger.info("Hoàn tất trích xuất dữ liệu cho %d thành phố.", len(results))
    return results
