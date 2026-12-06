param(
    [ValidateRange(1024, 65535)]
    [int]$Port = 8000
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
$indexPath = Join-Path $projectRoot 'frontend\dist\index.html'
$previewUrl = "http://localhost:$Port"
$probeUrl = "http://127.0.0.1:$Port"

if (!(Test-Path -LiteralPath $pythonPath)) {
    throw 'Python environment missing. Follow the initial setup in README.md first.'
}
if (!(Test-Path -LiteralPath $indexPath)) {
    throw 'Frontend build missing. Run npm ci and npm run build in frontend first.'
}

function Test-ArenaPreview {
    try {
        $health = Invoke-RestMethod "$probeUrl/healthz" -TimeoutSec 2
        $config = Invoke-RestMethod "$probeUrl/api/v1/config" -TimeoutSec 2
        return ($health.status -eq 'ok' -and $config.ruleset -eq 'arena-xq-v1' -and
            $config.dev_mode -eq $true -and $config.public_base_url -eq $previewUrl)
    } catch {
        return $false
    }
}

if (Test-ArenaPreview) {
    Write-Output "Preview is already running: $previewUrl"
    return
}
if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) {
    throw "Port $Port is occupied by a different service or configuration. Choose another -Port."
}

$dataPath = Join-Path $projectRoot 'data'
New-Item -ItemType Directory -Path $dataPath -Force | Out-Null
$stdoutPath = Join-Path $dataPath "preview-$Port.stdout.log"
$stderrPath = Join-Path $dataPath "preview-$Port.stderr.log"
# A detached, hidden process keeps serving after this launcher returns.
$previewProcess = Start-Process -FilePath $pythonPath -ArgumentList @('scripts/serve.py', '--port', $Port) `
    -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath

for ($attempt = 0; $attempt -lt 20; $attempt++) {
    if (Test-ArenaPreview) {
        Write-Output "Preview is ready: $previewUrl"
        Write-Output "Startup process: $($previewProcess.Id). Log: $stderrPath"
        return
    }
    if ($previewProcess.HasExited) {
        throw "Preview exited during startup. See $stderrPath"
    }
    Start-Sleep -Milliseconds 250
}
throw "Preview did not become ready. See $stderrPath"
