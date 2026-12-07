@echo off
rem ===========================================================================
rem  Art-Stream recorder (tkinter window)
rem  Script: modules\recorder\run_recorder.py
rem
rem  The recorder has NO command line parameters. Everything is set in the
rem  window, and the last values are saved to modules\recorder\settings.json
rem  (Art-Net port, universes, chips, fps, output folder, compression, ...).
rem
rem  PYTHON - python command. Change it if "python" is not in PATH, e.g.
rem           set "PYTHON=C:\Python312\python.exe"  or  set "PYTHON=py -3.12"
rem ===========================================================================
set "PYTHON=python"

rem Run from the repository root (the folder of this .bat), wherever it is started from.
cd /d "%~dp0"

%PYTHON% modules\recorder\run_recorder.py
if errorlevel 1 pause
