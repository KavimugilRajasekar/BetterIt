@echo off
setlocal EnableDelayedExpansion

:: ============================================================
::  BetterIt Installer Builder
::  Produces:  installer\dist\BetterIt-Installer.exe
::
::  Requirements (auto-installed if missing):
::    - Python 3.8+   on PATH
::    - PyInstaller   (any recent version)
::    - Pillow        10.3.0   (PNG -> ICO conversion)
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

set "FONT_COMFORTAA=%ROOT_DIR%\fonts\Comfortaa\Comfortaa-VariableFont_wght.ttf"
set "FONT_PLAYWRITE=%ROOT_DIR%\fonts\Playwrite_US_Modern\PlaywriteUSModern.ttf"

set "DIST_DIR=%SCRIPT_DIR%\dist"
set "BUILD_DIR=%SCRIPT_DIR%\build"
set "SPEC_FILE=%SCRIPT_DIR%\BetterIt-Installer.spec"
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
    echo.
    pause & exit /b 1
)
for /f "tokens=*" %%V in ('python --version 2^>^&1') do set "PY_VER=%%V"
echo          !PY_VER!

:: ── 2. Source script ─────────────────────────────────────────────────────────
echo   [2/6]  Checking Install-BetterIt.py...
if not exist "%PY_SCRIPT%" (
    echo   [ERROR] Not found: %PY_SCRIPT%
    pause & exit /b 1
)
echo          Found.

:: ── 3. Logo PNG ──────────────────────────────────────────────────────────────
echo   [3/6]  Checking BetterIt-Installer.png...
if not exist "%LOGO_PNG%" (
    echo   [ERROR] Not found: %LOGO_PNG%
    pause & exit /b 1
)
echo          Found.

:: ── 4. Pillow ────────────────────────────────────────────────────────────────
echo   [4/6]  Checking Pillow...
python -c "import PIL" >nul 2>&1
if errorlevel 1 (
    echo          Installing Pillow 10.3.0...
    python -m pip install --quiet "Pillow==10.3.0"
    if errorlevel 1 ( echo   [ERROR] Could not install Pillow. & pause & exit /b 1 )
)
echo          OK.

:: ── 5. PyInstaller ───────────────────────────────────────────────────────────
echo   [5/6]  Checking PyInstaller...
python -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo          Installing PyInstaller...
    python -m pip install --quiet "pyinstaller"
    if errorlevel 1 ( echo   [ERROR] Could not install PyInstaller. & pause & exit /b 1 )
)
for /f "tokens=*" %%V in ('python -m PyInstaller --version 2^>^&1') do set "PYI_VER=%%V"
echo          v!PYI_VER!

:: ── 6. Convert PNG -> ICO ────────────────────────────────────────────────────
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
    echo     print^(f"FAIL: {e}"^, file=sys.stderr^); sys.exit^(1^)
) > "%CONV%"
python "%CONV%"
del "%CONV%" >nul 2>&1
if errorlevel 1 ( echo   [ERROR] PNG to ICO conversion failed. & pause & exit /b 1 )
echo          BetterIt-Installer.ico created.

:: ── Discover Tcl/Tk source directories via Python ────────────────────────────
::  We write a small helper script, run it, and capture its two output lines
::  into separate variables using a line counter.
echo.
echo   Locating Tcl/Tk directories...

set "TCLHELPER=%TEMP%\bi_tcl_discover.py"
set "TCLOUT=%TEMP%\bi_tcl_paths.txt"

(
    echo import tkinter as tk, os
    echo r = tk.Tk^(^); r.withdraw^(^)
    echo tcl = r.tk.call^('info', 'library'^)
    echo r.destroy^(^)
    echo # tcl = .../Python313/tcl/tcl8.6   -- init.tcl lives here
    echo # parent = .../Python313/tcl        -- contains tcl8.6/ and tk8.6/
    echo parent = os.path.dirname^(tcl^)
    echo tk_dir = os.path.join^(parent, 'tk8.6'^)
    echo if not os.path.isdir^(tk_dir^):
    echo     # fallback: same version suffix as tcl
    echo     import glob
    echo     hits = glob.glob^(os.path.join^(parent, 'tk*'^)^)
    echo     tk_dir = hits[0] if hits else ''
    echo print^(tcl^)
    echo print^(tk_dir^)
) > "%TCLHELPER%"

