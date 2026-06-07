# WiFi baseline capture for SpectrumSetup-AC0A
param(
    [string]$Location = "router-office",
    [string]$TargetSSID = "SpectrumSetup-AC0A",
    [int]$SampleCount = 10,
    [int]$IntervalSeconds = 2,
    [string]$OutputDir = $PSScriptRoot
)

function Convert-SignalPercentToDbm {
    param([int]$Percent)
    # Windows WLAN quality % maps linearly: 0%=-100 dBm, 100%=-50 dBm (approx)
    return [math]::Round(($Percent / 2.0) - 100.0, 1)
}

function Get-WifiInterfaceData {
    $raw = netsh wlan show interfaces
    $data = @{
        timestamp = (Get-Date).ToString("o")
        name = $null
        ssid = $null
        bssid = $null
        state = $null
        channel = $null
        radio_type = $null
        signal_percent = $null
        signal_dbm = $null
        rx_mbps = $null
        tx_mbps = $null
    }

    foreach ($line in $raw) {
        if ($line -match '^\s*Name\s*:\s*(.+)$') { $data.name = $matches[1].Trim() }
        elseif ($line -match '^\s*SSID\s*:\s*(.+)$') { $data.ssid = $matches[1].Trim() }
        elseif ($line -match '^\s*BSSID\s*:\s*(.+)$') { $data.bssid = $matches[1].Trim() }
        elseif ($line -match '^\s*State\s*:\s*(.+)$') { $data.state = $matches[1].Trim() }
        elseif ($line -match '^\s*Channel\s*:\s*(\d+)') { $data.channel = [int]$matches[1] }
        elseif ($line -match '^\s*Radio type\s*:\s*(.+)$') { $data.radio_type = $matches[1].Trim() }
        elseif ($line -match '^\s*Signal\s*:\s*(\d+)%') {
            $data.signal_percent = [int]$matches[1]
            $data.signal_dbm = Convert-SignalPercentToDbm -Percent $data.signal_percent
        }
        elseif ($line -match '^\s*Receive rate \(Mbps\)\s*:\s*([\d.]+)') { $data.rx_mbps = [double]$matches[1] }
        elseif ($line -match '^\s*Transmit rate \(Mbps\)\s*:\s*([\d.]+)') { $data.tx_mbps = [double]$matches[1] }
    }
    return $data
}

function Get-TargetNetworkBssids {
    param([string]$SSID)
    $raw = netsh wlan show networks mode=bssid
    $bssids = @()
    $currentSSID = $null
    $currentBssid = $null
    $entry = $null

    foreach ($line in $raw) {
        if ($line -match '^SSID \d+ : (.+)$') {
            if ($entry) { $bssids += $entry }
            $currentSSID = $matches[1].Trim()
            $entry = $null
            $currentBssid = $null
        }
        elseif ($currentSSID -eq $SSID -and $line -match '^\s+BSSID \d+\s*:\s*([0-9a-f:]+)') {
            if ($entry) { $bssids += $entry }
            $currentBssid = $matches[1].Trim()
            $entry = @{
                ssid = $currentSSID
                bssid = $currentBssid
                signal_percent = $null
                signal_dbm = $null
                channel = $null
                radio_type = $null
            }
        }
        elseif ($entry -and $line -match '^\s+Signal\s*:\s*(\d+)%') {
            $entry.signal_percent = [int]$matches[1]
            $entry.signal_dbm = Convert-SignalPercentToDbm -Percent $entry.signal_percent
        }
        elseif ($entry -and $line -match '^\s+Channel\s*:\s*(\d+)') { $entry.channel = [int]$matches[1] }
        elseif ($entry -and $line -match '^\s+Radio type\s*:\s*(.+)$') { $entry.radio_type = $matches[1].Trim() }
    }
    if ($entry) { $bssids += $entry }
    return $bssids
}

$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$outputFile = Join-Path $OutputDir "baseline-$Location-$timestamp.json"

Write-Host "Capturing WiFi baseline at location: $Location"
Write-Host "Target SSID: $TargetSSID"
Write-Host "Samples: $SampleCount (every ${IntervalSeconds}s)"
Write-Host ""

