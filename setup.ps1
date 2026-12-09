#!/usr/bin/env pwsh
$KitRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
& "$KitRoot\ma.ps1" setup @args
exit $LASTEXITCODE
