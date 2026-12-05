@echo off
rem Daily job for Windows Task Scheduler: paper exits, Telegram report, dashboard refresh.
cd /d "%~dp0\.."
python trading\executor.py monitor --notify
python trading\alerts.py --send
python trading\build_dashboard.py
