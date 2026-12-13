@echo off
rem EHM Pixel Faces. Steam launch options for EHM:
rem   "<this folder>\EHM Faces Launcher.bat" %%command%%
cd /d "%~dp0"
set PY=python
if exist "%USERPROFILE%\anaconda3\python.exe" set PY="%USERPROFILE%\anaconda3\python.exe"
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
title EHM Pixel Faces
echo Updating EHM faces...
%PY% ehm_save_faces.py --game "%~1"
if "%~1"=="" (
  echo.
  echo Add this to EHM's Steam launch options:
  echo   "%~f0" %%command%%
  pause
  exit /b
)
start "" %*
exit
