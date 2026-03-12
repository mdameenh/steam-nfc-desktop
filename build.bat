@echo off
:: =============================================================================
:: build.bat — Steam NFC Launcher Desktop
:: =============================================================================
setlocal EnableDelayedExpansion

set "VENV=%~dp0.venv"
set "PY=%VENV%\Scripts\python.exe"
set "PIP=%VENV%\Scripts\pip.exe"
set "CMD=%~1"
if "%CMD%"=="" set "CMD=help"

if /i "%CMD%"=="help" (
    echo.
    echo  build.bat install   Create venv and install dependencies
    echo  build.bat run       Run the desktop application
    echo  build.bat dist      Build standalone SteamNFCLauncher.exe
    echo  build.bat msix      Package as MSIX for Windows Store / sideload
    echo  build.bat clean     Remove venv, dist, build artefacts
    echo.
    goto :eof
)

if /i "%CMD%"=="install" (
    echo [*] Creating virtual environment ...
    python -m venv "%VENV%"
    "%PIP%" install --upgrade pip --quiet
    "%PIP%" install -r "%~dp0requirements.txt" --quiet
    echo [+] Done.
    goto :eof
)

if /i "%CMD%"=="run" (
    if not exist "%PY%" ( echo [!] Run install first. & exit /b 1 )
    "%PY%" "%~dp0src\main.py"
    goto :eof
)

if /i "%CMD%"=="dist" (
    if not exist "%PY%" ( echo [!] Run install first. & exit /b 1 )
    "%PIP%" install pyinstaller --quiet
    "%PY%" -m PyInstaller ^
        --noconfirm ^
        --onefile ^
        --windowed ^
        --name "SteamNFCLauncher" ^
        --hidden-import pystray._win32 ^
        --hidden-import PIL._tkinter_finder ^
        --hidden-import qrcode.image.pil ^
        --hidden-import websockets ^
        "%~dp0src\main.py"
    echo [+] Built: dist\SteamNFCLauncher.exe
    goto :eof
)

if /i "%CMD%"=="msix" (
    call "%~dp0build.bat" dist
    if not exist "%~dp0dist\SteamNFCLauncher.exe" ( echo [!] Build dist first. & exit /b 1 )
    echo [*] Packaging MSIX ...
    if not exist "%~dp0msix_staging" mkdir "%~dp0msix_staging"
    copy "%~dp0dist\SteamNFCLauncher.exe" "%~dp0msix_staging\"
    copy "%~dp0Package.appxmanifest"      "%~dp0msix_staging\"
    xcopy /E /I /Q "%~dp0assets"          "%~dp0msix_staging\assets"
    MakeAppx.exe pack /d "%~dp0msix_staging" /p "%~dp0dist\SteamNFCLauncher.msix" /nv
    echo [+] MSIX: dist\SteamNFCLauncher.msix
    echo [!] Sign with SignTool before installing:
    echo     SignTool sign /fd SHA256 /a dist\SteamNFCLauncher.msix
    goto :eof
)

if /i "%CMD%"=="clean" (
    if exist "%VENV%"             rd /s /q "%VENV%"
    if exist "%~dp0dist"          rd /s /q "%~dp0dist"
    if exist "%~dp0build"         rd /s /q "%~dp0build"
    if exist "%~dp0msix_staging"  rd /s /q "%~dp0msix_staging"
    del /q "%~dp0*.spec" 2>nul
    echo [+] Cleaned.
    goto :eof
)

echo [!] Unknown command: %CMD%
exit /b 1
