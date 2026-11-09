@echo off
rem Opens only the offline mock preview in docs; see docs\PAGES.md for the real web UI.
setlocal
set "PREVIEW=%~dp0docs\preview.html"

if not exist "%PREVIEW%" (
    echo Preview file not found:
    echo "%PREVIEW%"
    echo Make sure docs\preview.html is present in the project folder.
    pause
    exit /b 1
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$path = (Resolve-Path -LiteralPath $env:PREVIEW).Path; $url = [System.Uri]::new($path).AbsoluteUri; Start-Process -FilePath $url"
if errorlevel 1 (
    echo Could not open the preview in the default browser.
    pause
    exit /b 1
)

endlocal
