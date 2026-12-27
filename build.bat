@echo off
cd /d "%~dp0"
py -3 -m venv .venv || goto :fail
call .venv\Scripts\activate.bat || goto :fail
python -m pip install --upgrade pip || goto :fail
pip install -r requirements-dev.txt || goto :fail
python -m pytest -q || goto :fail
pyinstaller --noconfirm --clean --onefile --windowed --name MovieMind --add-data "assets;assets" run.py || goto :fail
start /wait "" dist\MovieMind.exe --self-test || goto :fail
echo.
echo SUCCESS: dist\MovieMind.exe
pause
exit /b 0
:fail
echo BUILD FAILED. Read the messages above.
pause
exit /b 1
