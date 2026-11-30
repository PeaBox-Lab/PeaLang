@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "PY=python"
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY=py -3"
)

%PY% -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if errorlevel 1 (
    echo PeaLang needs Python 3.10 or newer.
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating .venv with %PY% ...
    %PY% -m venv .venv
    if errorlevel 1 exit /b 1
)
set "PY=.venv\Scripts\python.exe"

echo Installing PeaLang into .venv ...
"%PY%" -m pip install --disable-pip-version-check --upgrade pip
if errorlevel 1 exit /b 1

set "WHEEL="
for %%F in (dist\pealang-*-py3-none-any.whl) do if exist "%%F" set "WHEEL=%%F"
if defined WHEEL (
    "%PY%" -m pip install --disable-pip-version-check "%WHEEL%"
) else (
    "%PY%" -m pip install --disable-pip-version-check -e .
)
if errorlevel 1 exit /b 1

if "%~1"=="" (
    "%PY%" -m pealang.cli --help
    "%PY%" -m pealang.cli run examples\getting_started\hello.pea
    echo.
    echo Ready. Activate with .venv\Scripts\activate.bat
    echo Then run: pea run your_script.pea
    exit /b 0
)

"%PY%" -m pealang.cli %*
exit /b %ERRORLEVEL%
