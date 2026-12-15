@echo off
rem DeepLearnEdu: one-click setup and start for Windows.
rem   run.bat         set up if needed, then start the app and open the browser
rem   run.bat setup   set up only (no admin prompt, no server)
rem   run.bat test    set up, then run the installation smoke test on a temporary database
rem   run.bat demo    start the app on the demo database (database\demo\deeplearnedu-demo.db) at port 5080
rem Needs only Python 3.12 or 3.13 (64-bit) from python.org. Safe to run again: data is kept.
setlocal EnableExtensions
cd /d "%~dp0"
set "MODE=%~1"
if /i "%MODE%"=="help" goto :usage
if /i "%MODE%"=="/?" goto :usage
if not "%MODE%"=="" if /i not "%MODE%"=="setup" if /i not "%MODE%"=="test" if /i not "%MODE%"=="demo" goto :usage

echo.
echo === DeepLearnEdu ===

rem ---------------------------------------------------------------- 1. Python
set "PYCHECK=import sys; sys.exit(0 if sys.version_info[:2] in ((3, 12), (3, 13)) and sys.maxsize > 2**32 else 1)"
set "VPY=.venv\Scripts\python.exe"
if not exist "%VPY%" goto :find_python
"%VPY%" -c "%PYCHECK%" >nul 2>&1
if errorlevel 1 (
  echo The .venv folder was made with an unsupported Python version.
  echo Delete the .venv folder and run run.bat again.
  goto :fail
)
goto :deps

:find_python
set "PY="
for %%V in (3.13 3.12) do if not defined PY py -%%V -c "%PYCHECK%" >nul 2>&1 && set "PY=py -%%V"
if not defined PY python -c "%PYCHECK%" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo Python 3.12 or 3.13 ^(64-bit^) was not found.
  echo Install it from https://www.python.org/downloads/windows/
  echo and tick "Add python.exe to PATH" during installation. Then run run.bat again.
  goto :fail
)
echo [1/5] Creating the Python environment ^(.venv^) with %PY% ...
%PY% -m venv .venv
if errorlevel 1 goto :fail

rem ---------------------------------------------------------------- 2. packages
:deps
"%VPY%" -m backend.utils.setup_helper deps-changed
if errorlevel 1 (
  echo [2/5] Packages are up to date.
  goto :env
)
if exist "wheels\" (
  echo [2/5] Installing packages offline from the wheels folder ...
  "%VPY%" -m pip install --disable-pip-version-check --no-index --find-links wheels -r requirements-lock.txt
) else (
  echo [2/5] Installing packages. The first time this downloads about 400 MB and takes several minutes ...
  "%VPY%" -m pip install --disable-pip-version-check -r requirements-lock.txt
)
if errorlevel 1 (
  echo Package installation failed. Check the internet connection, or see docs\INSTALL.md for the offline method.
  goto :fail
)
"%VPY%" -m backend.utils.setup_helper deps-done

rem ---------------------------------------------------------------- 3. settings
:env
echo [3/5] Settings ^(.env^) ...
"%VPY%" -m backend.utils.setup_helper env
if errorlevel 1 goto :fail

rem ---------------------------------------------------------------- 4. database
echo [4/5] Database ...
"%VPY%" database\init_db.py
if errorlevel 1 goto :fail
"%VPY%" -m backend.utils.setup_helper model

if /i "%MODE%"=="setup" goto :setup_done
if /i "%MODE%"=="test" goto :smoke
if /i "%MODE%"=="demo" goto :demo

rem ---------------------------------------------------------------- 5. first admin, then start
"%VPY%" -m backend.utils.setup_helper has-admin
if not errorlevel 1 goto :start
echo.
echo No administrator account exists yet. Create one now.
set "ADMIN_USER="
set "ADMIN_NAME="
set /p "ADMIN_USER=Admin username: "
set /p "ADMIN_NAME=Your full name: "
"%VPY%" database\create_admin.py --username "%ADMIN_USER%" --full-name "%ADMIN_NAME%"
if errorlevel 1 goto :fail

:start
for /f "delims=" %%U in ('%VPY% -m backend.utils.setup_helper url') do set "APP_URL=%%U"
echo [5/5] Starting DeepLearnEdu at %APP_URL%
echo       The browser opens by itself. Keep this window open; press Ctrl+C here to stop the app.
set "DLE_OPEN_BROWSER=1"
"%VPY%" run.py
rem Exit code 3: another copy of the app already uses the port (message printed above). Keep the window open.
if "%ERRORLEVEL%"=="3" (
  echo.
  pause
  endlocal & exit /b 3
)
goto :end

:demo
rem The demo database is a separate file built by database\demo\build_demo_db.py; the real database is not opened.
if not exist "database\demo\deeplearnedu-demo.db" (
  echo The demo database does not exist yet. Build it first ^(a few minutes^):
  echo   .venv\Scripts\python.exe database\demo\build_demo_db.py build
  goto :fail
)
set "DATABASE_PATH=database/demo/deeplearnedu-demo.db"
set "UPLOAD_DIR=database/demo/uploads"
set "CATALOG_SCHEDULER=0"
set "ALLOW_MODEL_DOWNLOAD=0"
set "PORT=5080"
set "DEMO_NOTICE=Demo database: people, marks and decisions are synthetic. The course catalogue is real (NPTEL, MIT OCW)."
"%VPY%" database\init_db.py --db database\demo\deeplearnedu-demo.db
if errorlevel 1 goto :fail
goto :start

:smoke
echo [5/5] Installation smoke test ...
"%VPY%" -m backend.smoke_test
if errorlevel 1 goto :fail
goto :end

:setup_done
echo Setup complete. Start the app with run.bat
goto :end

:usage
echo Usage: run.bat [setup^|test^|demo]
echo   run.bat         set up if needed, then start the app
echo   run.bat setup   set up only
echo   run.bat test    set up, then run the installation smoke test
echo   run.bat demo    start the app on the demo database ^(see docs\DEMO_GUIDE.md^)
goto :end

:fail
echo.
echo Setup stopped because of the error above. Nothing was deleted; fix it and run run.bat again.
endlocal & exit /b 1

:end
endlocal & exit /b 0
