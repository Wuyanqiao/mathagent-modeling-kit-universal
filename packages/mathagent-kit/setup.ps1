#!/usr/bin/env pwsh
$KitRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
& "$KitRoot\mma.ps1" setup @args
exit $LASTEXITCODE
