@echo off
setlocal

cd /d "%~dp0"

if not exist logs mkdir logs

echo. >> logs\forecast.log
echo ======================================== >> logs\forecast.log
echo [%date% %time%] Forecast generation started >> logs\forecast.log

".venv\Scripts\python.exe" src\forecast.py >> logs\forecast.log 2>&1

if errorlevel 1 (
    echo [%date% %time%] ERROR: Forecast generation failed >> logs\forecast.log
    exit /b 1
)

echo [%date% %time%] Forecast generation completed >> logs\forecast.log
echo ======================================== >> logs\forecast.log

endlocal
exit /b 0