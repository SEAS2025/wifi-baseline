"""Parse hackrf_sweep output and map peaks to WiFi channels."""
import re
import json
from pathlib import Path

def channel_to_freq_mhz(channel: int) -> float:
    if 1 <= channel <= 14:
        return 2407 + 5 * channel
    if 36 <= channel <= 177:
        return 5000 + 5 * channel
    return 0.0

def freq_to_channel(freq_mhz: float) -> int | None:
    for ch in list(range(1, 15)) + list(range(36, 178)):
        cf = channel_to_freq_mhz(ch)
        if abs(freq_mhz - cf) <= 10:
            return ch
    return None

def parse_sweep_file(path: Path):
    bins = []
    for line in path.read_text(encoding='utf-8', errors='ignore').splitlines():
        if not re.match(r'^\d{4}-\d{2}-\d{2},', line):
            continue
        parts = [p.strip() for p in line.split(',')]
        if len(parts) < 7:
            continue
        hz_low = int(float(parts[2]))
        bin_width = float(parts[4])
        powers = [float(p) for p in parts[6:]]
        for i, power in enumerate(powers):
            freq_hz = hz_low + int(i * bin_width)
            bins.append((freq_hz / 1e6, power))
    return bins

def find_peaks(bins, top_n=8):
    sorted_bins = sorted(bins, key=lambda x: x[1], reverse=True)
    peaks = []
    used = []
    for freq, power in sorted_bins:
        if any(abs(freq - u) < 15 for u in used):
            continue
        ch = freq_to_channel(freq)
        peaks.append({
            'freq_mhz': round(freq, 3),
            'power_dbm': round(power, 1),
            'wifi_channel': ch,
            'band': '2.4 GHz' if freq < 3000 else '5 GHz'
        })
        used.append(freq)
        if len(peaks) >= top_n:
            break
    return peaks

def main():
    base = Path(__file__).parent
    results = {'source': 'HackRF sweep', 'ssid': 'SpectrumSetup-AC0A', 'bands': {}}

    for label, fname in [('2.4ghz', 'sweep-2.4ghz.txt'), ('5ghz', 'sweep-5ghz.txt')]:
        path = base / fname
        if not path.exists():
            continue
        bins = parse_sweep_file(path)
        peaks = find_peaks(bins)
        results['bands'][label] = {
            'peak_count': len(bins),
            'strongest_peaks': peaks
        }

    # Expected channels from WiFi adapter
    expected = [
        {'channel': 11, 'freq_mhz': channel_to_freq_mhz(11), 'band': '2.4 GHz'},
        {'channel': 157, 'freq_mhz': channel_to_freq_mhz(157), 'band': '5 GHz'},
    ]
    results['expected_from_wifi_adapter'] = expected

    out = base / 'spectrum-analysis.json'
    out.write_text(json.dumps(results, indent=2), encoding='utf-8')
    print(json.dumps(results, indent=2))

if __name__ == '__main__':
    main()
