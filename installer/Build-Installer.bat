@echo off
setlocal EnableDelayedExpansion

:: ============================================================
::  BetterIt Installer Builder
::  Produces:  installer\dist\BetterIt-Installer.exe
::
::  Requirements (auto-installed if missing):
::    - Python 3.8+  on PATH
::    - PyInstaller  6.6.0
::    - Pillow       10.3.0  (PNG → ICO conversion)
::
::  Output: a single, console-less, self-contained .exe with
::  BetterIt-Installer.png baked in as the window icon.
:: ============================================================

:: ── Locate this script's directory ───────────────────────────────────────────
set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

set "ROOT_DIR=%SCRIPT_DIR%\.."

:: ── Source & asset paths ─────────────────────────────────────────────────────
set "PY_SCRIPT=%SCRIPT_DIR%\Install-BetterIt.py"
set "LOGO_PNG=%SCRIPT_DIR%\BetterIt-Installer.png"
set "LOGO_ICO=%SCRIPT_DIR%\BetterIt-Installer.ico"

:: Font paths (relative to project root)
set "FONT_COMFORTAA=%ROOT_DIR%\fonts\Comfortaa\Comfortaa-VariableFont_wght.ttf"
set "FONT_PLAYWRITE=%ROOT_DIR%\fonts\Playwrite_US_Modern\PlaywriteUSModern.ttf"

:: Output paths
set "DIST_DIR=%SCRIPT_DIR%\dist"
set "BUILD_DIR=%SCRIPT_DIR%\build"
set "SPEC_FILE=%SCRIPT_DIR%\Install-BetterIt.spec"
set "OUT_EXE=%DIST_DIR%\BetterIt-Installer.exe"

:: ── Banner ────────────────────────────────────────────────────────────────────
echo.
echo   ╔══════════════════════════════════════════╗
echo   ║      BetterIt  Installer Builder         ║
echo   ╚══════════════════════════════════════════╝
echo.

:: ── 1. Python ────────────────────────────────────────────────────────────────
echo   [1/6]  Checking Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo   [ERROR] Python not found on PATH.
    echo          Install Python 3.8+ from https://python.org
    echo          and tick "Add Python to PATH" during setup.
    echo.
    pause & exit /b 1
)
for /f "tokens=*" %%V in ('python --version 2^>^&1') do set "PY_VER=%%V"
echo          !PY_VER!

:: ── 2. Source script ─────────────────────────────────────────────────────────
echo   [2/6]  Checking Install-BetterIt.py...
if not exist "%PY_SCRIPT%" (
    echo.
    echo   [ERROR] Not found: %PY_SCRIPT%
    echo.
    pause & exit /b 1
)
echo          Found.

:: ── 3. Logo PNG ──────────────────────────────────────────────────────────────
echo   [3/6]  Checking BetterIt-Installer.png...
if not exist "%LOGO_PNG%" (
    echo.
    echo   [ERROR] Not found: %LOGO_PNG%
    echo          Place BetterIt-Installer.png in the installer\ folder.
    echo.
    pause & exit /b 1
)
echo          Found.

:: ── 4. Pillow ────────────────────────────────────────────────────────────────
echo   [4/6]  Checking Pillow...
python -c "import PIL" >nul 2>&1
if errorlevel 1 (
    echo          Installing Pillow 10.3.0...
    python -m pip install --quiet "Pillow==10.3.0"
    if errorlevel 1 (
        echo   [ERROR] Could not install Pillow. Run:  pip install Pillow
        pause & exit /b 1
    )
)
echo          OK.

:: ── 5. PyInstaller ───────────────────────────────────────────────────────────
echo   [5/6]  Checking PyInstaller...
python -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo          Installing PyInstaller 6.6.0...
    python -m pip install --quiet "pyinstaller==6.6.0"
    if errorlevel 1 (
        echo   [ERROR] Could not install PyInstaller. Run:  pip install pyinstaller
        pause & exit /b 1
    )
)
for /f "tokens=*" %%V in ('python -m PyInstaller --version 2^>^&1') do set "PYI_VER=%%V"
echo          v!PYI_VER!

:: ── 6. Convert PNG → ICO (multi-size) ────────────────────────────────────────
echo   [6/6]  Converting PNG to ICO...

set "CONV=%TEMP%\bi_make_ico.py"
(
    echo from PIL import Image
    echo import sys
    echo src, dst = r"%LOGO_PNG%", r"%LOGO_ICO%"
    echo try:
    echo     img = Image.open^(src^).convert^("RGBA"^)
    echo     sizes = [^(16,16^),^(24,24^),^(32,32^),^(48,48^),^(64,64^),^(128,128^),^(256,256^)]
    echo     frames = [img.resize^(s, Image.LANCZOS^) for s in sizes]
    echo     frames[0].save^(dst, format="ICO", sizes=sizes, append_images=frames[1:]^)
    echo     print^("OK"^)
    echo except Exception as e:
    echo     print^(f"FAIL: {e}"^, file=sys.stderr^)
    echo     sys.exit^(1^)
) > "%CONV%"

