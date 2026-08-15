@echo off
title Xinyu Quant System Launcher
cd /d "%~dp0"
set "PY=python"
where python >nul 2>&1
if errorlevel 1 (
    if exist "C:\Users\Young\AppData\Local\Programs\Python\Python312\python.exe" (
        set "PY=C:\Users\Young\AppData\Local\Programs\Python\Python312\python.exe"
    ) else (
        echo [ERROR] Python not found. Please install Python 3.10+ and add it to PATH.
        pause
        exit /b 1
    )
)

"%PY%" -c "import urllib.request as u; u.urlopen('http://localhost:8501', timeout=2)" >nul 2>&1
if %errorlevel%==0 (
    start "" "http://localhost:8501"
    exit /b
)

start "" /min "%PY%" -m streamlit run app.py --server.port 8501 --server.headless true

set /a tries=0
:wait
"%PY%" -c "import urllib.request as u; u.urlopen('http://localhost:8501', timeout=2)" >nul 2>&1
if %errorlevel%==0 goto open
set /a tries+=1
if %tries% GEQ 30 (
    echo.
    echo [ERROR] Service did not start in 30 seconds.
    echo Check streamlit.log for details.
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul
goto wait

:open
start "" "http://localhost:8501"
exit /b