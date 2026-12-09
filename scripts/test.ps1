# Run every test suite: backend (pytest, against a real PostgreSQL) and frontend (vitest + type check + build).
#   powershell -ExecutionPolicy Bypass -File scripts\test.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "`nBackend tests" -ForegroundColor Cyan
& backend\.venv\Scripts\python.exe -m pytest backend\tests
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Push-Location frontend
Write-Host "`nFrontend unit tests" -ForegroundColor Cyan
npm test
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Write-Host "`nFrontend type check + production build" -ForegroundColor Cyan
npm run build
$code = $LASTEXITCODE
Pop-Location
exit $code
