@echo off
setlocal
echo.
echo ===========================================
echo       B.L.A.S.T. Daily Risk Check
echo ===========================================
echo.
cd /d "%~dp0"

echo Default Date: Today
echo Default Zip:  06426
echo.

set /p UserDate="Enter Date (YYYY-MM-DD) [Press Enter for Today]: "
if "%UserDate%"=="" (
    set DateArg=
) else (
    set DateArg=--date %UserDate%
)

set /p UserZip="Enter Zip Code [Press Enter for 06426]: "
if "%UserZip%"=="" (
    set ZipArg=--location 06426
) else (
    set ZipArg=--location %UserZip%
)

echo.
echo Running check...
echo Command: python tools/run_daily_check.py %ZipArg% %DateArg%
echo.

python tools/run_daily_check.py %ZipArg% %DateArg%

echo.
pause
endlocal
