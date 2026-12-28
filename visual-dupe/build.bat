@echo off
echo Building Visual Dupe with PyInstaller...
if not defined VENV_DIR set "VENV_DIR=C:\Users\chara\AppData\Local\VisualDupeDev\.venv"
if not exist "%VENV_DIR%\Scripts\activate.bat" (
    echo ERROR: Virtual environment not found at "%VENV_DIR%"
    exit /b 1
)
call "%VENV_DIR%\Scripts\activate.bat"
if errorlevel 1 (
    echo ERROR: Failed to activate virtual environment.
    exit /b 1
)
pyinstaller --name "VisualDupe" --windowed --onefile --hidden-import PySide6 --hidden-import imagehash --hidden-import pillow_heif app.py
if errorlevel 1 (
    echo ERROR: PyInstaller build failed.
    exit /b 1
)
echo Build complete. Executable is in the dist folder.
