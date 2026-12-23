@echo off
setlocal
pushd "%~dp0" || exit /b 2
chcp 65001 >nul
if exist "apps\bot-farm-ui\dist\index.html" goto serve
pushd "apps\bot-farm-ui" || goto failed
call npm ci --no-fund --no-audit
if errorlevel 1 goto build_failed
call npm run build
if errorlevel 1 goto build_failed
popd

:serve
py -3.12 -V >nul 2>&1
if not errorlevel 1 (
    py -3.12 -X utf8 farm_server.py
    goto done
)
py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1
if not errorlevel 1 (
    py -3 -X utf8 farm_server.py
    goto done
)
python -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1
if errorlevel 1 (
    echo Python 3.12 required.
    goto failed
)
python -X utf8 farm_server.py
:done
set "rc=%errorlevel%"
popd
if not "%rc%"=="0" pause
exit /b %rc%

:build_failed
popd
echo Build failed. Check Node.js 20.19+ and npm.
:failed
popd
pause
exit /b 2
