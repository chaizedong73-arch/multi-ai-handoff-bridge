param(
    [ValidateSet('portable', 'local')]
    [string]$Mode = 'portable',
    [string]$PyWsl = '$HOME/recallloop-venv/bin/python'
)
$ErrorActionPreference = 'Stop'
$EvalDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$p = ($EvalDir -replace '\\', '/')
if ($p -match '^([A-Za-z]):/(.*)$') { $EvalWsl = "/mnt/$($Matches[1].ToLower())/$($Matches[2])" } else { $EvalWsl = $p }
& wsl.exe -e bash -lc "$PyWsl '$EvalWsl/reproduce.py' --mode $Mode"
if ($LASTEXITCODE -ne 0) { throw "reproduce.py failed with exit $LASTEXITCODE" }