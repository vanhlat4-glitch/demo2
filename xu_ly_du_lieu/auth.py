"""Quản lý tài khoản người dùng & Nhật ký hoạt động trực tiếp trong CSDL (SQL Server / SQLite).

Mọi thao tác trên Web:
  - Đăng ký tài khoản mới (`REGISTER`)
  - Đăng nhập (`LOGIN`, cập nhật `is_online = 1`, `last_login_at`)
  - Đăng xuất (`LOGOUT`, cập nhật `is_online = 0`, `last_logout_at`)
  - Cập nhật cài đặt nhắc nhở (`UPDATE_PREFERENCES`)
  - Cập nhật dữ liệu thủ công (`REFRESH_ETL`)
đều được ghi trực tiếp tức thời vào bảng `users` và `user_activity_logs`.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import text
from sqlalchemy.engine import Engine

from xu_ly_du_lieu.config import CITY_MAP
from xu_ly_du_lieu.transform import get_vn_now

PBKDF2_ITERATIONS = 120_000
USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")


def hash_password(password: str) -> str:
    """Băm mật khẩu với salt ngẫu nhiên theo định dạng `pbkdf2_sha256$<salt>$<hash>`."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Kiểm tra mật khẩu nhập vào có khớp với chuỗi băm đã lưu trong CSDL hay không."""
    try:
        scheme, salt, expected_hex = stored_hash.split("$", 2)
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    )
    return hmac.compare_digest(dk.hex(), expected_hex)


def log_user_activity(
    engine: Engine,
    username: str,
    action: str,
    details: str = "",
) -> None:
    """Ghi nhận tức thời một sự kiện người dùng vào bảng user_activity_logs."""
    now_str = get_vn_now().strftime("%Y-%m-%d %H:%M:%S")
    sql = text(
        """
        INSERT INTO user_activity_logs (log_id, username, action, details, created_at)
        VALUES (:log_id, :username, :action, :details, :created_at)
        """
    )
    with engine.begin() as conn:
        conn.execute(
            sql,
            {
                "log_id": str(uuid.uuid4())[:12],
                "username": username.strip().lower(),
                "action": action,
                "details": details[:500],
                "created_at": now_str,
            },
        )


def ensure_default_user(engine: Engine) -> None:
    """Tạo sẵn tài khoản mẫu (`demo` / `demo123`) nếu bảng users chưa có người dùng nào."""
    with engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM users")).scalar_one()
    if count == 0:
        register_user(
            engine=engine,
            username="demo",
            password="demo123",
            display_name="Người dùng Demo",
            home_city_id="hanoi",
        )


def register_user(
    engine: Engine,
    username: str,
    password: str,
    display_name: str,
    home_city_id: str = "hanoi",
) -> Tuple[bool, str]:
    """Đăng ký tài khoản mới và lưu ngay vào CSDL."""
    clean_username = username.strip().lower()
    clean_name = display_name.strip()

    if not USERNAME_PATTERN.match(clean_username):
        return (
            False,
            "Tên đăng nhập phải dài 3–32 ký tự và chỉ gồm chữ cái, số, dấu chấm, gạch ngang hoặc gạch dưới.",
        )
    if len(password) < 6:
        return (False, "Mật khẩu phải có ít nhất 6 ký tự.")
    if not clean_name:
        return (False, "Vui lòng nhập tên hiển thị.")
    if home_city_id not in CITY_MAP:
        home_city_id = "hanoi"

    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM users WHERE username = :u"),
            {"u": clean_username},
        ).first()
    if exists:
        return (False, f"Tên đăng nhập `{clean_username}` đã tồn tại. Vui lòng chọn tên khác.")

    now_str = get_vn_now().strftime("%Y-%m-%d %H:%M:%S")
    sql = text(
        """
        INSERT INTO users (
            username, display_name, password_hash, home_city_id,
            alert_aqi_threshold, alert_rain_enabled, alert_uv_enabled,
            alert_temp_enabled, is_online, created_at
        ) VALUES (
            :username, :display_name, :password_hash, :home_city_id,
            100, 1, 1, 1, 0, :created_at
        )
        """
    )
    with engine.begin() as conn:
        conn.execute(
            sql,
            {
                "username": clean_username,
                "display_name": clean_name,
                "password_hash": hash_password(password),
                "home_city_id": home_city_id,
                "created_at": now_str,
            },
        )
    city_name = CITY_MAP[home_city_id].name
    log_user_activity(
        engine,
        clean_username,
        "REGISTER",
        f"Đăng ký tài khoản mới ({clean_name}) — Thành phố mặc định: {city_name}",
    )
    return (True, "Đăng ký tài khoản thành công! Bạn có thể đăng nhập ngay.")


