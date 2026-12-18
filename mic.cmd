@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Missing project environment. Run: py -3 -m venv .venv 1>&2
    popd
    exit /b 1
)
set "PATH=%CD%\gnu\bin;%PATH%"
".venv\Scripts\python.exe" -m mic %*
set "rc=%ERRORLEVEL%"
popd
exit /b %rc%