python "%TCLHELPER%" > "%TCLOUT%" 2>nul
del "%TCLHELPER%" >nul 2>&1

:: Read line 1 -> TCL_SRC,  line 2 -> TK_SRC
set "TCL_SRC="
set "TK_SRC="
set "_LINE=0"
for /f "usebackq delims=" %%L in ("%TCLOUT%") do (
    set /a "_LINE+=1"
    if "!_LINE!"=="1" set "TCL_SRC=%%L"
    if "!_LINE!"=="2" set "TK_SRC=%%L"
)
del "%TCLOUT%" >nul 2>&1

if not defined TCL_SRC (
    echo   [WARN] Could not locate Tcl directory - Tcl/Tk bundling may be incomplete.
    set "TCL_ADDDATA="
) else (
    echo          Tcl : !TCL_SRC!
    echo          Tk  : !TK_SRC!
    ::
    :: Map:  <TCL_SRC>  ->  tcl     (so _MEIPASS/tcl/init.tcl exists)
    ::        <TK_SRC>  ->  tk      (so _MEIPASS/tk/tk.tcl  exists)
    ::
    set "TCL_ADDDATA=--add-data "!TCL_SRC!;tcl""
    if defined TK_SRC (
        if exist "!TK_SRC!" set "TCL_ADDDATA=!TCL_ADDDATA! --add-data "!TK_SRC!;tk""
    )
)

:: ── Collect font --add-data args ─────────────────────────────────────────────
set "FONT_ARGS="
if exist "%FONT_COMFORTAA%" (
    echo          Embedding Comfortaa font.
    set "FONT_ARGS=!FONT_ARGS! --add-data "%FONT_COMFORTAA%;.""
) else (
    echo   [WARN] Comfortaa not found.
)
if exist "%FONT_PLAYWRITE%" (
    echo          Embedding Playwrite US Modern font.
    set "FONT_ARGS=!FONT_ARGS! --add-data "%FONT_PLAYWRITE%;.""
) else (
    echo   [WARN] Playwrite US Modern not found.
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
echo   Building BetterIt-Installer.exe  (this takes ~30-60 s)...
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
    !TCL_ADDDATA! ^
    --hidden-import=ctypes ^
    --hidden-import=json ^
    --hidden-import=urllib.request ^
    --hidden-import=urllib.error ^
    --hidden-import=socket ^
    --hidden-import=threading ^
    --hidden-import=shutil ^
    --hidden-import=tempfile ^
    --collect-all=tkinter ^
    --log-level=WARN ^
    "%PY_SCRIPT%"

if errorlevel 1 (
    echo.
    echo   ══════════════════════════════════════════
    echo   [ERROR] PyInstaller build failed.
    echo   ══════════════════════════════════════════
    goto :fail
)

:: ── Verify output ────────────────────────────────────────────────────────────
if not exist "%OUT_EXE%" (
    echo   [ERROR] Build finished but output not found: %OUT_EXE%
    goto :fail
)

for %%F in ("%OUT_EXE%") do set "EXE_BYTES=%%~zF"
set /a "EXE_MB=!EXE_BYTES! / 1048576"

:: ── Cleanup ──────────────────────────────────────────────────────────────────
if exist "%BUILD_DIR%" rmdir /s /q "%BUILD_DIR%"
if exist "%SPEC_FILE%" del  /q     "%SPEC_FILE%"
if exist "%LOGO_ICO%"  del  /q     "%LOGO_ICO%"

:: ── Success banner ───────────────────────────────────────────────────────────
echo.
echo   ══════════════════════════════════════════════════
echo    Build successful!
echo   ══════════════════════════════════════════════════
echo.
echo    Output  :  %OUT_EXE%
echo    Size    :  ~!EXE_MB! MB
echo.
echo    What's inside:
echo      - Single self-contained .exe  (--onefile)
echo      - No console window           (--noconsole)
echo      - Tcl/Tk fully bundled (Python 3.13 compatible)
echo      - BetterIt-Installer.png + fonts embedded
echo      - Check - Prompt - UAC - Install flow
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
