"""Cấu hình trung tâm cho hệ thống thu thập & phân tích Thời tiết và AQI Việt Nam."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from dotenv import load_dotenv

# Các thư mục gốc của dự án
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "du_lieu"
SQL_DIR = PROJECT_ROOT / "truy_van_sql"

load_dotenv(PROJECT_ROOT / ".env")

# Địa chỉ API Open-Meteo (miễn phí, không cần API key)
WEATHER_API_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_API_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

TIMEZONE = os.getenv("TIMEZONE", "Asia/Ho_Chi_Minh")
DEFAULT_PAST_DAYS = int(os.getenv("PAST_DAYS", "14"))
DEFAULT_FORECAST_DAYS = int(os.getenv("FORECAST_DAYS", "3"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Danh sách chỉ số thời tiết theo giờ cần lấy từ Open-Meteo
WEATHER_HOURLY_VARS: List[str] = [
    "temperature_2m",         # Nhiệt độ (°C) ở độ cao 2m
    "relative_humidity_2m",   # Độ ẩm tương đối (%)
    "apparent_temperature",   # Nhiệt độ cảm nhận (°C)
    "precipitation",          # Tổng lượng giáng thủy (mm)
    "rain",                   # Lượng mưa (mm)
    "weather_code",           # Mã trạng thái thời tiết chuẩn WMO
    "surface_pressure",       # Áp suất khí quyển bề mặt (hPa)
    "cloud_cover",            # Độ che phủ mây (%)
    "wind_speed_10m",         # Tốc độ gió ở độ cao 10m (km/h)
    "wind_direction_10m",     # Hướng gió (độ)
]

# Danh sách chỉ số chất lượng không khí theo giờ cần lấy từ Open-Meteo
AQI_HOURLY_VARS: List[str] = [
    "pm10",                   # Bụi PM10 (µg/m³)
    "pm2_5",                  # Bụi mịn PM2.5 (µg/m³)
    "carbon_monoxide",        # Khí CO (µg/m³)
    "nitrogen_dioxide",       # Khí NO2 (µg/m³)
    "sulphur_dioxide",        # Khí SO2 (µg/m³)
    "ozone",                  # Khí O3 (µg/m³)
    "us_aqi",                 # Chỉ số AQI theo chuẩn Hoa Kỳ (US EPA)
    "european_aqi",           # Chỉ số AQI theo chuẩn châu Âu
    "uv_index",               # Chỉ số tia cực tím (UV)
]


@dataclass(frozen=True)
class CityConfig:
    """Thông tin cấu hình của một thành phố được theo dõi tại Việt Nam."""

    city_id: str
    name: str
    name_en: str
    region: str
    latitude: float
    longitude: float


# 6 thành phố lớn đại diện 3 miền Bắc - Trung - Nam
# (Gồm 3 thành phố trọng điểm Hà Nội, Đà Nẵng, TP.HCM và 3 đô thị vùng lớn)
CITIES: List[CityConfig] = [
    CityConfig(
        city_id="hanoi",
        name="Hà Nội",
        name_en="Hanoi",
        region="Miền Bắc",
        latitude=21.0285,
        longitude=105.8542,
    ),
    CityConfig(
        city_id="haiphong",
        name="Hải Phòng",
        name_en="Hai Phong",
        region="Miền Bắc",
        latitude=20.8449,
        longitude=106.6881,
    ),
    CityConfig(
        city_id="hue",
        name="Huế",
        name_en="Hue",
        region="Miền Trung",
        latitude=16.4637,
        longitude=107.5909,
    ),
    CityConfig(
        city_id="danang",
        name="Đà Nẵng",
        name_en="Da Nang",
        region="Miền Trung",
        latitude=16.0544,
        longitude=108.2022,
    ),
    CityConfig(
        city_id="hcm",
        name="TP. Hồ Chí Minh",
        name_en="Ho Chi Minh City",
        region="Miền Nam",
        latitude=10.8231,
        longitude=106.6297,
    ),
    CityConfig(
        city_id="cantho",
        name="Cần Thơ",
        name_en="Can Tho",
        region="Miền Nam",
        latitude=10.0452,
        longitude=105.7469,
    ),
]

CITY_MAP: Dict[str, CityConfig] = {city.city_id: city for city in CITIES}


def get_database_url(override: Optional[str] = None) -> str:
    """Trả về chuỗi kết nối cơ sở dữ liệu chuẩn cho SQLAlchemy.

    Với SQLite dùng đường dẫn tương đối, hàm sẽ tự neo theo PROJECT_ROOT để
    CLI, Jupyter Notebook, Streamlit và Airflow luôn trỏ vào cùng 1 file .db.
    """
    raw_url = override or os.getenv("DATABASE_URL", "sqlite:///du_lieu/vn_weather_aqi.db")
    if raw_url.startswith("sqlite:///") and not raw_url.startswith("sqlite:////"):
        rel_path = raw_url[len("sqlite:///") :]
        path_obj = Path(rel_path)
        if not path_obj.is_absolute():
            abs_path = (PROJECT_ROOT / path_obj).resolve()
            return f"sqlite:///{abs_path.as_posix()}"
    return raw_url


# Bảng giải mã trạng thái thời tiết WMO -> (Mô tả tiếng Việt, biểu tượng)
WMO_WEATHER_CODES: Dict[int, Tuple[str, str]] = {
    0: ("Trời quang đãng", "☀️"),
    1: ("Chủ yếu quang mây", "🌤️"),
    2: ("Có mây rải rác", "⛅"),
    3: ("Nhiều mây", "☁️"),
    45: ("Sương mù", "🌫️"),
    48: ("Sương mù đóng băng", "🌫️"),
    51: ("Mưa phùn nhẹ", "🌦️"),
    53: ("Mưa phùn vừa", "🌦️"),
    55: ("Mưa phùn dày", "🌧️"),
    56: ("Mưa phùn lạnh nhẹ", "🌧️"),
    57: ("Mưa phùn lạnh dày", "🌧️"),
    61: ("Mưa nhỏ", "🌦️"),
    63: ("Mưa vừa", "🌧️"),
    65: ("Mưa to", "⛈️"),
    66: ("Mưa lạnh nhẹ", "🌧️"),
    67: ("Mưa lạnh nặng", "🌧️"),
    71: ("Tuyết rơi nhẹ", "🌨️"),
    73: ("Tuyết rơi vừa", "🌨️"),
    75: ("Tuyết rơi dày", "❄️"),
    77: ("Mưa tuyết hạt", "🌨️"),
    80: ("Mưa rào nhẹ", "🌦️"),
    81: ("Mưa rào vừa", "🌧️"),
    82: ("Mưa rào rất to", "⛈️"),
    85: ("Mưa tuyết nhẹ", "🌨️"),
    86: ("Mưa tuyết dày", "❄️"),
    95: ("Giông bão", "⛈️"),
    96: ("Giông kèm mưa đá nhẹ", "⛈️"),
    99: ("Giông kèm mưa đá lớn", "⛈️"),
}


# Bản dịch tiếng Anh cho mã thời tiết WMO (dùng khi bật chế độ Tiếng Anh)
WMO_WEATHER_CODES_EN: Dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def describe_weather_code(code: Optional[float], lang: str = "vi") -> Tuple[str, str]:
    """Chuyển đổi mã thời tiết WMO sang (mô tả theo ngôn ngữ, biểu tượng)."""
    if code is None:
        return ("Unknown" if lang == "en" else "Không rõ", "🌡️")
    try:
        int_code = int(round(float(code)))
    except (TypeError, ValueError):
        return ("Unknown" if lang == "en" else "Không rõ", "🌡️")
    vi_desc, icon = WMO_WEATHER_CODES.get(int_code, (f"Mã thời tiết {int_code}", "🌡️"))
    if lang == "en":
        en_desc = WMO_WEATHER_CODES_EN.get(int_code, f"Weather code {int_code}")
        return (en_desc, icon)
    return (vi_desc, icon)


# Thang phân loại US EPA AQI: (ngưỡng trên, cấp độ 1..6, nhãn tiếng Việt, mã màu, khuyến nghị)
US_AQI_LEVELS: List[Tuple[float, int, str, str, str]] = [
    (
        50,
        1,
        "Tốt",
        "#16A34A",
        "Không khí trong lành, an toàn cho mọi hoạt động ngoài trời.",
    ),
    (
        100,
        2,
        "Trung bình",
        "#EAB308",
        "Chất lượng không khí chấp nhận được; nhóm quá nhạy cảm nên lưu ý.",
    ),
    (
        150,
        3,
        "Kém (nhóm nhạy cảm)",
        "#F97316",
        "Trẻ em, người lớn tuổi và người bệnh hô hấp nên hạn chế vận động ngoài trời.",
    ),
    (
        200,
        4,
        "Xấu",
        "#EF4444",
        "Ảnh hưởng sức khỏe chung; nên đeo khẩu trang lọc bụi mịn PM2.5 khi ra ngoài.",
    ),
    (
        300,
        5,
        "Rất xấu",
        "#9333EA",
        "Cảnh báo sức khỏe nghiêm trọng; hạn chế tối đa ra ngoài trời.",
    ),
    (
        float("inf"),
        6,
        "Nguy hại",
        "#7F1D1D",
        "Tình trạng khẩn cấp về ô nhiễm không khí; ở trong nhà và dùng máy lọc không khí.",
    ),
]

US_AQI_LEVELS_EN: Dict[int, Tuple[str, str]] = {
    1: ("Good", "Clean air — safe for all outdoor activities."),
    2: ("Moderate", "Acceptable air quality; unusually sensitive people should take care."),
    3: ("Unhealthy for Sensitive", "Children, seniors, and respiratory patients should limit outdoor exertion."),
    4: ("Unhealthy", "General health impact; wear a PM2.5 filtering mask (N95/KF94) outdoors."),
    5: ("Very Unhealthy", "Health alert; avoid outdoor exposure as much as possible."),
    6: ("Hazardous", "Emergency air pollution; stay indoors with an air purifier."),
}


def classify_us_aqi(aqi: Optional[float], lang: str = "vi") -> Tuple[int, str, str, str]:
    """Phân loại giá trị số US AQI thành (cấp độ, nhãn, mã màu, khuyến nghị)."""
    if aqi is None:
        return (
            0,
            "No data" if lang == "en" else "Không có dữ liệu",
            "#94A3B8",
            "No AQI data available." if lang == "en" else "Chưa có dữ liệu AQI.",
        )
    try:
        val = float(aqi)
    except (TypeError, ValueError):
        return (
            0,
            "No data" if lang == "en" else "Không có dữ liệu",
            "#94A3B8",
            "No AQI data available." if lang == "en" else "Chưa có dữ liệu AQI.",
        )
    if val != val:  # Kiểm tra giá trị NaN
        return (
            0,
            "No data" if lang == "en" else "Không có dữ liệu",
            "#94A3B8",
            "No AQI data available." if lang == "en" else "Chưa có dữ liệu AQI.",
        )

    for upper, rank, label_vi, color, advice_vi in US_AQI_LEVELS:
        if val <= upper:
            if lang == "en":
                label_en, advice_en = US_AQI_LEVELS_EN[rank]
                return (rank, label_en, color, advice_en)
            return (rank, label_vi, color, advice_vi)
    rank, label_vi, color, advice_vi = US_AQI_LEVELS[-1][1:]
    if lang == "en":
        label_en, advice_en = US_AQI_LEVELS_EN[rank]
        return (rank, label_en, color, advice_en)
    return (rank, label_vi, color, advice_vi)
