"""Giao diện Dashboard Streamlit: Dự Báo Thời Tiết & Chất Lượng Không Khí (AQI) Việt Nam.

Tính năng nổi bật:
  - Song ngữ Tiếng Việt (mặc định) & Tiếng Anh (chuyển trực tiếp 1-click).
  - Chế độ Sáng (☀️) & Tối (🌙) đồng bộ cả giao diện, biểu đồ Plotly lẫn bản đồ Việt Nam.
  - Đăng nhập / Đăng ký / Đăng xuất kết nối thời gian thực trực tiếp vào SQL Server / SQLite.
  - Dự đoán Nhiệt độ & Bụi mịn TRONG NHÀ + 4 trợ lý độc quyền + Nhắc nhở mang áo mưa/khẩu trang.

Chạy cục bộ:
    streamlit run giao_dien/ung_dung.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import text

# Đảm bảo import được gói `xu_ly_du_lieu` dù chạy từ bất kỳ thư mục nào
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from xu_ly_du_lieu.alerts import (
    RAIN_WEATHER_CODES,
    SmartReminder,
    build_reminders_from_frame,
    format_reminders_text,
    generate_user_reminders,
    get_city_next_hours,
    send_telegram_alert,
)
from xu_ly_du_lieu.analytics import (
    get_aqi_category_distribution,
    get_cities,
    get_city_pollution_ranking,
    get_daily_summary,
    get_database_stats,
    get_hourly_aqi_pattern,
    get_hourly_timeseries,
    get_latest_snapshot,
    get_pipeline_runs,
    get_user_activity_logs,
    get_worst_hours_overall,
)
from xu_ly_du_lieu.auth import (
    authenticate_user,
    ensure_default_user,
    log_user_activity,
    logout_user,
    register_user,
    update_user_preferences,
)
from xu_ly_du_lieu.config import (
    CITIES,
    CITY_MAP,
    SQL_DIR,
    classify_us_aqi,
    describe_weather_code,
)
from xu_ly_du_lieu.database import get_engine, init_db, is_mssql, seed_cities
from xu_ly_du_lieu.etl import run_etl
from xu_ly_du_lieu.indoor_model import (
    HOUSE_PROFILES,
    TRAFFIC_EXPOSURE,
    WINDOW_MODES,
    compute_lifestyle_insights,
    simulate_indoor_environment,
)
from xu_ly_du_lieu.ngon_ngu import apply_plotly_theme, build_theme_css, t

# ---------------------------------------------------------------------------
# Cấu hình trang
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Dự Báo Thời Tiết & AQI Việt Nam",
    page_icon="🌤️",
    layout="wide",
    initial_sidebar_state="expanded",
)

AQI_CATEGORY_COLORS: Dict[str, str] = {
    "Tốt": "#16A34A",
    "Trung bình": "#EAB308",
    "Kém (nhóm nhạy cảm)": "#F97316",
    "Xấu": "#EF4444",
    "Rất xấu": "#9333EA",
    "Nguy hại": "#7F1D1D",
    "Good": "#16A34A",
    "Moderate": "#EAB308",
    "Unhealthy for Sensitive": "#F97316",
    "Unhealthy": "#EF4444",
    "Very Unhealthy": "#9333EA",
    "Hazardous": "#7F1D1D",
}


def get_curated_sql_queries(lang: str) -> Dict[str, str]:
    """Trả về bộ truy vấn SQL mẫu theo ngôn ngữ đang chọn."""
    if lang == "en":
        return {
            "1. Most Polluted Cities (US AQI & PM2.5 Ranking)": """SELECT
    RANK() OVER (ORDER BY AVG(us_aqi) DESC) AS rank_no,
    city_name,
    region,
    COUNT(*) AS observed_hours,
    ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
    ROUND(MAX(us_aqi), 1) AS max_us_aqi,
    ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
    SUM(CASE WHEN us_aqi > 100 THEN 1 ELSE 0 END) AS unhealthy_hours
FROM v_city_hourly_metrics
WHERE is_forecast = 0 AND us_aqi IS NOT NULL
GROUP BY city_name, region
ORDER BY avg_us_aqi DESC;""",
            "2. Worst Hours of the Day (00:00 - 23:00)": """SELECT
    obs_hour,
    COUNT(*) AS samples,
    ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
    ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
    ROUND(AVG(wind_speed_10m), 1) AS avg_wind_kmh
FROM v_city_hourly_metrics
WHERE is_forecast = 0 AND us_aqi IS NOT NULL
GROUP BY obs_hour
ORDER BY avg_us_aqi DESC;""",
            "3. Peak Pollution Hour per City": """WITH hourly_city AS (
    SELECT
        city_name,
        obs_hour,
        ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
        ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
        ROW_NUMBER() OVER (PARTITION BY city_name ORDER BY AVG(us_aqi) DESC) AS rn
    FROM v_city_hourly_metrics
    WHERE is_forecast = 0 AND us_aqi IS NOT NULL
    GROUP BY city_name, obs_hour
)
SELECT city_name, obs_hour AS worst_hour, avg_us_aqi, avg_pm2_5
FROM hourly_city
WHERE rn = 1
ORDER BY avg_us_aqi DESC;""",
            "4. Rainy vs Dry Hours AQI Comparison": """SELECT
    city_name,
    CASE WHEN COALESCE(precipitation, 0) > 0.1 THEN 'Rainy' ELSE 'Dry' END AS weather_state,
    COUNT(*) AS hours_count,
    ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
    ROUND(AVG(pm2_5), 1) AS avg_pm2_5
FROM v_city_hourly_metrics
WHERE is_forecast = 0 AND us_aqi IS NOT NULL
GROUP BY city_name, CASE WHEN COALESCE(precipitation, 0) > 0.1 THEN 'Rainy' ELSE 'Dry' END
ORDER BY city_name, weather_state;""",
            "5. 3-Day Forecast Summary": """SELECT
    obs_date AS forecast_date,
    city_name,
    ROUND(MIN(temperature_2m), 1) AS min_temp_c,
    ROUND(MAX(temperature_2m), 1) AS max_temp_c,
    ROUND(SUM(COALESCE(precipitation, 0)), 1) AS total_precip_mm,
    ROUND(AVG(us_aqi), 1) AS avg_forecast_aqi
FROM v_city_hourly_metrics
WHERE is_forecast = 1
GROUP BY obs_date, city_name
ORDER BY obs_date ASC, city_name ASC;""",
        }

    return {
        "1. Thành phố nào ô nhiễm nhất? (Xếp hạng US AQI & PM2.5)": """SELECT
    RANK() OVER (ORDER BY AVG(us_aqi) DESC) AS hang,
    city_name AS thanh_pho,
    region AS khu_vuc,
    COUNT(*) AS so_gio_quan_trac,
    ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
    ROUND(MAX(us_aqi), 1) AS max_us_aqi,
    ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
    SUM(CASE WHEN us_aqi > 100 THEN 1 ELSE 0 END) AS so_gio_vuot_100
FROM v_city_hourly_metrics
WHERE is_forecast = 0 AND us_aqi IS NOT NULL
GROUP BY city_name, region
ORDER BY avg_us_aqi DESC;""",
        "2. Giờ nào trong ngày ô nhiễm tệ nhất? (0h - 23h)": """SELECT
    obs_hour AS gio_trong_ngay,
    COUNT(*) AS so_mau,
    ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
    ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
    ROUND(AVG(wind_speed_10m), 1) AS toc_do_gio_kmh
FROM v_city_hourly_metrics
WHERE is_forecast = 0 AND us_aqi IS NOT NULL
GROUP BY obs_hour
ORDER BY avg_us_aqi DESC;""",
        "3. Giờ cao điểm ô nhiễm riêng theo từng thành phố": """WITH hourly_city AS (
    SELECT
        city_name,
        obs_hour,
        ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
        ROUND(AVG(pm2_5), 1) AS avg_pm2_5,
        ROW_NUMBER() OVER (PARTITION BY city_name ORDER BY AVG(us_aqi) DESC) AS rn
    FROM v_city_hourly_metrics
    WHERE is_forecast = 0 AND us_aqi IS NOT NULL
    GROUP BY city_name, obs_hour
)
SELECT
    city_name AS thanh_pho,
    obs_hour AS gio_o_nhiem_nhat,
    avg_us_aqi,
    avg_pm2_5
