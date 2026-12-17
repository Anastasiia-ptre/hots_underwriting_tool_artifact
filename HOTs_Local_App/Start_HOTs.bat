@echo off
setlocal

set "PYTHON_EXE=C:\Users\nasty\AppData\Local\Programs\Python\Python312\python.exe"
set "APP_DIR=%~dp0"
set "PORT=5057"

echo Starting HOTs Underwriting Tool local engine server...
start "HOTs Local Engine" /D "%APP_DIR%" "%PYTHON_EXE%" hots_local_server.py %PORT%

timeout /t 3 /nobreak >nul

echo Opening http://127.0.0.1:%PORT%/ in your browser...
start "" "http://127.0.0.1:%PORT%/"

echo.
echo HOTs Underwriting Tool is running in a separate window titled "HOTs Local Engine".
echo Close that window to stop the server.
echo.
pause
