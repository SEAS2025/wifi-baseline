import re
import json
from pathlib import Path


def channel_to_freq(ch: int) -> int:
    if 1 <= ch <= 14:
        return 2407 + 5 * ch
    if 36 <= ch <= 177:
        return 5000 + 5 * ch
    return 0


def parse_bins(path: Path):
    bins = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not re.match(r"^\d{4}-", line):
            continue
        parts = [p.strip() for p in line.split(",")]
        hz_low, bw = int(float(parts[2])), float(parts[4])
        for i, p in enumerate(float(x) for x in parts[6:]):
            bins.append(((hz_low + int(i * bw)) / 1e6, p))
    return bins


def channel_power(bins, ch: int, width: int = 20):
    cf = channel_to_freq(ch)
    lo, hi = cf - width / 2, cf + width / 2
    vals = [p for f, p in bins if lo <= f <= hi]
    if not vals:
        return None
    return {
        "peak_dbm": round(max(vals), 1),
        "mean_dbm": round(sum(vals) / len(vals), 1),
        "median_dbm": round(sorted(vals)[len(vals) // 2], 1),
    }


def main():
    base = Path(__file__).parent / "hackrf"
    f24 = sorted(base.glob("noise-all-power-off-2.4ghz_full*.txt"))[-1]
    f5 = sorted(base.glob("noise-all-power-off-5ghz_lower*.txt"))[-1]
    bins24 = parse_bins(f24)
    bins5 = parse_bins(f5)

    ch24 = []
    for ch in range(1, 14):
        p = channel_power(bins24, ch)
        if p:
            ch24.append({"channel": ch, "freq_mhz": channel_to_freq(ch), **p})
    ch24.sort(key=lambda x: x["peak_dbm"])

    ch5_list = [
        36, 40, 44, 48, 52, 56, 60, 64,
        100, 104, 108, 112, 116, 120, 124, 128, 132, 136,
        140, 144, 149, 153, 157, 161, 165, 169, 172,
    ]
    ch5 = []
    for ch in ch5_list:
        p = channel_power(bins5, ch)
        if p:
            ch5.append({"channel": ch, "freq_mhz": channel_to_freq(ch), **p})
    ch5.sort(key=lambda x: x["peak_dbm"])

    result = {
        "source": "HackRF all-power-off sweep (no in-house sources)",
        "quietest_2.4ghz": ch24[:5],
        "loudest_2.4ghz": ch24[-5:],
        "quietest_5ghz": ch5[:8],
        "loudest_5ghz": ch5[-8:],
        "all_2.4ghz": ch24,
        "all_5ghz": ch5,
    }
    out = Path(__file__).parent / "channel-quietness.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print("QUIETEST 2.4 GHz:")
    for r in ch24[:5]:
        print(f"  ch{r['channel']:2d} {r['freq_mhz']} MHz  peak={r['peak_dbm']} dBm")
    print("AVOID 2.4 GHz:")
    for r in ch24[-5:]:
        print(f"  ch{r['channel']:2d} {r['freq_mhz']} MHz  peak={r['peak_dbm']} dBm")
    print("QUIETEST 5 GHz:")
    for r in ch5[:8]:
        print(f"  ch{r['channel']:3d} {r['freq_mhz']} MHz  peak={r['peak_dbm']} dBm")
    print("AVOID 5 GHz:")
    for r in ch5[-8:]:
        print(f"  ch{r['channel']:3d} {r['freq_mhz']} MHz  peak={r['peak_dbm']} dBm")


if __name__ == "__main__":
    main()