def authenticate_user(
    engine: Engine,
    username: str,
    password: str,
) -> Optional[Dict[str, Any]]:
    """Xác thực tài khoản, cập nhật trạng thái đang hoạt động và ghi log LOGIN."""
    clean_username = username.strip().lower()
    if not clean_username or not password:
        return None

    sql = text(
        """
        SELECT
            username, display_name, password_hash, home_city_id,
            alert_aqi_threshold, alert_rain_enabled, alert_uv_enabled,
            alert_temp_enabled, is_online, last_login_at, last_logout_at, created_at
        FROM users
        WHERE username = :u
        """
    )
    with engine.connect() as conn:
        row = conn.execute(sql, {"u": clean_username}).mappings().first()

    if not row or not verify_password(password, row["password_hash"]):
        return None

    now_str = get_vn_now().strftime("%Y-%m-%d %H:%M:%S")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE users
                SET is_online = 1, last_login_at = :now_ts
                WHERE username = :u
                """
            ),
            {"now_ts": now_str, "u": clean_username},
        )

    log_user_activity(engine, clean_username, "LOGIN", f"Đăng nhập vào hệ thống ({row['display_name']})")

    user = dict(row)
    user.pop("password_hash", None)
    user["is_online"] = 1
    user["last_login_at"] = now_str
    return user


def logout_user(engine: Engine, username: str) -> None:
    """Cập nhật trạng thái offline (`is_online = 0`) và ghi log LOGOUT vào CSDL."""
    clean_username = username.strip().lower()
    if not clean_username:
        return
    now_str = get_vn_now().strftime("%Y-%m-%d %H:%M:%S")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE users
                SET is_online = 0, last_logout_at = :now_ts
                WHERE username = :u
                """
            ),
            {"now_ts": now_str, "u": clean_username},
        )
    log_user_activity(engine, clean_username, "LOGOUT", "Đăng xuất khỏi hệ thống")


def get_user_profile(engine: Engine, username: str) -> Optional[Dict[str, Any]]:
    """Đọc lại thông tin và tùy chọn nhắc nhở mới nhất của người dùng."""
    sql = text(
        """
        SELECT
            username, display_name, home_city_id,
            alert_aqi_threshold, alert_rain_enabled, alert_uv_enabled,
            alert_temp_enabled, is_online, last_login_at, last_logout_at, created_at
        FROM users
        WHERE username = :u
        """
    )
    with engine.connect() as conn:
        row = conn.execute(sql, {"u": username.strip().lower()}).mappings().first()
    return dict(row) if row else None


def update_user_preferences(
    engine: Engine,
    username: str,
    home_city_id: str,
    alert_aqi_threshold: int,
    alert_rain_enabled: bool,
    alert_uv_enabled: bool,
    alert_temp_enabled: bool,
) -> Dict[str, Any]:
    """Cập nhật thành phố theo dõi chính và các tùy chọn nhắc nhở trực tiếp vào CSDL."""
    if home_city_id not in CITY_MAP:
        home_city_id = "hanoi"

    sql = text(
        """
        UPDATE users
        SET home_city_id = :home_city_id,
            alert_aqi_threshold = :aqi_th,
            alert_rain_enabled = :rain_en,
            alert_uv_enabled = :uv_en,
            alert_temp_enabled = :temp_en
        WHERE username = :u
        """
    )
    with engine.begin() as conn:
        conn.execute(
            sql,
            {
                "u": username.strip().lower(),
                "home_city_id": home_city_id,
                "aqi_th": int(alert_aqi_threshold),
                "rain_en": 1 if alert_rain_enabled else 0,
                "uv_en": 1 if alert_uv_enabled else 0,
                "temp_en": 1 if alert_temp_enabled else 0,
            },
        )
    city_name = CITY_MAP[home_city_id].name
    log_user_activity(
        engine,
        username,
        "UPDATE_PREFERENCES",
        f"Đổi cài đặt: Thành phố={city_name}, Ngưỡng AQI={alert_aqi_threshold}, "
        f"Nhắc mưa={'Bật' if alert_rain_enabled else 'Tắt'}",
    )
    updated = get_user_profile(engine, username)
    assert updated is not None
    return updated
