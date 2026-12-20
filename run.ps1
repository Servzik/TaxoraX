param([switch]$Offline, [switch]$OpenBrowser, [int]$Port = 8765)

$ErrorActionPreference = 'Stop'

Set-Location -LiteralPath $PSScriptRoot

$taskVenvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$taskDepsStamp = Join-Path $PSScriptRoot '.venv\.itr-deps-ready'
$taskRequirements = Join-Path $PSScriptRoot 'requirements.txt'
$taskWheelhouse = Join-Path $PSScriptRoot 'wheelhouse'
$taskCli = Join-Path $PSScriptRoot 'cli.py'
$taskUrl = "http://127.0.0.1:$Port"

# ------------------------------------------------------------
# Already running? Open it, unless it is running older code:
# then stop that TaxoraX server so the new version starts below.
# ------------------------------------------------------------

$taskRunning = $null
try { $taskRunning = Invoke-RestMethod -Uri "$taskUrl/api/session" -TimeoutSec 2 } catch { }
if ($taskRunning) {
    $taskCurrent = $null
    if (Test-Path -LiteralPath $taskVenvPython) {
        try { $taskCurrent = (& $taskVenvPython -c 'from api.build import code_build; print(code_build())' 2>$null | Select-Object -Last 1) } catch { }
    }
    if ($taskRunning.build -and $taskCurrent -and ($taskRunning.build -eq $taskCurrent)) {
        Write-Host "TaxoraX is already running at $taskUrl"
        if ($OpenBrowser) { Start-Process $taskUrl }
        exit 0
    }
    Write-Host 'TaxoraX has been updated since it started. Restarting it with the new version...'
    $taskConn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($taskConn) {
        $taskProc = Get-CimInstance Win32_Process -Filter "ProcessId=$($taskConn.OwningProcess)" -ErrorAction SilentlyContinue
        if ($taskProc -and $taskProc.CommandLine -like '*cli.py*run*') {
            Stop-Process -Id $taskConn.OwningProcess -Force
            for ($i = 0; $i -lt 20 -and (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue); $i++) { Start-Sleep -Milliseconds 250 }
            Write-Host 'Stopped the old TaxoraX server. Your saved returns are untouched; unlock the vault again after it opens.'
        }
        else {
            throw "Port $Port is used by another program. Close it, or start TaxoraX on another port: run.ps1 -Port 8766"
        }
    }
}

# ------------------------------------------------------------
# Find Python 3.12+ (only needed the first time)
# ------------------------------------------------------------

function Find-SystemPython {
    $candidates = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in '-3.14', '-3.13', '-3.12', '-3') {
            try { $candidates += (& py $v -c 'import sys; print(sys.executable)' 2>$null) } catch { }
        }
    }
    foreach ($name in 'python', 'python3') {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -notlike '*WindowsApps*') { $candidates += $cmd.Source }
    }
    $candidates += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object FullName
    foreach ($exe in ($candidates | Where-Object { $_ } | Select-Object -Unique)) {
        try {
            & $exe -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>$null
            if ($LASTEXITCODE -eq 0) { return $exe }
        } catch { }
    }
    return $null
}

if (-not (Test-Path -LiteralPath $taskVenvPython)) {
    $taskSystemPython = Find-SystemPython
    if (-not $taskSystemPython) {
        throw 'Python 3.12 or newer was not found. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH"), then run this again.'
    }
    Write-Host "Using Python: $taskSystemPython"
}

# ------------------------------------------------------------
# Create virtual environment
# ------------------------------------------------------------

if (-not (Test-Path -LiteralPath $taskVenvPython)) {

    Write-Host ''
    Write-Host 'Creating Python virtual environment...'

    & $taskSystemPython -m venv (Join-Path $PSScriptRoot '.venv')

    if ($LASTEXITCODE -ne 0) {
        throw 'Could not create the local virtual environment.'
    }
}

# Verify virtual environment was created

if (-not (Test-Path -LiteralPath $taskVenvPython)) {
    throw "Virtual environment Python was not created: $taskVenvPython"
}

Write-Host 'Virtual environment ready.'

# ------------------------------------------------------------
# Install dependencies
# ------------------------------------------------------------

# Reinstall whenever requirements.txt changes (new readers, OCR, updates), not only the first time.
$taskReqHash = if (Test-Path -LiteralPath $taskRequirements) { (Get-FileHash -LiteralPath $taskRequirements -Algorithm SHA256).Hash } else { '' }
$taskStampValue = if (Test-Path -LiteralPath $taskDepsStamp) { (Get-Content -LiteralPath $taskDepsStamp -Raw).Trim() } else { '' }

if ($taskStampValue -ne $taskReqHash) {

    Write-Host ''
    Write-Host 'Installing Python dependencies (first run, or the app was updated)...'

    if (-not (Test-Path -LiteralPath $taskRequirements)) {
        throw "requirements.txt not found: $taskRequirements"
    }

    if ($Offline) {

        if (-not (Test-Path -LiteralPath $taskWheelhouse)) {
            throw "Offline mode requested, but wheelhouse was not found: $taskWheelhouse"
        }

        Write-Host 'Offline mode: installing from wheelhouse...'

        & $taskVenvPython `
            -m pip install `
            --no-index `
            --find-links $taskWheelhouse `
            -r $taskRequirements
    }
    else {

        Write-Host 'Online mode: installing from PyPI...'

        & $taskVenvPython `
            -m pip install `
            -r $taskRequirements
    }

    if ($LASTEXITCODE -ne 0) {
        throw 'Dependency installation failed.'
    }

    Set-Content `
        -LiteralPath $taskDepsStamp `
        -Value $taskReqHash `
        -Encoding UTF8
}

# ------------------------------------------------------------
# Start application
# ------------------------------------------------------------

if (-not (Test-Path -LiteralPath $taskCli)) {
    throw "cli.py not found: $taskCli"
}

Write-Host ''
Write-Host '=========================================='
Write-Host ' TaxoraX'
Write-Host " $taskUrl"
Write-Host ' Keep this window open while you use the app.'
Write-Host ' Close it (or press Ctrl+C) to stop.'
Write-Host '=========================================='
Write-Host ''

if ($OpenBrowser) {
    # Open the browser once the server answers (up to 30 seconds).
    Start-Job -ArgumentList $taskUrl -ScriptBlock {
        param($url)
        for ($i = 0; $i -lt 60; $i++) {
            try { Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 1 | Out-Null; Start-Process $url; return } catch { Start-Sleep -Milliseconds 500 }
        }
    } | Out-Null
}

& $taskVenvPython $taskCli run --port $Port
