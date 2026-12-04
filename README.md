# TRES Converter

App that converts the POS / TIME / MAP `.txt` files of a TRES measurement into an `.h5` file
and a `.jpeg` preview (time-averaged spectrum and spectrum map).

The `.h5` file contains `TIME`, `ENERGY`, `SPECTRUM_MAP`, `INTERFEROGRAM_MAP` and `POS`.

## Usage

1. Start the app.
2. Click **Browse…** (or drag the folder onto the window) to choose the folder that contains
   the `*POS.txt`, `*TIME.txt` and `*MAP.txt` files.
3. Choose the **apodisation method**, **fiber length** and **zero filling factor**.
   Tick **Delete the .txt files after converting** if you want the input files removed (off by default).
4. Click **Convert**. The progress bar shows the processing step; the `.h5` and `.jpeg` files
   are written next to the MAP file. Each conversion is added to the list
   (`<name> — <settings>`, or the error in red) and its plots appear on the right.
   Click an earlier entry (or use the arrow keys) to show its plots again;
   **Clear history** empties the list.
5. **Show folder** opens the folder in Finder / Explorer.

## Files

| File                               | Content                                   |
|------------------------------------|-------------------------------------------|
| `tres_converter.py`                | the app window (Qt / PySide6)             |
| `conversion.py`                    | the data processing                       |
| `NIREOS_CAL/`, `Dispersion_CAL/`   | calibration files, bundled into the app   |
| `build_mac.sh`                     | builds `dist/TRES Converter.app`          |
| `build_windows.bat`                | builds `dist\TRES Converter.exe`          |

## Building

- **macOS:** run `./build_mac.sh` in this folder.
- **Windows:** double-click `build_windows.bat`.

The first build creates the `.venv-build` folder; later builds reuse it. You can delete
`.venv-build` and `build` at any time.

The apps are not signed: on macOS right-click the app → *Open* the first time; on Windows
click *More info → Run anyway* if SmartScreen warns.

## Running from source

```bash
pip install numpy scipy pandas matplotlib h5py PySide6-Essentials
python tres_converter.py
```
