@echo off
rem EHM Pixel Faces. Steam launch options for EHM:
rem   "<this folder>\EHM Faces Launcher.bat" %command%
cd /d "%~dp0"
title EHM Pixel Faces

rem Find Python: PATH, then a python.org install, then Anaconda.
set PY=python
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set PY="%%D\python.exe"
if exist "%USERPROFILE%\anaconda3\python.exe" set PY="%USERPROFILE%\anaconda3\python.exe"
%PY% --version >nul 2>nul
if errorlevel 1 goto nopython

rem First run only: install the two libraries the face generator needs.
%PY% -c "import PIL, numpy" >nul 2>nul
if errorlevel 1 goto install
goto faces

:install
echo First run: installing Pillow and numpy, one time only...
%PY% -m pip install --user --quiet --disable-pip-version-check pillow numpy

:faces
echo Updating EHM faces...
%PY% ehm_save_faces.py --game "%~1"
goto launch

:nopython
echo Python 3 was not found, so faces were skipped this time.
echo Install it from python.org and tick "Add python.exe to PATH".
timeout /t 6 >nul

:launch
if "%~1"=="" goto noargs
start "" %*
exit

:noargs
echo.
echo Add this to EHM's Steam launch options:
echo   "%~f0" %%command%%
pause
