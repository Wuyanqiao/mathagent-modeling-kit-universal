@echo off
setlocal
set "KIT_ROOT=%~dp0"
if "%KIT_ROOT:~-1%"=="\" set "KIT_ROOT=%KIT_ROOT:~0,-1%"
echo ========================================================================
echo   MathAgent Modeling Kit - One-Command Universal Setup
echo   (Offline Runtime + Global CLI + Claude Code / Codex / DSH / Antigravity)
echo ========================================================================
call "%KIT_ROOT%\mma.cmd" setup %*
exit /b %ERRORLEVEL%
