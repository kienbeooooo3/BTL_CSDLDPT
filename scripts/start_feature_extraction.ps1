param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$metadataDir = Join-Path $projectRoot "dataset\metadata"
$stdoutLog = Join-Path $metadataDir "feature_extraction.out.log"
$stderrLog = Join-Path $metadataDir "feature_extraction.err.log"
$pidFile = Join-Path $metadataDir "feature_extraction.pid"

if (Test-Path -LiteralPath $pidFile) {
    $oldPid = Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue
    if ($oldPid -and (Get-Process -Id $oldPid -ErrorAction SilentlyContinue)) {
        Write-Host "Feature extraction is already running with PID $oldPid"
        exit 0
    }
}

$arguments = @(
    "compose", "exec", "-T", "api", "python", "-u",
    "/app/scripts/extract_audio_features.py"
)
if ($Force) {
    $arguments += "--force"
}

$process = Start-Process -FilePath "docker" `
    -ArgumentList $arguments `
    -WorkingDirectory $projectRoot `
    -RedirectStandardOutput $stdoutLog `
    -RedirectStandardError $stderrLog `
    -WindowStyle Hidden `
    -PassThru

Set-Content -LiteralPath $pidFile -Value $process.Id
Write-Host "Feature extraction started with PID $($process.Id)"
Write-Host "Progress log: $stdoutLog"
Write-Host "Error log:    $stderrLog"
