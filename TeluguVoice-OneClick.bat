@echo off
setlocal EnableExtensions EnableDelayedExpansion
title TeluguVoice - One Click (Install + Update + Run)

REM ====================================================================
REM  TELUGUVOICE - ONE-CLICK launcher for Windows 10 / 11
REM  https://github.com/annagirimokshith7/TELUGUVOICE
REM
REM  Double-click this file. It does everything automatically:
REM    [1/5] Installs Git if it is missing (uses winget)
REM    [2/5] Installs Python 3.11 if it is missing (uses winget)
REM    [3/5] Downloads the latest code from GitHub - or updates the
REM          copy you already have - so every fix lands automatically
REM    [4/5] Creates a private Python environment and installs:
REM            - the app + neural voices (fast, required)
REM            - AI extras: CUDA torch for your RTX 4050, video
REM              dubbing, translation, Kokoro (best effort)
REM    [5/5] Starts the server and opens http://localhost:8000
REM
REM  Advanced (run from a terminal):
REM      TeluguVoice-OneClick.bat repair   wipe the venv and reinstall
REM      TeluguVoice-OneClick.bat core     skip the big AI extras
REM
REM  If anything goes wrong:
REM    - this window stays open with the error
REM    - the full log opens in Notepad and is saved as
REM        %USERPROFILE%\TeluguVoice-last-run.txt
REM    - send the error or the log back to the assistant in the chat.
REM      A fix is pushed to GitHub - then just run this file again.
REM
REM  NOTE: C:\Users\<you>\TeluguVoice is managed by this launcher.
REM        Do not keep personal files inside that folder.
REM ====================================================================

set "REPO_URL=https://github.com/annagirimokshith7/TELUGUVOICE.git"
set "APP_DIR=%USERPROFILE%\TeluguVoice"
set "PORT=8000"
set "LOGFILE=%USERPROFILE%\TeluguVoice-last-run.txt"
set "LAUNCHER=TeluguVoice-OneClick.bat"

>"%LOGFILE%" echo ===== TeluguVoice run started %DATE% %TIME% =====

echo.
echo  ============================================================
echo    TELUGUVOICE  -  one click:  install + update + start
echo  ============================================================
echo    Code folder : %APP_DIR%
echo    Log file    : %LOGFILE%
echo  ============================================================
echo.

REM ------------------------------ winget ---------------------------
set "WINGET="
where winget >nul 2>nul && set "WINGET=winget"

REM ------------------------------ [1/5] Git ------------------------
echo [1/5] Checking Git ...
set "GITEXE="
where git >nul 2>nul
if not errorlevel 1 ( set "GITEXE=git" & goto :git_ok )
if exist "C:\Program Files\Git\cmd\git.exe" ( set "GITEXE=C:\Program Files\Git\cmd\git.exe" & goto :git_ok )
if exist "%LOCALAPPDATA%\Programs\Git\cmd\git.exe" ( set "GITEXE=%LOCALAPPDATA%\Programs\Git\cmd\git.exe" & goto :git_ok )
if not defined WINGET goto :no_git
echo       Installing Git - if a permission window appears, click Yes ...
( %WINGET% install -e --id Git.Git --accept-source-agreements --accept-package-agreements ) >>"%LOGFILE%" 2>&1
if exist "C:\Program Files\Git\cmd\git.exe" ( set "GITEXE=C:\Program Files\Git\cmd\git.exe" & goto :git_ok )
if exist "%LOCALAPPDATA%\Programs\Git\cmd\git.exe" set "GITEXE=%LOCALAPPDATA%\Programs\Git\cmd\git.exe"
if not defined GITEXE goto :no_git
:git_ok
echo       Git OK.
goto :step2

:no_git
echo       ERROR: Git is missing and could not be installed.
echo       Please install Git from https://git-scm.com/download/win
echo       then run this file again.
goto :fail

REM ------------------------------ [2/5] Python ---------------------
:step2
echo [2/5] Checking Python ...
set "PYBIN="
set "PYARG="
py -3 -c "print(1)" >nul 2>nul
if not errorlevel 1 ( set "PYBIN=py" & set "PYARG=-3" )
if defined PYBIN goto :py_verify
python -c "print(1)" >nul 2>nul
if errorlevel 1 goto :py_install
set "PYBIN=python"
goto :py_verify

