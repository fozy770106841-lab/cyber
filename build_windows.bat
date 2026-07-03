@echo off
REM build_windows.bat — builds CipherMaster Pro into a standalone .exe
REM Run this from the project root (same folder as main.py).

echo Installing PyInstaller if needed...
pip install pyinstaller

echo Cleaning previous build artifacts...
rmdir /s /q build 2>nul
rmdir /s /q dist 2>nul

echo Building CipherMaster Pro...
pyinstaller build.spec

echo.
echo Done! Find your app in: dist\CipherMasterPro\CipherMasterPro.exe
pause
