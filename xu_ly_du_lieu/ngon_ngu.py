"""Bộ từ điển đa ngôn ngữ (Tiếng Việt / Tiếng Anh) và giao diện Sáng / Tối cho Dashboard."""

from __future__ import annotations

from typing import Any, Dict

import plotly.graph_objects as go

# ---------------------------------------------------------------------------
# Bộ văn bản song ngữ Việt (vi) / Anh (en)
# ---------------------------------------------------------------------------
TEXTS: Dict[str, Dict[str, str]] = {
    "vi": {
        "page_title": "Dự Báo Thời Tiết & AQI Việt Nam",
        "lang_label": "🌐 Ngôn ngữ",
        "theme_label": "🎨 Giao diện",
        "theme_light": "☀️ Sáng",
        "theme_dark": "🌙 Tối",
        # Màn hình đăng nhập / đăng ký
        "auth_title": "🌤️ Thời Tiết & AQI Việt Nam",
        "auth_subtitle": "Đăng nhập để nhận dự đoán trong nhà và nhắc nhở thời tiết cá nhân hóa theo thành phố của bạn",
        "tab_login": "🔑 Đăng nhập",
        "tab_register": "📝 Đăng ký tài khoản mới",
        "username": "Tên đăng nhập",
        "username_ph": "Ví dụ: demo",
        "password": "Mật khẩu",
        "password_ph": "Nhập mật khẩu...",
        "btn_login": "Đăng nhập",
        "login_err": "Tên đăng nhập hoặc mật khẩu chưa chính xác. Vui lòng thử lại.",
        "demo_hint": "💡 **Tài khoản dùng thử có sẵn:** Tên đăng nhập `demo` · Mật khẩu `demo123`",
        "btn_demo": "⚡ Vào nhanh bằng tài khoản Demo",
        "display_name": "Tên hiển thị",
        "display_name_ph": "Ví dụ: Minh Anh",
        "reg_username_ph": "Viết liền không dấu, tối thiểu 3 ký tự",
        "reg_city": "Thành phố bạn đang sống (để nhận nhắc nhở thời tiết)",
        "reg_pass": "Mật khẩu (tối thiểu 6 ký tự)",
        "reg_pass_confirm": "Nhập lại mật khẩu",
        "btn_register": "Tạo tài khoản",
        "pass_mismatch": "Mật khẩu nhập lại chưa khớp.",
        # Tiêu đề & Thanh bên
        "hero_title": "🌤️ Bảng Theo Dõi Thời Tiết & Chất Lượng Không Khí (AQI) Việt Nam",
        "hero_sub": "Xin chào <b>{name}</b> · Thành phố theo dõi chính: <b>{city}</b> · Nguồn Open-Meteo",
        "btn_logout": "🚪 Đăng xuất",
        "pref_expander": "🔔 Cài đặt nhắc nhở cá nhân",
        "pref_city": "Thành phố nhận nhắc nhở",
        "pref_aqi": "Nhắc đeo khẩu trang khi US AQI ≥",
        "pref_rain": "☔ Nhắc mang áo mưa / ô khi sắp mưa",
        "pref_uv": "🕶️ Nhắc chống nắng khi tia UV cao",
        "pref_temp": "🧥 Nhắc áo khoác / chống nắng nóng",
        "btn_save_pref": "💾 Lưu cài đặt nhắc nhở",
        "toast_saved": "✅ Đã lưu cài đặt nhắc nhở cá nhân!",
        "filter_header": "🎛️ Bộ lọc phân tích",
        "preset_label": "Chọn nhanh nhóm thành phố",
        "preset_all": "Tất cả 6 thành phố",
        "preset_core": "3 thành phố chính (HN, ĐN, HCM)",
        "preset_custom": "Tùy chọn",
        "select_cities": "Chọn thành phố phân tích",
        "select_one_city": "Vui lòng chọn ít nhất 1 thành phố.",
        "lookback_label": "Khoảng thời gian lịch sử",
        "lookback_fmt": "{d} ngày gần nhất",
        "toggle_forecast": "Hiển thị dự báo 3 ngày tới",
        "btn_refresh": "🔄 Cập nhật dữ liệu mới nhất",
        "refresh_spinner": "Đang gọi Open-Meteo & cập nhật trực tiếp vào cơ sở dữ liệu...",
        "refresh_done": "Đã cập nhật xong trong {sec} giây ({rows:,} dòng AQI).",
        "db_status": "📊 **Trạng thái cơ sở dữ liệu**",
        "db_conn": "• Kết nối: {label}",
        "db_sqlserver": "🟢 SQL Server (`VN_Weather_AQI` — ghi trực tiếp)",
        "db_weather_rows": "• Dữ liệu thời tiết: **{n:,}** bản ghi",
        "db_aqi_rows": "• Dữ liệu AQI: **{n:,}** bản ghi",
        "db_latest_obs": "• Quan trắc mới nhất: `{ts}`",
        "empty_db_warn": "Cơ sở dữ liệu hiện chưa có dữ liệu. Nhấn nút bên dưới để chạy ETL lấy dữ liệu từ Open-Meteo.",
        "btn_first_etl": "🚀 Chạy ETL lần đầu (lấy dữ liệu 14 ngày + dự báo 3 ngày)",
        # Nhắc nhở đầu trang & 4 thẻ KPI
        "rem_banner": "🔔 Nhắc nhở thời tiết & sức khỏe 12 giờ tới tại {city} ({n} mục)",
        "tip_prefix": "💡 Gợi ý:",
        "kpi_worst": "Ô nhiễm nhất ({d} ngày)",
        "kpi_best": "Trong lành nhất ({d} ngày)",
        "kpi_worst_hour": "Khung giờ ô nhiễm tệ nhất",
        "kpi_weather": "Thời tiết TB ({d} ngày)",
        "kpi_cleanest_at": "Sạch nhất lúc {h}:00 ({aqi:.1f})",
        "kpi_hum_rain": "Độ ẩm TB: <b>{hum:.0f}%</b> · Tổng mưa: {rain:.1f} mm",
        # 7 Tab chính
        "tab_overview": "🗺️ Tổng quan & Bản đồ",
        "tab_indoor": "🏠 Trong nhà & Tính năng Độc quyền",
        "tab_reminders": "🔔 Nhắc nhở & Lịch trình 24h",
        "tab_aqi": "🌫️ Chất lượng không khí (AQI)",
        "tab_weather": "🌤️ Thời tiết & Dự báo 3 ngày",
        "tab_sql": "🧮 Trình chạy SQL & Xuất dữ liệu",
        "tab_health": "⚙️ Giám sát Hệ thống & Nhật ký",
        # Tab 1: Tổng quan
        "map_title": "Bản đồ Chất lượng không khí Việt Nam (hiện tại)",
        "latest_title": "Tình trạng mới nhất tại các thành phố",
        "feels_like": "cảm giác",
        "rank_table_title": "Bảng tổng hợp xếp hạng ô nhiễm & thời tiết",
        # Tab 2: Trong nhà & Độc quyền
        "indoor_title": "🏠 Dự đoán Nhiệt độ & Bụi mịn TRONG NHÀ (khi không có máy lọc không khí)",
        "indoor_sub": "Mô phỏng theo thời gian thực từ dữ liệu ngoài trời kết hợp đặc điểm cách nhiệt & độ kín khí ngôi nhà bạn.",
        "sim_city": "Thành phố mô phỏng",
        "house_type": "Loại hình nhà ở",
        "window_mode": "Trạng thái cửa sổ hiện tại",
        "traffic_level": "Môi trường xung quanh nhà",
        "cooking_chk": "🍳 Tính thêm nguồn bụi mịn từ việc nấu ăn trong nhà (khung giờ 11h–12h & 18h–19h)",
        "house_note": "ℹ️ **Đặc điểm nhà đã chọn:** {desc}",
        "kpi_in_temp": "Nhiệt độ dự đoán TRONG NHÀ",
        "kpi_out_temp": "Ngoài trời: <b>{t:.1f}°C</b> (chênh {sign}{diff:.1f}°C)",
        "kpi_in_aqi": "Không khí TRONG NHÀ (không máy lọc)",
        "kpi_in_aqi_sub": "<b>{cat}</b> · PM2.5 ≈ <b>{pm:.1f}</b> µg/m³ (có HEPA: {hepa:.1f})",
        "kpi_cigs": "Quy đổi hút thuốc thụ động / ngày",
        "kpi_cigs_val": "🚬 {c:.2f} điếu",
        "kpi_cigs_sub": "Ngoài trời: <b>{out:.2f}</b> điếu · Có HEPA chỉ còn <b>{hepa:.2f}</b> điếu",
        "kpi_in_hum": "Độ ẩm trong nhà & Nồm ẩm",
        "chart_in_temp": "So sánh Nhiệt độ: Ngoài trời vs Trong nhà (48 giờ tới)",
        "chart_in_pm": "Mật độ bụi mịn PM2.5: Ngoài trời vs Trong nhà (48 giờ tới)",
        "lbl_out_temp": "Ngoài trời (°C)",
        "lbl_in_temp": "Dự đoán TRONG NHÀ (°C)",
        "lbl_out_pm": "Ngoài trời (µg/m³)",
        "lbl_in_pm": "Trong nhà (KHÔNG máy lọc)",
        "lbl_hepa_pm": "Giả lập nếu có máy lọc HEPA",
        "who_line": "Ngưỡng an toàn WHO 24h (15 µg/m³)",
        "exclusive_title": "✨ Bộ 4 Trợ lý Độc quyền (các app thời tiết thông thường không có)",
        "vent_title": "🪟 Giờ VÀNG mở cửa sổ thông gió: {w}",
        "exercise_title": "🏃 Giờ VÀNG chạy bộ / tập thể dục: {w}",
        "exercise_tip": "💡 Hệ thống cân bằng cả 4 yếu tố: AQI thấp, nhiệt độ mát, không mưa và UV thấp.",
        "laundry_title": "👕 Chỉ số Phơi quần áo: {score}/100 — {label}",
        "laundry_dry": "Thời gian khô ước tính: <b>{hrs}</b>",
        "mold_title": "💧 Nguy cơ Nồm ẩm & Nấm mốc trong nhà: {lvl}",
        "mold_tip": "💡 Đặc biệt hữu ích cho nhà phố & chung cư tại miền Bắc mùa nồm ẩm.",
        "science_expander": "🔬 Cơ sở khoa học của mô hình ước lượng trong nhà (để thuyết trình / giải thích)",
        # Tab 3: Nhắc nhở 24h
        "rem24_title": "Kiểm tra lời nhắc ra ngoài chi tiết 24 giờ tới",
        "rem24_city": "Chọn thành phố muốn xem lịch nhắc chi tiết (mặc định là thành phố của bạn)",
        "rem24_table": "Lịch trình dự báo từng giờ tại {city} (24 giờ tới)",
        "tg_title": "📲 Gửi bản tin nhắc nhở về điện thoại (Telegram / Sao chép nhanh)",
        "tg_msg_label": "Nội dung bản tin nhắc nhở (bạn có thể sao chép gửi Zalo/nhóm)",
        "tg_caption": "Tùy chọn: kết nối Bot Telegram để nhận tin nhắn nhắc mang áo mưa/khẩu trang thẳng về điện thoại.",
        "btn_send_tg": "📨 Gửi thử bản tin sang Telegram",
        # Tab 4: AQI
        "aqi_rank_title": "Thành phố nào ô nhiễm nhất?",
        "aqi_dist_title": "Tỷ lệ số giờ theo phân loại US AQI",
        "aqi_daily_title": "Xu hướng US AQI & bụi mịn trung bình theo ngày",
        "aqi_metric_radio": "Chọn chỉ số hiển thị",
        "aqi_hour_title": "Khung giờ nào trong ngày ô nhiễm tệ nhất? (Chu kỳ 00:00 – 23:00)",
        # Tab 5: Thời tiết
        "weather_temp_title": "Diễn biến Nhiệt độ theo giờ (Quan trắc thực tế & Dự báo 3 ngày)",
        "weather_rain_title": "Tổng lượng mưa theo ngày (mm)",
        "weather_corr_title": "Tương quan Thời tiết vs Bụi mịn PM2.5",
        "weather_factor": "Chọn yếu tố thời tiết (trục ngang X)",
        "weather_corr_r": "Hệ số tương quan tuyến tính r = {r:.2f}",
        "weather_fc_title": "Tóm tắt dự báo 3 ngày tới",
        "obs_suffix": "Thực tế",
        "fc_suffix": "Dự báo",
        # Tab 6: SQL
        "sql_title": "Khám phá dữ liệu trực tiếp bằng SQL (chế độ chỉ đọc)",
        "sql_preset": "Chọn câu truy vấn phân tích mẫu",
        "sql_input": "Câu lệnh SQL (chỉ cho phép SELECT / WITH để đảm bảo an toàn dữ liệu)",
        "btn_run_sql": "▶️ Chạy truy vấn SQL",
        "sql_readonly_err": "Chỉ cho phép chạy truy vấn đọc dữ liệu (SELECT / WITH).",
        "sql_ok": "Truy vấn thành công — trả về {n:,} dòng.",
        "export_title": "Xuất dữ liệu đã lọc ra file CSV",
        "btn_download_csv": "⬇️ Tải xuống dữ liệu ({n:,} dòng, chuẩn UTF-8 mở được bằng Excel)",
        "view_sql_file": "📄 Xem toàn bộ file truy vấn phân tích SQL",
        # Tab 7: Giám sát
        "etl_runs_title": "Lịch sử các lần chạy quy trình ETL (`pipeline_runs`)",
        "m_cities": "Số thành phố",
        "m_weather": "Bản ghi Thời tiết",
        "m_aqi": "Bản ghi AQI",
        "m_runs": "Tổng số lần chạy ETL",
        "coverage_caption": "Phạm vi dữ liệu thực tế: `{min_ts}` → `{max_ts}` | Dự báo đến: `{fc_ts}`",
        "activity_title": "👤 Nhật ký Đăng nhập / Đăng xuất & Thay đổi dữ liệu (`user_activity_logs`)",
        "no_activity": "Chưa có nhật ký hoạt động người dùng.",
        # Trục chung
        "axis_time": "Thời gian (UTC+7)",
        "axis_temp": "Nhiệt độ (°C)",
        "axis_city": "Thành phố",
        "axis_date": "Ngày",
        "axis_hour": "Giờ trong ngày (UTC+7)",
        "axis_aqi": "US AQI trung bình",
        "axis_rain": "Lượng mưa (mm)",
        "axis_hours_cnt": "Số giờ quan trắc",
        "axis_aqi_cat": "Mức độ AQI",
    },
    "en": {
        "page_title": "Vietnam Weather & AQI Dashboard",
        "lang_label": "🌐 Language",
        "theme_label": "🎨 Appearance",
        "theme_light": "☀️ Light",
        "theme_dark": "🌙 Dark",
        # Auth
        "auth_title": "🌤️ Vietnam Weather & AQI",
        "auth_subtitle": "Sign in for indoor air/temperature predictions and personalized daily weather reminders",
        "tab_login": "🔑 Sign In",
        "tab_register": "📝 Create Account",
        "username": "Username",
        "username_ph": "e.g., demo",
        "password": "Password",
        "password_ph": "Enter password...",
        "btn_login": "Sign In",
        "login_err": "Invalid username or password. Please try again.",
        "demo_hint": "💡 **Demo Account:** Username `demo` · Password `demo123`",
        "btn_demo": "⚡ Quick Sign In as Demo",
        "display_name": "Display Name",
        "display_name_ph": "e.g., Alex Nguyen",
        "reg_username_ph": "3-32 characters, letters/numbers/_",
        "reg_city": "Your Home City (for personalized alerts)",
        "reg_pass": "Password (min 6 characters)",
        "reg_pass_confirm": "Confirm Password",
        "btn_register": "Create Account",
        "pass_mismatch": "Passwords do not match.",
        # Hero & Sidebar
        "hero_title": "🌤️ Vietnam Weather & Air Quality (AQI) Analytics Dashboard",
        "hero_sub": "Welcome <b>{name}</b> · Home city: <b>{city}</b> · Powered by Open-Meteo",
        "btn_logout": "🚪 Sign Out",
        "pref_expander": "🔔 Personal Alert Settings",
        "pref_city": "Alert City",
        "pref_aqi": "Mask alert when US AQI ≥",
        "pref_rain": "☔ Raincoat / umbrella alert",
        "pref_uv": "🕶️ High UV sunscreen alert",
        "pref_temp": "🧥 Cold jacket / heatwave alert",
        "btn_save_pref": "💾 Save Alert Settings",
        "toast_saved": "✅ Personal alert settings saved!",
        "filter_header": "🎛️ Analysis Filters",
        "preset_label": "Quick City Group",
        "preset_all": "All 6 Cities",
        "preset_core": "3 Major Cities (HN, DN, HCMC)",
        "preset_custom": "Custom",
        "select_cities": "Select Cities",
        "select_one_city": "Please select at least 1 city.",
        "lookback_label": "Historical Range",
        "lookback_fmt": "Last {d} days",
        "toggle_forecast": "Show 3-day forecast",
        "btn_refresh": "🔄 Refresh Live Data",
        "refresh_spinner": "Fetching Open-Meteo & updating database live...",
        "refresh_done": "Updated in {sec}s ({rows:,} AQI rows).",
        "db_status": "📊 **Database Status**",
        "db_conn": "• Connection: {label}",
        "db_sqlserver": "🟢 SQL Server (`VN_Weather_AQI` — live sync)",
        "db_weather_rows": "• Weather records: **{n:,}**",
        "db_aqi_rows": "• AQI records: **{n:,}**",
        "db_latest_obs": "• Latest observation: `{ts}`",
        "empty_db_warn": "Database is empty. Click below to run the first ETL load from Open-Meteo.",
        "btn_first_etl": "🚀 Run First ETL (14-day history + 3-day forecast)",
        # Banner & KPIs
        "rem_banner": "🔔 Smart Weather & Health Reminders for next 12h in {city} ({n} items)",
        "tip_prefix": "💡 Tip:",
        "kpi_worst": "Most Polluted ({d}d)",
        "kpi_best": "Cleanest Air ({d}d)",
        "kpi_worst_hour": "Worst Hour of Day",
        "kpi_weather": "Avg Weather ({d}d)",
        "kpi_cleanest_at": "Cleanest at {h}:00 ({aqi:.1f})",
        "kpi_hum_rain": "Avg Humidity: <b>{hum:.0f}%</b> · Rain: {rain:.1f} mm",
        # 7 Tabs
        "tab_overview": "🗺️ Overview & Map",
        "tab_indoor": "🏠 Indoor Simulation & Exclusives",
        "tab_reminders": "🔔 24h Alerts & Schedule",
        "tab_aqi": "🌫️ Air Quality (AQI)",
        "tab_weather": "🌤️ Weather & 3-Day Forecast",
        "tab_sql": "🧮 SQL Explorer & Export",
        "tab_health": "⚙️ System Health & Logs",
        # Tab 1
        "map_title": "Live Vietnam Air Quality Map",
        "latest_title": "Current Conditions by City",
        "feels_like": "feels like",
        "rank_table_title": "City Pollution & Weather Ranking",
        # Tab 2: Indoor
        "indoor_title": "🏠 Indoor Temperature & PM2.5 Prediction (Without Air Purifier)",
        "indoor_sub": "Real-time physical simulation based on Open-Meteo outdoor metrics and your home insulation/airtightness.",
        "sim_city": "City to Simulate",
        "house_type": "Home Type",
        "window_mode": "Window State",
        "traffic_level": "Surrounding Environment",
        "cooking_chk": "🍳 Include indoor cooking PM2.5 spikes (11:00–12:00 & 18:00–19:00)",
        "house_note": "ℹ️ **Selected Home Profile:** {desc}",
        "kpi_in_temp": "Predicted INDOOR Temp",
        "kpi_out_temp": "Outdoor: <b>{t:.1f}°C</b> (diff {sign}{diff:.1f}°C)",
        "kpi_in_aqi": "INDOOR Air (No Purifier)",
        "kpi_in_aqi_sub": "<b>{cat}</b> · PM2.5 ≈ <b>{pm:.1f}</b> µg/m³ (with HEPA: {hepa:.1f})",
        "kpi_cigs": "Passive Cigarette Equivalent / Day",
        "kpi_cigs_val": "🚬 {c:.2f} cigs",
        "kpi_cigs_sub": "Outdoor: <b>{out:.2f}</b> · With HEPA only <b>{hepa:.2f}</b> cigs",
        "kpi_in_hum": "Indoor Humidity & Mold Risk",
        "chart_in_temp": "Temperature: Outdoor vs Predicted Indoor (Next 48h)",
        "chart_in_pm": "Fine Dust PM2.5: Outdoor vs Indoor (Next 48h)",
        "lbl_out_temp": "Outdoor (°C)",
        "lbl_in_temp": "Predicted INDOOR (°C)",
        "lbl_out_pm": "Outdoor (µg/m³)",
        "lbl_in_pm": "Indoor (NO Purifier)",
        "lbl_hepa_pm": "Simulated with HEPA Purifier",
        "who_line": "WHO 24h Safe Guideline (15 µg/m³)",
        "exclusive_title": "✨ 4 Exclusive Lifestyle Assistants (Not in Standard Weather Apps)",
        "vent_title": "🪟 Golden Window to Open Windows: {w}",
        "exercise_title": "🏃 Golden Window for Outdoor Exercise: {w}",
        "exercise_tip": "💡 Balances 4 factors simultaneously: low AQI, comfortable temperature, no rain, and low UV.",
        "laundry_title": "👕 Laundry Drying Index: {score}/100 — {label}",
        "laundry_dry": "Estimated drying time: <b>{hrs}</b>",
        "mold_title": "💧 Indoor Dampness & Mold Risk: {lvl}",
        "mold_tip": "💡 Especially helpful during humid seasons in Northern Vietnam.",
        "science_expander": "🔬 Scientific Methodology of the Indoor Model",
        # Tab 3: Reminders
        "rem24_title": "Detailed Going-Out Reminders (Next 24 Hours)",
        "rem24_city": "Select city to inspect hourly checklist",
        "rem24_table": "Hour-by-Hour Forecast & Action Checklist in {city} (Next 24h)",
        "tg_title": "📲 Send Alert Summary to Phone (Telegram / Quick Copy)",
        "tg_msg_label": "Formatted Alert Message (copy & share anywhere)",
        "tg_caption": "Optional: connect a Telegram Bot to push raincoat/mask reminders directly to your phone.",
        "btn_send_tg": "📨 Send Test Message to Telegram",
        # Tab 4: AQI
        "aqi_rank_title": "Most Polluted Cities",
        "aqi_dist_title": "Hourly Distribution by US AQI Category",
        "aqi_daily_title": "Daily US AQI & Particulate Matter Trend",
        "aqi_metric_radio": "Metric to Display",
        "aqi_hour_title": "Worst Hours of the Day (00:00 – 23:00 Diurnal Pattern)",
        # Tab 5: Weather
        "weather_temp_title": "Hourly Temperature (Observed & 3-Day Forecast)",
        "weather_rain_title": "Daily Total Precipitation (mm)",
        "weather_corr_title": "Weather vs PM2.5 Correlation",
        "weather_factor": "Select Weather Factor (X-axis)",
        "weather_corr_r": "Pearson Correlation r = {r:.2f}",
        "weather_fc_title": "3-Day Forecast Summary",
        "obs_suffix": "Observed",
        "fc_suffix": "Forecast",
        # Tab 6: SQL
        "sql_title": "Interactive Read-Only SQL Explorer",
        "sql_preset": "Choose a Sample Analytical Query",
        "sql_input": "SQL Query (SELECT / WITH only for safety)",
        "btn_run_sql": "▶️ Run SQL Query",
        "sql_readonly_err": "Only read-only queries (SELECT / WITH) are permitted.",
        "sql_ok": "Query succeeded — returned {n:,} rows.",
        "export_title": "Export Filtered Data to CSV",
        "btn_download_csv": "⬇️ Download CSV ({n:,} rows, Excel-compatible UTF-8)",
        "view_sql_file": "📄 View full SQL analytics script",
        # Tab 7: Health
        "etl_runs_title": "ETL Pipeline Execution History (`pipeline_runs`)",
        "m_cities": "Cities",
        "m_weather": "Weather Rows",
        "m_aqi": "AQI Rows",
        "m_runs": "Total ETL Runs",
        "coverage_caption": "Observed range: `{min_ts}` → `{max_ts}` | Forecast through: `{fc_ts}`",
        "activity_title": "👤 User Login / Logout & Data Change Audit Log (`user_activity_logs`)",
        "no_activity": "No user activity logs recorded yet.",
        # Common Axes
        "axis_time": "Time (UTC+7)",
        "axis_temp": "Temperature (°C)",
        "axis_city": "City",
        "axis_date": "Date",
        "axis_hour": "Hour of Day (UTC+7)",
        "axis_aqi": "Average US AQI",
        "axis_rain": "Precipitation (mm)",
        "axis_hours_cnt": "Observed Hours",
        "axis_aqi_cat": "AQI Category",
    },
}


