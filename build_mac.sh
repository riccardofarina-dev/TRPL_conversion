#!/bin/bash
# Builds "TRES Converter.app" in ./dist  (run on a Mac)
set -e
cd "$(dirname "$0")"

# Build environment: (re)created when missing or copied from Windows (no bin folder)
if [ ! -f .venv-build/bin/activate ]; then
    rm -rf .venv-build
    python3 -m venv .venv-build
fi
source .venv-build/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# --add-data: calibration files bundled into the app
# --exclude-module: other GUI toolkits the app does not use
pyinstaller --noconfirm --clean --windowed \
    --name "TRES Converter" \
    --workpath build --specpath build \
    --icon "$PWD/icon.icns" --add-data "$PWD/icon.png:." \
    --add-data "$PWD/NIREOS_CAL:NIREOS_CAL" \
    --add-data "$PWD/Dispersion_CAL:Dispersion_CAL" \
    --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module PySide2 \
    --exclude-module tkinter \
    tres_converter.py

rm -rf "dist/TRES Converter"     # loose copy next to the .app, not needed
echo
echo "Done: dist/TRES Converter.app"
