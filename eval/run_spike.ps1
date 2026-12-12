param(
    [string]$RunName = "",
    [string]$PyWsl = '$HOME/recallloop-venv/bin/python'
)
$ErrorActionPreference = 'Stop'
$EvalDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $RunName) {
    $RunName = 'spike-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
}
$RunDirWin = Join-Path $EvalDir (Join-Path 'runs' $RunName)
New-Item -ItemType Directory -Force -Path $RunDirWin | Out-Null

function Convert-WinToWsl([string]$WinPath) {
    $p = $WinPath -replace '\\', '/'
    if ($p -match '^([A-Za-z]):/(.*)$') {
        return "/mnt/$($Matches[1].ToLower())/$($Matches[2])"
    }
    return $p
}

$RunDirWsl = Convert-WinToWsl $RunDirWin
$BenchWsl = Convert-WinToWsl (Join-Path $EvalDir 'benchmark_v1.json')
$RunnerWsl = Convert-WinToWsl (Join-Path $EvalDir 'spike_10x3.py')

Write-Host "[run_spike] RunDir: $RunDirWin"
$wslCmd = "$PyWsl '$RunnerWsl' --benchmark '$BenchWsl' --run-dir '$RunDirWsl'"
& wsl.exe -e bash -lc $wslCmd
if ($LASTEXITCODE -ne 0) { throw "spike_10x3.py failed with exit $LASTEXITCODE" }

Write-Host "[run_spike] Report: $(Join-Path $RunDirWin 'spike_report.md')"
Write-Host "[run_spike] Chart : $(Join-Path $RunDirWin 'spike_distribution.svg')"