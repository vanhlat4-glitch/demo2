"""Bước Transform (Biến đổi): Làm sạch, kiểm tra biên vật lý và làm giàu dữ liệu bằng Pandas."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from xu_ly_du_lieu.config import (
    AQI_HOURLY_VARS,
    WEATHER_HOURLY_VARS,
    classify_us_aqi,
    describe_weather_code,
)

logger = logging.getLogger(__name__)

# Múi giờ chuẩn Việt Nam (UTC+7)
VN_TZ = timezone(timedelta(hours=7))


def get_vn_now() -> datetime:
    """Trả về thời gian hiện tại theo giờ Việt Nam (UTC+7)."""
    return datetime.now(VN_TZ).replace(tzinfo=None)


def _normalize_hourly_frame(
    city_id: str,
    raw_json: Dict[str, Any],
    metric_cols: List[str],
    reference_now: Optional[datetime] = None,
) -> pd.DataFrame:
    """Chuyển dữ liệu JSON theo giờ từ Open-Meteo sang DataFrame đã chuẩn hóa thời gian."""
    hourly = raw_json.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return pd.DataFrame()

    data: Dict[str, Any] = {"timestamp_dt": pd.to_datetime(times, errors="coerce")}
    for col in metric_cols:
        values = hourly.get(col)
        if values is None:
            data[col] = [None] * len(times)
        else:
            data[col] = values

    df = pd.DataFrame(data)
    df = df.dropna(subset=["timestamp_dt"]).copy()

    # Ép kiểu số an toàn cho tất cả các cột chỉ số
    for col in metric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    now_vn = reference_now or get_vn_now()
    current_hour_cutoff = now_vn.replace(minute=0, second=0, microsecond=0)

    df["city_id"] = city_id
    df["timestamp"] = df["timestamp_dt"].dt.strftime("%Y-%m-%d %H:%M:%S")
    df["obs_date"] = df["timestamp_dt"].dt.strftime("%Y-%m-%d")
    df["obs_hour"] = df["timestamp_dt"].dt.hour.astype(int)
    # Gắn cờ phân biệt: 0 = dữ liệu đã quan trắc, 1 = dữ liệu dự báo tương lai
    df["is_forecast"] = (df["timestamp_dt"] > current_hour_cutoff).astype(int)
    df["ingested_at"] = now_vn.strftime("%Y-%m-%d %H:%M:%S")

    # Loại bỏ dòng trùng lặp theo khóa chính (city_id, timestamp)
    df = df.drop_duplicates(subset=["city_id", "timestamp"], keep="last")
    df = df.drop(columns=["timestamp_dt"])
    return df


def transform_weather(
    city_id: str,
    raw_json: Dict[str, Any],
    reference_now: Optional[datetime] = None,
) -> pd.DataFrame:
    """Làm sạch và bổ sung mô tả tiếng Việt cho dữ liệu thời tiết theo giờ của 1 thành phố."""
    df = _normalize_hourly_frame(
        city_id=city_id,
        raw_json=raw_json,
        metric_cols=WEATHER_HOURLY_VARS,
        reference_now=reference_now,
    )
    if df.empty:
        return df

    # Xóa các dòng bị thiếu toàn bộ chỉ số thời tiết
    df = df.dropna(subset=WEATHER_HOURLY_VARS, how="all").copy()

    # Ràng buộc giới hạn vật lý hợp lệ
    df["relative_humidity_2m"] = df["relative_humidity_2m"].clip(lower=0, upper=100)
    df["cloud_cover"] = df["cloud_cover"].clip(lower=0, upper=100)
    df["precipitation"] = df["precipitation"].clip(lower=0)
    df["rain"] = df["rain"].clip(lower=0)
    df["wind_speed_10m"] = df["wind_speed_10m"].clip(lower=0)

    # Làm tròn 2 chữ số thập phân cho gọn và dễ đọc
    round_cols = [
        "temperature_2m",
        "relative_humidity_2m",
        "apparent_temperature",
        "precipitation",
        "rain",
        "surface_pressure",
        "cloud_cover",
        "wind_speed_10m",
        "wind_direction_10m",
    ]
    for col in round_cols:
        df[col] = df[col].round(2)

    # Giải mã WMO weather_code thành mô tả tiếng Việt và biểu tượng
    weather_meta = df["weather_code"].apply(
        lambda c: describe_weather_code(None if pd.isna(c) else c)
    )
    df["weather_desc"] = weather_meta.apply(lambda t: t[0])
    df["weather_icon"] = weather_meta.apply(lambda t: t[1])

    ordered_cols = [
        "city_id",
        "timestamp",
        "obs_date",
        "obs_hour",
        "is_forecast",
        "temperature_2m",
        "apparent_temperature",
        "relative_humidity_2m",
        "precipitation",
        "rain",
        "weather_code",
        "weather_desc",
        "weather_icon",
        "surface_pressure",
        "cloud_cover",
        "wind_speed_10m",
        "wind_direction_10m",
        "ingested_at",
    ]
    return df[ordered_cols].reset_index(drop=True)


def transform_air_quality(
    city_id: str,
    raw_json: Dict[str, Any],
    reference_now: Optional[datetime] = None,
) -> pd.DataFrame:
    """Làm sạch và gắn nhãn mức độ ô nhiễm US AQI cho dữ liệu chất lượng không khí."""
    df = _normalize_hourly_frame(
        city_id=city_id,
        raw_json=raw_json,
        metric_cols=AQI_HOURLY_VARS,
        reference_now=reference_now,
    )
    if df.empty:
        return df

    # Xóa các dòng thiếu toàn bộ dữ liệu AQI/bụi mịn
    df = df.dropna(subset=AQI_HOURLY_VARS, how="all").copy()

    # Nồng độ chất ô nhiễm và chỉ số AQI không được âm
    for col in AQI_HOURLY_VARS:
        df[col] = df[col].clip(lower=0).round(2)

    # Phân loại US AQI thành cấp độ (1..6) và nhãn tiếng Việt
    aqi_meta = df["us_aqi"].apply(lambda v: classify_us_aqi(None if pd.isna(v) else v))
    df["aqi_level"] = aqi_meta.apply(lambda t: t[0]).astype(int)
    df["aqi_category"] = aqi_meta.apply(lambda t: t[1])

    ordered_cols = [
        "city_id",
        "timestamp",
        "obs_date",
        "obs_hour",
        "is_forecast",
        "us_aqi",
        "european_aqi",
        "aqi_level",
        "aqi_category",
        "pm2_5",
        "pm10",
        "carbon_monoxide",
        "nitrogen_dioxide",
        "sulphur_dioxide",
        "ozone",
        "uv_index",
        "ingested_at",
    ]
    return df[ordered_cols].reset_index(drop=True)


def transform_all(
    raw_data: Dict[str, Dict[str, Any]],
    reference_now: Optional[datetime] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Biến đổi toàn bộ dữ liệu thô của các thành phố thành 2 bảng DataFrame sạch."""
    now_vn = reference_now or get_vn_now()
    weather_frames: List[pd.DataFrame] = []
    aqi_frames: List[pd.DataFrame] = []

    for city_id, payloads in raw_data.items():
        w_df = transform_weather(city_id, payloads["weather"], reference_now=now_vn)
        a_df = transform_air_quality(city_id, payloads["air_quality"], reference_now=now_vn)
        if not w_df.empty:
            weather_frames.append(w_df)
        if not a_df.empty:
            aqi_frames.append(a_df)

    weather_all = (
        pd.concat(weather_frames, ignore_index=True) if weather_frames else pd.DataFrame()
    )
    aqi_all = pd.concat(aqi_frames, ignore_index=True) if aqi_frames else pd.DataFrame()

    logger.info(
        "Đã làm sạch %d dòng thời tiết và %d dòng chất lượng không khí (AQI).",
        len(weather_all),
        len(aqi_all),
    )
    return weather_all, aqi_all
