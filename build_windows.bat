@echo off
REM Builds "TRES Converter.exe" in .\dist  (run on Windows)
cd /d "%~dp0"

REM Build environment: (re)created when missing or copied from a Mac (no Scripts folder)
if not exist ".venv-build\Scripts\activate.bat" (
    if exist .venv-build rmdir /s /q .venv-build
    python -m venv .venv-build || goto :error
)
call .venv-build\Scripts\activate.bat || goto :error
REM stop if the environment is not active, instead of installing into the global Python
python -c "import sys; sys.exit(sys.prefix == sys.base_prefix)" || (echo The build environment .venv-build could not be activated. & goto :error)
python -m pip install --upgrade pip || goto :error
python -m pip install -r requirements.txt || goto :error

REM --add-data: calibration files bundled into the exe
REM --exclude-module: other GUI toolkits the app does not use
pyinstaller --noconfirm --clean --onefile --windowed ^
    --name "TRES Converter" ^
    --workpath build --specpath build ^
    --icon "%CD%\icon.ico" --add-data "%CD%\icon.png;." ^
    --add-data "%CD%\NIREOS_CAL;NIREOS_CAL" ^
    --add-data "%CD%\Dispersion_CAL;Dispersion_CAL" ^
    --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module PySide2 ^
    --exclude-module tkinter ^
    tres_converter.py || goto :error

echo.
echo Done: dist\TRES Converter.exe
pause
exit /b 0

:error
echo Build failed.
pause
exit /b 1