python "%CONV%"
del "%CONV%" >nul 2>&1

if errorlevel 1 (
    echo   [ERROR] PNG → ICO conversion failed.
    echo          Make sure BetterIt-Installer.png is a valid image.
    pause & exit /b 1
)
echo          BetterIt-Installer.ico created.

:: ── Collect font --add-data args ─────────────────────────────────────────────
set "FONT_ARGS="

if exist "%FONT_COMFORTAA%" (
    echo          Embedding Comfortaa font.
    set "FONT_ARGS=!FONT_ARGS! --add-data "%FONT_COMFORTAA%;.""
) else (
    echo   [WARN] Comfortaa not found — will fall back to Segoe UI at runtime.
)

if exist "%FONT_PLAYWRITE%" (
    echo          Embedding Playwrite US Modern font.
    set "FONT_ARGS=!FONT_ARGS! --add-data "%FONT_PLAYWRITE%;.""
) else (
    echo   [WARN] Playwrite US Modern not found — will fall back to Comfortaa/Segoe UI.
)

:: ── Clean previous artifacts ─────────────────────────────────────────────────
echo.
echo   Cleaning previous build artifacts...
if exist "%DIST_DIR%"  rmdir /s /q "%DIST_DIR%"
if exist "%BUILD_DIR%" rmdir /s /q "%BUILD_DIR%"
if exist "%SPEC_FILE%" del  /q     "%SPEC_FILE%"
echo   Done.

:: ── PyInstaller ──────────────────────────────────────────────────────────────
echo.
echo   Building BetterIt-Installer.exe  (this takes ~30–60 s)...
echo.

python -m PyInstaller ^
    --onefile ^
    --noconsole ^
    --noupx ^
    --icon="%LOGO_ICO%" ^
    --name="BetterIt-Installer" ^
    --distpath="%DIST_DIR%" ^
    --workpath="%BUILD_DIR%" ^
    --specpath="%SCRIPT_DIR%" ^
    --add-data "%LOGO_PNG%;." ^
    !FONT_ARGS! ^
    --hidden-import=ctypes ^
    --hidden-import=ctypes.windll ^
    --hidden-import=json ^
    --hidden-import=urllib.request ^
    --hidden-import=urllib.error ^
    --hidden-import=socket ^
    --hidden-import=threading ^
    --hidden-import=shutil ^
    --hidden-import=tempfile ^
    --hidden-import=tkinter ^
    --hidden-import=tkinter.font ^
    --collect-all=tkinter ^
    --log-level=WARN ^
    "%PY_SCRIPT%"

if errorlevel 1 (
    echo.
    echo   ══════════════════════════════════════════
    echo   [ERROR] PyInstaller build failed.
    echo   Common causes:
    echo     - Antivirus blocking the build
    echo     - Missing Python packages
    echo     - Insufficient disk space
    echo   ══════════════════════════════════════════
    echo.
    goto :fail
)

:: ── Verify output ────────────────────────────────────────────────────────────
if not exist "%OUT_EXE%" (
    echo.
    echo   [ERROR] Build finished but output not found:
    echo          %OUT_EXE%
    echo.
    goto :fail
)

for %%F in ("%OUT_EXE%") do set "EXE_BYTES=%%~zF"
set /a "EXE_MB=!EXE_BYTES! / 1048576"

:: ── Clean up build noise (keep dist\ only) ───────────────────────────────────
if exist "%BUILD_DIR%" rmdir /s /q "%BUILD_DIR%"
if exist "%SPEC_FILE%" del  /q     "%SPEC_FILE%"
if exist "%LOGO_ICO%"  del  /q     "%LOGO_ICO%"

:: ── Success banner ───────────────────────────────────────────────────────────
echo.
echo   ══════════════════════════════════════════════════
echo    Build successful!
echo   ══════════════════════════════════════════════════
echo.
echo    Output   :  %OUT_EXE%
echo    Size     :  ~!EXE_MB! MB
echo.
echo    What's inside:
echo      - Single self-contained .exe  (--onefile)
echo      - No console window           (--noconsole)
echo      - BetterIt-Installer.png as window icon
echo      - Fonts embedded (Comfortaa + Playwrite US Modern)
echo      - Check → Prompt → UAC → Install flow
echo.
echo    Distribute:  installer\dist\BetterIt-Installer.exe
echo.
pause
exit /b 0

:fail
if exist "%BUILD_DIR%" rmdir /s /q "%BUILD_DIR%"
if exist "%LOGO_ICO%"  del  /q     "%LOGO_ICO%"
pause
exit /b 1
