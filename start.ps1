# CodeGuard AI - one command that does everything (first run installs; later runs just start).
#   double-click start.bat   or   powershell -ExecutionPolicy Bypass -File start.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = "backend\.venv\Scripts\python.exe"

function Step($msg) { Write-Host "`n $msg" -ForegroundColor Cyan }

# -- prerequisites
foreach ($tool in "python", "node", "npm") {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-Host "Missing prerequisite: $tool. Install Python 3.11+ and Node 20+, then run again." -ForegroundColor Red
        exit 1
    }
}

# -- backend dependencies (first run, or when requirements change)
$reqStamp = "backend\.venv\.requirements.stamp"
$reqHash = (Get-FileHash backend\requirements-dev.txt -Algorithm SHA1).Hash
if (-not (Test-Path $py) -or -not (Test-Path $reqStamp) -or (Get-Content $reqStamp) -ne $reqHash) {
    Step "Installing backend dependencies"
    if (-not (Test-Path $py)) { python -m venv backend\.venv }
    & $py -m pip install --upgrade pip --quiet
    & $py -m pip install -r backend\requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Set-Content -Path $reqStamp -Value $reqHash
}

# -- frontend dependencies
if (-not (Test-Path "frontend\node_modules")) {
    Step "Installing frontend dependencies"
    Push-Location frontend; npm install --no-audit --no-fund; Pop-Location
}

# -- database (bundled PostgreSQL, no Docker needed)
Step "Starting PostgreSQL"
$out = & $py backend\scripts\dev_db.py start
if ($LASTEXITCODE -ne 0) { Write-Host $out -ForegroundColor Red; exit 1 }
$out | ForEach-Object { Write-Host "  $_" }
$dbUrl = ($out | Where-Object { $_ -like "DATABASE_URL=*" } | Select-Object -First 1)

# -- .env (created once; your API keys are never overwritten)
if (-not (Test-Path ".env")) { Copy-Item .env.example .env }
$env = Get-Content .env -Raw
if ($dbUrl -and $env -match "(?m)^DATABASE_URL=.*(localhost:5432|127\.0\.0\.1:\d+)/codeguard\s*$") {
    $env = [regex]::Replace($env, "(?m)^DATABASE_URL=.*$", $dbUrl)
    Set-Content -Path .env -Value $env -NoNewline -Encoding utf8
}
$ai = if ($env -match "(?m)^GEMINI_API_KEY=\S+") { "Gemini" } elseif ($env -match "(?m)^OPENAI_API_KEY=\S+") { "ChatGPT (OpenAI)" } elseif ($env -match "(?m)^ANTHROPIC_API_KEY=\S+") { "Claude (Anthropic)" } else { "built-in offline explainer (add an API key in the app's Settings page)" }
if ($ai -notlike "built-in*") { $ai += " from .env (keys saved in Settings take precedence)" }
Write-Host "  AI explanations: $ai"

# -- demo data on the very first run
$first = & $py backend\scripts\has_data.py 2>$null
if ($first -ne "True") {
    Step "Loading demo scenarios"
    & $py backend\scripts\seed.py 2>&1 | Where-Object { $_ -match "^[+=]" } | ForEach-Object { Write-Host "  $_" }
}

# -- run
$root = (Resolve-Path $PSScriptRoot).Path

# taskkill through cmd so its messages never reach PowerShell (with ErrorActionPreference=Stop,
# Windows PowerShell 5.1 turns any stderr line from a native command into a fatal error).
function Stop-Tree([int]$procId) { cmd /c "taskkill /PID $procId /T /F >nul 2>&1" | Out-Null }

function Get-Proc([int]$procId) { Get-CimInstance Win32_Process -Filter "ProcessId=$procId" -ErrorAction SilentlyContinue }

function Test-Ours($proc) { $proc -and $proc.CommandLine -and $proc.CommandLine.ToLower().Contains($root.ToLower()) }

# Leftovers from an earlier run of THIS folder (e.g. a window that was killed) would block the ports.
# Only processes whose command line points into this folder are stopped; anything else is reported.
foreach ($port in 8000, 5173) {
    foreach ($c in @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) {
        $proc = Get-Proc $c.OwningProcess
        if (-not (Test-Ours $proc)) {
            $name = if ($proc) { $proc.Name } else { "unknown" }
            Write-Host "Port $port is used by another program ($name, pid $($c.OwningProcess)). Close it and run again." -ForegroundColor Red
            exit 1
        }
        # venv python.exe / npm.cmd are launchers whose child does the listening: stop from the top of our tree.
        $top = $proc
        for ($k = 0; $k -lt 5; $k++) {
            $parent = Get-Proc $top.ParentProcessId
            if ((Test-Ours $parent) -and $parent.Name -in "python.exe", "node.exe", "cmd.exe") { $top = $parent } else { break }
        }
        Stop-Tree $top.ProcessId
        Write-Host "  stopped a previous CodeGuard process on port $port"
    }
    for ($k = 0; $k -lt 10 -and (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue); $k++) { Start-Sleep -Milliseconds 500 }
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        Write-Host "Port $port is still busy. Close the program using it and run again." -ForegroundColor Red
        exit 1
    }
}

Step "Starting the API (:8000) and the web UI (:5173)"
$logs = Join-Path $root ".devdata\logs"
New-Item -ItemType Directory -Force $logs | Out-Null
# -NoNewWindow keeps both inside THIS console: closing this window, Ctrl+C or Enter stops them too.
$api = Start-Process -PassThru -NoNewWindow -FilePath $py `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--port", "8000", "--reload", "--reload-dir", "backend\app" `
    -RedirectStandardOutput "$logs\api.log" -RedirectStandardError "$logs\api.err.log"
$web = Start-Process -PassThru -NoNewWindow -FilePath "npm.cmd" -WorkingDirectory "frontend" -ArgumentList "run", "dev" `
    -RedirectStandardOutput "$logs\web.log" -RedirectStandardError "$logs\web.err.log"

function Stop-CodeGuard {
    foreach ($p in @($api, $web)) { if ($p -and -not $p.HasExited) { Stop-Tree $p.Id } }
}

try {
    $ready = $false
    for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
        Start-Sleep -Seconds 1
        if ($api.HasExited) { break }
        try { $ready = (Invoke-WebRequest "http://127.0.0.1:8000/api/health" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch { }
    }
    if (-not $ready) {
        Write-Host "The API did not start. Last lines of $logs\api.err.log:" -ForegroundColor Red
        Get-Content "$logs\api.err.log" -Tail 15 -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "  $_" }
        exit 1
    }
    Start-Sleep -Seconds 2
    Start-Process "http://localhost:5173"

    Write-Host "`n CodeGuard AI is running:  http://localhost:5173   (API docs: http://localhost:8000/api/docs)" -ForegroundColor Green
    Write-Host "  Logs: $logs"
    Write-Host "  Press Enter (or close this window) to stop it. PostgreSQL keeps running; stop it with: $py backend\scripts\dev_db.py stop"
    [void](Read-Host)
}
finally {
    Stop-CodeGuard
    Write-Host "Stopped."
}