$sampleList = [System.Collections.Generic.List[object]]::new()
for ($i = 1; $i -le $SampleCount; $i++) {
    $iface = Get-WifiInterfaceData
    $bssids = Get-TargetNetworkBssids -SSID $TargetSSID
    $sample = @{
        sample = $i
        interface = $iface
        target_bssids = $bssids
    }
    $sampleList.Add($sample) | Out-Null

    $sig = if ($iface.signal_percent) { "$($iface.signal_percent)% (~$($iface.signal_dbm) dBm)" } else { "N/A" }
    Write-Host "[$i/$SampleCount] Connected: $($iface.ssid) ch$($iface.channel) signal=$sig rx=$($iface.rx_mbps) tx=$($iface.tx_mbps) Mbps"

    if ($i -lt $SampleCount) { Start-Sleep -Seconds $IntervalSeconds }
}

$bssidsNow = Get-TargetNetworkBssids -SSID $TargetSSID
$samples = @($sampleList)
$signalValues = $samples | ForEach-Object { $_.interface.signal_percent } | Where-Object { $_ -ne $null }

$baseline = @{
    capture_info = @{
        location = $Location
        target_ssid = $TargetSSID
        notes = "Baseline capture - compare against weak bedroom readings"
        captured_at = (Get-Date).ToString("o")
        sample_count = $SampleCount
        interval_seconds = $IntervalSeconds
    }
    summary = @{
        connected_channel = ($samples[-1].interface.channel)
        connected_bssid = ($samples[-1].interface.bssid)
        connected_radio = ($samples[-1].interface.radio_type)
        signal_percent_min = ($signalValues | Measure-Object -Minimum).Minimum
        signal_percent_max = ($signalValues | Measure-Object -Maximum).Maximum
        signal_percent_avg = [math]::Round(($signalValues | Measure-Object -Average).Average, 1)
        signal_dbm_min = Convert-SignalPercentToDbm -Percent ($signalValues | Measure-Object -Minimum).Minimum
        signal_dbm_max = Convert-SignalPercentToDbm -Percent ($signalValues | Measure-Object -Maximum).Maximum
        signal_dbm_avg = [math]::Round((Convert-SignalPercentToDbm -Percent ([int][math]::Round(($signalValues | Measure-Object -Average).Average))), 1)
        rx_mbps_avg = [math]::Round((($samples | ForEach-Object { $_.interface.rx_mbps }) | Measure-Object -Average).Average, 1)
        tx_mbps_avg = [math]::Round((($samples | ForEach-Object { $_.interface.tx_mbps }) | Measure-Object -Average).Average, 1)
        all_target_bssids = $bssidsNow
    }
    samples = $samples
}

$baseline | ConvertTo-Json -Depth 10 | Set-Content -Path $outputFile -Encoding UTF8

Write-Host ""
Write-Host "=== BASELINE SUMMARY ==="
Write-Host "Location:       $Location"
Write-Host "SSID:           $TargetSSID"
Write-Host "Connected BSSID: $($baseline.summary.connected_bssid)"
Write-Host "Channel:        $($baseline.summary.connected_channel) ($($baseline.summary.connected_radio))"
Write-Host "Signal range:   $($baseline.summary.signal_percent_min)-$($baseline.summary.signal_percent_max)% (~$($baseline.summary.signal_dbm_min) to ~$($baseline.summary.signal_dbm_max) dBm)"
Write-Host "Signal average: $($baseline.summary.signal_percent_avg)% (~$($baseline.summary.signal_dbm_avg) dBm)"
Write-Host "Link rate avg:  RX $($baseline.summary.rx_mbps_avg) / TX $($baseline.summary.tx_mbps_avg) Mbps"
Write-Host ""
Write-Host "All AP radios visible for $TargetSSID :"
foreach ($ap in $baseline.summary.all_target_bssids) {
    $band = if ($ap.channel -le 14) { "2.4 GHz" } else { "5 GHz" }
    Write-Host "  $($ap.bssid) ch$($ap.channel) ($band) $($ap.signal_percent)% (~$($ap.signal_dbm) dBm) $($ap.radio_type)"
}
Write-Host ""
Write-Host "Saved to: $outputFile"
