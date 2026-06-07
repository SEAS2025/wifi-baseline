"""Measure RF noise floor and interference at WiFi frequencies using HackRF sweep data."""
import re
import json
import subprocess
import statistics
from datetime import datetime
from pathlib import Path

HACKRF_SWEEP = r"C:\Users\User\radioconda\Library\bin\hackrf_sweep.exe"
OUTPUT_DIR = Path(__file__).parent

# WiFi channels for SpectrumSetup-AC0A
BANDS = {
    "2.4ghz_ch11": {
        "label": "2.4 GHz - Channel 11 (SpectrumSetup-AC0A)",
        "channel": 11,
        "center_mhz": 2462,
        "sweep_range": "2440:2485",
        "target_range_mhz": (2452, 2472),
    },
    "5ghz_ch157": {
        "label": "5 GHz - Channel 157 (SpectrumSetup-AC0A)",
        "channel": 157,
        "center_mhz": 5785,
        "sweep_range": "5760:5810",
        "target_range_mhz": (5775, 5795),
    },
}

# Broader scans to catch nearby interference
INTERFERENCE_BANDS = {
    "2.4ghz_full": {"label": "2.4 GHz full ISM", "sweep_range": "2400:2500"},
    "5ghz_lower": {"label": "5 GHz UNII-2", "sweep_range": "5700:5900"},
}


