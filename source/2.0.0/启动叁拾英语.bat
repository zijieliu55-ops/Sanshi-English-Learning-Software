@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo 没有找到 Python。请先确认 Python 已安装并在 PATH 中。
  pause
  exit /b 1
)
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8765'"
python app.py
echo.
echo 应用已停止。若上方提示端口被占用，说明它已经在运行：直接打开 http://127.0.0.1:8765
pause
