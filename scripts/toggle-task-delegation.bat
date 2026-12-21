@echo off
setlocal EnableExtensions
title Gemini Web Task Delegation Toggle
python "%~dp0gemini_web_task.py" --toggle flip
echo.
echo Toggle updated. Press any key to close.
pause >nul
