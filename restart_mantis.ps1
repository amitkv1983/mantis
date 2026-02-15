param(
    [int]$Port = 8501,
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$appPath = "app/ui/streamlit_app.py"

Write-Host "MANTIS restart started..."

# Stop old Streamlit process for this app if running.
$existing = Get-CimInstance Win32_Process |
    Where-Object {
        $_.Name -eq "python.exe" -and
        $_.CommandLine -match "streamlit run app/ui/streamlit_app.py"
    }

if ($existing) {
    foreach ($proc in $existing) {
        Write-Host "Stopping existing process PID=$($proc.ProcessId)"
        Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
    }
}

# Ensure venv exists.
if (-not (Test-Path $venvPython)) {
    Write-Host "Creating virtual environment (.venv)..."
    if (Get-Command py -ErrorAction SilentlyContinue) {
        py -3 -m venv .venv
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        python -m venv .venv
    } else {
        throw "Python 3 not found on PATH."
    }
}

# Install/update dependencies.
if (-not $SkipInstall) {
    Write-Host "Installing dependencies from requirements.txt..."
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -r requirements.txt
} else {
    Write-Host "Skipping dependency install (--SkipInstall set)."
}

# Launch Streamlit in background.
Write-Host "Starting Streamlit on port $Port..."
$proc = Start-Process -FilePath $venvPython `
    -ArgumentList "-m streamlit run $appPath --server.headless true --server.port $Port" `
    -WorkingDirectory $root `
    -PassThru

Start-Sleep -Seconds 3
$isListening = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue

if ($isListening) {
    Write-Host "MANTIS is running."
    Write-Host "URL: http://localhost:$Port"
    Write-Host "PID: $($proc.Id)"
    exit 0
}

throw "Streamlit did not start successfully. Check logs/output."
