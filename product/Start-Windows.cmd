@echo off
setlocal
pushd "%~dp0" || exit /b 1
where py >nul 2>&1
if errorlevel 1 (
    python serve.py --bootstrap %*
) else (
    py -3 serve.py --bootstrap %*
)
set "rc=%errorlevel%"
popd
if not "%rc%"=="0" (
    echo.
    echo Check docs\INSTALL.md and confirm Python 3.11+ is installed.
    pause
)
exit /b %rc%
