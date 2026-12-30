@echo off
rem %1 = setup or menu. Runs elevated because the tool folder and D:\migration are for administrators only.
chcp 65001 >nul
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0' -ArgumentList '%1'"
  exit /b
)
cd /d "%~dp0.."
set "PATH=%CD%\bin;%PATH%"
set "VMOVA_DIR=D:\migration"
set "VMOVA_NFS=/migration"
set "VMOVA_REPORT=%CD%"
set VMOVA_LANGUAGE=
set KUBECONFIG=
for %%f in (*.yaml *.yml) do set "KUBECONFIG=%CD%\%%f"
if "%1"=="setup" goto setup
bin\python\python.exe -X utf8 -B bin\app\main.py --config bin\settings.yaml
goto end

:setup
rem Setup changes the folder permissions, so it must not run while a migration is running.
bin\python\python.exe -X utf8 -B bin\app\main.py --config bin\settings.yaml --idle
if errorlevel 1 goto end
echo vm-migrate Setup
echo.
echo Language
echo   1  English
echo   2  Japanese
:language
set "NUMBER="
set /p "NUMBER=Number (Enter for 1): "
if not defined NUMBER set "NUMBER=1"
if "%NUMBER:"=%"=="1" set "VMOVA_LANGUAGE=en"
if "%NUMBER:"=%"=="2" set "VMOVA_LANGUAGE=ja"
if not defined VMOVA_LANGUAGE echo   Enter 1 or 2.
if not defined VMOVA_LANGUAGE goto language
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File bin\setup.ps1
if errorlevel 1 goto end
bin\python\python.exe -X utf8 -B bin\app\main.py --config bin\settings.yaml --setup
:end
echo.
pause
