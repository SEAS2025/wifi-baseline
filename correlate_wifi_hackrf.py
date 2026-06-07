"""Correlate WiFi adapter scan results with HackRF frequency findings."""
import re
import json
import subprocess
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).parent
HACKRF_JSON = sorted(BASE.glob("hackrf/noise-floor-router-office-*.json"))[-1]


def channel_to_freq_mhz(channel: int) -> float:
    if 1 <= channel <= 14:
        return 2407 + 5 * channel
    if 36 <= channel <= 177:
        return 5000 + 5 * channel
    return 0.0


def freq_to_channel(freq_mhz: float) -> int | None:
    best_ch, best_delta = None, 999
    channels = list(range(1, 15)) + list(range(36, 178))
    for ch in channels:
        cf = channel_to_freq_mhz(ch)
        delta = abs(freq_mhz - cf)
        if delta < best_delta:
            best_delta = delta
            best_ch = ch
    return best_ch if best_delta <= 12 else None


def percent_to_dbm(percent: int) -> float:
    return round((percent / 2.0) - 100.0, 1)


def parse_netsh_bssid() -> list[dict]:
    raw = subprocess.check_output(
        ["netsh", "wlan", "show", "networks", "mode=bssid"],
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    networks = []
    current = None
    entry = None

    for line in raw.splitlines():
        m = re.match(r"^SSID \d+ : (.+)$", line)
        if m:
            if entry:
                current["radios"].append(entry)
                entry = None
            current = {"ssid": m.group(1).strip(), "radios": []}
            networks.append(current)
            continue
        if current is None:
            continue
        m = re.match(r"^\s+BSSID \d+\s*:\s*([0-9a-f:]+)", line, re.I)
        if m:
            if entry:
                current["radios"].append(entry)
            entry = {"bssid": m.group(1).strip().lower()}
            continue
        if entry is None:
            continue
        m = re.match(r"^\s+Signal\s*:\s*(\d+)%", line)
        if m:
            pct = int(m.group(1))
            entry["signal_percent"] = pct
            entry["signal_dbm_est"] = percent_to_dbm(pct)
        m = re.match(r"^\s+Channel\s*:\s*(\d+)", line)
        if m:
            ch = int(m.group(1))
            entry["channel"] = ch
            entry["center_freq_mhz"] = channel_to_freq_mhz(ch)
            entry["band"] = "2.4 GHz" if ch <= 14 else "5 GHz"
            entry["freq_range_mhz"] = (
                f"{channel_to_freq_mhz(ch) - 10:.0f}-{channel_to_freq_mhz(ch) + 10:.0f}"
            )
        m = re.match(r"^\s+Radio type\s*:\s*(.+)$", line)
        if m:
            entry["radio_type"] = m.group(1).strip()

    if entry and current:
        current["radios"].append(entry)
    return networks


def match_hackrf_peak(freq_mhz: float, tolerance_mhz: float = 15) -> list[dict]:
    hackrf = json.loads(HACKRF_JSON.read_text(encoding="utf-8"))
    matches = []

    for key, band in hackrf["bands"].items():
        center = band["center_freq_mhz"]
        if abs(freq_mhz - center) <= tolerance_mhz:
            matches.append({
                "type": "target_band",
                "band_key": key,
                "hackrf_peak_dbm": band["peak_in_channel_dbm"],
                "hackrf_noise_floor_dbm": band["noise_floor_dbm"],
                "delta_mhz": round(freq_mhz - center, 2),
            })

    for key, band in hackrf.get("interference", {}).items():
        for peak in band.get("strongest_non_target_peaks", []):
            pf = peak["freq_mhz"]
            if abs(freq_mhz - pf) <= tolerance_mhz:
                matches.append({
                    "type": "interference_peak",
                    "band_key": key,
                    "hackrf_freq_mhz": pf,
                    "hackrf_power_dbm": peak["power_dbm"],
                    "delta_mhz": round(freq_mhz - pf, 2),
                })
    return matches


def main():
    networks = parse_netsh_bssid()
    hackrf = json.loads(HACKRF_JSON.read_text(encoding="utf-8"))

    correlated = []
    for net in networks:
        for radio in net.get("radios", []):
            if "channel" not in radio:
                continue
            freq = radio["center_freq_mhz"]
            item = {
                "ssid": net["ssid"],
                **radio,
                "hackrf_matches": match_hackrf_peak(freq),
            }
            correlated.append(item)

    # Also map HackRF interference peaks to nearest WiFi channels
    peak_map = []
    for key, band in hackrf.get("interference", {}).items():
        for peak in band.get("strongest_non_target_peaks", []):
            ch = freq_to_channel(peak["freq_mhz"])
            wifi_hits = [
                r for r in correlated
                if r.get("channel") == ch or (
                    ch and abs(r.get("center_freq_mhz", 0) - peak["freq_mhz"]) <= 15
                )
            ]
            peak_map.append({
                "hackrf_freq_mhz": peak["freq_mhz"],
                "hackrf_power_dbm": peak["power_dbm"],
                "nearest_wifi_channel": ch,
                "nearest_channel_freq_mhz": channel_to_freq_mhz(ch) if ch else None,
                "wifi_networks_at_channel": [
                    {"ssid": w["ssid"], "bssid": w["bssid"], "signal_dbm_est": w.get("signal_dbm_est")}
                    for w in wifi_hits
                ],
            })

    result = {
        "captured_at": datetime.now().isoformat(),
        "hackrf_source": HACKRF_JSON.name,
        "wifi_adapter": "Intel(R) Wireless-AC 9560 160MHz",
        "wifi_networks_with_frequencies": correlated,
        "hackrf_interference_to_wifi_mapping": peak_map,
        "spectrumsetup_ac0a": {
            "hackrf": {
                "ch11_2462mhz": hackrf["bands"]["2.4ghz_ch11"],
                "ch157_5785mhz": hackrf["bands"]["5ghz_ch157"],
            },
            "wifi_adapter": [
                r for r in correlated if r["ssid"] == "SpectrumSetup-AC0A"
            ],
        },
    }

    out = BASE / f"wifi-hackrf-correlation-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print("=== WiFi Adapter <-> HackRF Frequency Correlation ===\n")
    print("Networks seen by WiFi adapter (channel -> MHz):\n")
    for r in correlated:
        print(f"  {r['ssid']}")
        print(f"    BSSID: {r['bssid']}")
        print(f"    Ch {r['channel']} ({r['band']}) -> {r['center_freq_mhz']} MHz  [{r['freq_range_mhz']} MHz]")
        print(f"    Signal: {r.get('signal_percent')}% (~{r.get('signal_dbm_est')} dBm)")
        if r["hackrf_matches"]:
            for m in r["hackrf_matches"]:
                if m["type"] == "target_band":
                    print(f"    HackRF match: target band peak {m['hackrf_peak_dbm']} dBm, noise floor {m['hackrf_noise_floor_dbm']} dBm")
                else:
                    print(f"    HackRF match: interference @ {m['hackrf_freq_mhz']} MHz ({m['hackrf_power_dbm']} dBm)")
        else:
            print("    HackRF match: no direct peak (may be below scan threshold)")
        print()

    print("HackRF interference peaks mapped to WiFi channels:\n")
    for p in peak_map:
        ch = p["nearest_wifi_channel"]
        cf = p["nearest_channel_freq_mhz"]
        print(f"  {p['hackrf_freq_mhz']} MHz @ {p['hackrf_power_dbm']} dBm")
        print(f"    -> Nearest WiFi ch {ch} ({cf} MHz)")
        if p["wifi_networks_at_channel"]:
            for w in p["wifi_networks_at_channel"]:
                print(f"    -> Identified: {w['ssid']} ({w['bssid']}) ~{w['signal_dbm_est']} dBm")
        else:
            print("    -> No matching WiFi network in adapter scan (hidden/non-WiFi source)")
        print()

    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