def t(key: str, lang: str = "vi", **kwargs: Any) -> str:
    """Lấy chuỗi văn bản theo ngôn ngữ (`vi` hoặc `en`) và định dạng tham số nếu có."""
    bundle = TEXTS.get(lang, TEXTS["vi"])
    template = bundle.get(key, TEXTS["vi"].get(key, key))
    return template.format(**kwargs) if kwargs else template


def build_theme_css(theme: str = "light") -> str:
    """Sinh CSS hoàn chỉnh cho Chế độ Sáng (light) hoặc Chế độ Tối (dark)."""
    if theme == "dark":
        bg = "#0B1120"
        sidebar_bg = "#111827"
        card_bg = "#1E293B"
        card_border = "#334155"
        text_main = "#F1F5F9"
        text_muted = "#94A3B8"
        text_sub = "#CBD5E1"
        user_bg = "linear-gradient(135deg, #1E293B 0%, #0F172A 100%)"
        user_border = "#0284C7"
        hero_bg = "linear-gradient(135deg, #020617 0%, #0C4A6E 55%, #0284C7 100%)"
        rem_danger = ("#3B1219", "#EF4444", "#7F1D1D")
        rem_warning = ("#33220B", "#F59E0B", "#78350F")
        rem_info = ("#0F2544", "#38BDF8", "#1E3A8A")
        rem_success = ("#0B2E1E", "#22C55E", "#14532D")
        input_bg = "#0F172A"
        extra_dark_overrides = f"""
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {{
            background-color: {bg} !important;
            color: {text_main} !important;
        }}
        [data-testid="stSidebar"] {{
            background-color: {sidebar_bg} !important;
            border-right: 1px solid {card_border};
        }}
        [data-testid="stSidebar"] *, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
        .stApp p, .stApp label, .stApp span, .stMarkdown, [data-testid="stMetricValue"],
        [data-testid="stMetricLabel"] {{
            color: {text_main} !important;
        }}
        .stTextInput input, .stTextArea textarea, [data-baseweb="select"] > div {{
            background-color: {input_bg} !important;
            color: {text_main} !important;
            border-color: {card_border} !important;
        }}
        [data-testid="stExpander"] {{
            background-color: {card_bg} !important;
            border: 1px solid {card_border} !important;
            border-radius: 12px;
        }}
        button[data-baseweb="tab"] {{
            color: {text_sub} !important;
        }}
        button[data-baseweb="tab"][aria-selected="true"] {{
            color: #38BDF8 !important;
        }}
        """
    else:
        bg = "#F8FAFC"
        sidebar_bg = "#FFFFFF"
        card_bg = "#FFFFFF"
        card_border = "#E2E8F0"
        text_main = "#0F172A"
        text_muted = "#64748B"
        text_sub = "#334155"
        user_bg = "linear-gradient(135deg, #F0F9FF 0%, #E0F2FE 100%)"
        user_border = "#BAE6FD"
        hero_bg = "linear-gradient(135deg, #0F172A 0%, #0369A1 60%, #0EA5E9 100%)"
        rem_danger = ("#FEF2F2", "#DC2626", "#FECACA")
        rem_warning = ("#FFFBEB", "#D97706", "#FDE68A")
        rem_info = ("#EFF6FF", "#2563EB", "#BFDBFE")
        rem_success = ("#F0FDF4", "#16A34A", "#BBF7D0")
        extra_dark_overrides = f"""
        .stApp, [data-testid="stAppViewContainer"] {{
            background-color: {bg} !important;
            color: {text_main} !important;
        }}
        [data-testid="stSidebar"] {{
            background-color: {sidebar_bg} !important;
        }}
        """

    return f"""
    <style>
        {extra_dark_overrides}
        .block-container {{
            padding-top: 1.4rem;
            padding-bottom: 2rem;
        }}
        .hero-banner {{
            background: {hero_bg};
            color: #FFFFFF !important;
            padding: 1.4rem 1.8rem;
            border-radius: 14px;
            margin-bottom: 1.1rem;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.16);
        }}
        .hero-banner h1 {{
            margin: 0;
            font-size: 1.7rem;
            font-weight: 700;
            color: #FFFFFF !important;
            letter-spacing: -0.02em;
        }}
        .hero-banner p {{
            margin: 0.35rem 0 0 0;
            font-size: 0.94rem;
            color: #E0F2FE !important;
        }}
        .auth-header {{
            background: {hero_bg};
            color: #FFFFFF !important;
            padding: 1.6rem 1.8rem;
            border-radius: 16px;
            text-align: center;
            margin-bottom: 1.2rem;
            box-shadow: 0 10px 28px rgba(15, 23, 42, 0.18);
        }}
        .auth-header h1 {{
            margin: 0;
            font-size: 1.65rem;
            font-weight: 700;
            color: #FFFFFF !important;
        }}
        .auth-header p {{
            margin: 0.4rem 0 0 0;
            font-size: 0.92rem;
            color: #E0F2FE !important;
        }}
        .user-box {{
            background: {user_bg};
            border: 1px solid {user_border};
            border-radius: 12px;
            padding: 0.85rem 1rem;
            margin-bottom: 0.8rem;
        }}
        .reminder-card {{
            border-radius: 12px;
            padding: 0.9rem 1.1rem;
            margin-bottom: 0.65rem;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.06);
        }}
        .reminder-danger {{
            background: {rem_danger[0]};
            border: 1px solid {rem_danger[2]};
            border-left: 5px solid {rem_danger[1]};
        }}
        .reminder-warning {{
            background: {rem_warning[0]};
            border: 1px solid {rem_warning[2]};
            border-left: 5px solid {rem_warning[1]};
        }}
        .reminder-info {{
            background: {rem_info[0]};
            border: 1px solid {rem_info[2]};
            border-left: 5px solid {rem_info[1]};
        }}
        .reminder-success {{
            background: {rem_success[0]};
            border: 1px solid {rem_success[2]};
            border-left: 5px solid {rem_success[1]};
        }}
        .reminder-title {{
            font-size: 0.98rem;
            font-weight: 700;
            color: {text_main} !important;
            margin-bottom: 0.25rem;
        }}
        .reminder-msg {{
            font-size: 0.88rem;
            color: {text_sub} !important;
            margin-bottom: 0.25rem;
        }}
        .reminder-tip {{
            font-size: 0.82rem;
            color: {text_muted} !important;
            font-style: italic;
        }}
        .kpi-card {{
            background: {card_bg};
            border: 1px solid {card_border};
            border-radius: 12px;
            padding: 1rem 1.15rem;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.06);
            height: 100%;
        }}
        .kpi-label {{
            font-size: 0.78rem;
            font-weight: 600;
            color: {text_muted} !important;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            margin-bottom: 0.35rem;
        }}
        .kpi-value {{
            font-size: 1.5rem;
            font-weight: 700;
            color: {text_main} !important;
            line-height: 1.2;
        }}
        .kpi-sub {{
            font-size: 0.82rem;
            color: {text_sub} !important;
            margin-top: 0.3rem;
        }}
        .city-card {{
            background: {card_bg};
            border: 1px solid {card_border};
            border-radius: 12px;
            padding: 1rem 1.1rem;
            margin-bottom: 0.85rem;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.06);
        }}
        .aqi-badge {{
            display: inline-block;
            padding: 0.18rem 0.6rem;
            border-radius: 999px;
            color: #FFFFFF !important;
            font-weight: 600;
            font-size: 0.78rem;
        }}
    </style>
    """


def apply_plotly_theme(fig: go.Figure, theme: str = "light") -> go.Figure:
    """Áp dụng màu sắc Chế độ Sáng / Tối đồng bộ cho tất cả biểu đồ Plotly."""
    if theme == "dark":
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="#1E293B",
            plot_bgcolor="#1E293B",
            font={"color": "#F1F5F9"},
        )
    else:
        fig.update_layout(
            template="plotly_white",
            paper_bgcolor="#FFFFFF",
            plot_bgcolor="#FFFFFF",
            font={"color": "#0F172A"},
        )
    return fig