FROM hourly_city
WHERE rn = 1
ORDER BY avg_us_aqi DESC;""",
        "4. So sánh AQI khi trời mưa vs không mưa": """SELECT
    city_name AS thanh_pho,
    CASE WHEN COALESCE(precipitation, 0) > 0.1 THEN N'Có mưa' ELSE N'Không mưa' END AS trang_thai_mua,
    COUNT(*) AS so_gio,
    ROUND(AVG(us_aqi), 1) AS avg_us_aqi,
    ROUND(AVG(pm2_5), 1) AS avg_pm2_5
FROM v_city_hourly_metrics
WHERE is_forecast = 0 AND us_aqi IS NOT NULL
GROUP BY city_name, CASE WHEN COALESCE(precipitation, 0) > 0.1 THEN N'Có mưa' ELSE N'Không mưa' END
ORDER BY city_name, trang_thai_mua;""",
        "5. Tóm tắt dự báo 3 ngày tới": """SELECT
    obs_date AS ngay_du_bao,
    city_name AS thanh_pho,
    ROUND(MIN(temperature_2m), 1) AS nhiet_do_thap_nhat,
    ROUND(MAX(temperature_2m), 1) AS nhiet_do_cao_nhat,
    ROUND(SUM(COALESCE(precipitation, 0)), 1) AS tong_luong_mua_mm,
    ROUND(AVG(us_aqi), 1) AS du_bao_avg_aqi
