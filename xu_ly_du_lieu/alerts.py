"""Hệ thống Thông báo & Nhắc nhở thông minh theo Thời tiết và AQI cho người dùng.

Hỗ trợ song ngữ Tiếng Việt (`vi`) và Tiếng Anh (`en`):
  - ☔ Nhắc mang áo mưa / ô (dù) khi sắp có mưa hoặc giông.
  - 😷 Nhắc đeo khẩu trang lọc bụi mịn PM2.5 khi US AQI vượt ngưỡng cài đặt.
  - 🥵 / 🧥 Nhắc chống nóng hoặc mang áo khoác ấm theo nhiệt độ cảm nhận.
  - 🕶️ Nhắc chống nắng khi chỉ số tia UV cao.
  - 💨 Nhắc đi lại cẩn thận khi gió mạnh.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pandas as pd
import requests
from sqlalchemy import text
from sqlalchemy.engine import Engine

from xu_ly_du_lieu.analytics import normalize_time_columns
from xu_ly_du_lieu.config import CITY_MAP, classify_us_aqi, describe_weather_code
from xu_ly_du_lieu.database import is_mssql

# Các mã thời tiết WMO biểu thị có mưa, mưa phùn, mưa rào hoặc giông bão
RAIN_WEATHER_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}


@dataclass(frozen=True)
class SmartReminder:
    """Một mục nhắc nhở cá nhân hóa cho người dùng."""

    severity: str       # 'danger' | 'warning' | 'info' | 'success'
    icon: str
    title: str
    message: str
    action_tip: str


def get_city_next_hours(
    engine: Engine,
    city_id: str,
    horizon_hours: int = 24,
) -> pd.DataFrame:
    """Lấy bản ghi hiện tại gần nhất cộng thêm `horizon_hours` giờ dự báo tiếp theo."""
    if is_mssql(engine):
        query = text(
            """
            WITH latest_obs AS (
                SELECT MAX([timestamp]) AS max_ts
                FROM dbo.v_city_hourly_metrics
                WHERE city_id = :city_id
                  AND is_forecast = 0
            )
            SELECT TOP (:limit_rows)
                city_id, city_name, region, [timestamp], obs_date, obs_hour, is_forecast,
                temperature_2m, apparent_temperature, relative_humidity_2m,
                precipitation, rain, weather_code, weather_desc, weather_icon,
                wind_speed_10m, us_aqi, aqi_category, pm2_5, uv_index
            FROM dbo.v_city_hourly_metrics
            WHERE city_id = :city_id
              AND [timestamp] >= COALESCE((SELECT max_ts FROM latest_obs), CAST('1900-01-01' AS DATETIME2(0)))
            ORDER BY [timestamp] ASC
            """
        )
    else:
        query = text(
            """
            WITH latest_obs AS (
                SELECT MAX(timestamp) AS max_ts
                FROM v_city_hourly_metrics
                WHERE city_id = :city_id
                  AND is_forecast = 0
            )
            SELECT
                city_id, city_name, region, timestamp, obs_date, obs_hour, is_forecast,
                temperature_2m, apparent_temperature, relative_humidity_2m,
                precipitation, rain, weather_code, weather_desc, weather_icon,
                wind_speed_10m, us_aqi, aqi_category, pm2_5, uv_index
            FROM v_city_hourly_metrics
            WHERE city_id = :city_id
              AND timestamp >= COALESCE((SELECT max_ts FROM latest_obs), '')
            ORDER BY timestamp ASC
            LIMIT :limit_rows
            """
        )
    with engine.connect() as conn:
        return normalize_time_columns(
            pd.read_sql_query(
                query,
                conn,
                params={"city_id": city_id, "limit_rows": horizon_hours + 1},
            )
        )


def build_reminders_from_frame(
    df: pd.DataFrame,
    city_name: str,
    aqi_threshold: int = 100,
    rain_enabled: bool = True,
    uv_enabled: bool = True,
    temp_enabled: bool = True,
    lang: str = "vi",
) -> List[SmartReminder]:
    """Phân tích khung dữ liệu 12–24 giờ tới để tạo danh sách lời nhắc thông minh."""
    en = lang == "en"
    if df.empty:
        return [
            SmartReminder(
                severity="info",
                icon="ℹ️",
                title=(
                    f"No forecast data yet for {city_name}"
                    if en
                    else f"Chưa có dữ liệu dự báo cho {city_name}"
                ),
                message=(
                    "Click Refresh Live Data in the sidebar to generate reminders."
                    if en
                    else "Vui lòng bấm cập nhật dữ liệu mới nhất để hệ thống phân tích nhắc nhở."
                ),
                action_tip=(
                    "Click 'Refresh Live Data' in the sidebar."
                    if en
                    else "Bấm nút 'Cập nhật dữ liệu mới nhất' ở thanh bên trái."
                ),
            )
        ]

    reminders: List[SmartReminder] = []
    current = df.iloc[0]
    next_12h = df.iloc[:13]

    # 1. Nhắc mang áo mưa / ô (dù)
    if rain_enabled:
        rain_rows = next_12h[
            (next_12h["precipitation"].fillna(0) >= 0.2)
            | (next_12h["rain"].fillna(0) >= 0.2)
            | (next_12h["weather_code"].fillna(-1).round().isin(RAIN_WEATHER_CODES))
        ]
        if not rain_rows.empty:
            first_rain = rain_rows.iloc[0]
            total_rain = float(next_12h["precipitation"].fillna(0).sum())
            max_hourly_rain = float(next_12h["precipitation"].fillna(0).max())
            rain_time = str(first_rain["timestamp"])[11:16]
            is_now = first_rain["timestamp"] == current["timestamp"]
            w_desc = describe_weather_code(
                None if pd.isna(first_rain["weather_code"]) else first_rain["weather_code"],
                lang=lang,
            )[0]

            severity = "danger" if max_hourly_rain >= 5.0 or total_rain >= 15.0 else "warning"
            if en:
                when_text = "Currently raining" if is_now else f"Rain expected starting around {rain_time}"
                reminders.append(
                    SmartReminder(
                        severity=severity,
                        icon="☔",
                        title="Bring a Raincoat or Umbrella!",
                        message=f"{when_text} in {city_name} ({w_desc}). Expected 12h rainfall: ~{total_rain:.1f} mm.",
                        action_tip="Pack an umbrella, raincoat, or waterproof sleeve for electronics.",
                    )
                )
            else:
                when_text = "Hiện tại đang có mưa" if is_now else f"Dự báo bắt đầu có mưa lúc {rain_time}"
                reminders.append(
                    SmartReminder(
                        severity=severity,
                        icon="☔",
                        title="Nhớ mang áo mưa hoặc ô (dù)!",
                        message=(
                            f"{when_text} tại {city_name} ({w_desc}). "
                            f"Tổng lượng mưa dự kiến trong 12 giờ tới khoảng {total_rain:.1f} mm."
                        ),
                        action_tip="Chuẩn bị sẵn áo mưa, ô gấp hoặc bọc chống nước cho laptop/điện thoại.",
                    )
                )

    # 2. Nhắc đeo khẩu trang lọc bụi mịn khi US AQI vượt ngưỡng
    aqi_series = next_12h["us_aqi"].dropna()
    if not aqi_series.empty:
        peak_idx = aqi_series.idxmax()
        peak_row = next_12h.loc[peak_idx]
        peak_aqi = float(peak_row["us_aqi"])
        curr_aqi = float(current["us_aqi"]) if pd.notna(current["us_aqi"]) else peak_aqi
        peak_pm25 = float(peak_row["pm2_5"]) if pd.notna(peak_row["pm2_5"]) else 0.0
        peak_time = str(peak_row["timestamp"])[11:16]
        peak_cat = classify_us_aqi(peak_aqi, lang=lang)[1]

        if peak_aqi >= aqi_threshold:
            severity = "danger" if peak_aqi >= 150 else "warning"
            if en:
                reminders.append(
                    SmartReminder(
                        severity=severity,
                        icon="😷",
                        title="Air Pollution Alert — Wear a PM2.5 Mask!",
                        message=(
                            f"Current US AQI in {city_name} is {curr_aqi:.0f}, peaking at {peak_aqi:.0f} "
                            f"({peak_cat}) around {peak_time} (PM2.5 ≈ {peak_pm25:.1f} µg/m³)."
                        ),
                        action_tip="Wear an N95/KF94 mask outdoors, avoid intense outdoor runs, and keep windows closed.",
                    )
                )
            else:
                reminders.append(
                    SmartReminder(
                        severity=severity,
                        icon="😷",
                        title="Cảnh báo không khí ô nhiễm — Nhớ đeo khẩu trang!",
                        message=(
                            f"US AQI hiện tại ở {city_name} là {curr_aqi:.0f}, "
                            f"dự báo đạt đỉnh {peak_aqi:.0f} ({peak_cat}) "
                            f"vào lúc {peak_time} (bụi mịn PM2.5 ≈ {peak_pm25:.1f} µg/m³)."
                        ),
                        action_tip="Đeo khẩu trang lọc bụi mịn (N95/KF94), hạn chế chạy bộ ngoài trời và đóng cửa sổ.",
                    )
                )

    # 3. Nhắc trang phục theo nhiệt độ (nắng nóng / se lạnh)
    if temp_enabled:
        app_temps = next_12h["apparent_temperature"].dropna()
        temps = next_12h["temperature_2m"].dropna()
        if not app_temps.empty and float(app_temps.max()) >= 34.0:
            max_feel = float(app_temps.max())
            reminders.append(
                SmartReminder(
                    severity="warning",
                    icon="🥵",
                    title="Hot Weather — Stay Hydrated!" if en else "Trời nắng nóng — Nhớ mang nước & đồ thoáng mát!",
                    message=(
                        f"Feels-like temperature in {city_name} may reach {max_feel:.1f}°C in the next 12h."
                        if en
                        else f"Nhiệt độ cảm nhận tại {city_name} trong 12 giờ tới có thể lên tới {max_feel:.1f}°C."
                    ),
                    action_tip=(
                        "Drink plenty of water, wear breathable clothing, and avoid midday heat."
                        if en
                        else "Uống đủ nước, mặc quần áo sáng màu và tránh ở lâu ngoài trời nắng gắt."
                    ),
                )
            )
        if not temps.empty and float(temps.min()) <= 18.0:
            min_t = float(temps.min())
            reminders.append(
                SmartReminder(
                    severity="info",
                    icon="🧥",
                    title="Chilly Weather — Bring a Jacket!" if en else "Trời se lạnh — Nhớ mang theo áo khoác ấm!",
                    message=(
                        f"Temperature in {city_name} may dip to {min_t:.1f}°C within the next 12h."
                        if en
                        else f"Nhiệt độ tại {city_name} có lúc xuống khoảng {min_t:.1f}°C trong 12 giờ tới."
                    ),
                    action_tip=(
                        "Bring a light jacket or windbreaker for early morning and evening commutes."
                        if en
                        else "Mang thêm áo khoác gió hoặc áo ấm khi ra ngoài vào sáng sớm / tối muộn."
                    ),
                )
            )

    # 4. Nhắc chống nắng khi chỉ số tia cực tím (UV) cao
    if uv_enabled:
        uv_series = next_12h["uv_index"].dropna()
        if not uv_series.empty and float(uv_series.max()) >= 6.0:
            uv_idx = uv_series.idxmax()
            uv_row = next_12h.loc[uv_idx]
            uv_peak = float(uv_row["uv_index"])
            uv_time = str(uv_row["timestamp"])[11:16]
            reminders.append(
                SmartReminder(
                    severity="warning" if uv_peak >= 8.0 else "info",
                    icon="🕶️",
                    title="High UV Index — Use Sun Protection!" if en else "Chỉ số tia UV cao — Nhớ chống nắng!",
                    message=(
                        f"UV index in {city_name} reaches {uv_peak:.1f} around {uv_time}."
                        if en
                        else f"Tia UV tại {city_name} đạt mức {uv_peak:.1f} vào lúc {uv_time}."
                    ),
                    action_tip=(
                        "Apply SPF 30+ sunscreen, wear sunglasses, and bring a hat outdoors."
                        if en
                        else "Thoa kem chống nắng SPF 30+, đội mũ rộng vành và đeo kính râm khi ra đường."
                    ),
                )
            )

    # 5. Nhắc gió mạnh
    wind_series = next_12h["wind_speed_10m"].dropna()
    if not wind_series.empty and float(wind_series.max()) >= 30.0:
        max_wind = float(wind_series.max())
        reminders.append(
            SmartReminder(
                severity="info",
                icon="💨",
                title="Strong Winds — Ride Carefully!" if en else "Gió khá mạnh — Lưu ý khi di chuyển!",
                message=(
                    f"Wind speed in {city_name} may reach {max_wind:.1f} km/h in the next 12h."
                    if en
                    else f"Tốc độ gió tại {city_name} có thể đạt {max_wind:.1f} km/h trong 12 giờ tới."
                ),
                action_tip=(
                    "Exercise caution when riding a motorbike across bridges or open areas."
                    if en
                    else "Chú ý an toàn khi đi xe máy qua cầu hoặc khu vực trống trải."
                ),
            )
        )

    # 6. Nếu không có cảnh báo nào -> Trời đẹp, không khí dễ chịu!
    if not reminders:
        curr_temp = float(current["temperature_2m"]) if pd.notna(current["temperature_2m"]) else 0.0
        curr_aqi = float(current["us_aqi"]) if pd.notna(current["us_aqi"]) else 0.0
        curr_cat = classify_us_aqi(curr_aqi, lang=lang)[1]
        reminders.append(
            SmartReminder(
                severity="success",
                icon="✨",
                title=(
                    f"Great Weather in {city_name}!"
                    if en
                    else f"Thời tiết tại {city_name} rất thuận lợi!"
                ),
                message=(
                    f"No rain expected in the next 12h, temperature around {curr_temp:.1f}°C and US AQI {curr_aqi:.0f} ({curr_cat})."
                    if en
                    else f"Không dự báo mưa trong 12 giờ tới, nhiệt độ khoảng {curr_temp:.1f}°C và US AQI ở mức {curr_aqi:.0f} ({curr_cat})."
                ),
                action_tip=(
                    "Ideal conditions for outdoor plans and commuting."
                    if en
                    else "Thời tiết lý tưởng cho các hoạt động ngoài trời và di chuyển."
                ),
            )
        )

    return reminders


def generate_user_reminders(
    engine: Engine,
    user_profile: Dict[str, Any],
    horizon_hours: int = 24,
    lang: str = "vi",
) -> List[SmartReminder]:
    """Tạo danh sách nhắc nhở cá nhân hóa dựa trên cấu hình tài khoản người dùng."""
    city_id = user_profile.get("home_city_id", "hanoi")
    city_cfg = CITY_MAP.get(city_id)
    city_name = (city_cfg.name_en if lang == "en" else city_cfg.name) if city_cfg else city_id

    df = get_city_next_hours(engine, city_id=city_id, horizon_hours=horizon_hours)
    return build_reminders_from_frame(
        df=df,
        city_name=city_name,
        aqi_threshold=int(user_profile.get("alert_aqi_threshold", 100)),
        rain_enabled=bool(user_profile.get("alert_rain_enabled", 1)),
        uv_enabled=bool(user_profile.get("alert_uv_enabled", 1)),
        temp_enabled=bool(user_profile.get("alert_temp_enabled", 1)),
        lang=lang,
    )


def format_reminders_text(
    city_name: str,
    reminders: List[SmartReminder],
    display_name: Optional[str] = None,
    lang: str = "vi",
) -> str:
    """Định dạng danh sách nhắc nhở thành bản tin văn bản gọn đẹp (dùng gửi Telegram / Zalo)."""
    if lang == "en":
        greeting = f"Hi {display_name}!\n" if display_name else ""
        lines = [f"{greeting}🔔 Weather & AQI Reminders for {city_name}:"]
        for item in reminders:
            lines.append(f"\n{item.icon} {item.title}\n• {item.message}\n• Tip: {item.action_tip}")
        return "\n".join(lines)

    greeting = f"Chào {display_name}!\n" if display_name else ""
    lines = [f"{greeting}🔔 Bản tin nhắc nhở Thời tiết & AQI tại {city_name}:"]
    for item in reminders:
        lines.append(f"\n{item.icon} {item.title}\n• {item.message}\n• Gợi ý: {item.action_tip}")
    return "\n".join(lines)


def send_telegram_alert(bot_token: str, chat_id: str, text_message: str) -> tuple[bool, str]:
    """Gửi tin nhắn nhắc nhở trực tiếp tới điện thoại qua Telegram Bot API (tùy chọn)."""
    if not bot_token.strip() or not chat_id.strip():
        return (False, "Vui lòng nhập đầy đủ Bot Token và Chat ID của Telegram.")
    url = f"https://api.telegram.org/bot{bot_token.strip()}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={"chat_id": chat_id.strip(), "text": text_message},
            timeout=15,
        )
        if resp.status_code == 200:
            return (True, "Đã gửi thông báo nhắc nhở sang Telegram thành công!")
        return (False, f"Telegram trả về lỗi ({resp.status_code}): {resp.text[:200]}")
    except Exception as exc:
        return (False, f"Không thể kết nối Telegram: {exc}")