def run_sweep(freq_range: str, outfile: Path, lna=32, vga=40) -> None:
    cmd = [
        HACKRF_SWEEP,
        "-f", freq_range,
        "-w", "50000",
        "-1",
        "-l", str(lna),
        "-g", str(vga),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    lines = []
    for line in (proc.stdout + proc.stderr).splitlines():
        if re.match(r"^\d{4}-\d{2}-\d{2},", line):
            lines.append(line)
    outfile.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_bins(path: Path) -> list[tuple[float, float]]:
    bins = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not re.match(r"^\d{4}-\d{2}-\d{2},", line):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 7:
            continue
        hz_low = int(float(parts[2]))
        bin_width = float(parts[4])
        for i, power in enumerate(float(p) for p in parts[6:]):
            freq_mhz = (hz_low + int(i * bin_width)) / 1e6
            bins.append((freq_mhz, power))
    return bins


def noise_stats(powers: list[float]) -> dict:
    if not powers:
        return {}
    sorted_p = sorted(powers)
    return {
        "min_dbm": round(min(powers), 1),
        "p10_dbm": round(sorted_p[max(0, len(sorted_p) // 10)], 1),
        "median_dbm": round(statistics.median(powers), 1),
        "mean_dbm": round(statistics.mean(powers), 1),
        "p90_dbm": round(sorted_p[min(len(sorted_p) - 1, len(sorted_p) * 9 // 10)], 1),
        "max_dbm": round(max(powers), 1),
    }


def find_interference_peaks(bins: list[tuple[float, float]], exclude_ranges: list[tuple[float, float]], top_n=6):
    candidates = []
    for freq, power in bins:
        if any(lo <= freq <= hi for lo, hi in exclude_ranges):
            continue
        candidates.append((freq, power))
    candidates.sort(key=lambda x: x[1], reverse=True)
    peaks = []
    used = []
    for freq, power in candidates:
        if any(abs(freq - u) < 12 for u in used):
            continue
        peaks.append({"freq_mhz": round(freq, 2), "power_dbm": round(power, 1)})
        used.append(freq)
        if len(peaks) >= top_n:
            break
    return peaks


def analyze_band(band_key: str, band_cfg: dict, sweep_file: Path) -> dict:
    bins = parse_bins(sweep_file)
    all_powers = [p for _, p in bins]

    target_lo, target_hi = band_cfg["target_range_mhz"]
    in_channel = [p for f, p in bins if target_lo <= f <= target_hi]
    out_channel = [p for f, p in bins if not (target_lo <= f <= target_hi)]

    in_stats = noise_stats(in_channel)
    out_stats = noise_stats(out_channel)
    all_stats = noise_stats(all_powers)

    # Noise floor estimate: median of out-of-channel bins (ambient)
    noise_floor = out_stats.get("median_dbm", all_stats.get("median_dbm"))
    peak_in_channel = in_stats.get("max_dbm")
    snr = None
    if noise_floor is not None and peak_in_channel is not None:
        snr = round(peak_in_channel - noise_floor, 1)

    return {
        "label": band_cfg["label"],
        "channel": band_cfg["channel"],
        "center_freq_mhz": band_cfg["center_mhz"],
        "target_range_mhz": f"{target_lo}-{target_hi}",
        "noise_floor_dbm": noise_floor,
        "in_channel_stats": in_stats,
        "out_of_channel_stats": out_stats,
        "full_band_stats": all_stats,
        "peak_in_channel_dbm": peak_in_channel,
        "snr_db": snr,
        "sweep_file": sweep_file.name,
    }


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--location", default="router-office")
    args = parser.parse_args()
    location = args.location
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    results = {
        "capture_info": {
            "location": location,
            "captured_at": datetime.now().isoformat(),
            "ssid": "SpectrumSetup-AC0A",
            "purpose": "Noise floor baseline before bedroom scan and power-off hotspot test",
            "hackrf_settings": {"lna_gain": 32, "vga_gain": 40, "bin_width_hz": 50000},
        },
        "bands": {},
        "interference": {},
    }

    print(f"Noise floor scan at: {location}")
    print()

    for key, cfg in BANDS.items():
        sweep_file = OUTPUT_DIR / f"noise-{location}-{key}-{timestamp}.txt"
        print(f"Scanning {cfg['label']} ({cfg['sweep_range']} MHz)...")
        run_sweep(cfg["sweep_range"], sweep_file)
        results["bands"][key] = analyze_band(key, cfg, sweep_file)
        b = results["bands"][key]
        print(f"  Noise floor (adjacent): {b['noise_floor_dbm']} dBm")
        print(f"  Peak in channel:        {b['peak_in_channel_dbm']} dBm")
        print(f"  SNR:                    {b['snr_db']} dB")
        print()

    for key, cfg in INTERFERENCE_BANDS.items():
        sweep_file = OUTPUT_DIR / f"noise-{location}-{key}-{timestamp}.txt"
        print(f"Scanning {cfg['label']} ({cfg['sweep_range']} MHz) for interference...")
        run_sweep(cfg["sweep_range"], sweep_file)
        bins = parse_bins(sweep_file)
        exclude = [(2452, 2472), (5775, 5795)]
        peaks = find_interference_peaks(bins, exclude)
        results["interference"][key] = {
            "label": cfg["label"],
            "sweep_range_mhz": cfg["sweep_range"],
            "noise_floor_median_dbm": noise_stats([p for _, p in bins]).get("median_dbm"),
            "strongest_non_target_peaks": peaks,
            "sweep_file": sweep_file.name,
        }
        print(f"  Band median: {results['interference'][key]['noise_floor_median_dbm']} dBm")
        if peaks:
            top = peaks[0]
            print(f"  Strongest non-target peak: {top['freq_mhz']} MHz @ {top['power_dbm']} dBm")
        print()

    out_file = OUTPUT_DIR / f"noise-floor-{location}-{timestamp}.json"
    out_file.write_text(json.dumps(results, indent=2), encoding="utf-8")

    print("=== NOISE FLOOR BASELINE (ROUTER) ===")
    for key, b in results["bands"].items():
        print(f"{b['label']}")
        print(f"  Channel {b['channel']} @ {b['center_freq_mhz']} MHz")
        print(f"  Noise floor: {b['noise_floor_dbm']} dBm | Peak: {b['peak_in_channel_dbm']} dBm | SNR: {b['snr_db']} dB")
    print()
    print(f"Saved: {out_file}")


if __name__ == "__main__":
    main()
