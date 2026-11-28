@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PYTHON=python"
if exist ".venv\Scripts\python.exe" (
    set "PYTHON=.venv\Scripts\python.exe"
    "!PYTHON!" -c "import tkinter as tk; root=tk.Tk(); root.withdraw(); root.destroy()" >nul 2>&1
    if errorlevel 1 set "PYTHON=python"
)

"%PYTHON%" -c "import tkinter as tk; root=tk.Tk(); root.withdraw(); root.destroy()" >nul 2>&1
if errorlevel 1 (
    echo Tkinter could not start. Repair or reinstall Python with Tcl/Tk support, then run this script again.
    pause
    exit /b 1
)

"%PYTHON%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo PyInstaller is not installed for this Python interpreter.
    echo Install the build requirements with:
    echo   %PYTHON% -m pip install -r requirements-dev.txt
    pause
    exit /b 1
)

"%PYTHON%" -m PyInstaller --noconfirm --clean --onefile --windowed --name TidyFolder main.py
if errorlevel 1 (
    echo.
    echo Build failed. Review the PyInstaller output above.
    pause
    exit /b 1
)

copy /y "dist\TidyFolder.exe" "TidyFolder.exe" >nul
if errorlevel 1 (
    echo Build succeeded, but could not copy TidyFolder.exe into the project folder.
    pause
    exit /b 1
)

echo.
echo Build complete. Double-click %~dp0TidyFolder.exe to open TidyFolder.
exit /b 0
