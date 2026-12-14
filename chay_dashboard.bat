@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo   DU BAO THOI TIET & CHAT LUONG KHONG KHI (AQI) VIET NAM
echo ============================================================
echo.

if not exist ".venv\Scripts\streamlit.exe" (
    echo [LOI] Khong tim thay .venv! Hay cai lai thu vien bang:
    echo       uv venv ^&^& uv pip install -r requirements.txt
    pause
    exit /b 1
)

REM Kiem tra xem cong 8501 da co server chay san chua
netstat -ano | findstr ":8501 " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo Server Dashboard da dang chay san tai http://localhost:8501
    echo Dang mo trinh duyet cho ban...
    start "" "http://localhost:8501"
    timeout /t 3 >nul
    exit /b 0
)

echo Dang khoi dong Dashboard Streamlit tai http://localhost:8501 ...
echo (Trinh duyet se tu dong mo. De tat server, hay dong cua so nay.)
echo.
".venv\Scripts\streamlit.exe" run giao_dien\ung_dung.py --server.port 8501 --server.headless false --browser.gatherUsageStats false
pause
