@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Spot Swing Bot
python bot.py jalan
pause
