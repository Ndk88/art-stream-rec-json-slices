@echo off
rem ===========================================================================
rem  Art-Stream test sender (sends Art-Net instead of TouchDesigner / Madrix)
rem  Script: modules\artnet_sniffer\tools\send_test.py
rem
rem  Parameters (empty value = default of the script):
rem
rem  HOST        --host <ip>         Where to send. Default 127.0.0.1 (this PC).
rem                                  For another PC use its IP, e.g. 192.168.1.50
rem  PORT        --port <n>          UDP port. Default 6454 (standard Art-Net port)
rem  UNIVERSES   --universes <n>     How many universes to send. Default 1
rem  START       --start <n>         First universe (Art-Net port address, from 0).
rem                                  Default 0. In the recorder UI 0 is shown as
rem                                  "0.0.1 (U1)", 16 as "0.1.1 (U17)".
rem  CHIPS       --chips <n>         RGBW chips per universe, 1..128 (128 * 4 = 512
rem                                  channels). Default 104
rem  FPS         --fps <n>           Frames per second. Default 44.0
rem  DURATION    --duration <sec>    How long to send. Default 5.0; 0 = until Ctrl+C
rem  PATTERN     --pattern <name>    static, chase or rainbow. Default rainbow
rem                                    static  - even chips red, odd chips blue
rem                                    chase   - one white chip runs along the line
rem                                    rainbow - moving color rainbow
rem  DROP_EVERY  --drop-every <n>    Skip every n-th frame (simulates lost packets).
rem                                  Default 0 = never skip
rem  NO_SEQ      --no-seq            1 = send sequence number 0 (sequence check off)
rem  BROADCAST   --broadcast         1 = allow broadcast; use with a broadcast HOST,
rem                                  e.g. 255.255.255.255 or 192.168.1.255
rem
rem  PYTHON      python command, e.g. "python", "py -3.12", "C:\Python312\python.exe"
rem ===========================================================================
set "PYTHON=python"
set "HOST="
set "PORT="
set "UNIVERSES=3"
set "START="
set "CHIPS=128"
set "FPS=60"
set "DURATION=15"
set "PATTERN="
set "DROP_EVERY="
set "NO_SEQ="
set "BROADCAST="

rem Run from the repository root (the folder of this .bat), wherever it is started from.
cd /d "%~dp0"

set "ARGS="
if not "%HOST%"=="" set "ARGS=%ARGS% --host %HOST%"
if not "%PORT%"=="" set "ARGS=%ARGS% --port %PORT%"
if not "%UNIVERSES%"=="" set "ARGS=%ARGS% --universes %UNIVERSES%"
if not "%START%"=="" set "ARGS=%ARGS% --start %START%"
if not "%CHIPS%"=="" set "ARGS=%ARGS% --chips %CHIPS%"
if not "%FPS%"=="" set "ARGS=%ARGS% --fps %FPS%"
if not "%DURATION%"=="" set "ARGS=%ARGS% --duration %DURATION%"
if not "%PATTERN%"=="" set "ARGS=%ARGS% --pattern %PATTERN%"
if not "%DROP_EVERY%"=="" set "ARGS=%ARGS% --drop-every %DROP_EVERY%"
if "%NO_SEQ%"=="1" set "ARGS=%ARGS% --no-seq"
if "%BROADCAST%"=="1" set "ARGS=%ARGS% --broadcast"

echo %PYTHON% modules\artnet_sniffer\tools\send_test.py%ARGS%
%PYTHON% modules\artnet_sniffer\tools\send_test.py%ARGS%
pause
