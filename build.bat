@echo off
rem Builds dist\ffxi_bridge\ (PyInstaller) and then the installer (Inno Setup).
setlocal
cd /d "%~dp0"

set VIGEM=redist\ViGEmBus_1.22.0_x64_x86_arm64.exe
set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe

echo Checking Python packages...
py -c "import pygame, vgamepad, PyInstaller" || (
  echo.
  echo Missing packages. Run:  py -m pip install pygame-ce vgamepad pyinstaller
  goto :fail
)

if not exist "%VIGEM%" (
  echo.
  echo Missing %VIGEM%
  echo Download it from the ViGEmBus GitHub releases page and put it in the redist folder.
  goto :fail
)

if not exist "%ISCC%" (
  echo.
  echo Inno Setup 6 not found. Install it from https://jrsoftware.org/isinfo.php
  goto :fail
)

echo Building the app...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
py -m PyInstaller --noconfirm --onedir --noconsole --name ffxi_bridge --collect-all vgamepad ffxi_bridge.py || goto :fail

echo Building the installer...
"%ISCC%" FFXIBridge.iss || goto :fail

echo.
echo Done. Your installer is in the "installer" folder.
pause
exit /b 0

:fail
echo.
echo Build failed.
pause
exit /b 1
