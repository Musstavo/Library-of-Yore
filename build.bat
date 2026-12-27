@echo off
REM One-click build. Double-click it for the portable app (dist\LibraryOfYore.exe).
REM build_release.bat runs it with --release for everything a release needs.
REM The packages go into .build_env, so your own Python isn't changed.
setlocal
cd /d "%~dp0"

set "PY=python"
%PY% --version >nul 2>&1
if not errorlevel 1 goto :found
set "PY=py -3"
%PY% --version >nul 2>&1
if not errorlevel 1 goto :found
echo [ERROR] Python not found. Install Python 3.10 or newer from https://www.python.org
echo         and tick "Add python.exe to PATH".
goto :failed

:found
set "ENV_PY=.build_env\Scripts\python.exe"
if exist "%ENV_PY%" "%ENV_PY%" -m pip --version >nul 2>&1
if exist "%ENV_PY%" if not errorlevel 1 goto :packages
echo Setting up the build folder (only the first time)...
%PY% -m venv --clear .build_env
if errorlevel 1 goto :failed

:packages
echo Installing the packages. The first time this downloads about 300 MB...
"%ENV_PY%" -m pip install --quiet --disable-pip-version-check --upgrade -r requirements.txt
if errorlevel 1 (
    echo [ERROR] The packages couldn't be installed. Check your internet connection.
    goto :failed
)

"%ENV_PY%" build.py %*
if errorlevel 1 goto :failed

echo.
echo SUCCESS!
if exist release\SHA256.txt start "" release
pause
exit /b 0

:failed
echo.
echo The build didn't finish. The reason is above.
pause
exit /b 1
