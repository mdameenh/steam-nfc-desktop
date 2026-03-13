@echo off
:: =============================================================================
:: build.bat - Steam Card Desktop
:: =============================================================================
setlocal EnableDelayedExpansion

set "ROOT=%~dp0"
set "VENV=%ROOT%.venv"
set "PY=%VENV%\Scripts\python.exe"
set "PIP=%VENV%\Scripts\pip.exe"
set "ICON=%ROOT%assets\icon.ico"
set "CMD=%~1"
if "%CMD%"=="" set "CMD=help"

if /i "%CMD%"=="help" (
    echo.
    echo  build.bat install     Create venv and install dependencies
    echo  build.bat run         Run the desktop application from source
    echo  build.bat dist        Build standalone SteamCard.exe  [dist\SteamCard.exe]
    echo  build.bat installer   Build Inno Setup installer       [dist\SteamCard-Setup.exe]
    echo  build.bat msix        Package as MSIX for Windows Store / sideload
    echo  build.bat clean       Remove venv, dist, build artefacts
    echo.
    goto :eof
)

:: ── install ──────────────────────────────────────────────────────────────────
if /i "%CMD%"=="install" (
    echo [*] Creating virtual environment ...
    python -m venv "%VENV%"
    "%PIP%" install --upgrade pip --quiet
    "%PIP%" install -r "%ROOT%requirements.txt" --quiet
    echo [+] Done. Run: build.bat run
    goto :eof
)

:: ── run ──────────────────────────────────────────────────────────────────────
if /i "%CMD%"=="run" (
    if not exist "%PY%" ( echo [!] Run "build.bat install" first. & exit /b 1 )
    "%PY%" "%ROOT%src\main.py"
    goto :eof
)

:: ── dist ─────────────────────────────────────────────────────────────────────
if /i "%CMD%"=="dist" (
    if not exist "%PY%" ( echo [!] Run "build.bat install" first. & exit /b 1 )

    echo [*] Installing PyInstaller ...
    "%PIP%" install pyinstaller --quiet

    :: Generate assets folder and icon if missing
    if not exist "%ROOT%assets" mkdir "%ROOT%assets"
    if not exist "%ICON%" (
        echo [*] Generating icon.ico ...
        "%PY%" "%ROOT%src\make_icon.py"
    )

    echo [*] Building SteamCard.exe ...

    if exist "%ICON%" (
        echo [*] Using icon: %ICON%
        "%PY%" -m PyInstaller ^
            --noconfirm ^
            --onefile ^
            --windowed ^
            --name "SteamCard" ^
            --icon "%ICON%" ^
            --add-data "%ROOT%assets;assets" ^
            --hidden-import pystray._win32 ^
            --hidden-import PIL._tkinter_finder ^
            --hidden-import qrcode.image.pil ^
            --hidden-import websockets ^
            "%ROOT%src\main.py"
    ) else (
        echo [~] icon.ico not found - building without custom icon
        "%PY%" -m PyInstaller ^
            --noconfirm ^
            --onefile ^
            --windowed ^
            --name "SteamCard" ^
            --hidden-import pystray._win32 ^
            --hidden-import PIL._tkinter_finder ^
            --hidden-import qrcode.image.pil ^
            --hidden-import websockets ^
            "%ROOT%src\main.py"
    )

    if exist "%ROOT%dist\SteamCard.exe" (
        echo [+] Built: dist\SteamCard.exe
    ) else (
        echo [!] Build failed - check output above.
        exit /b 1
    )
    goto :eof
)

:: ── installer ────────────────────────────────────────────────────────────────
if /i "%CMD%"=="installer" (
    call "%ROOT%build.bat" dist
    if not exist "%ROOT%dist\SteamCard.exe" ( echo [!] dist\SteamCard.exe missing. & exit /b 1 )

    set "ISCC="
    for %%P in (
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
        "C:\Program Files\Inno Setup 6\ISCC.exe"
        "C:\Program Files (x86)\Inno Setup 5\ISCC.exe"
    ) do (
        if exist %%P set "ISCC=%%P"
    )

    if not defined ISCC (
        echo [!] Inno Setup not found.
        echo     Download from: https://jrsoftware.org/isdl.php
        echo     Then re-run: build.bat installer
        exit /b 1
    )

    echo [*] Compiling installer ...
    "%ISCC%" "%ROOT%installer\SteamCard.iss"

    if exist "%ROOT%dist\SteamCard-Setup.exe" (
        echo [+] Installer: dist\SteamCard-Setup.exe
    ) else (
        echo [!] Inno Setup failed - check output above.
        exit /b 1
    )
    goto :eof
)

:: ── msix ─────────────────────────────────────────────────────────────────────
if /i "%CMD%"=="msix" (
    call "%ROOT%build.bat" dist
    if not exist "%ROOT%dist\SteamCard.exe" ( echo [!] Build dist first. & exit /b 1 )
    echo [*] Packaging MSIX ...
    if not exist "%ROOT%msix_staging" mkdir "%ROOT%msix_staging"
    copy "%ROOT%dist\SteamCard.exe"    "%ROOT%msix_staging\"
    copy "%ROOT%Package.appxmanifest"  "%ROOT%msix_staging\"
    xcopy /E /I /Q "%ROOT%assets"      "%ROOT%msix_staging\assets"
    MakeAppx.exe pack /d "%ROOT%msix_staging" /p "%ROOT%dist\SteamCard.msix" /nv
    echo [+] MSIX: dist\SteamCard.msix
    echo [!] Sign before installing:
    echo     SignTool sign /fd SHA256 /a dist\SteamCard.msix
    goto :eof
)

:: ── clean ─────────────────────────────────────────────────────────────────────
if /i "%CMD%"=="clean" (
    if exist "%VENV%"              rd /s /q "%VENV%"
    if exist "%ROOT%dist"          rd /s /q "%ROOT%dist"
    if exist "%ROOT%build"         rd /s /q "%ROOT%build"
    if exist "%ROOT%msix_staging"  rd /s /q "%ROOT%msix_staging"
    del /q "%ROOT%*.spec" 2>nul
    echo [+] Cleaned.
    goto :eof
)

echo [!] Unknown command: %CMD%
exit /b 1
