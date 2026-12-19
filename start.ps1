$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Write-Error "Virtual environment not found at $Py"
    exit 1
}

Write-Host "Starting FOMO Backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
$Backend = Start-Process -FilePath $Py -ArgumentList "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000" -PassThru -NoNewWindow

try {
    Write-Host "Starting FOMO Frontend on http://localhost:5173 ..." -ForegroundColor Cyan
    npm --prefix frontend run dev -- --port 5173
}
finally {
    if ($Backend -and -not $Backend.HasExited) {
        Stop-Process -Id $Backend.Id -Force -ErrorAction SilentlyContinue
    }
}
