@echo off
cd /d "%~dp0"
echo Installing Panda3D into the QUANTIX .venv ...
"..\.venv\Scripts\python.exe" -m pip install panda3d
echo.
pause
