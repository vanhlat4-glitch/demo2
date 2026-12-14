"""Mô hình ước lượng Nhiệt độ & Chất lượng không khí TRONG NHÀ + Các tính năng độc quyền.

Hỗ trợ song ngữ Tiếng Việt (`vi`) và Tiếng Anh (`en`):
  1. Dự đoán Nhiệt độ & Bụi mịn PM2.5 / US AQI trong nhà (khi KHÔNG có máy lọc không khí),
     kèm so sánh giả lập nếu lắp máy lọc HEPA.
  2. Quy đổi bụi mịn PM2.5 sang "số điếu thuốc lá hít thụ động / ngày" (Berkeley Earth).
  3. Khung giờ VÀNG mở cửa sổ thông gió vs khung giờ cần đóng kín cửa.
  4. Chỉ số Phơi quần áo (0–100 điểm) & ước tính thời gian khô đồ.
  5. Khung giờ VÀNG chạy bộ / tập thể dục ngoài trời & Cảnh báo nồm ẩm / nấm mốc trong nhà.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from xu_ly_du_lieu.alerts import RAIN_WEATHER_CODES
from xu_ly_du_lieu.config import classify_us_aqi

# ---------------------------------------------------------------------------
# Cấu hình vật lý cho các loại hình nhà phổ biến tại Việt Nam
# ---------------------------------------------------------------------------
HOUSE_PROFILES: Dict[str, Dict[str, Any]] = {
    "phong_tro_mai_ton": {
        "label": "Phòng trọ / Nhà mái tôn",
        "label_en": "Boarding Room / Corrugated Metal Roof",
        "thermal_alpha": 0.42,
        "solar_gain_max": 4.2,
        "internal_heat": 0.8,
        "infiltration_factor": 0.82,
        "aqi_alpha": 0.45,
        "desc": "Mái tôn hấp nhiệt mạnh vào buổi trưa và độ kín khí thấp nên bụi dễ lọt vào.",
        "desc_en": "Metal roofs absorb intense midday heat and loose seals allow high outdoor PM2.5 infiltration.",
    },
    "nha_ong": {
        "label": "Nhà ống / Nhà phố bê tông",
        "label_en": "Concrete Townhouse (Tube House)",
        "thermal_alpha": 0.26,
        "solar_gain_max": 1.8,
        "internal_heat": 0.7,
        "infiltration_factor": 0.68,
        "aqi_alpha": 0.32,
        "desc": "Tường bê tông giữ nhiệt chậm hơn ngoài trời 2–3 giờ; bụi lọt qua khe cửa và giếng trời.",
        "desc_en": "Concrete walls lag outdoor temperatures by 2–3 hours; dust enters through doors and airwells.",
    },
    "chung_cu": {
        "label": "Căn hộ chung cư (cửa kính kín)",
        "label_en": "Apartment (Sealed Glass Windows)",
        "thermal_alpha": 0.18,
        "solar_gain_max": 1.4,
        "internal_heat": 0.9,
        "infiltration_factor": 0.55,
        "aqi_alpha": 0.24,
        "desc": "Cửa kính kín giúp giảm đáng kể bụi xâm nhập nhưng dễ bí nếu không chọn đúng giờ thông gió.",
        "desc_en": "Sealed glass windows block ~45% of outdoor fine dust, but need smart ventilation windows.",
    },
}

WINDOW_MODES: Dict[str, Dict[str, Any]] = {
    "closed": {
        "label": "Đóng kín cửa sổ",
        "label_en": "Windows Closed",
        "infiltration_mult": 0.80,
        "thermal_mult": 0.75,
        "aqi_alpha_mult": 0.75,
    },
    "half_open": {
        "label": "Mở hé thông gió",
        "label_en": "Slightly Open",
        "infiltration_mult": 1.00,
        "thermal_mult": 1.00,
        "aqi_alpha_mult": 1.00,
    },
    "wide_open": {
        "label": "Mở toang cửa đón gió",
        "label_en": "Wide Open",
        "infiltration_mult": 1.28,
        "thermal_mult": 1.45,
        "aqi_alpha_mult": 1.50,
    },
}

TRAFFIC_EXPOSURE: Dict[str, Dict[str, Any]] = {
    "quiet_alley": {
        "label": "Ngõ yên tĩnh / nhiều cây xanh",
        "label_en": "Quiet Alley / Green Area",
        "pm_mult": 0.90,
    },
    "residential": {
        "label": "Khu dân cư bình thường",
        "label_en": "Typical Residential Area",
        "pm_mult": 1.00,
    },
    "main_road": {
        "label": "Mặt đường lớn / sát trục giao thông",
        "label_en": "Main Road / Heavy Traffic",
        "pm_mult": 1.15,
    },
}


def pm25_to_us_aqi(pm25: float) -> float:
    """Quy đổi nồng độ bụi mịn PM2.5 (µg/m³) sang chỉ số US EPA AQI theo bảng chuẩn."""
    if pm25 is None or math.isnan(pm25):
        return float("nan")
    c = max(0.0, round(float(pm25), 1))
    breakpoints: List[Tuple[float, float, int, int]] = [
        (0.0, 9.0, 0, 50),
        (9.1, 35.4, 51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 125.4, 151, 200),
        (125.5, 225.4, 201, 300),
        (225.5, 325.4, 301, 400),
        (325.5, 500.4, 401, 500),
    ]
    for c_low, c_high, i_low, i_high in breakpoints:
        if c <= c_high:
            return round(((i_high - i_low) / (c_high - c_low)) * (c - c_low) + i_low, 1)
    return 500.0


def pm25_to_cigarettes_per_day(pm25: float) -> float:
    """Quy đổi PM2.5 (µg/m³) sang số điếu thuốc lá hít thụ động/ngày (Berkeley Earth: 22 µg/m³ ≈ 1 điếu)."""
    if pm25 is None or math.isnan(pm25):
        return 0.0
    return round(max(0.0, float(pm25)) / 22.0, 2)


def _calc_dew_point(temp_c: float, rh_pct: float) -> float:
    """Tính nhiệt độ điểm sương (°C) bằng công thức Magnus-Tetens."""
    rh = max(1.0, min(100.0, float(rh_pct)))
    a, b = 17.625, 243.04
    gamma = math.log(rh / 100.0) + (a * temp_c) / (b + temp_c)
    return round((b * gamma) / (a - gamma), 1)


def simulate_indoor_environment(
    hourly_df: pd.DataFrame,
    house_type: str = "nha_ong",
    window_mode: str = "half_open",
    traffic_level: str = "residential",
    cooking_activity: bool = False,
    hepa_efficiency: float = 0.65,
) -> pd.DataFrame:
    """Mô phỏng Nhiệt độ, Độ ẩm và Bụi mịn PM2.5 / US AQI trong nhà theo từng giờ."""
    if hourly_df.empty:
        return pd.DataFrame()

    df = hourly_df.sort_values("timestamp").reset_index(drop=True).copy()
    house = HOUSE_PROFILES.get(house_type, HOUSE_PROFILES["nha_ong"])
    window = WINDOW_MODES.get(window_mode, WINDOW_MODES["half_open"])
    traffic = TRAFFIC_EXPOSURE.get(traffic_level, TRAFFIC_EXPOSURE["residential"])

    thermal_alpha = min(0.85, house["thermal_alpha"] * window["thermal_mult"])
    aqi_alpha = min(0.85, house["aqi_alpha"] * window["aqi_alpha_mult"])
    infiltration = min(
        0.96,
        max(0.30, house["infiltration_factor"] * window["infiltration_mult"] * traffic["pm_mult"]),
    )

    temps_out = df["temperature_2m"].ffill().bfill().fillna(26.0).to_numpy(dtype=float)
    hums_out = df["relative_humidity_2m"].ffill().bfill().fillna(75.0).to_numpy(dtype=float)
    pm_out = df["pm2_5"].ffill().bfill().fillna(20.0).to_numpy(dtype=float)
    uv_vals = df["uv_index"].fillna(0.0).to_numpy(dtype=float)
    hours = df["obs_hour"].fillna(12).to_numpy(dtype=int)

    t_in = float(np.mean(temps_out[: min(6, len(temps_out))])) + house["internal_heat"]
    pm_in = float(pm_out[0]) * infiltration
    pm_in_hepa = pm_in * (1.0 - hepa_efficiency)

    indoor_temps: List[float] = []
    indoor_hums: List[float] = []
    indoor_pms: List[float] = []
    indoor_aqis: List[float] = []
    indoor_pms_hepa: List[float] = []
    indoor_aqis_hepa: List[float] = []
    dew_points: List[float] = []

    for i in range(len(df)):
        solar_factor = min(1.0, uv_vals[i] / 8.0)
        solar_gain = house["solar_gain_max"] * solar_factor
        target_t = temps_out[i] + house["internal_heat"] + solar_gain
        t_in = t_in + thermal_alpha * (target_t - t_in)

        rh_in = hums_out[i] - 1.6 * (t_in - temps_out[i])
        rh_in = max(30.0, min(98.0, rh_in))

        cooking_spike = 6.5 if (cooking_activity and hours[i] in (11, 12, 18, 19)) else 0.0
        target_pm = pm_out[i] * infiltration + cooking_spike
        pm_in = max(1.0, pm_in + aqi_alpha * (target_pm - pm_in))

        target_pm_hepa = target_pm * (1.0 - hepa_efficiency)
        pm_in_hepa = max(1.0, pm_in_hepa + min(0.9, aqi_alpha + 0.25) * (target_pm_hepa - pm_in_hepa))

        indoor_temps.append(round(t_in, 1))
        indoor_hums.append(round(rh_in, 1))
        indoor_pms.append(round(pm_in, 1))
        indoor_aqis.append(pm25_to_us_aqi(pm_in))
        indoor_pms_hepa.append(round(pm_in_hepa, 1))
        indoor_aqis_hepa.append(pm25_to_us_aqi(pm_in_hepa))
        dew_points.append(_calc_dew_point(temps_out[i], hums_out[i]))

    df["indoor_temp_c"] = indoor_temps
    df["indoor_humidity_pct"] = indoor_hums
    df["indoor_pm2_5"] = indoor_pms
    df["indoor_us_aqi"] = indoor_aqis
    df["indoor_aqi_category"] = df["indoor_us_aqi"].apply(lambda v: classify_us_aqi(v)[1])
    df["indoor_pm2_5_hepa"] = indoor_pms_hepa
    df["indoor_us_aqi_hepa"] = indoor_aqis_hepa
    df["dew_point_c"] = dew_points
    return df


@dataclass(frozen=True)
class LifestyleInsights:
    """Tổng hợp các tính năng độc quyền cho 24 giờ tới."""

    best_vent_window: str
    best_vent_reason: str
    avoid_vent_window: str
    laundry_score: int
    laundry_label: str
    laundry_advice: str
    est_dry_hours: str
    best_exercise_window: str
    best_exercise_detail: str
    mold_risk_level: str
    mold_risk_advice: str
    cigs_outdoor: float
    cigs_indoor_no_purifier: float
    cigs_indoor_hepa: float


def compute_lifestyle_insights(sim_df: pd.DataFrame, lang: str = "vi") -> LifestyleInsights:
    """Tính toàn bộ 5 chỉ số độc quyền từ dữ liệu mô phỏng 24 giờ tới (hỗ trợ vi/en)."""
    en = lang == "en"
    next_24h = sim_df.iloc[:24].copy() if len(sim_df) > 24 else sim_df.copy()

    # 1. Quy đổi điếu thuốc lá
    avg_pm_out = float(next_24h["pm2_5"].dropna().mean()) if next_24h["pm2_5"].notna().any() else 0.0
    avg_pm_in = float(next_24h["indoor_pm2_5"].mean())
    avg_pm_hepa = float(next_24h["indoor_pm2_5_hepa"].mean())

    cigs_out = pm25_to_cigarettes_per_day(avg_pm_out)
    cigs_in = pm25_to_cigarettes_per_day(avg_pm_in)
    cigs_hepa = pm25_to_cigarettes_per_day(avg_pm_hepa)

    # 2. Khung giờ VÀNG mở cửa sổ thông gió
    vent_scores: List[float] = []
    for _, r in next_24h.iterrows():
        pm = float(r["pm2_5"]) if pd.notna(r["pm2_5"]) else 25.0
        rain = float(r["precipitation"]) if pd.notna(r["precipitation"]) else 0.0
        rh = float(r["relative_humidity_2m"]) if pd.notna(r["relative_humidity_2m"]) else 75.0
        wcode = int(round(float(r["weather_code"]))) if pd.notna(r["weather_code"]) else 0
        rain_penalty = 50.0 if (rain >= 0.2 or wcode in RAIN_WEATHER_CODES) else 0.0
        humid_penalty = max(0.0, (rh - 82.0) * 1.5)
        vent_scores.append(100.0 - pm * 1.4 - rain_penalty - humid_penalty)

    next_24h["vent_score"] = vent_scores
    best_v = next_24h.loc[next_24h["vent_score"].idxmax()]
    worst_v = next_24h.loc[next_24h["vent_score"].idxmin()]

    best_v_hour = int(best_v["obs_hour"])
    best_v_end = (best_v_hour + 2) % 24
    best_vent_window = f"{best_v_hour:02d}:00 – {best_v_end:02d}:00"
    worst_v_hour = int(worst_v["obs_hour"])

    if en:
        best_vent_reason = (
            f"Lowest outdoor PM2.5 ({best_v['pm2_5']:.1f} µg/m³), humidity {best_v['relative_humidity_2m']:.0f}%, "
            "no rain — best window to refresh indoor air."
        )
        avoid_vent_window = (
            f"Keep windows closed around {worst_v_hour:02d}:00 "
            f"(PM2.5 ≈ {worst_v['pm2_5']:.1f} µg/m³, humidity {worst_v['relative_humidity_2m']:.0f}%)."
        )
    else:
        best_vent_reason = (
            f"PM2.5 ngoài trời thấp nhất ({best_v['pm2_5']:.1f} µg/m³), "
            f"độ ẩm {best_v['relative_humidity_2m']:.0f}%, không mưa — lý tưởng để thay khí trong nhà."
        )
        avoid_vent_window = (
            f"Tránh mở cửa quanh {worst_v_hour:02d}:00 "
            f"(PM2.5 ≈ {worst_v['pm2_5']:.1f} µg/m³, độ ẩm {worst_v['relative_humidity_2m']:.0f}%)."
        )

    # 3. Chỉ số Phơi quần áo
    day_window = next_24h[next_24h["obs_hour"].between(7, 17)]
    laundry_slice = day_window.iloc[:8] if not day_window.empty else next_24h.iloc[:8]

    avg_temp_l = float(laundry_slice["temperature_2m"].mean())
    avg_rh_l = float(laundry_slice["relative_humidity_2m"].mean())
    avg_wind_l = float(laundry_slice["wind_speed_10m"].mean())
    total_rain_l = float(laundry_slice["precipitation"].fillna(0).sum())

    raw_l_score = (
        50.0
        + (avg_temp_l - 22.0) * 2.2
        - (avg_rh_l - 60.0) * 1.35
        + min(avg_wind_l, 20.0) * 1.0
        - (45.0 if total_rain_l >= 0.5 else total_rain_l * 30.0)
    )
    laundry_score = int(round(max(0.0, min(100.0, raw_l_score))))

    if laundry_score >= 75:
        laundry_label = "☀️ Ideal for outdoor drying" if en else "☀️ Rất lý tưởng để phơi đồ"
        est_dry_hours = "2 – 4 hrs" if en else "2 – 4 giờ"
        laundry_advice = (
            "Dry and breezy — even heavy blankets and bedding will dry quickly!"
            if en
            else "Trời khô thoáng, có nắng/gió tốt — giặt chăn ga gối đệm cũng kịp khô!"
        )
    elif laundry_score >= 50:
        laundry_label = "🌤️ Moderate drying conditions" if en else "🌤️ Phơi được, khô ở mức trung bình"
        est_dry_hours = "4 – 7 hrs" if en else "4 – 7 giờ"
        laundry_advice = (
            "Hang clothes early in a well-ventilated spot; space items out evenly."
            if en
            else "Nên phơi sớm từ sáng ở nơi thoáng gió, tránh phơi quá dày."
        )
    elif laundry_score >= 25:
        laundry_label = "☁️ Slow drying, musty odor risk" if en else "☁️ Lâu khô, dễ có mùi ẩm"
        est_dry_hours = "8 – 14 hrs" if en else "8 – 14 giờ"
        laundry_advice = (
            "High humidity or light rain — dry under cover with a fan or dryer."
            if en
            else "Độ ẩm cao hoặc có mưa rải rác — nên phơi dưới mái che kèm quạt hoặc máy sấy."
        )
    else:
        laundry_label = "🌧️ Avoid outdoor drying" if en else "🌧️ Không nên phơi ngoài trời"
        est_dry_hours = "> 15 hrs" if en else "> 15 giờ (khó khô)"
        laundry_advice = (
            "Rain or saturated humidity — postpone heavy laundry or use a dryer."
            if en
            else "Có mưa hoặc độ ẩm bão hòa — hãy hoãn giặt đồ dày hoặc dùng chế độ sấy."
        )

    # 4. Giờ vàng chạy bộ / tập thể dục
    ex_candidates = next_24h[next_24h["obs_hour"].between(5, 21)].copy()
    if ex_candidates.empty:
        ex_candidates = next_24h.copy()

    ex_scores: List[float] = []
    for _, r in ex_candidates.iterrows():
        aqi = float(r["us_aqi"]) if pd.notna(r["us_aqi"]) else 80.0
        temp = float(r["temperature_2m"]) if pd.notna(r["temperature_2m"]) else 25.0
        uv = float(r["uv_index"]) if pd.notna(r["uv_index"]) else 0.0
        rain = float(r["precipitation"]) if pd.notna(r["precipitation"]) else 0.0
        ex_scores.append(
            100.0
            - aqi * 0.65
            - abs(temp - 22.0) * 2.5
            - max(0.0, (uv - 4.0) * 6.0)
            - (55.0 if rain >= 0.2 else 0.0)
        )

    ex_candidates["ex_score"] = ex_scores
    best_ex = ex_candidates.loc[ex_candidates["ex_score"].idxmax()]
    ex_h = int(best_ex["obs_hour"])
    best_exercise_window = f"{ex_h:02d}:00 – {(ex_h + 1) % 24:02d}:00"
    if en:
        best_exercise_detail = (
            f"Temp {best_ex['temperature_2m']:.1f}°C · US AQI {best_ex['us_aqi']:.0f} "
            f"· UV {best_ex['uv_index']:.1f} · No rain."
        )
    else:
        best_exercise_detail = (
            f"Nhiệt độ {best_ex['temperature_2m']:.1f}°C · US AQI {best_ex['us_aqi']:.0f} "
            f"· Tia UV {best_ex['uv_index']:.1f} · Không mưa."
        )

    # 5. Nguy cơ Nồm ẩm & Nấm mốc trong nhà
    max_in_rh = float(next_24h["indoor_humidity_pct"].max())
    avg_in_rh = float(next_24h["indoor_humidity_pct"].mean())
    if max_in_rh >= 85.0 or avg_in_rh >= 80.0:
        mold_risk_level = "🔴 High (Dampness / Mold Risk)" if en else "🔴 Cao (Nguy cơ nồm ẩm / nấm mốc)"
        mold_risk_advice = (
            f"Indoor humidity may hit {max_in_rh:.0f}%. Keep windows shut and run AC Dry mode or a dehumidifier."
            if en
            else f"Độ ẩm trong nhà có thể đạt {max_in_rh:.0f}%. Đóng kín cửa hạn chế gió ẩm, bật điều hòa chế độ Dry hoặc máy hút ẩm để tránh mốc tường & hư đồ điện tử."
        )
    elif max_in_rh >= 72.0:
        mold_risk_level = "🟡 Medium (Slightly Humid)" if en else "🟡 Trung bình (Hơi ẩm)"
        mold_risk_advice = (
            f"Average indoor humidity ~{avg_in_rh:.0f}%. Ventilate during dry window ({best_vent_window})."
            if en
            else f"Độ ẩm trong nhà khoảng {avg_in_rh:.0f}%. Nên thông gió vào khung giờ nắng ráo ({best_vent_window})."
        )
    else:
        mold_risk_level = "🟢 Low (Dry & Comfortable)" if en else "🟢 Thấp (Khô ráo, thoải mái)"
        mold_risk_advice = (
            f"Comfortable indoor humidity (~{avg_in_rh:.0f}%), low mold risk."
            if en
            else f"Độ ẩm trong nhà lý tưởng ({avg_in_rh:.0f}%), không lo nồm ẩm hay nấm mốc."
        )

    return LifestyleInsights(
        best_vent_window=best_vent_window,
        best_vent_reason=best_vent_reason,
        avoid_vent_window=avoid_vent_window,
        laundry_score=laundry_score,
        laundry_label=laundry_label,
        laundry_advice=laundry_advice,
        est_dry_hours=est_dry_hours,
        best_exercise_window=best_exercise_window,
        best_exercise_detail=best_exercise_detail,
        mold_risk_level=mold_risk_level,
        mold_risk_advice=mold_risk_advice,
        cigs_outdoor=cigs_out,
        cigs_indoor_no_purifier=cigs_in,
        cigs_indoor_hepa=cigs_hepa,
    )
