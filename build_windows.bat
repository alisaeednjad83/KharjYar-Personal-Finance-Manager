@echo off
setlocal
cd /d "%~dp0"
title Build KharjYar for Windows

echo ==========================================
echo          KHARJYAR - WINDOWS BUILDER
echo ==========================================
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo Python is required ONLY on the build computer.
    echo Install Python 3.10 or newer, then run this file again.
    pause
    exit /b 1
)

if not exist ".build-venv\Scripts\python.exe" (
    py -3 -m venv ".build-venv"
    if errorlevel 1 goto failed
)

".build-venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed

".build-venv\Scripts\python.exe" -m pip install -r requirements-build.txt
if errorlevel 1 goto failed

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

".build-venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --onedir ^
 --name KharjYar ^
 --icon "assets\kharjyar.ico" ^
 --add-data "templates;templates" ^
 --add-data "static;static" ^
 --collect-all flask ^
 --collect-all waitress ^
 app.py
if errorlevel 1 goto failed

if not exist "dist\KharjYar\data" mkdir "dist\KharjYar\data"
copy /Y "PORTABLE_README.txt" "dist\KharjYar\راهنمای-اجرا.txt" >nul

echo.
echo Build completed successfully.
echo Output folder: dist\KharjYar
echo Copy the ENTIRE KharjYar folder to another Windows PC.
echo Run KharjYar.exe inside that folder.
echo.
pause
exit /b 0

:failed
echo.
echo BUILD FAILED. Read the error messages above.
pause
exit /b 1