FROM v_city_hourly_metrics
WHERE is_forecast = 1
GROUP BY obs_date, city_name
ORDER BY obs_date ASC, thanh_pho ASC;""",
    }


def _display_city_name(city_id: str, lang: str) -> str:
    cfg = CITY_MAP.get(city_id)
    if not cfg:
        return city_id
    return cfg.name_en if lang == "en" else cfg.name


def _localize_city_col(df: pd.DataFrame, lang: str) -> pd.DataFrame:
    """Hiển thị tên thành phố bằng tiếng Anh khi bật chế độ English."""
    if df.empty or lang != "en" or "city_id" not in df.columns or "city_name" not in df.columns:
        return df
    out = df.copy()
    out["city_name"] = out["city_id"].map(lambda cid: _display_city_name(cid, "en"))
    return out


# ---------------------------------------------------------------------------
# Kết nối CSDL & bộ nhớ đệm (cache)
# ---------------------------------------------------------------------------
@st.cache_resource
def get_db_engine():
    engine = get_engine()
    init_db(engine)
    seed_cities(engine, CITIES)
    ensure_default_user(engine)
    return engine


@st.cache_data(ttl=300)
def load_dashboard_data(days: int, city_ids_tuple: tuple[str, ...], include_forecast: bool):
    engine = get_db_engine()
    city_ids = list(city_ids_tuple) if city_ids_tuple else None
    return {
        "stats": get_database_stats(engine),
        "latest": get_latest_snapshot(engine),
        "ranking": get_city_pollution_ranking(engine, days=days),
        "daily": get_daily_summary(engine, days=days, city_ids=city_ids),
        "hourly_pattern": get_hourly_aqi_pattern(engine, days=days, city_ids=city_ids),
        "worst_hours": get_worst_hours_overall(engine, days=days, city_ids=city_ids),
        "timeseries": get_hourly_timeseries(
            engine, days=days, city_ids=city_ids, include_forecast=include_forecast
        ),
        "aqi_dist": get_aqi_category_distribution(engine, days=days, city_ids=city_ids),
        "runs": get_pipeline_runs(engine, limit=20),
    }


def render_appearance_controls(key_prefix: str) -> tuple[str, str]:
    """Hiển thị cặp nút chuyển Ngôn ngữ (Việt/Anh) và Giao diện (Sáng/Tối)."""
    if "lang" not in st.session_state:
        st.session_state["lang"] = "vi"
    if "theme" not in st.session_state:
        st.session_state["theme"] = "light"

    c_lang, c_theme = st.columns(2)
    with c_lang:
        chosen_lang = st.selectbox(
            t("lang_label", st.session_state["lang"]),
            options=["vi", "en"],
            index=0 if st.session_state["lang"] == "vi" else 1,
            format_func=lambda code: "🇻🇳 Tiếng Việt" if code == "vi" else "🇬🇧 English",
            key=f"{key_prefix}_lang",
        )
    with c_theme:
        chosen_theme = st.selectbox(
            t("theme_label", chosen_lang),
            options=["light", "dark"],
            index=0 if st.session_state["theme"] == "light" else 1,
            format_func=lambda th: t("theme_light", chosen_lang) if th == "light" else t("theme_dark", chosen_lang),
            key=f"{key_prefix}_theme",
        )

    if chosen_lang != st.session_state["lang"] or chosen_theme != st.session_state["theme"]:
        st.session_state["lang"] = chosen_lang
        st.session_state["theme"] = chosen_theme
        st.rerun()

    return st.session_state["lang"], st.session_state["theme"]


def render_kpi_card(label: str, value: str, subtext: str, accent: str = "#0EA5E9") -> None:
    st.markdown(
        f"""
        <div class="kpi-card" style="border-top: 4px solid {accent};">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-sub">{subtext}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_reminder_card(item: SmartReminder, lang: str) -> None:
    css_class = f"reminder-card reminder-{item.severity}"
    st.markdown(
        f"""
        <div class="{css_class}">
            <div class="reminder-title">{item.icon} {item.title}</div>
            <div class="reminder-msg">{item.message}</div>
            <div class="reminder-tip">{t('tip_prefix', lang)} {item.action_tip}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _hourly_action_badge(row: pd.Series, aqi_threshold: int, lang: str) -> str:
    en = lang == "en"
    badges: List[str] = []
    precip = float(row["precipitation"]) if pd.notna(row["precipitation"]) else 0.0
    wcode = int(round(float(row["weather_code"]))) if pd.notna(row["weather_code"]) else -1
    aqi = float(row["us_aqi"]) if pd.notna(row["us_aqi"]) else 0.0
    temp = float(row["temperature_2m"]) if pd.notna(row["temperature_2m"]) else 25.0
    uv = float(row["uv_index"]) if pd.notna(row["uv_index"]) else 0.0

    if precip >= 0.2 or wcode in RAIN_WEATHER_CODES:
        badges.append("☔ Umbrella / Raincoat" if en else "☔ Mang áo mưa / ô")
    if aqi >= aqi_threshold:
        badges.append("😷 Wear Mask" if en else "😷 Đeo khẩu trang")
    if temp <= 18.0:
        badges.append("🧥 Jacket" if en else "🧥 Mang áo khoác")
    elif temp >= 34.0:
        badges.append("🥵 Hydrate" if en else "🥵 Uống đủ nước")
    if uv >= 6.0:
        badges.append("🕶️ Sunscreen" if en else "🕶️ Chống nắng")

    return " · ".join(badges) if badges else ("✅ Clear & Comfortable" if en else "✅ Thời tiết thuận lợi")


def render_auth_screen(engine) -> None:
    """Màn hình Đăng nhập / Đăng ký tích hợp sẵn nút đổi Tiếng Việt-Anh và Sáng-Tối."""
    _, center_col, _ = st.columns([1, 1.35, 1])

    with center_col:
        lang, theme = render_appearance_controls("auth")
        st.markdown(build_theme_css(theme), unsafe_allow_html=True)

        st.markdown(
            f"""
            <div class="auth-header">
                <h1>{t('auth_title', lang)}</h1>
                <p>{t('auth_subtitle', lang)}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        tab_login, tab_register = st.tabs([t("tab_login", lang), t("tab_register", lang)])

        with tab_login:
            with st.form("login_form"):
                username = st.text_input(t("username", lang), placeholder=t("username_ph", lang))
                password = st.text_input(t("password", lang), type="password", placeholder=t("password_ph", lang))
                submitted = st.form_submit_button(t("btn_login", lang), type="primary", width="stretch")

            if submitted:
                user = authenticate_user(engine, username, password)
                if user:
                    st.session_state["user"] = user
                    st.session_state["toasts_shown"] = False
                    st.rerun()
                else:
                    st.error(t("login_err", lang))

            st.info(t("demo_hint", lang))
            if st.button(t("btn_demo", lang), width="stretch"):
                demo_user = authenticate_user(engine, "demo", "demo123")
                if demo_user:
                    st.session_state["user"] = demo_user
                    st.session_state["toasts_shown"] = False
                    st.rerun()

        with tab_register:
            city_choices = {
                c.city_id: (f"{c.name_en}" if lang == "en" else f"{c.name} ({c.region})")
                for c in CITIES
            }
            with st.form("register_form"):
                reg_display = st.text_input(t("display_name", lang), placeholder=t("display_name_ph", lang))
                reg_username = st.text_input(t("username", lang), placeholder=t("reg_username_ph", lang))
                reg_city = st.selectbox(
                    t("reg_city", lang),
                    options=list(city_choices.keys()),
                    format_func=lambda cid: city_choices[cid],
                )
                reg_pass = st.text_input(t("reg_pass", lang), type="password")
                reg_pass_confirm = st.text_input(t("reg_pass_confirm", lang), type="password")
                reg_submit = st.form_submit_button(t("btn_register", lang), type="primary", width="stretch")

            if reg_submit:
                if reg_pass != reg_pass_confirm:
                    st.error(t("pass_mismatch", lang))
                else:
                    ok, msg = register_user(
                        engine=engine,
                        username=reg_username,
                        password=reg_pass,
                        display_name=reg_display,
                        home_city_id=reg_city,
                    )
                    if ok:
                        st.success(msg)
                        user = authenticate_user(engine, reg_username, reg_pass)
                        if user:
                            st.session_state["user"] = user
                            st.session_state["toasts_shown"] = False
                            st.rerun()
                    else:
                        st.error(msg)


def build_vietnam_map(latest_df: pd.DataFrame, lang: str, theme: str) -> go.Figure:
    """Vẽ bản đồ Việt Nam tương tác tự động đổi nền Sáng / Tối."""
    plot_df = _localize_city_col(latest_df, lang).copy()
    plot_df["marker_size"] = plot_df["us_aqi"].fillna(30).clip(lower=20, upper=200)
    plot_df["hover_text"] = plot_df.apply(
        lambda r: (
            f"<b>{r['city_name']}</b><br>"
            f"US AQI: <b>{r['us_aqi']:.0f}</b> — {classify_us_aqi(r['us_aqi'], lang=lang)[1]}<br>"
            f"PM2.5: {r['pm2_5']:.1f} µg/m³ | PM10: {r['pm10']:.1f} µg/m³<br>"
            f"{r['weather_icon']} {describe_weather_code(r['weather_code'], lang=lang)[0]}<br>"
            f"{'Temp' if lang == 'en' else 'Nhiệt độ'}: {r['temperature_2m']:.1f}°C | "
            f"{'Humidity' if lang == 'en' else 'Độ ẩm'}: {r['relative_humidity_2m']:.0f}%"
        ),
        axis=1,
    )
    tile_style = "carto-darkmatter" if theme == "dark" else "carto-positron"

    if hasattr(px, "scatter_map"):
        fig = px.scatter_map(
            plot_df,
            lat="latitude",
            lon="longitude",
            color="us_aqi",
            size="marker_size",
            size_max=28,
            hover_name="city_name",
            custom_data=["hover_text"],
            color_continuous_scale=[
                (0.0, "#16A34A"),
                (0.25, "#EAB308"),
                (0.5, "#F97316"),
                (0.75, "#EF4444"),
                (1.0, "#9333EA"),
            ],
            range_color=[0, 200],
            zoom=4.7,
            center={"lat": 16.0, "lon": 106.5},
            map_style=tile_style,
            height=470,
        )
    else:
        fig = px.scatter_mapbox(
            plot_df,
            lat="latitude",
            lon="longitude",
            color="us_aqi",
            size="marker_size",
            size_max=28,
            hover_name="city_name",
            custom_data=["hover_text"],
            color_continuous_scale=[
                (0.0, "#16A34A"),
                (0.25, "#EAB308"),
                (0.5, "#F97316"),
                (0.75, "#EF4444"),
                (1.0, "#9333EA"),
            ],
            range_color=[0, 200],
            zoom=4.7,
            center={"lat": 16.0, "lon": 106.5},
            mapbox_style=tile_style,
            height=470,
        )

    fig.update_traces(hovertemplate="%{customdata[0]}<extra></extra>")
    fig.update_layout(
        margin={"r": 0, "t": 10, "l": 0, "b": 0},
        coloraxis_colorbar={"title": "US AQI"},
    )
    return apply_plotly_theme(fig, theme)


def main() -> None:
    engine = get_db_engine()

    if "lang" not in st.session_state:
        st.session_state["lang"] = "vi"
    if "theme" not in st.session_state:
        st.session_state["theme"] = "light"

    # Kiểm tra trạng thái đăng nhập
    user: Dict[str, Any] | None = st.session_state.get("user")
    if not user:
        render_auth_screen(engine)
        return

    # Đọc ngôn ngữ & chế độ sáng/tối hiện tại (cũng cho phép đổi ngay trong thanh bên)
    with st.sidebar:
        lang, theme = render_appearance_controls("sidebar")
        st.divider()

    st.markdown(build_theme_css(theme), unsafe_allow_html=True)

    stats = get_database_stats(engine)
    home_city_id = user.get("home_city_id", "hanoi")
    home_city_name = _display_city_name(home_city_id, lang)

    # Tiêu đề chính đầu trang
    st.markdown(
        f"""
        <div class="hero-banner">
            <h1>{t('hero_title', lang)}</h1>
            <p>{t('hero_sub', lang, name=user['display_name'], city=home_city_name)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not stats or stats.get("weather_rows", 0) == 0:
        st.warning(t("empty_db_warn", lang))
        if st.button(t("btn_first_etl", lang), type="primary"):
            with st.spinner(t("refresh_spinner", lang)):
                summary = run_etl()
            st.cache_data.clear()
            st.success(t("refresh_done", lang, sec=summary["duration_sec"], rows=summary["aqi_rows"]))
            st.rerun()
        return

    cities_df = get_cities(engine)
    city_options = {
        row["city_id"]: (_display_city_name(row["city_id"], lang))
        for _, row in cities_df.iterrows()
    }

    # -----------------------------------------------------------------------
    # Thanh bên trái (Sidebar): Tài khoản, Cài đặt nhắc nhở, Bộ lọc & Cập nhật
    # -----------------------------------------------------------------------
    with st.sidebar:
        st.markdown(
            f"""
            <div class="user-box">
                <div style="font-size:1rem; font-weight:700;">👤 {user['display_name']}</div>
                <div style="font-size:0.82rem; opacity:0.82; margin-top:2px;">
                    @{user['username']} · 📍 {home_city_name}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button(t("btn_logout", lang), width="stretch"):
            logout_user(engine, user["username"])
            st.session_state.pop("user", None)
            st.session_state.pop("toasts_shown", None)
            st.rerun()

        with st.expander(t("pref_expander", lang)):
            pref_city = st.selectbox(
                t("pref_city", lang),
                options=list(city_options.keys()),
                index=list(city_options.keys()).index(home_city_id)
                if home_city_id in city_options
                else 0,
                format_func=lambda cid: city_options[cid],
            )
            pref_aqi = st.slider(
                t("pref_aqi", lang),
                min_value=50,
                max_value=200,
                step=10,
                value=int(user.get("alert_aqi_threshold", 100)),
            )
            pref_rain = st.checkbox(t("pref_rain", lang), value=bool(user.get("alert_rain_enabled", 1)))
            pref_uv = st.checkbox(t("pref_uv", lang), value=bool(user.get("alert_uv_enabled", 1)))
            pref_temp = st.checkbox(t("pref_temp", lang), value=bool(user.get("alert_temp_enabled", 1)))
            if st.button(t("btn_save_pref", lang), type="primary", width="stretch"):
                updated_user = update_user_preferences(
                    engine=engine,
                    username=user["username"],
                    home_city_id=pref_city,
                    alert_aqi_threshold=pref_aqi,
                    alert_rain_enabled=pref_rain,
                    alert_uv_enabled=pref_uv,
                    alert_temp_enabled=pref_temp,
                )
                st.session_state["user"] = updated_user
                st.session_state["toasts_shown"] = False
                st.toast(t("toast_saved", lang))
                st.rerun()

        st.divider()
        st.header(t("filter_header", lang))

        preset_opts = [t("preset_all", lang), t("preset_core", lang), t("preset_custom", lang)]
        preset = st.radio(t("preset_label", lang), options=preset_opts, index=0)
        if preset == preset_opts[0]:
            default_ids = list(city_options.keys())
        elif preset == preset_opts[1]:
            default_ids = [cid for cid in ["hanoi", "danang", "hcm"] if cid in city_options]
        else:
            default_ids = list(city_options.keys())

        selected_city_ids: List[str] = st.multiselect(
            t("select_cities", lang),
            options=list(city_options.keys()),
            default=default_ids,
            format_func=lambda cid: city_options.get(cid, cid),
        )
        if not selected_city_ids:
            st.info(t("select_one_city", lang))
            return

        lookback_days = st.select_slider(
            t("lookback_label", lang),
            options=[3, 7, 14],
            value=14,
            format_func=lambda d: t("lookback_fmt", lang, d=d),
        )
        include_forecast = st.toggle(t("toggle_forecast", lang), value=True)

        st.divider()
        if st.button(t("btn_refresh", lang), width="stretch", type="primary"):
            with st.spinner(t("refresh_spinner", lang)):
                summary = run_etl(past_days=14, forecast_days=3)
                log_user_activity(
                    engine,
                    user["username"],
                    "REFRESH_ETL",
                    f"Cập nhật thủ công từ Web: {summary['weather_rows']} dòng thời tiết, {summary['aqi_rows']} dòng AQI",
                )
            st.cache_data.clear()
            st.session_state["toasts_shown"] = False
            st.success(t("refresh_done", lang, sec=summary["duration_sec"], rows=summary["aqi_rows"]))
            st.rerun()

        st.divider()
        st.caption(t("db_status", lang))
        db_label = t("db_sqlserver", lang) if is_mssql(engine) else f"`{engine.url.drivername}`"
        st.caption(t("db_conn", lang, label=db_label))
        st.caption(t("db_weather_rows", lang, n=stats.get("weather_rows", 0)))
        st.caption(t("db_aqi_rows", lang, n=stats.get("aqi_rows", 0)))
        st.caption(t("db_latest_obs", lang, ts=stats.get("max_obs_ts", "N/A")))

    # -----------------------------------------------------------------------
    # Nhắc nhở thông minh đầu trang & Popup Toast
    # -----------------------------------------------------------------------
    user_reminders = generate_user_reminders(engine, user, horizon_hours=24, lang=lang)

    if not st.session_state.get("toasts_shown", False):
        for rem in user_reminders[:3]:
            st.toast(f"{rem.icon} {rem.title} — {rem.action_tip}")
        st.session_state["toasts_shown"] = True

    with st.expander(
        t("rem_banner", lang, city=home_city_name, n=len(user_reminders)),
        expanded=True,
    ):
        rem_cols = st.columns(min(len(user_reminders), 2))
        for idx, rem in enumerate(user_reminders):
            with rem_cols[idx % len(rem_cols)]:
                render_reminder_card(rem, lang)

    # -----------------------------------------------------------------------
    # Tải dữ liệu phân tích
    # -----------------------------------------------------------------------
    data = load_dashboard_data(lookback_days, tuple(selected_city_ids), include_forecast)
    latest_filtered = _localize_city_col(
        data["latest"][data["latest"]["city_id"].isin(selected_city_ids)].copy(), lang
    )
    ranking_filtered = _localize_city_col(
        data["ranking"][data["ranking"]["city_id"].isin(selected_city_ids)].copy(), lang
    )
    daily_df = _localize_city_col(data["daily"], lang)
    hourly_pattern_df = _localize_city_col(data["hourly_pattern"], lang)
    worst_hours_df = data["worst_hours"]
    ts_df = _localize_city_col(data["timeseries"], lang)
    aqi_dist_df = _localize_city_col(data["aqi_dist"], lang)
    runs_df = data["runs"]

    # -----------------------------------------------------------------------
    # 4 Thẻ KPI nổi bật
    # -----------------------------------------------------------------------
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        if not ranking_filtered.empty:
            worst = ranking_filtered.iloc[0]
            _, _, color, _ = classify_us_aqi(worst["avg_us_aqi"], lang=lang)
            render_kpi_card(
                label=t("kpi_worst", lang, d=lookback_days),
                value=f"{worst['city_name']}",
                subtext=f"AQI: <b>{worst['avg_us_aqi']:.1f}</b> · PM2.5: {worst['avg_pm2_5']:.1f} µg/m³",
                accent=color,
            )
    with col2:
        if not ranking_filtered.empty:
            best = ranking_filtered.iloc[-1]
            _, _, color, _ = classify_us_aqi(best["avg_us_aqi"], lang=lang)
            render_kpi_card(
                label=t("kpi_best", lang, d=lookback_days),
                value=f"{best['city_name']}",
                subtext=f"AQI: <b>{best['avg_us_aqi']:.1f}</b> · PM2.5: {best['avg_pm2_5']:.1f} µg/m³",
                accent=color,
            )
    with col3:
        if not worst_hours_df.empty:
            wh = worst_hours_df.iloc[0]
            best_h = worst_hours_df.iloc[-1]
            render_kpi_card(
                label=t("kpi_worst_hour", lang),
                value=f"{int(wh['obs_hour']):02d}:00",
                subtext=(
                    f"AQI: <b>{wh['avg_us_aqi']:.1f}</b> · "
                    + t("kpi_cleanest_at", lang, h=f"{int(best_h['obs_hour']):02d}", aqi=best_h["avg_us_aqi"])
                ),
                accent="#F97316",
            )
    with col4:
        if not daily_df.empty:
            render_kpi_card(
                label=t("kpi_weather", lang, d=lookback_days),
                value=f"{daily_df['avg_temp_c'].mean():.1f}°C",
                subtext=t(
                    "kpi_hum_rain",
                    lang,
                    hum=daily_df["avg_humidity_pct"].mean(),
                    rain=daily_df["total_precip_mm"].sum(),
                ),
                accent="#0EA5E9",
            )

    st.markdown("")

    # -----------------------------------------------------------------------
    # 7 Tab chính
    # -----------------------------------------------------------------------
    (
        tab_overview,
        tab_indoor,
        tab_reminders,
        tab_aqi,
        tab_weather,
        tab_sql,
        tab_health,
    ) = st.tabs(
        [
            t("tab_overview", lang),
            t("tab_indoor", lang),
            t("tab_reminders", lang),
            t("tab_aqi", lang),
            t("tab_weather", lang),
            t("tab_sql", lang),
            t("tab_health", lang),
        ]
    )

    # =======================================================================
    # TAB 1: TỔNG QUAN & BẢN ĐỒ
    # =======================================================================
    with tab_overview:
        left_col, right_col = st.columns([1.25, 1])

        with left_col:
            st.subheader(t("map_title", lang))
            if not latest_filtered.empty:
                st.plotly_chart(build_vietnam_map(latest_filtered, lang, theme), width="stretch")

        with right_col:
            st.subheader(t("latest_title", lang))
            for _, row in latest_filtered.iterrows():
                _, aqi_label, aqi_color, advice = classify_us_aqi(row["us_aqi"], lang=lang)
                w_desc = describe_weather_code(row["weather_code"], lang=lang)[0]
                st.markdown(
                    f"""
                    <div class="city-card">
                        <div style="display:flex; justify-content:space-between; align-items:center;">
                            <div>
                                <span style="font-size:1.05rem; font-weight:700;">
                                    {row['weather_icon']} {row['city_name']}
                                </span>
                                <span style="font-size:0.8rem; opacity:0.75; margin-left:6px;">
                                    {row['timestamp'][5:16]}
                                </span>
                            </div>
                            <span class="aqi-badge" style="background:{aqi_color};">
                                AQI {row['us_aqi']:.0f} · {aqi_label}
                            </span>
                        </div>
                        <div style="margin-top:0.5rem; font-size:0.88rem;">
                            🌡️ <b>{row['temperature_2m']:.1f}°C</b> ({t('feels_like', lang)} {row['apparent_temperature']:.1f}°C)
                            &nbsp;·&nbsp; 💧 {row['relative_humidity_2m']:.0f}%
                            &nbsp;·&nbsp; 💨 {row['wind_speed_10m']:.1f} km/h
                            &nbsp;·&nbsp; 🌫️ PM2.5: <b>{row['pm2_5']:.1f}</b> µg/m³
                        </div>
                        <div style="margin-top:0.35rem; font-size:0.78rem; opacity:0.78;">
                            {w_desc} — {advice}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        st.subheader(t("rank_table_title", lang))
        if not ranking_filtered.empty:
            col_map = (
                {
                    "city_name": "City",
                    "region": "Region",
                    "total_hours": "Observed Hours",
                    "avg_us_aqi": "Avg US AQI",
                    "max_us_aqi": "Peak US AQI",
                    "avg_pm2_5": "Avg PM2.5 (µg/m³)",
                    "avg_pm10": "Avg PM10 (µg/m³)",
                    "avg_temp_c": "Avg Temp (°C)",
                    "avg_humidity_pct": "Avg Humidity (%)",
                    "unhealthy_hours": "Hours AQI > 100",
                    "unhealthy_pct": "% Unhealthy Hours",
                }
                if lang == "en"
                else {
                    "city_name": "Thành phố",
                    "region": "Khu vực",
                    "total_hours": "Số giờ quan trắc",
                    "avg_us_aqi": "US AQI TB",
                    "max_us_aqi": "US AQI Đỉnh",
                    "avg_pm2_5": "PM2.5 TB (µg/m³)",
                    "avg_pm10": "PM10 TB (µg/m³)",
                    "avg_temp_c": "Nhiệt độ TB (°C)",
                    "avg_humidity_pct": "Độ ẩm TB (%)",
                    "unhealthy_hours": "Số giờ AQI > 100",
                    "unhealthy_pct": "% Giờ vượt ngưỡng",
                }
            )
            st.dataframe(
                ranking_filtered.rename(columns=col_map).drop(columns=["city_id", "max_pm2_5"]),
                width="stretch",
                hide_index=True,
            )

    # =======================================================================
    # TAB 2: DỰ ĐOÁN TRONG NHÀ & TÍNH NĂNG ĐỘC QUYỀN
    # =======================================================================
    with tab_indoor:
        st.subheader(t("indoor_title", lang))
        st.caption(t("indoor_sub", lang))

        lbl_key = "label_en" if lang == "en" else "label"
        desc_key = "desc_en" if lang == "en" else "desc"

        p1, p2, p3, p4 = st.columns(4)
        with p1:
            sim_city_id = st.selectbox(
                t("sim_city", lang),
                options=list(city_options.keys()),
                index=list(city_options.keys()).index(home_city_id)
                if home_city_id in city_options
                else 0,
                format_func=lambda cid: city_options[cid],
                key="indoor_city",
            )
        with p2:
            house_type = st.selectbox(
                t("house_type", lang),
                options=list(HOUSE_PROFILES.keys()),
                index=1,
                format_func=lambda k: HOUSE_PROFILES[k][lbl_key],
            )
        with p3:
            window_mode = st.selectbox(
                t("window_mode", lang),
                options=list(WINDOW_MODES.keys()),
                index=1,
                format_func=lambda k: WINDOW_MODES[k][lbl_key],
            )
        with p4:
            traffic_level = st.selectbox(
                t("traffic_level", lang),
                options=list(TRAFFIC_EXPOSURE.keys()),
                index=1,
                format_func=lambda k: TRAFFIC_EXPOSURE[k][lbl_key],
            )

        cooking_on = st.checkbox(t("cooking_chk", lang), value=True)
        st.info(t("house_note", lang, desc=HOUSE_PROFILES[house_type][desc_key]))

        sim_source_df = get_city_next_hours(engine, city_id=sim_city_id, horizon_hours=48)
        sim_df = simulate_indoor_environment(
            hourly_df=sim_source_df,
            house_type=house_type,
            window_mode=window_mode,
            traffic_level=traffic_level,
            cooking_activity=cooking_on,
        )

        if not sim_df.empty:
            now_sim = sim_df.iloc[0]
            insights = compute_lifestyle_insights(sim_df, lang=lang)
            temp_diff = float(now_sim["indoor_temp_c"] - now_sim["temperature_2m"])
            diff_sign = "+" if temp_diff >= 0 else ""
            _, in_aqi_label, in_aqi_color, _ = classify_us_aqi(now_sim["indoor_us_aqi"], lang=lang)

            ic1, ic2, ic3, ic4 = st.columns(4)
            with ic1:
                render_kpi_card(
                    label=t("kpi_in_temp", lang),
                    value=f"{now_sim['indoor_temp_c']:.1f}°C",
                    subtext=t("kpi_out_temp", lang, t=now_sim["temperature_2m"], sign=diff_sign, diff=temp_diff),
                    accent="#EA580C",
                )
            with ic2:
                render_kpi_card(
                    label=t("kpi_in_aqi", lang),
                    value=f"AQI {now_sim['indoor_us_aqi']:.0f}",
                    subtext=t(
                        "kpi_in_aqi_sub",
                        lang,
                        cat=in_aqi_label,
                        pm=now_sim["indoor_pm2_5"],
                        hepa=now_sim["indoor_pm2_5_hepa"],
                    ),
                    accent=in_aqi_color,
                )
            with ic3:
                render_kpi_card(
                    label=t("kpi_cigs", lang),
                    value=t("kpi_cigs_val", lang, c=insights.cigs_indoor_no_purifier),
                    subtext=t("kpi_cigs_sub", lang, out=insights.cigs_outdoor, hepa=insights.cigs_indoor_hepa),
                    accent="#9333EA",
                )
            with ic4:
                render_kpi_card(
                    label=t("kpi_in_hum", lang),
                    value=f"{now_sim['indoor_humidity_pct']:.0f}%",
                    subtext=f"{insights.mold_risk_level}",
                    accent="#0284C7",
                )

            st.markdown("")
            g1, g2 = st.columns(2)
            with g1:
                st.subheader(t("chart_in_temp", lang))
                fig_in_temp = go.Figure()
                fig_in_temp.add_trace(
                    go.Scatter(
                        x=sim_df["timestamp"],
                        y=sim_df["temperature_2m"],
                        mode="lines",
                        name=t("lbl_out_temp", lang),
                        line={"color": "#0EA5E9", "width": 2, "dash": "dot"},
                    )
                )
                fig_in_temp.add_trace(
                    go.Scatter(
                        x=sim_df["timestamp"],
                        y=sim_df["indoor_temp_c"],
                        mode="lines",
                        name=t("lbl_in_temp", lang),
                        line={"color": "#EA580C", "width": 2.8},
                    )
                )
                fig_in_temp.update_layout(
                    xaxis_title=t("axis_time", lang),
                    yaxis_title=t("axis_temp", lang),
                    hovermode="x unified",
                    height=340,
                    margin={"t": 15, "b": 10},
                )
                st.plotly_chart(apply_plotly_theme(fig_in_temp, theme), width="stretch")

            with g2:
                st.subheader(t("chart_in_pm", lang))
                fig_in_pm = go.Figure()
                fig_in_pm.add_trace(
                    go.Scatter(
                        x=sim_df["timestamp"],
                        y=sim_df["pm2_5"],
                        mode="lines",
                        name=t("lbl_out_pm", lang),
                        line={"color": "#94A3B8", "width": 1.8, "dash": "dot"},
                    )
                )
                fig_in_pm.add_trace(
                    go.Scatter(
                        x=sim_df["timestamp"],
                        y=sim_df["indoor_pm2_5"],
                        mode="lines",
                        name=t("lbl_in_pm", lang),
                        line={"color": "#DC2626", "width": 2.8},
                    )
                )
                fig_in_pm.add_trace(
                    go.Scatter(
                        x=sim_df["timestamp"],
                        y=sim_df["indoor_pm2_5_hepa"],
                        mode="lines",
                        name=t("lbl_hepa_pm", lang),
                        line={"color": "#16A34A", "width": 2.2, "dash": "dash"},
                    )
                )
                fig_in_pm.add_hline(
                    y=15,
                    line_dash="dot",
                    line_color="#16A34A",
                    annotation_text=t("who_line", lang),
                )
                fig_in_pm.update_layout(
                    xaxis_title=t("axis_time", lang),
                    yaxis_title="PM2.5 (µg/m³)",
                    hovermode="x unified",
                    height=340,
                    margin={"t": 15, "b": 10},
                )
                st.plotly_chart(apply_plotly_theme(fig_in_pm, theme), width="stretch")

            st.divider()
            st.subheader(t("exclusive_title", lang))

            u1, u2 = st.columns(2)
            with u1:
                st.markdown(
                    f"""
                    <div class="reminder-card reminder-success">
                        <div class="reminder-title">{t('vent_title', lang, w=insights.best_vent_window)}</div>
                        <div class="reminder-msg">{insights.best_vent_reason}</div>
                        <div class="reminder-tip">🚫 {insights.avoid_vent_window}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f"""
                    <div class="reminder-card reminder-info">
                        <div class="reminder-title">{t('exercise_title', lang, w=insights.best_exercise_window)}</div>
                        <div class="reminder-msg">{insights.best_exercise_detail}</div>
                        <div class="reminder-tip">{t('exercise_tip', lang)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with u2:
                laundry_css = (
                    "reminder-success"
                    if insights.laundry_score >= 70
                    else ("reminder-warning" if insights.laundry_score >= 40 else "reminder-danger")
                )
                st.markdown(
                    f"""
                    <div class="reminder-card {laundry_css}">
                        <div class="reminder-title">{t('laundry_title', lang, score=insights.laundry_score, label=insights.laundry_label)}</div>
                        <div class="reminder-msg">{t('laundry_dry', lang, hrs=insights.est_dry_hours)}</div>
                        <div class="reminder-tip">💡 {insights.laundry_advice}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                mold_css = (
                    "reminder-danger"
                    if "🔴" in insights.mold_risk_level
                    else ("reminder-warning" if "🟡" in insights.mold_risk_level else "reminder-success")
                )
                st.markdown(
                    f"""
                    <div class="reminder-card {mold_css}">
                        <div class="reminder-title">{t('mold_title', lang, lvl=insights.mold_risk_level)}</div>
                        <div class="reminder-msg">{insights.mold_risk_advice}</div>
                        <div class="reminder-tip">{t('mold_tip', lang)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            with st.expander(t("science_expander", lang)):
                if lang == "en":
                    st.markdown(
                        """
                        - **Indoor Temperature Model** uses a first-order RC thermal lag equation combining wall/roof heat transfer speed, daytime solar gain (`uv_index`), and internal household heat.
                        - **Indoor PM2.5 Model** uses an Indoor/Outdoor infiltration mass-balance ratio ($I/O \\in [0.45, 0.96]$) adjusted by building type, window state, traffic proximity, and optional cooking spikes.
                        - **Passive Cigarette Equivalence** applies the **Berkeley Earth** rule: breathing an average of `22 µg/m³` of PM2.5 over 24 hours carries roughly the same health risk as smoking **1 cigarette/day**.
                        """
                    )
                else:
                    st.markdown(
                        """
                        - **Ước lượng nhiệt độ trong nhà** dùng mô hình trễ nhiệt bậc nhất (RC Thermal Lag): tính độ chậm truyền nhiệt qua tường/mái kết hợp bức xạ mặt trời ban ngày (`uv_index`) và nhiệt sinh hoạt nội bộ.
                        - **Ước lượng mật độ bụi mịn PM2.5 trong nhà** dùng mô hình cân bằng khối lượng thấm khí (Indoor/Outdoor Infiltration Ratio $I/O \\in [0.45, 0.96]$) theo loại nhà, cửa sổ, giao thông và bụi nấu ăn.
                        - **Quy đổi số điếu thuốc lá thụ động** áp dụng nghiên cứu của **Berkeley Earth**: hít trung bình `22 µg/m³` PM2.5 trong 24 giờ tương đương hút **1 điếu thuốc lá/ngày**.
                        """
                    )

    # =======================================================================
    # TAB 3: NHẮC NHỞ & LỊCH TRÌNH 24H
    # =======================================================================
    with tab_reminders:
        st.subheader(t("rem24_title", lang))
        check_city_id = st.selectbox(
            t("rem24_city", lang),
            options=list(city_options.keys()),
            index=list(city_options.keys()).index(home_city_id)
            if home_city_id in city_options
            else 0,
            format_func=lambda cid: city_options[cid],
        )
        check_city_name = city_options[check_city_id]
        next_24h_df = get_city_next_hours(engine, city_id=check_city_id, horizon_hours=24)
        aqi_th = int(user.get("alert_aqi_threshold", 100))

        city_reminders = build_reminders_from_frame(
            df=next_24h_df,
            city_name=check_city_name,
            aqi_threshold=aqi_th,
            rain_enabled=bool(user.get("alert_rain_enabled", 1)),
            uv_enabled=bool(user.get("alert_uv_enabled", 1)),
            temp_enabled=bool(user.get("alert_temp_enabled", 1)),
            lang=lang,
        )

        for rem in city_reminders:
            render_reminder_card(rem, lang)

        if not next_24h_df.empty:
            st.subheader(t("rem24_table", lang, city=check_city_name))
            schedule_df = next_24h_df.copy()
            col_time = "Time" if lang == "en" else "Thời điểm"
            col_w = "Weather" if lang == "en" else "Thời tiết"
            col_act = "Action Reminder" if lang == "en" else "Nhắc nhở cần chuẩn bị"
            schedule_df[col_time] = schedule_df["timestamp"].str.slice(5, 16)
            schedule_df[col_w] = schedule_df.apply(
                lambda r: f"{r['weather_icon'] or ''} {describe_weather_code(r['weather_code'], lang=lang)[0]}",
                axis=1,
            )
            schedule_df[col_act] = schedule_df.apply(
                lambda r: _hourly_action_badge(r, aqi_th, lang), axis=1
            )
            rename_sched = (
                {
                    "temperature_2m": "Temp (°C)",
                    "precipitation": "Rain (mm)",
                    "us_aqi": "US AQI",
                    "uv_index": "UV Index",
                }
                if lang == "en"
                else {
                    "temperature_2m": "Nhiệt độ (°C)",
                    "precipitation": "Lượng mưa (mm)",
                    "us_aqi": "US AQI",
                    "uv_index": "Tia UV",
                }
            )
            st.dataframe(
                schedule_df[
                    [col_time, col_w, "temperature_2m", "precipitation", "us_aqi", "uv_index", col_act]
                ].rename(columns=rename_sched),
                width="stretch",
                hide_index=True,
            )

        st.divider()
        st.subheader(t("tg_title", lang))
        formatted_msg = format_reminders_text(
            city_name=check_city_name,
            reminders=city_reminders,
            display_name=user["display_name"],
            lang=lang,
        )
        msg_col, tg_col = st.columns([1.15, 1])
        with msg_col:
            st.text_area(t("tg_msg_label", lang), value=formatted_msg, height=220)
        with tg_col:
            st.caption(t("tg_caption", lang))
            tg_token = st.text_input("Telegram Bot Token", type="password", placeholder="123456:ABC-DEF...")
            tg_chat_id = st.text_input("Telegram Chat ID", placeholder="987654321")
            if st.button(t("btn_send_tg", lang), width="stretch"):
                ok, res_msg = send_telegram_alert(tg_token, tg_chat_id, formatted_msg)
                if ok:
                    st.success(res_msg)
                else:
                    st.error(res_msg)

    # =======================================================================
    # TAB 4: CHẤT LƯỢNG KHÔNG KHÍ (AQI)
    # =======================================================================
    with tab_aqi:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader(t("aqi_rank_title", lang))
            if not ranking_filtered.empty:
                fig_rank = px.bar(
                    ranking_filtered.sort_values("avg_us_aqi", ascending=True),
                    x="avg_us_aqi",
                    y="city_name",
                    orientation="h",
                    color="avg_us_aqi",
                    text="avg_us_aqi",
                    color_continuous_scale=[
                        (0.0, "#16A34A"),
                        (0.35, "#EAB308"),
                        (0.65, "#F97316"),
                        (1.0, "#EF4444"),
                    ],
                    range_color=[0, 180],
                    labels={"avg_us_aqi": t("axis_aqi", lang), "city_name": t("axis_city", lang)},
                    height=360,
                )
                fig_rank.add_vline(x=50, line_dash="dot", line_color="#16A34A", annotation_text="50")
                fig_rank.add_vline(x=100, line_dash="dash", line_color="#F97316", annotation_text="100")
                fig_rank.update_traces(texttemplate="%{text:.1f}", textposition="outside")
                fig_rank.update_layout(coloraxis_showscale=False, margin={"t": 20, "b": 10})
                st.plotly_chart(apply_plotly_theme(fig_rank, theme), width="stretch")

        with c2:
            st.subheader(t("aqi_dist_title", lang))
            if not aqi_dist_df.empty:
                dist_plot = aqi_dist_df.copy()
                if lang == "en":
                    en_cat_map = {
                        "Tốt": "Good",
                        "Trung bình": "Moderate",
                        "Kém (nhóm nhạy cảm)": "Unhealthy for Sensitive",
                        "Xấu": "Unhealthy",
                        "Rất xấu": "Very Unhealthy",
                        "Nguy hại": "Hazardous",
                    }
                    dist_plot["aqi_category"] = dist_plot["aqi_category"].replace(en_cat_map)
                cat_order = (
                    ["Good", "Moderate", "Unhealthy for Sensitive", "Unhealthy", "Very Unhealthy", "Hazardous"]
                    if lang == "en"
                    else ["Tốt", "Trung bình", "Kém (nhóm nhạy cảm)", "Xấu", "Rất xấu", "Nguy hại"]
                )
                fig_dist = px.bar(
                    dist_plot,
                    x="city_name",
                    y="hours_count",
                    color="aqi_category",
                    barmode="stack",
                    color_discrete_map=AQI_CATEGORY_COLORS,
                    category_orders={"aqi_category": cat_order},
                    labels={
                        "city_name": t("axis_city", lang),
                        "hours_count": t("axis_hours_cnt", lang),
                        "aqi_category": t("axis_aqi_cat", lang),
                    },
                    height=360,
                )
                fig_dist.update_layout(margin={"t": 20, "b": 10}, legend_title_text=t("axis_aqi_cat", lang))
                st.plotly_chart(apply_plotly_theme(fig_dist, theme), width="stretch")

        st.subheader(t("aqi_daily_title", lang))
        metric_labels = (
            {"avg_us_aqi": "Daily Avg US AQI", "avg_pm2_5": "PM2.5 (µg/m³)", "avg_pm10": "PM10 (µg/m³)"}
            if lang == "en"
            else {"avg_us_aqi": "US AQI trung bình ngày", "avg_pm2_5": "Bụi mịn PM2.5 (µg/m³)", "avg_pm10": "Bụi PM10 (µg/m³)"}
        )
        metric_choice = st.radio(
            t("aqi_metric_radio", lang),
            options=list(metric_labels.keys()),
            format_func=lambda m: metric_labels[m],
            horizontal=True,
        )
        if not daily_df.empty:
            fig_daily = px.line(
                daily_df,
                x="obs_date",
                y=metric_choice,
                color="city_name",
                markers=True,
                labels={
                    "obs_date": t("axis_date", lang),
                    metric_choice: metric_labels[metric_choice],
                    "city_name": t("axis_city", lang),
                },
                height=380,
            )
            if metric_choice == "avg_us_aqi":
                fig_daily.add_hline(y=100, line_dash="dash", line_color="#F97316", annotation_text="100")
            elif metric_choice == "avg_pm2_5":
                fig_daily.add_hline(y=15, line_dash="dot", line_color="#16A34A", annotation_text=t("who_line", lang))
            fig_daily.update_layout(margin={"t": 20, "b": 10}, hovermode="x unified")
            st.plotly_chart(apply_plotly_theme(fig_daily, theme), width="stretch")

        st.subheader(t("aqi_hour_title", lang))
        h1, h2 = st.columns([1.15, 1])
        with h1:
            if not hourly_pattern_df.empty:
                fig_hour = px.line(
                    hourly_pattern_df,
                    x="obs_hour",
                    y="avg_us_aqi",
                    color="city_name",
                    markers=True,
                    labels={
                        "obs_hour": t("axis_hour", lang),
                        "avg_us_aqi": t("axis_aqi", lang),
                        "city_name": t("axis_city", lang),
                    },
                    height=350,
                )
                fig_hour.update_xaxes(dtick=2)
                fig_hour.update_layout(margin={"t": 15, "b": 10}, hovermode="x unified")
                st.plotly_chart(apply_plotly_theme(fig_hour, theme), width="stretch")
        with h2:
            if not hourly_pattern_df.empty:
                pivot_heat = hourly_pattern_df.pivot(
                    index="city_name", columns="obs_hour", values="avg_us_aqi"
                )
                fig_heat = px.imshow(
                    pivot_heat,
                    color_continuous_scale="YlOrRd",
                    labels={"x": t("axis_hour", lang), "y": t("axis_city", lang), "color": "US AQI"},
                    aspect="auto",
                    height=350,
                )
                fig_heat.update_layout(margin={"t": 15, "b": 10})
                st.plotly_chart(apply_plotly_theme(fig_heat, theme), width="stretch")

    # =======================================================================
    # TAB 5: THỜI TIẾT & DỰ BÁO 3 NGÀY
    # =======================================================================
    with tab_weather:
        st.subheader(t("weather_temp_title", lang))
        if not ts_df.empty:
            fig_temp = go.Figure()
            for city_name, group in ts_df.groupby("city_name"):
                obs_part = group[group["is_forecast"] == 0]
                fc_part = group[group["is_forecast"] == 1]
                if not obs_part.empty:
                    fig_temp.add_trace(
                        go.Scatter(
                            x=obs_part["timestamp"],
                            y=obs_part["temperature_2m"],
                            mode="lines",
                            name=f"{city_name} ({t('obs_suffix', lang)})",
                            line={"width": 2.2},
                        )
                    )
                if include_forecast and not fc_part.empty:
                    fc_plot = pd.concat([obs_part.iloc[[-1]], fc_part], ignore_index=True) if not obs_part.empty else fc_part
                    fig_temp.add_trace(
                        go.Scatter(
                            x=fc_plot["timestamp"],
                            y=fc_plot["temperature_2m"],
                            mode="lines",
                            name=f"{city_name} ({t('fc_suffix', lang)})",
                            line={"width": 2, "dash": "dot"},
                        )
                    )
            fig_temp.update_layout(
                xaxis_title=t("axis_time", lang),
                yaxis_title=t("axis_temp", lang),
                hovermode="x unified",
                height=390,
                margin={"t": 20, "b": 10},
            )
            st.plotly_chart(apply_plotly_theme(fig_temp, theme), width="stretch")

        w1, w2 = st.columns(2)
        with w1:
            st.subheader(t("weather_rain_title", lang))
            if not daily_df.empty:
                fig_rain = px.bar(
                    daily_df,
                    x="obs_date",
                    y="total_precip_mm",
                    color="city_name",
                    barmode="group",
                    labels={
                        "obs_date": t("axis_date", lang),
                        "total_precip_mm": t("axis_rain", lang),
                        "city_name": t("axis_city", lang),
                    },
                    height=350,
                )
                fig_rain.update_layout(margin={"t": 15, "b": 10})
                st.plotly_chart(apply_plotly_theme(fig_rain, theme), width="stretch")

        with w2:
            st.subheader(t("weather_corr_title", lang))
            obs_only = ts_df[ts_df["is_forecast"] == 0].dropna(subset=["pm2_5"])
            factor_labels = (
                {
                    "wind_speed_10m": "Wind Speed (km/h)",
                    "relative_humidity_2m": "Relative Humidity (%)",
                    "temperature_2m": "Temperature (°C)",
                    "surface_pressure": "Surface Pressure (hPa)",
                }
                if lang == "en"
                else {
                    "wind_speed_10m": "Tốc độ gió (km/h)",
                    "relative_humidity_2m": "Độ ẩm tương đối (%)",
                    "temperature_2m": "Nhiệt độ (°C)",
                    "surface_pressure": "Áp suất khí quyển (hPa)",
                }
            )
            x_factor = st.selectbox(
                t("weather_factor", lang),
                options=list(factor_labels.keys()),
                format_func=lambda k: factor_labels[k],
            )
            if not obs_only.empty:
                corr_val = obs_only[[x_factor, "pm2_5"]].corr().iloc[0, 1]
                fig_corr = px.scatter(
                    obs_only,
                    x=x_factor,
                    y="pm2_5",
                    color="city_name",
                    opacity=0.65,
                    labels={
                        x_factor: factor_labels[x_factor],
                        "pm2_5": "PM2.5 (µg/m³)",
                        "city_name": t("axis_city", lang),
                    },
                    title=t("weather_corr_r", lang, r=corr_val),
                    height=315,
                )
                fig_corr.update_layout(margin={"t": 40, "b": 10})
                st.plotly_chart(apply_plotly_theme(fig_corr, theme), width="stretch")

        if include_forecast:
            fc_df = ts_df[ts_df["is_forecast"] == 1]
            if not fc_df.empty:
                st.subheader(t("weather_fc_title", lang))
                fc_cols = (
                    {
                        "obs_date": "Forecast Date",
                        "city_name": "City",
                        "min_temp": "Min Temp (°C)",
                        "max_temp": "Max Temp (°C)",
                        "total_precip": "Total Rain (mm)",
                        "avg_aqi": "Avg Forecast AQI",
                        "max_aqi": "Peak Forecast AQI",
                    }
                    if lang == "en"
                    else {
                        "obs_date": "Ngày dự báo",
                        "city_name": "Thành phố",
                        "min_temp": "Nhiệt độ thấp nhất (°C)",
                        "max_temp": "Nhiệt độ cao nhất (°C)",
                        "total_precip": "Tổng mưa dự báo (mm)",
                        "avg_aqi": "AQI TB dự báo",
                        "max_aqi": "AQI đỉnh dự báo",
                    }
                )
                fc_summary = (
                    fc_df.groupby(["obs_date", "city_name"], as_index=False)
                    .agg(
                        min_temp=("temperature_2m", "min"),
                        max_temp=("temperature_2m", "max"),
                        total_precip=("precipitation", "sum"),
                        avg_aqi=("us_aqi", "mean"),
                        max_aqi=("us_aqi", "max"),
                    )
                    .round(1)
                    .rename(columns=fc_cols)
                )
                st.dataframe(fc_summary, width="stretch", hide_index=True)

    # =======================================================================
    # TAB 6: TRÌNH CHẠY SQL & XUẤT DỮ LIỆU
    # =======================================================================
    with tab_sql:
        st.subheader(t("sql_title", lang))
        curated_queries = get_curated_sql_queries(lang)
        selected_preset = st.selectbox(t("sql_preset", lang), options=list(curated_queries.keys()))
        sql_input = st.text_area(t("sql_input", lang), value=curated_queries[selected_preset], height=210)

        if st.button(t("btn_run_sql", lang), type="primary"):
            cleaned = sql_input.strip().lstrip("(")
            upper_sql = cleaned.upper()
            forbidden = ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER ", "TRUNCATE ", "ATTACH ", "PRAGMA ")
            if not (upper_sql.startswith("SELECT") or upper_sql.startswith("WITH")) or any(
                kw in upper_sql for kw in forbidden
            ):
                st.error(t("sql_readonly_err", lang))
            else:
                try:
                    with engine.connect() as conn:
                        sql_result = pd.read_sql_query(text(sql_input), conn)
                    st.success(t("sql_ok", lang, n=len(sql_result)))
                    st.dataframe(sql_result, width="stretch", hide_index=True)
                except Exception as exc:
                    st.error(f"SQL Error: {exc}")

        st.divider()
        st.subheader(t("export_title", lang))
        csv_bytes = ts_df.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            label=t("btn_download_csv", lang, n=len(ts_df)),
            data=csv_bytes,
            file_name=f"thoi_tiet_aqi_viet_nam_{lookback_days}ngay.csv",
            mime="text/csv",
        )

        with st.expander(t("view_sql_file", lang)):
            sql_file = SQL_DIR / ("analytics_queries_sqlserver.sql" if is_mssql(engine) else "analytics_queries.sql")
            if sql_file.exists():
                st.code(sql_file.read_text(encoding="utf-8"), language="sql")

    # =======================================================================
    # TAB 7: GIÁM SÁT HỆ THỐNG & NHẬT KÝ HOẠT ĐỘNG
    # =======================================================================
    with tab_health:
        st.subheader(t("etl_runs_title", lang))
        m1, m2, m3, m4 = st.columns(4)
        m1.metric(t("m_cities", lang), stats.get("total_cities", 0))
        m2.metric(t("m_weather", lang), f"{stats.get('weather_rows', 0):,}")
        m3.metric(t("m_aqi", lang), f"{stats.get('aqi_rows', 0):,}")
        m4.metric(t("m_runs", lang), stats.get("total_runs", 0))

        st.caption(
            t(
                "coverage_caption",
                lang,
                min_ts=stats.get("min_obs_ts", "N/A"),
                max_ts=stats.get("max_obs_ts", "N/A"),
                fc_ts=stats.get("max_forecast_ts", "N/A"),
            )
        )

        if not runs_df.empty:
            display_runs = runs_df.copy()
            display_runs["status"] = display_runs["status"].replace(
                {"SUCCESS": "✅ Success", "FAILED": "❌ Failed"}
                if lang == "en"
                else {"SUCCESS": "✅ Thành công", "FAILED": "❌ Thất bại"}
            )
            run_cols_map = (
                {
                    "run_id": "Run ID",
                    "started_at": "Started At",
                    "finished_at": "Finished At",
                    "duration_sec": "Duration (s)",
                    "status": "Status",
                    "cities_processed": "Cities",
                    "weather_rows": "Weather Rows",
                    "aqi_rows": "AQI Rows",
                    "error_message": "Error",
                }
                if lang == "en"
                else {
                    "run_id": "Mã lượt chạy",
                    "started_at": "Thời điểm bắt đầu",
                    "finished_at": "Thời điểm kết thúc",
                    "duration_sec": "Thời lượng (giây)",
                    "status": "Trạng thái",
                    "cities_processed": "Số thành phố",
                    "weather_rows": "Dòng Thời tiết",
                    "aqi_rows": "Dòng AQI",
                    "error_message": "Chi tiết lỗi (nếu có)",
                }
            )
            st.dataframe(display_runs.rename(columns=run_cols_map), width="stretch", hide_index=True)

        st.divider()
        st.subheader(t("activity_title", lang))
        activity_df = get_user_activity_logs(engine, limit=30)
        if not activity_df.empty:
            action_labels = (
                {
                    "REGISTER": "📝 Register",
                    "LOGIN": "🔑 Login",
                    "LOGOUT": "🚪 Logout",
                    "UPDATE_PREFERENCES": "⚙️ Update Settings",
                    "REFRESH_ETL": "🔄 Refresh ETL",
                }
                if lang == "en"
                else {
                    "REGISTER": "📝 Đăng ký",
                    "LOGIN": "🔑 Đăng nhập",
                    "LOGOUT": "🚪 Đăng xuất",
                    "UPDATE_PREFERENCES": "⚙️ Đổi cài đặt",
                    "REFRESH_ETL": "🔄 Cập nhật ETL",
                }
            )
            act_cols_map = (
                {
                    "log_id": "Log ID",
                    "username": "Username",
                    "action": "Action",
                    "details": "Details",
                    "created_at": "Timestamp (UTC+7)",
                }
                if lang == "en"
                else {
                    "log_id": "Mã nhật ký",
                    "username": "Tài khoản",
                    "action": "Hành động",
                    "details": "Chi tiết",
                    "created_at": "Thời điểm (UTC+7)",
                }
            )
            display_act = activity_df.copy()
            display_act["action"] = display_act["action"].replace(action_labels)
            st.dataframe(display_act.rename(columns=act_cols_map), width="stretch", hide_index=True)
        else:
            st.info(t("no_activity", lang))


if __name__ == "__main__":
    main()
