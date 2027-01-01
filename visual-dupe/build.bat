@echo off
setlocal
echo Building Visual Dupe v1.0.0 desktop executable with PyInstaller...

set "SCRIPT_DIR=%~dp0"
if not defined VENV_DIR set "VENV_DIR=C:\Users\chara\AppData\Local\VisualDupeDev\.venv"
set "PYINSTALLER=%VENV_DIR%\Scripts\pyinstaller.exe"

if not exist "%PYINSTALLER%" (
    echo ERROR: PyInstaller not found at "%PYINSTALLER%"
    echo Install it with: uv pip install --python "%VENV_DIR%\Scripts\python.exe" pyinstaller
    exit /b 1
)

if not defined BUILD_ROOT set "BUILD_ROOT=%LOCALAPPDATA%\VisualDupeBuild"
set "WORK_DIR=%BUILD_ROOT%\build"
set "DIST_DIR=%SCRIPT_DIR%dist"

pushd "%SCRIPT_DIR%"
"%PYINSTALLER%" ^
    --noconfirm ^
    --clean ^
    --name "VisualDupe" ^
    --windowed ^
    --onefile ^
    --icon "%SCRIPT_DIR%ui\assets\visual_dupe.ico" ^
    --add-data "%SCRIPT_DIR%ui\assets\check_white.svg;ui\assets" ^
    --add-data "%SCRIPT_DIR%ui\assets\visual_dupe.ico;ui\assets" ^
    --collect-all pillow_heif ^
    --hidden-import PySide6.QtSvg ^
    --hidden-import imagehash ^
    --hidden-import scipy.fftpack ^
    --hidden-import pywt ^
    --hidden-import send2trash ^
    --exclude-module PySide6.QtWebEngineCore ^
    --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.QtWebEngineQuick ^
    --exclude-module PySide6.QtWebChannel ^
    --exclude-module PySide6.QtPdf ^
    --exclude-module PySide6.QtPdfWidgets ^
    --exclude-module PySide6.QtQml ^
    --exclude-module PySide6.QtQuick ^
    --exclude-module PySide6.QtQuickWidgets ^
    --exclude-module PySide6.QtQuickControls2 ^
    --exclude-module PySide6.Qt3DCore ^
    --exclude-module PySide6.Qt3DRender ^
    --exclude-module PySide6.QtMultimedia ^
    --exclude-module PySide6.QtMultimediaWidgets ^
    --exclude-module PySide6.QtBluetooth ^
    --exclude-module PySide6.QtNfc ^
    --exclude-module PySide6.QtPositioning ^
    --exclude-module PySide6.QtSensors ^
    --exclude-module PySide6.QtSerialPort ^
    --exclude-module PySide6.QtSql ^
    --exclude-module PySide6.QtCharts ^
    --exclude-module PySide6.QtDataVisualization ^
    --exclude-module pytest ^
    --workpath "%WORK_DIR%" ^
    --specpath "%BUILD_ROOT%" ^
    --distpath "%DIST_DIR%" ^
    app.py
set "RC=%ERRORLEVEL%"
popd

if not "%RC%"=="0" (
    echo ERROR: PyInstaller build failed with code %RC%.
    exit /b %RC%
)

echo Build complete. Executable is at "%DIST_DIR%\VisualDupe.exe".
