param(
    [string]$Url = "https://huggingface.co/datasets/kfajdsl/tedlium/resolve/main/TEDLIUM_release1/train.tar.gz?download=true",
    [string]$OutputDirectory = (Join-Path $PSScriptRoot "..\data_raw")
)

$ErrorActionPreference = "Stop"
$minimumFreeGB = 45
$outputDirectory = [System.IO.Path]::GetFullPath($OutputDirectory)
$drive = Get-PSDrive -Name ([System.IO.Path]::GetPathRoot($outputDirectory).Substring(0, 1))
$freeGB = [math]::Round($drive.Free / 1GB, 2)

if ($freeGB -lt $minimumFreeGB) {
    throw "Can it nhat $minimumFreeGB GB trong. Hien chi con $freeGB GB tren o $($drive.Name)."
}

New-Item -ItemType Directory -Force -Path $outputDirectory | Out-Null
$target = Join-Path $outputDirectory "TEDLIUM_release1_train.tar.gz"

Write-Host "TED-LIUM Release 1 - train split"
Write-Host "Free space: $freeGB GB"
Write-Host "Destination: $target"
Write-Host "License: CC BY-NC-ND 3.0"
Write-Host "Mirror: https://huggingface.co/datasets/kfajdsl/tedlium"
Write-Host "Do not close this terminal while downloading."

& curl.exe -L --fail --retry 5 --retry-delay 10 -C - -o $target $Url
if ($LASTEXITCODE -ne 0) {
    throw "Download failed with curl exit code $LASTEXITCODE. Run this script again to resume."
}

Write-Host "Download completed. Verify and extract with:"
Write-Host "tar -xzf `"$target`" -C `"$outputDirectory`""
