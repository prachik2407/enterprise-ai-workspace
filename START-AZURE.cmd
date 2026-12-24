@echo off
setlocal
cd /d "%~dp0"
if not exist "START-WINDOWS.cmd" goto wrongfolder
if not exist "start.py" goto wrongfolder
if not exist "backend\.env" goto missing
echo Azure mode requested. After sign-in, questions and matching passages go to Azure.
echo If you see the sample workspace only, check PUBLIC_DEMO=false in backend\.env.
set "ANSWER_MODE=azure"
call "START-WINDOWS.cmd"
exit /b
:wrongfolder
echo Extract the update into the existing project folder that contains start.py.
pause
exit /b 1
:missing
echo Could not find backend\.env in this project. Check the file name and location.
if exist "backend\.env.txt" echo Rename backend\.env.txt to .env in the backend folder.
echo Keep your key private. Never paste it in this window.
pause
exit /b 1