:py_install
if not defined WINGET goto :no_python
echo       Installing Python 3.11 - if a permission window appears, click Yes ...
echo       This can take a few minutes. Please wait.
( %WINGET% install -e --id Python.Python.3.11 --accept-source-agreements --accept-package-agreements ) >>"%LOGFILE%" 2>&1
if exist "C:\Windows\py.exe" ( set "PYBIN=C:\Windows\py.exe" & set "PYARG=-3" )
if defined PYBIN goto :py_verify
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PYBIN=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if defined PYBIN goto :py_verify
if exist "C:\Program Files\Python311\python.exe" set "PYBIN=C:\Program Files\Python311\python.exe"
if defined PYBIN goto :py_verify
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYBIN=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined PYBIN goto :py_verify
if exist "C:\Program Files\Python312\python.exe" set "PYBIN=C:\Program Files\Python312\python.exe"
if defined PYBIN goto :py_verify
if exist "%LOCALAPPDATA%\Programs\Python\Python310\python.exe" set "PYBIN=%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
if defined PYBIN goto :py_verify
goto :no_python

:py_verify
"%PYBIN%" %PYARG% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if errorlevel 1 goto :old_python
echo       Python OK.
goto :step3

:old_python
echo       ERROR: Python 3.10 or newer is required, but the Python found
echo       on this PC is older. Install Python 3.11 from
echo       https://www.python.org/downloads/ and tick
echo       "Add python.exe to PATH", then run this file again.
goto :fail

:no_python
echo       ERROR: Python was not found and could not be installed.
echo       Please install Python 3.11 from https://www.python.org/downloads/
echo       and tick "Add python.exe to PATH", then run this file again.
goto :fail

REM ------------------------------ [3/5] code -----------------------
:step3
echo [3/5] Getting the latest TeluguVoice code from GitHub ...
if exist "%APP_DIR%\.git" goto :update_repo
if exist "%APP_DIR%" rmdir /s /q "%APP_DIR%"
echo       First run: downloading the app ...
( "%GITEXE%" clone "%REPO_URL%" "%APP_DIR%" ) >>"%LOGFILE%" 2>&1
if errorlevel 1 goto :clone_failed
echo       Download complete.
goto :code_ready

:clone_failed
echo       ERROR: download from GitHub failed - see the log file.
echo       Check your internet connection, then run this file again.
goto :fail

:update_repo
cd /d "%APP_DIR%"
set "BRANCH="
for /f "delims=" %%b in ('"%GITEXE%" rev-parse --abbrev-ref HEAD 2^>nul') do set "BRANCH=%%b"
if not defined BRANCH set "BRANCH=main"
( "%GITEXE%" fetch origin ) >>"%LOGFILE%" 2>&1
"%GITEXE%" rev-parse --verify "origin/!BRANCH!" >nul 2>nul
if errorlevel 1 (
    echo       Cannot reach GitHub right now - starting with the copy on this PC.
    goto :code_ready
)
( "%GITEXE%" reset --hard "origin/!BRANCH!" ) >>"%LOGFILE%" 2>&1
( "%GITEXE%" clean -fd ) >>"%LOGFILE%" 2>&1
echo       Updated to the latest version from GitHub.

:code_ready
cd /d "%APP_DIR%"

REM Always continue with the launcher that came from GitHub, so
REM fixes to this very file are used automatically.
if /i "%~f0"=="%APP_DIR%\%LAUNCHER%" goto :launcher_current
if not exist "%APP_DIR%\%LAUNCHER%" goto :launcher_current
echo       Handing over to the updated launcher from GitHub ...
call "%APP_DIR%\%LAUNCHER%" %1
exit /b !errorlevel!

:launcher_current

REM ------------------------------ [4/5] env ------------------------
echo [4/5] Preparing the Python environment ...
if /i "%~1"=="repair" (
    echo       REPAIR: removing the old environment for a clean reinstall ...
    if exist "venv" rmdir /s /q "venv"
)
if exist "venv\Scripts\python.exe" goto :venv_ready
echo       Creating the environment ...
( "%PYBIN%" %PYARG% -m venv venv ) >>"%LOGFILE%" 2>&1
if errorlevel 1 goto :venv_failed
( "venv\Scripts\python.exe" -m pip install --upgrade pip ) >>"%LOGFILE%" 2>&1
goto :venv_ready

:venv_failed
echo       ERROR: could not create the Python environment - see the log.
goto :fail

:venv_ready
set "REQHASH="
for /f "delims=" %%h in ('certutil -hashfile "pyproject.toml" SHA256 2^>nul ^| findstr /v ":"') do set "REQHASH=%%h"
set "LASTHASH="
if exist "venv\.core_hash" set /p LASTHASH=<"venv\.core_hash"
set "NEED_CORE="
if not exist "venv\.core_hash" set "NEED_CORE=1"
if not "!REQHASH!"=="!LASTHASH!" set "NEED_CORE=1"
if not defined NEED_CORE goto :core_ok
echo       Installing the app + neural voices - a few minutes on the
echo       first run. Please wait ...
( "venv\Scripts\python.exe" -m pip install -e ".[neural]" ) >>"%LOGFILE%" 2>&1
if errorlevel 1 goto :core_failed
>"venv\.core_hash" echo !REQHASH!
echo       Core installed.
goto :core_done

