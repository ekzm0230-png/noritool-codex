@echo off
cd /d "%~dp0"
set "SRC=NoriTool_Codex.py"
if not exist "%SRC%" goto missing
if not exist "config.json" goto missing
if not exist "monsters" goto missing
echo Installing build tools...
py -3 -m pip install --upgrade pyinstaller opencv-python numpy mss pyautogui pygetwindow keyboard
if errorlevel 1 goto fail
echo Building NoriTool Codex executable...
py -3 -m PyInstaller --onefile --windowed --uac-admin --name "NoriTool_Codex_v4_0_7" --add-data "config.json;." --add-data "monsters;monsters" "%SRC%"
if errorlevel 1 goto fail
copy /y "dist\NoriTool_Codex_v4_0_7.exe" ".\NoriTool_Codex_v4_0_7.exe" >nul
echo Done. NoriTool_Codex_v4_0_7.exe was created without replacing other tools.
echo The app checks the NoriTool Codex GitHub Release for updates.
pause
exit /b 0
:missing
echo Required source, config.json, or monsters folder is missing.
pause
exit /b 2
:fail
echo Build failed. Send a screenshot of this window.
pause
exit /b 1



