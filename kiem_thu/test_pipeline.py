"""Bộ kiểm thử tự động (pytest) cho quy trình ETL và các truy vấn phân tích SQL."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from xu_ly_du_lieu.alerts import build_reminders_from_frame, format_reminders_text
from xu_ly_du_lieu.analytics import (
    get_aqi_category_distribution,
    get_city_pollution_ranking,
    get_daily_summary,
    get_database_stats,
    get_hourly_aqi_pattern,
    get_latest_snapshot,
    get_worst_hours_overall,
)
from xu_ly_du_lieu.auth import (
    authenticate_user,
    ensure_default_user,
    register_user,
    update_user_preferences,
)
from xu_ly_du_lieu.indoor_model import (
    compute_lifestyle_insights,
    pm25_to_cigarettes_per_day,
    pm25_to_us_aqi,
    simulate_indoor_environment,
)
from xu_ly_du_lieu.config import CITY_MAP, classify_us_aqi, describe_weather_code
from xu_ly_du_lieu.database import (
    get_engine,
    init_db,
    seed_cities,
    upsert_air_quality,
    upsert_weather,
)
from xu_ly_du_lieu.transform import transform_air_quality, transform_weather


def _sample_weather_payload() -> dict:
    """Tạo dữ liệu JSON thời tiết giả lập (gồm cả bản ghi trùng lặp và vượt biên)."""
    return {
        "hourly": {
            "time": [
                "2026-12-10T07:00",
                "2026-12-10T08:00",
                "2026-12-10T08:00",  # Mốc thời gian trùng lặp để kiểm tra khử trùng
                "2026-12-12T08:00",  # Mốc tương lai (dữ liệu dự báo)
            ],
            "temperature_2m": [20.5, 22.1, 22.3, 24.0],
            "relative_humidity_2m": [105.0, 80.0, 82.0, -5.0],  # Kiểm tra giới hạn 0-100%
            "apparent_temperature": [21.0, 23.0, 23.2, 25.0],
            "precipitation": [0.0, -1.0, 0.2, 0.0],
            "rain": [0.0, 0.0, 0.2, 0.0],
            "weather_code": [0, 61, 61, 2],
            "surface_pressure": [1012.0, 1011.5, 1011.4, 1010.0],
            "cloud_cover": [10.0, 90.0, 95.0, 40.0],
            "wind_speed_10m": [8.5, 10.2, 10.0, 12.0],
            "wind_direction_10m": [120.0, 135.0, 140.0, 180.0],
        }
    }


def _sample_aqi_payload(base_aqi: float = 125.0) -> dict:
    """Tạo dữ liệu JSON chất lượng không khí giả lập (gồm cả PM2.5 âm để kiểm tra lọc lỗi)."""
    return {
        "hourly": {
            "time": [
                "2026-12-10T07:00",
                "2026-12-10T08:00",
                "2026-12-12T08:00",
            ],
            "pm10": [80.0, 95.0, 60.0],
            "pm2_5": [-3.0, 52.5, 30.0],  # Giá trị âm phải được chuẩn hóa về 0
            "carbon_monoxide": [450.0, 500.0, 400.0],
            "nitrogen_dioxide": [25.0, 32.0, 18.0],
            "sulphur_dioxide": [10.0, 12.0, 8.0],
            "ozone": [40.0, 45.0, 50.0],
            "us_aqi": [base_aqi - 20.0, base_aqi, 70.0],
            "european_aqi": [60.0, 75.0, 40.0],
            "uv_index": [1.5, 3.2, 4.0],
        }
    }


def test_classify_us_aqi_boundaries() -> None:
    """Kiểm tra phân loại đủ 6 ngưỡng US AQI và các trường hợp thiếu dữ liệu."""
    assert classify_us_aqi(35)[:2] == (1, "Tốt")
    assert classify_us_aqi(50)[:2] == (1, "Tốt")
    assert classify_us_aqi(75)[:2] == (2, "Trung bình")
    assert classify_us_aqi(125)[:2] == (3, "Kém (nhóm nhạy cảm)")
    assert classify_us_aqi(175)[:2] == (4, "Xấu")
    assert classify_us_aqi(250)[:2] == (5, "Rất xấu")
    assert classify_us_aqi(350)[:2] == (6, "Nguy hại")
    assert classify_us_aqi(None)[:2] == (0, "Không có dữ liệu")
    assert classify_us_aqi(float("nan"))[:2] == (0, "Không có dữ liệu")


def test_describe_weather_code() -> None:
    """Kiểm tra ánh xạ mã thời tiết WMO sang mô tả tiếng Việt và biểu tượng."""
    assert describe_weather_code(0) == ("Trời quang đãng", "☀️")
    assert describe_weather_code(61) == ("Mưa nhỏ", "🌦️")
    assert describe_weather_code(None) == ("Không rõ", "🌡️")


def test_transform_weather_cleans_and_deduplicates() -> None:
    """Kiểm tra làm sạch thời tiết: khử trùng lặp, kẹp biên độ ẩm/mưa và gắn cờ dự báo."""
    ref_now = datetime(2026, 12, 11, 12, 0, 0)
    df = transform_weather("hanoi", _sample_weather_payload(), reference_now=ref_now)

    # Mốc 08:00 trùng lặp phải được gộp từ 4 dòng còn 3 dòng
    assert len(df) == 3
    # Độ ẩm luôn nằm trong [0, 100]
    assert df["relative_humidity_2m"].max() <= 100.0
    assert df["relative_humidity_2m"].min() >= 0.0
    # Lượng mưa không âm
    assert df["precipitation"].min() >= 0.0
    # Tách đúng 2 dòng thực tế (0) và 1 dòng dự báo (1)
    assert df["is_forecast"].tolist() == [0, 0, 1]
    assert df.loc[0, "weather_desc"] == "Trời quang đãng"


def test_transform_air_quality_cleans_and_classifies() -> None:
    """Kiểm tra làm sạch AQI: không âm PM2.5 và gắn đúng nhãn mức độ ô nhiễm."""
    ref_now = datetime(2026, 12, 11, 12, 0, 0)
    df = transform_air_quality("hanoi", _sample_aqi_payload(125.0), reference_now=ref_now)

    assert len(df) == 3
    assert df["pm2_5"].min() == 0.0
    assert df.loc[1, "aqi_level"] == 3
    assert df.loc[1, "aqi_category"] == "Kém (nhóm nhạy cảm)"
    assert df["is_forecast"].tolist() == [0, 0, 1]


def test_database_idempotent_upsert_and_sql_analytics(tmp_path: Path) -> None:
    """Kiểm tra tính idempotent khi UPSERT lặp lại và xác nhận toàn bộ truy vấn phân tích SQL."""
    db_path = tmp_path / "test_weather.db"
    engine = get_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    seed_cities(engine, [CITY_MAP["hanoi"], CITY_MAP["danang"]])

    ref_now = datetime(2026, 12, 11, 12, 0, 0)
    w_hn = transform_weather("hanoi", _sample_weather_payload(), reference_now=ref_now)
    a_hn = transform_air_quality("hanoi", _sample_aqi_payload(140.0), reference_now=ref_now)

    w_dn = transform_weather("danang", _sample_weather_payload(), reference_now=ref_now)
    a_dn = transform_air_quality("danang", _sample_aqi_payload(60.0), reference_now=ref_now)

    # Nạp lần 1
    upsert_weather(engine, w_hn)
    upsert_weather(engine, w_dn)
    upsert_air_quality(engine, a_hn)
    upsert_air_quality(engine, a_dn)

    stats_first = get_database_stats(engine)
    assert stats_first["weather_rows"] == 6
    assert stats_first["aqi_rows"] == 6

    # Nạp lần 2 (kiểm tra idempotent — tổng số dòng tuyệt đối không tăng gấp đôi)
    upsert_weather(engine, w_hn)
    upsert_air_quality(engine, a_hn)
    stats_second = get_database_stats(engine)
    assert stats_second["weather_rows"] == 6
    assert stats_second["aqi_rows"] == 6

    # Kiểm tra các truy vấn phân tích SQL
    snapshot = get_latest_snapshot(engine)
    assert len(snapshot) == 2

    ranking = get_city_pollution_ranking(engine, days=3650)
    assert len(ranking) == 2
    assert ranking.iloc[0]["city_id"] == "hanoi"   # Hà Nội có AQI cao hơn Đà Nẵng
    assert ranking.iloc[1]["city_id"] == "danang"

    daily = get_daily_summary(engine, days=3650)
    assert not daily.empty

    hourly = get_hourly_aqi_pattern(engine, days=3650)
    assert not hourly.empty

    worst_hours = get_worst_hours_overall(engine, days=3650)
    assert worst_hours.iloc[0]["obs_hour"] == 8    # 08:00 ô nhiễm hơn 07:00

    dist = get_aqi_category_distribution(engine, days=3650)
    assert not dist.empty


def test_user_auth_register_login_and_preferences(tmp_path: Path) -> None:
    """Kiểm tra tạo tài khoản mẫu, đăng ký, đăng nhập, chống trùng tên và cập nhật cài đặt."""
    db_path = tmp_path / "test_auth.db"
    engine = get_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    seed_cities(engine)
    ensure_default_user(engine)

    # Tài khoản mẫu demo/demo123 hoạt động ngay
    demo = authenticate_user(engine, "demo", "demo123")
    assert demo is not None
    assert demo["username"] == "demo"
    assert "password_hash" not in demo

    # Sai mật khẩu phải trả về None
    assert authenticate_user(engine, "demo", "wrongpass") is None

    # Đăng ký tài khoản mới
    ok, _ = register_user(engine, "minhanh", "matkhau123", "Minh Anh", "hcm")
    assert ok is True
    # Đăng ký trùng tên phải bị từ chối
    ok_dup, _ = register_user(engine, "minhanh", "matkhau123", "Minh Anh", "hcm")
    assert ok_dup is False

    # Đăng nhập và cập nhật cấu hình nhắc nhở
    user = authenticate_user(engine, "minhanh", "matkhau123")
    assert user is not None and user["home_city_id"] == "hcm"

    updated = update_user_preferences(
        engine=engine,
        username="minhanh",
        home_city_id="danang",
        alert_aqi_threshold=80,
        alert_rain_enabled=True,
        alert_uv_enabled=False,
        alert_temp_enabled=True,
    )
    assert updated["home_city_id"] == "danang"
    assert updated["alert_aqi_threshold"] == 80
    assert updated["alert_uv_enabled"] == 0


def test_smart_reminders_rain_aqi_and_clear_weather() -> None:
    """Kiểm tra sinh lời nhắc mang áo mưa, đeo khẩu trang, áo khoác và trời đẹp."""
    rainy_polluted_df = pd.DataFrame(
        [
            {
                "timestamp": "2026-12-11 19:00:00",
                "temperature_2m": 16.5,
                "apparent_temperature": 16.0,
                "precipitation": 0.0,
                "rain": 0.0,
                "weather_code": 3,
                "weather_desc": "Nhiều mây",
                "wind_speed_10m": 12.0,
                "us_aqi": 135.0,
                "aqi_category": "Kém (nhóm nhạy cảm)",
                "pm2_5": 48.0,
                "uv_index": 0.0,
            },
            {
                "timestamp": "2026-12-11 20:00:00",
                "temperature_2m": 16.0,
                "apparent_temperature": 15.5,
                "precipitation": 3.5,
                "rain": 3.5,
                "weather_code": 63,
                "weather_desc": "Mưa vừa",
                "wind_speed_10m": 15.0,
                "us_aqi": 120.0,
                "aqi_category": "Kém (nhóm nhạy cảm)",
                "pm2_5": 40.0,
                "uv_index": 0.0,
            },
        ]
    )
    reminders = build_reminders_from_frame(rainy_polluted_df, city_name="Hà Nội", aqi_threshold=100)
    icons = [r.icon for r in reminders]
    assert "☔" in icons  # Nhắc mang áo mưa / ô
    assert "😷" in icons  # Nhắc đeo khẩu trang
    assert "🧥" in icons  # Nhắc mang áo khoác ấm

    formatted = format_reminders_text("Hà Nội", reminders, display_name="Minh Anh")
    assert "áo mưa" in formatted.lower()

    # Trường hợp trời đẹp, không mưa, không khí tốt
    clear_df = pd.DataFrame(
        [
            {
                "timestamp": "2026-12-11 10:00:00",
                "temperature_2m": 25.0,
                "apparent_temperature": 25.5,
                "precipitation": 0.0,
                "rain": 0.0,
                "weather_code": 1,
                "weather_desc": "Chủ yếu quang mây",
                "wind_speed_10m": 10.0,
                "us_aqi": 40.0,
                "aqi_category": "Tốt",
                "pm2_5": 9.0,
                "uv_index": 4.0,
            }
        ]
    )
    clear_reminders = build_reminders_from_frame(clear_df, city_name="Đà Nẵng", aqi_threshold=100)
    assert len(clear_reminders) == 1
    assert clear_reminders[0].severity == "success"


def test_indoor_simulation_and_lifestyle_insights() -> None:
    """Kiểm tra mô hình dự đoán nhiệt độ & PM2.5 trong nhà và các tính năng độc quyền."""
    assert pm25_to_cigarettes_per_day(22.0) == 1.0
    assert pm25_to_us_aqi(9.0) == 50.0
    assert pm25_to_us_aqi(55.4) == 150.0

    # Tạo dữ liệu mẫu 12 giờ liên tiếp (có nắng trưa & bụi cao)
    rows = []
    for h in range(8, 20):
        rows.append(
            {
                "timestamp": f"2026-12-11 {h:02d}:00:00",
                "obs_hour": h,
                "temperature_2m": 28.0 + (4.0 if 11 <= h <= 15 else 0.0),
                "relative_humidity_2m": 78.0,
                "precipitation": 0.0,
                "weather_code": 1,
                "wind_speed_10m": 10.0,
                "pm2_5": 44.0 if h in (17, 18, 19) else 22.0,
                "us_aqi": 120.0 if h in (17, 18, 19) else 72.0,
                "uv_index": 8.0 if 11 <= h <= 14 else 1.0,
            }
        )
    sample_df = pd.DataFrame(rows)

    # Nhà mái tôn mở toang cửa phải nóng & nhiều bụi hơn chung cư đóng kín cửa
    sim_ton = simulate_indoor_environment(
        sample_df, house_type="phong_tro_mai_ton", window_mode="wide_open", traffic_level="main_road"
    )
    sim_cc = simulate_indoor_environment(
        sample_df, house_type="chung_cu", window_mode="closed", traffic_level="quiet_alley"
    )

    assert sim_ton["indoor_temp_c"].max() > sim_cc["indoor_temp_c"].max()
    assert sim_ton["indoor_pm2_5"].mean() > sim_cc["indoor_pm2_5"].mean()
    # Giả lập máy lọc HEPA luôn giảm bụi mịn đáng kể so với không có máy lọc
    assert sim_ton["indoor_pm2_5_hepa"].mean() < sim_ton["indoor_pm2_5"].mean()

    insights = compute_lifestyle_insights(sim_ton)
    assert 0 <= insights.laundry_score <= 100
    assert insights.cigs_indoor_hepa < insights.cigs_indoor_no_purifier
    assert "–" in insights.best_vent_window
    assert "–" in insights.best_exercise_window


