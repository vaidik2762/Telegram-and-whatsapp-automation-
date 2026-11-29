@echo off
echo Starting Telegram Daily Poster...
cd /d "%~dp0telegram_daily_poster"
python run_bot.py
pause