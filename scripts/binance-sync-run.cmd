@echo off
rem 바이낸스 → 시트 동기화 ( 성훈♥나은 PC Windows 작업 스케줄러 'SondBinanceSync', 10분 간격 )
rem 등록: schtasks /Create /TN "SondBinanceSync" /TR "cmd /c \"%USERPROFILE%\pc-tools\binance-sync\run.cmd\"" /SC MINUTE /MO 10 /F /IT
rem 해제: schtasks /Delete /TN "SondBinanceSync" /F
@echo off
chcp 65001 >nul
set D=%USERPROFILE%\pc-tools\binance-sync
if not exist "%D%" mkdir "%D%"
if exist "%D%\sync.log" for %%A in ("%D%\sync.log") do if %%~zA GTR 1048576 del "%D%\sync.log"
echo [%DATE% %TIME%] start >> "%D%\sync.log"
curl -sL --max-time 60 -o "%D%\binance_sync.py.new" https://raw.githubusercontent.com/acesond/Sond-coin-app/main/scripts/binance_sync.py
if exist "%D%\binance_sync.py.new" move /Y "%D%\binance_sync.py.new" "%D%\binance_sync.py" >nul
python "%D%\binance_sync.py" --env-file "%D%\binance.env" --url "https://script.google.com/macros/s/AKfycbzrR9WYm67ggHFrCdu_b7aNxebxhs1OdMiMCQD21srCThXYU1tCmkTQC0cruB3bQncf/exec" --state "%D%\state.json" >> "%D%\sync.log" 2>&1
echo [%DATE% %TIME%] rc=%ERRORLEVEL% >> "%D%\sync.log"
