@echo off
setlocal
set PORT=9223
set PROFILE=%LOCALAPPDATA%\GeminiWebCDP
set BROWSER=
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" set BROWSER=C:\Program Files\Google\Chrome\Application\chrome.exe
if "%BROWSER%"=="" if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" set BROWSER=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe
if "%BROWSER%"=="" if exist "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" set BROWSER=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
if "%BROWSER%"=="" (echo Chrome or Edge not found. & pause & exit /b 1)
set PROXY_ARGS=
powershell -NoProfile -Command "try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1', 7897); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>&1
if %errorlevel%==0 set PROXY_ARGS=--proxy-server=http://127.0.0.1:7897 --proxy-bypass-list=127.0.0.1;localhost
start "" "%BROWSER%" --remote-debugging-port=%PORT% --remote-allow-origins=* --user-data-dir="%PROFILE%" --no-first-run --no-default-browser-check %PROXY_ARGS% https://flow.google.com/
echo Launched Google Flow CDP on port %PORT%.
