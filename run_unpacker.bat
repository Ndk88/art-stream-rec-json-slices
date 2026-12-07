@echo off
rem ===========================================================================
rem  Art-Stream unpacker (console, runs until Ctrl+C)
rem  Script: modules\zip_worker\run_unpacker.py
rem
rem  Watches ROOT\incoming\ for show zips, checks them and publishes them to
rem  ROOT\shows\<name>\ for UE. Subfolders are created on the first start.
rem
rem  Parameters (empty value = default of the script):
rem
rem  ROOT          --root <folder>   REQUIRED. Working folder with incoming\,
rem                                  work\, shows\, processed\, rejected\,
rem                                  status\ and unpacker.log.
rem                                  Relative paths are from the repository root.
rem                                  Example: D:\ArtStream\server
rem  POLL          --poll <sec>      Seconds between scans of incoming\. Default 1.0
rem  ONCE          --once            1 = process what is in incoming\ once and exit.
rem                                  Empty = run until Ctrl+C.
rem  MAX_ZIP_MB    --max-zip-mb <n>  Max size of one .zip file in MB. Default 200
rem  MAX_FILES     --max-files <n>   Max number of files in one zip. Default 1000
rem  MAX_TOTAL_MB  --max-total-mb <n> Max unpacked size of one zip in MB. Default 4096
rem
rem  PYTHON        python command, e.g. "python", "py -3.12", "C:\Python312\python.exe"
rem ===========================================================================
set "PYTHON=python"
set "ROOT=modules\zip_worker\working_zips_area"
set "POLL="
set "ONCE="
set "MAX_ZIP_MB="
set "MAX_FILES="
set "MAX_TOTAL_MB="

rem Run from the repository root (the folder of this .bat), wherever it is started from.
cd /d "%~dp0"

set "ARGS=--root "%ROOT%""
if not "%POLL%"=="" set "ARGS=%ARGS% --poll %POLL%"
if "%ONCE%"=="1" set "ARGS=%ARGS% --once"
if not "%MAX_ZIP_MB%"=="" set "ARGS=%ARGS% --max-zip-mb %MAX_ZIP_MB%"
if not "%MAX_FILES%"=="" set "ARGS=%ARGS% --max-files %MAX_FILES%"
if not "%MAX_TOTAL_MB%"=="" set "ARGS=%ARGS% --max-total-mb %MAX_TOTAL_MB%"

echo %PYTHON% modules\zip_worker\run_unpacker.py %ARGS%
%PYTHON% modules\zip_worker\run_unpacker.py %ARGS%
pause