:core_failed
echo       ERROR: installing the app failed - see the log file.
goto :fail

:core_ok
echo       Core already installed - fast start.

:core_done
if /i "%~1"=="core" goto :extras_skipped
call :install_extras
:extras_skipped

REM ------------------------------ [5/5] start ----------------------
echo [5/5] Starting TeluguVoice ...
netstat -ano | find "LISTENING" | find ":%PORT% " >nul 2>nul
if errorlevel 1 goto :port_free
curl -s -m 2 "http://127.0.0.1:%PORT%/api/health" 2>nul | find /i "teluguvoice" >nul 2>&1
if errorlevel 1 goto :port_busy
echo       TeluguVoice is already running - opening the dashboard ...
start "" http://localhost:%PORT%
goto :already

:port_busy
echo       ERROR: port %PORT% is already used by another program.
echo       Close that program, or change the PORT number near the top
echo       of this file, then run it again.
goto :fail

:port_free
echo       Launching the server in a new window ...
start "TeluguVoice Server" /D "%APP_DIR%" cmd /k venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port %PORT%
echo       Waiting for the server to respond ...
set /a TRIES=0

:waitloop
ping -n 3 127.0.0.1 >nul
set /a TRIES+=1
where curl >nul 2>nul
if errorlevel 1 goto :no_curl
curl -s -m 2 "http://127.0.0.1:%PORT%/api/health" 2>nul | find /i "teluguvoice" >nul 2>&1
if not errorlevel 1 goto :server_up
if %TRIES% geq 60 goto :server_down
goto :waitloop

:no_curl
if %TRIES% geq 8 goto :server_maybe
goto :waitloop

:server_maybe
echo       curl was not found - opening the browser anyway ...
start "" http://localhost:%PORT%
goto :running

:server_up
start "" http://localhost:%PORT%

:running
echo.
echo  ============================================================
echo    TELUGUVOICE IS RUNNING  -  http://localhost:%PORT%
echo  ============================================================
echo    - Your browser opened the TeluguVoice dashboard.
echo    - The server runs in the OTHER window named
echo      "TeluguVoice Server" - keep that window open.
echo    - To STOP:  close the "TeluguVoice Server" window.
echo    - To UPDATE later:  just run this file again. It downloads
echo      the latest fixes from GitHub before starting.
echo  ============================================================
goto :done

:server_down
echo.
echo       ERROR: the server did not start within 2 minutes.
echo       Look at the "TeluguVoice Server" window, copy the error
echo       text and send it back to the assistant in the chat.
goto :fail

:already
echo.
echo This window can be closed. Log file: %LOGFILE%
pause
exit /b 0

:done
echo.
echo This window can be closed now. Log file: %LOGFILE%
pause
exit /b 0

REM ------------------------------ extras ---------------------------
:install_extras
if exist "venv\.extras_done" goto :eof
echo       Installing AI extras: CUDA torch, video dubbing, translation, Kokoro ...
echo       First run only - this can take 10-30 minutes depending on your
echo       internet speed. Please let it finish; everything is automatic.
where nvidia-smi >nul 2>nul
if errorlevel 1 goto :no_gpu
echo       NVIDIA GPU detected - downloading the CUDA build of PyTorch ...
( "venv\Scripts\python.exe" -m pip install torch --index-url https://download.pytorch.org/whl/cu121 ) >>"%LOGFILE%" 2>&1
if errorlevel 1 echo       GPU build of torch failed - the normal build will be used instead.
:no_gpu
( "venv\Scripts\python.exe" -m pip install -e ".[gpu,dub,translate,kokoro]" ) >>"%LOGFILE%" 2>&1
if errorlevel 1 (
    echo       Some AI extras could not be installed. The app still starts and
    echo       uses every voice that is available. Details: %LOGFILE%
)
>"venv\.extras_done" echo done
goto :eof

REM ------------------------------ failure --------------------------
:fail
echo.
echo  ============================================================
echo    SOMETHING WENT WRONG  -  this is easy to fix
echo  ============================================================
echo    1. Copy the error text above, or take a screenshot.
echo    2. Send it back to the assistant in the chat.
echo    3. The assistant pushes a fix to GitHub.
echo    4. Run this same file again - it updates itself and retries.
echo    Full details are in: %LOGFILE%
echo  ============================================================
start notepad "%LOGFILE%"
pause
exit /b 1
