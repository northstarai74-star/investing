@echo off
rem Sends the daily Telegram report and refreshes the dashboard. Used by Windows Task Scheduler.
cd /d "%~dp0\.."
python trading\alerts.py --send
python trading\build_dashboard.py
