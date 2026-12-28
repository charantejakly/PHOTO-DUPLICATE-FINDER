@echo off
echo Building Visual Dupe with PyInstaller...
call "..\venv\Scripts\activate.bat"
pyinstaller --name "VisualDupe" --windowed --onefile --hidden-import PySide6 app.py
echo Build complete. Executable is in the dist folder.
pause
