@echo off
setlocal EnableExtensions
title Gemini Web CDP (Port 9223)

set "CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if not exist "%CHROME%" (
  echo [ERROR] Chrome or Edge not found.
  pause
  exit /b 1
)

set "PROFILE=%LOCALAPPDATA%\GeminiWebCDP"
if not exist "%PROFILE%" mkdir "%PROFILE%"

echo [1/4] Stopping previous GeminiWebCDP browser instances (your normal Chrome is untouched)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*GeminiWebCDP*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
timeout /t 2 /nobreak >nul

echo [2/4] Checking local proxy 127.0.0.1:7897...
set "PROXY_ARG="
powershell -NoProfile -Command "if (Test-NetConnection 127.0.0.1 -Port 7897 -InformationLevel Quiet -WarningAction SilentlyContinue) { exit 0 } else { exit 1 }"
if not errorlevel 1 (
  echo   Proxy 7897 detected, enabling --proxy-server=http://127.0.0.1:7897
  set "PROXY_ARG=--proxy-server=http://127.0.0.1:7897 --proxy-bypass-list=127.0.0.1;localhost"
) else (
  echo   Proxy 7897 not detected, using system network settings
)

echo [3/4] Launching isolated Gemini Web browser on CDP port 9223...
start "" "%CHROME%" --remote-debugging-port=9223 --remote-allow-origins=* --user-data-dir="%PROFILE%" --no-first-run --no-default-browser-check %PROXY_ARG% "https://gemini.google.com/app"

echo [4/4] Waiting for CDP port 9223 to become ready...
powershell -NoProfile -Command "$ok=$false; for($i=0;$i -lt 20;$i++){ try { $r=Invoke-RestMethod -Uri 'http://127.0.0.1:9223/json/version' -TimeoutSec 2 -Proxy $null; if($r.webSocketDebuggerUrl){ Write-Host ('  OK: ' + $r.Browser) -ForegroundColor Green; $ok=$true; break } } catch {}; Start-Sleep -Seconds 1 }; if(-not $ok){ Write-Host '  WARN: Port 9223 not ready yet.' -ForegroundColor Yellow; exit 1 }"

echo.
echo Ready! CDP endpoint: http://127.0.0.1:9223
echo First time only: sign in to your Google account in the opened Chrome window.
timeout /t 4 >nul
