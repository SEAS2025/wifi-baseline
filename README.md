# WiFi Baseline Survey

RF and WiFi survey of a Spectrum **SpectrumSetup-AC0A** home network using a laptop WiFi adapter (Intel AX9560), **HackRF One**, and **Spectrum WiFi 7** mesh pods.

## Problem

Weak WiFi in a bedroom ~40 ft from the office router through multiple walls. 5 GHz signal dropped to ~30% (~-85 dBm) with ~125 Mbps link rates.

## Solution

Two **Spectrum WiFi 7 mesh pods** (bedroom + living room). Final bedroom results:

| Metric | Before | After |
|--------|--------|-------|
| WiFi signal | 30% | 96–99% |
| Internet download | unusable | up to 316 Mbps |
| Internet upload | — | ~31–35 Mbps |

## Key Findings

- **Root cause:** 5 GHz range loss through walls, not in-house RF noise
- **In-room interference:** Bluetooth camera light added +4.5 dB noise on 2.4 GHz (remove it)
- **External interference:** Persistent peaks at 2440 MHz (ch 6–7) and 5858 MHz (ch 172) from neighbors
- **Quietest channels:** 2.4 GHz ch 1/3/4; 5 GHz ch 140/144/161 (Spectrum auto-selected ch 44)
- **Spectrum router:** No manual channel selection; mesh managed via My Spectrum app

## Tools & Scripts

| Script | Purpose |
|--------|---------|
| `capture_baseline.ps1` | WiFi signal/link samples via `netsh wlan` |
| `hackrf/noise_floor_scan.py` | HackRF noise floor + interference sweeps |
| `hackrf/scan_location.ps1` | Run both scans at a location |
| `correlate_wifi_hackrf.py` | Map WiFi channels to HackRF frequencies |
| `channel_analysis.py` | Rank quietest WiFi channels from sweep data |

### Requirements

- Windows 10/11 with WiFi adapter
- Python 3.12+ with `pyrtlsdr` (optional; HackRF uses `hackrf_sweep` from radioconda/PothosSDR)
- HackRF One + `hackrf_sweep.exe` in PATH or edit path in `noise_floor_scan.py`

### Quick scan

```powershell
powershell -ExecutionPolicy Bypass -File hackrf\scan_location.ps1 -Location "bedroom"
```

## Data Layout

- `baseline-*.json` — WiFi adapter measurements per location
- `hackrf/noise-floor-*.json` — HackRF noise floor summaries
- `hackrf/noise-*.txt` — Raw `hackrf_sweep` output
- `channel-quietness.json` — Per-channel RF ranking
- `iphone-hotspot-profile.json` — iPhone hotspot frequencies (exclude from interference analysis)

## Survey Locations

| Location | Notes |
|----------|-------|
| `router-office` | Baseline next to router |
| `living-room` | Halfway point |
| `farthest-point` | Weakest spot in house |
| `target-bedroom` | Original problem room |
| `power-off` / `all-power-off` | House power killed isolation test |
| `bedroom-extender-on` | Single pod |
| `bedroom-two-pods` / `living-room-two-pods` | Full mesh |

## Hardware

- Spectrum WiFi 7 router (SBE1V1X)
- 2× Spectrum WiFi 7 mesh pods
- HackRF One (RTL2832U also tested; cannot tune WiFi bands)
- Intel Wireless-AC 9560
