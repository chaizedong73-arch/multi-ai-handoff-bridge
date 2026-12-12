param(
    [string]$RunName = "",
    [string]$PyWsl = '$HOME/recallloop-venv/bin/python'
)
$ErrorActionPreference = 'Stop'
$EvalDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $RunName) {
    $RunName = 'fi-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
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
$RunnerWsl = Convert-WinToWsl (Join-Path $EvalDir 'fault_injection.py')
$McpResWsl = "$RunDirWsl/fi_mcp_results.jsonl"

Write-Host "[run_fi] RunDir: $RunDirWin"
Write-Host "[run_fi] Step 1/2: MCP stdio fault-injection (FI04,FI05,FI06,FI08,FI12,FI16)..."
& node (Join-Path $EvalDir 'fault_injection_mcp.mjs') --run-dir $RunDirWin --py-wsl $PyWsl
if ($LASTEXITCODE -ne 0) { throw "fault_injection_mcp.mjs failed with exit $LASTEXITCODE" }

Write-Host "[run_fi] Step 2/2: Python fault-injection (18 scenarios) + unified 24-scenario aggregation..."
$wslCmd = "$PyWsl '$RunnerWsl' --run-dir '$RunDirWsl' --mcp-results '$McpResWsl'"
& wsl.exe -e bash -lc $wslCmd
if ($LASTEXITCODE -ne 0) { throw "fault_injection.py failed with exit $LASTEXITCODE" }

Write-Host "[run_fi] Summary: $(Join-Path $RunDirWin 'fi_summary.json')"