#!/usr/bin/env pwsh
$KitRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:MATHAGENT_KIT_ROOT = $KitRoot
$env:PYTHONPATH = "$KitRoot\src$([IO.Path]::PathSeparator)$env:PYTHONPATH"
$env:PYTHONUTF8 = "1"
$env:PYTHONDONTWRITEBYTECODE = "1"
$RtPy = Join-Path $KitRoot "runtime\python\python.exe"
$Entry = Join-Path $KitRoot "bin\mma_entry.py"
if (Test-Path $RtPy) {
    & $RtPy -X utf8 $Entry @args
} else {
    & python -X utf8 $Entry @args
}
exit $LASTEXITCODE
