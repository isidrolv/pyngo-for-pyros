@echo off
REM Genera PYNGO.exe (Windows) con PyInstaller
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --onedir --windowed --name PYNGO main.py
if not exist dist\PYNGO\music mkdir dist\PYNGO\music
copy music\LEEME.txt dist\PYNGO\music\ >nul
echo.
echo Listo: dist\PYNGO\PYNGO.exe
pause
