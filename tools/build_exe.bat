@echo off
setlocal
cd /d "%~dp0\.."

if not exist .venv (
    echo Creazione ambiente virtuale .venv...
    py -m venv .venv
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements-dev.txt

pyinstaller --noconfirm --windowed --name SmartCollaudo_PRO --paths . --add-data "version.txt;." --add-data "CollaudoPro.png;." src\main.py

echo.
echo Build completata. Controlla la cartella dist\SmartCollaudo_PRO
pause
