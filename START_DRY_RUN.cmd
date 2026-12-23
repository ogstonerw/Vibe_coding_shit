@echo off
setlocal
pushd "%~dp0" || exit /b 2
chcp 65001 >nul
py -3.12 -V >nul 2>&1
if not errorlevel 1 (
    py -3.12 -X utf8 dry_run.py
    goto done
)
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if not errorlevel 1 (
    py -3 -X utf8 dry_run.py
    goto done
)
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if errorlevel 1 (
    echo Python 3.12 required. Install Python and restart this launcher.
    popd
    pause
    exit /b 2
)
python -X utf8 dry_run.py
:done
set "rc=%errorlevel%"
popd
if not "%rc%"=="0" pause
exit /b %rc%
