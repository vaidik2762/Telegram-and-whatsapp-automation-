@echo off
echo Starting Telegram Daily Poster...
cd /d "%~dp0telegram_daily_poster"
python run_bot.py

echo.
echo Telegram Poster finished. Starting WhatsApp Daily Poster...
cd /d "%~dp0whatsapp_daily_poster"
python run_whatsapp.py

echo.
echo All scripts have finished running.
pause