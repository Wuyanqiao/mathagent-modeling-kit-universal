@echo off
setlocal DisableDelayedExpansion
set "NoDefaultCurrentDirectoryInExePath=1"
if not defined MODUS_NODE if exist "%~dp0..\..\node.exe" set "MODUS_NODE=%~dp0..\..\node.exe"
if not defined MODUS_NODE if exist "%~dp0..\..\node\node.exe" set "MODUS_NODE=%~dp0..\..\node\node.exe"
if not defined MODUS_NODE if exist "%~dp0..\..\..\Modus.exe" (
  set "MODUS_NODE=%~dp0..\..\..\Modus.exe"
  set "ELECTRON_RUN_AS_NODE=1"
)
if not defined MODUS_NODE set "MODUS_NODE=node"
"%MODUS_NODE%" "%~dp0..\dist\cli.js" %*
exit /b %errorlevel%
