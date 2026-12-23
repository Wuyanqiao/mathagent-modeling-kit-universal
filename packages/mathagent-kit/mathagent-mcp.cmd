@echo off
setlocal
set "KIT_ROOT=%~dp0"
if "%KIT_ROOT:~-1%"=="\" set "KIT_ROOT=%KIT_ROOT:~0,-1%"
set "MATHAGENT_KIT_ROOT=%KIT_ROOT%"
set "PYTHONPATH=%KIT_ROOT%\src;%PYTHONPATH%"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
if exist "%KIT_ROOT%\runtime\python\python.exe" (
    "%KIT_ROOT%\runtime\python\python.exe" -X utf8 "%KIT_ROOT%\bin\mcp_entry.py" %*
) else (
    python -X utf8 "%KIT_ROOT%\bin\mcp_entry.py" %*
)
exit /b %ERRORLEVEL%
