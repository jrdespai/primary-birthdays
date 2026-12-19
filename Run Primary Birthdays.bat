@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

echo Primary Birthdays
echo.

set "PYTHON_CMD="
where py >nul 2>&1
if %ERRORLEVEL%==0 (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
  if !ERRORLEVEL!==0 set "PYTHON_CMD=py -3"
)
if not defined PYTHON_CMD (
  where python >nul 2>&1
  if !ERRORLEVEL!==0 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
    if !ERRORLEVEL!==0 set "PYTHON_CMD=python"
  )
)
if not defined PYTHON_CMD (
  where python3 >nul 2>&1
  if !ERRORLEVEL!==0 (
    python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
    if !ERRORLEVEL!==0 set "PYTHON_CMD=python3"
  )
)
if not defined PYTHON_CMD goto python_missing

set "VENV_PY=%~dp0.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
  echo Setting up Primary Birthdays for the first time.
  echo This can take a few minutes. Please leave this window open.
  echo.
  %PYTHON_CMD% -m venv "%~dp0.venv"
  if errorlevel 1 goto venv_failed
)
if not exist "%VENV_PY%" goto venv_failed

"%VENV_PY%" -c "import lcr, dotenv, jinja2" >nul 2>&1
if errorlevel 1 (
  echo Installing the programs Primary Birthdays needs...
  echo.
  if not exist "%~dp0requirements.txt" goto missing_requirements
  "%VENV_PY%" -m pip install -r "%~dp0requirements.txt"
  if errorlevel 1 goto pip_failed
  echo.
)

if not exist "%~dp0.env" (
  if not exist "%~dp0.env.example" goto missing_example
  copy /Y "%~dp0.env.example" "%~dp0.env" >nul
)
if not exist "%~dp0.env" goto need_env

findstr /I /C:"your@email.com" "%~dp0.env" >nul
if %ERRORLEVEL%==0 goto need_env
findstr /I /C:"your-church-account-password" "%~dp0.env" >nul
if %ERRORLEVEL%==0 goto need_env
findstr /C:"LCR_UNIT=123456" "%~dp0.env" >nul
if %ERRORLEVEL%==0 goto need_env
findstr /R /C:"LCR_USERNAME=[ ]*$" "%~dp0.env" >nul
if %ERRORLEVEL%==0 goto need_env
findstr /R /C:"LCR_PASSWORD=[ ]*$" "%~dp0.env" >nul
if %ERRORLEVEL%==0 goto need_env
findstr /R /C:"LCR_UNIT=[ ]*$" "%~dp0.env" >nul
if %ERRORLEVEL%==0 goto need_env

set "CHROME_FOUND="
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "CHROME_FOUND=1"
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "CHROME_FOUND=1"
if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "CHROME_FOUND=1"
if defined CHROME_BIN if exist "%CHROME_BIN%" set "CHROME_FOUND=1"
if not defined CHROME_FOUND goto chrome_missing

echo Creating the birthday report. A Chrome window may open so you can sign in.
echo.
"%VENV_PY%" "%~dp0main.py"
if errorlevel 1 goto report_failed

if not exist "%~dp0output\primary-birthdays.html" goto missing_html
start "" "%~dp0output\primary-birthdays.html"
echo.
echo The birthday report is open in your browser.
exit /b 0

:python_missing
echo Python was not found on this computer.
echo.
echo Install Python 3.9 or newer from https://www.python.org/downloads/
echo During setup, check the box that says Add python.exe to PATH.
echo Then double-click Run Primary Birthdays again.
goto fail_pause

:venv_failed
echo Primary Birthdays could not create its private Python folder.
echo Check that Python 3.9 or newer is installed, then try again.
goto fail_pause

:missing_requirements
echo The file requirements.txt is missing from this folder.
goto fail_pause

:pip_failed
echo Primary Birthdays could not install the programs it needs.
echo Check your internet connection, then double-click Run Primary Birthdays again.
goto fail_pause

:missing_example
echo The sample settings file .env.example is missing from this folder.
goto fail_pause

:need_env
echo Primary Birthdays needs your Church Account details before it can make the report.
echo.
echo A settings file named .env is in this same folder.
echo Open .env in Notepad and fill in:
echo.
echo   1. LCR_USERNAME  - your Church Account email (replace your@email.com^)
echo   2. LCR_PASSWORD  - your Church Account password (replace your-church-account-password^)
echo   3. LCR_UNIT      - your ward unit number (replace 123456^)
echo.
echo Your ward unit number is the number in parentheses next to your ward name
echo on the LCR home page.
echo.
echo Save .env, then double-click Run Primary Birthdays again.
echo.
echo These details stay on this computer. They are used only to sign in to LCR.
goto fail_pause

:chrome_missing
echo Google Chrome was not found on this computer.
echo.
echo Primary Birthdays uses Chrome to sign in to LCR.
echo Install Chrome from https://www.google.com/chrome/
echo Then double-click Run Primary Birthdays again.
goto fail_pause

:report_failed
echo.
echo The birthday report could not be created.
echo Read the messages above, fix the problem if you can, then try again.
goto fail_pause

:missing_html
echo The report finished, but the file output\primary-birthdays.html was not found.
goto fail_pause

:fail_pause
echo.
echo Press any key to close this window.
pause >nul
exit /b 1
