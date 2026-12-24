@echo off
setlocal
cd /d "%~dp0"
title Enterprise AI Workspace
py -3.12 --version >nul 2>&1
if errorlevel 1 goto fallback
py -3.12 start.py
goto finish
:fallback
python --version >nul 2>&1
if errorlevel 1 goto missing
python start.py
goto finish
:missing
echo Install 64-bit Python 3.12 from python.org and check Add Python to PATH.
:finish
pause
