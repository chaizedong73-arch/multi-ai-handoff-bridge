param(
    [string]$RunName = "",
    [string]$PyWsl = '$HOME/recallloop-venv/bin/python'
)
$ErrorActionPreference = 'Stop'
$EvalDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $EvalDir
if (-not $RunName) {
    $RunName = Get-Date -Format 'yyyyMMdd-HHmmss'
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
$RunnerWsl = Convert-WinToWsl (Join-Path $EvalDir 'run_benchmark.py')
$McpRawWsl = "$RunDirWsl/mcp_raw.jsonl"

Write-Host "[run_eval] RunDir: $RunDirWin"
Write-Host "[run_eval] Step 1/2: MCP stdio tasks (T37-T40) via Windows Node..."
& node (Join-Path $EvalDir 'run_mcp_eval.mjs') --run-dir $RunDirWin --py-wsl $PyWsl
if ($LASTEXITCODE -ne 0) { throw "run_mcp_eval.mjs failed with exit $LASTEXITCODE" }

Write-Host "[run_eval] Step 2/2: Python trajectory tasks (T01-T36) + unified 40-task aggregation via WSL..."
$wslCmd = "$PyWsl '$RunnerWsl' --benchmark '$BenchWsl' --run-dir '$RunDirWsl' --mcp-raw '$McpRawWsl'"
& wsl.exe -e bash -lc $wslCmd
if ($LASTEXITCODE -ne 0) { throw "run_benchmark.py failed with exit $LASTEXITCODE" }

Write-Host "[run_eval] Report: $(Join-Path $RunDirWin 'report.md')"