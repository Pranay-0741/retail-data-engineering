@echo off
setlocal

cd /d "%~dp0"

if not exist logs mkdir logs

echo. >> logs\scheduler.log
echo ======================================== >> logs\scheduler.log
echo [%date% %time%] Scheduler started >> logs\scheduler.log

REM Synchronize submission deadlines

echo [%date% %time%] Deadline synchronization started >> logs\scheduler.log

".venv\Scripts\python.exe" src\sync_deadlines.py >> logs\scheduler.log 2>&1

if errorlevel 1 (
    echo [%date% %time%] ERROR: Deadline synchronization failed >> logs\scheduler.log
    echo [%date% %time%] Scheduler aborted >> logs\scheduler.log
    exit /b 1
)

echo [%date% %time%] Deadline synchronization completed >> logs\scheduler.log

REM Execute collection scheduler

echo [%date% %time%] Data collection started >> logs\scheduler.log

".venv\Scripts\python.exe" src\scheduler.py >> logs\scheduler.log 2>&1

if errorlevel 1 (
    echo [%date% %time%] ERROR: Data collection scheduler failed >> logs\scheduler.log
    exit /b 1
)

echo [%date% %time%] Data collection completed >> logs\scheduler.log
echo [%date% %time%] Scheduler finished successfully >> logs\scheduler.log
echo ======================================== >> logs\scheduler.log

endlocal
exit /b 0