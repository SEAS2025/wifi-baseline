# Run noise floor + WiFi baseline at any location
param(
    [Parameter(Mandatory=$true)]
    [string]$Location
)

$hackrfDir = $PSScriptRoot
$baselineDir = Split-Path $hackrfDir -Parent

Write-Host "=== RF + WiFi scan: $Location ===" -ForegroundColor Cyan
Write-Host ""

python "$hackrfDir\noise_floor_scan.py" --location $Location

powershell -ExecutionPolicy Bypass -File "$baselineDir\capture_baseline.ps1" -Location $Location -SampleCount 10 -IntervalSeconds 2
