import os
import json
import math
import time
import requests
import numpy as np
from datetime import datetime, timezone, timedelta

# pip install sgp4 numpy requests
from sgp4.api import Satrec, jday

# =========================
# SETTINGS (30 min)
# =========================
TLE_URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=tle"

MAX_SATS = 15000
WINDOW_MINUTES = 30
DT_SECONDS = 5
CHUNK_SATS = 500

OUTPUT_DIR = "public_data"

R_EARTH_KM = 6371.0
MU_EARTH = 398600.4418


def ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)


def parse_tle_text(tle_text: str):
    lines = [ln.strip() for ln in tle_text.splitlines() if ln.strip()]
    out = []
    i = 0
    while i + 2 < len(lines):
        name, l1, l2 = lines[i], lines[i + 1], lines[i + 2]
        if l1.startswith("1 ") and l2.startswith("2 "):
            out.append((name, l1, l2))
            i += 3
        else:
            i += 1
    return out


def norad_id_from_line1(line1: str) -> str:
    return line1[2:7].strip()


def estimate_altitude_km_from_mean_motion(rev_per_day: float) -> float:
    if rev_per_day <= 0:
        return 0.0
    n = (rev_per_day * 2.0 * math.pi) / 86400.0
    a = (MU_EARTH / (n * n)) ** (1.0 / 3.0)
    return max(0.0, a - R_EARTH_KM)


def classify_orbit(alt_km: float) -> str:
    if alt_km < 2000:
        return "LEO"
    if alt_km < 20000:
        return "MEO"
    if abs(alt_km - 35786) < 3000:
        return "GEO"
    return "HEO"


def satrec_from_tle(l1: str, l2: str):
    return Satrec.twoline2rv(l1, l2)


def gmst_from_jd(jd_ut1: float):
    T = (jd_ut1 - 2451545.0) / 36525.0
    gmst_deg = (
        280.46061837
        + 360.98564736629 * (jd_ut1 - 2451545.0)
        + 0.000387933 * T * T
        - (T**3) / 38710000.0
    )
    gmst_deg = gmst_deg % 360.0
    return gmst_deg * math.pi / 180.0


def to_lat_lng_altfrac_from_eci_km(r_eci_km, gmst):
    x, y, z = r_eci_km

    cg = math.cos(gmst)
    sg = math.sin(gmst)
    x_ecef = cg * x + sg * y
    y_ecef = -sg * x + cg * y
    z_ecef = z

    r = math.sqrt(x_ecef * x_ecef + y_ecef * y_ecef + z_ecef * z_ecef)
    if r <= 0:
        return 0.0, 0.0, 0.0

    lat = math.asin(z_ecef / r) * (180.0 / math.pi)
    lng = math.atan2(y_ecef, x_ecef) * (180.0 / math.pi)

    alt_km = r - R_EARTH_KM
    alt_frac = max(0.0, alt_km / R_EARTH_KM)
    return float(lat), float(lng), float(alt_frac)


def main():
    ensure_dir(OUTPUT_DIR)

    print("Downloading TLE data...")
    resp = requests.get(TLE_URL, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()

    blocks = parse_tle_text(resp.text)
    if not blocks:
        raise RuntimeError("No valid TLE blocks parsed.")

    blocks = blocks[:MAX_SATS]
    print(f"Loaded {len(blocks)} TLEs (max {MAX_SATS}).")

    sats = []
    satrecs = []

    for name, l1, l2 in blocks:
        try:
            sat = satrec_from_tle(l1, l2)
            norad = norad_id_from_line1(l1)

            rev_per_day = sat.no_kozai * (1440.0 / (2.0 * math.pi))  # rad/min -> rev/day
            alt_est = estimate_altitude_km_from_mean_motion(rev_per_day)
            otype = classify_orbit(alt_est)

            sats.append({"id": norad, "name": name.strip()[:60], "type": otype})
            satrecs.append(sat)
        except Exception:
            continue

    sat_count = len(satrecs)
    if sat_count == 0:
        raise RuntimeError("No valid satellites after parsing.")

    steps = int((WINDOW_MINUTES * 60) / DT_SECONDS) + 1
    t0 = datetime.now(timezone.utc)

    print(f"Precomputing tracks: sats={sat_count}, window={WINDOW_MINUTES}min, dt={DT_SECONDS}s, steps={steps}")

    meta = {
        "generated_utc": t0.isoformat().replace("+00:00", "Z"),
        "window_minutes": WINDOW_MINUTES,
        "dt_seconds": DT_SECONDS,
        "steps": steps,
        "sat_count": sat_count,
        "chunk_sats": CHUNK_SATS,
        "format": {
            "type": "float32",
            "order": ["lat_deg", "lng_deg", "alt_fraction"],
            "layout": "chunked: (chunkSat, steps, 3) flattened row-major",
        },
        "chunks": [],
    }

    times = [t0 + timedelta(seconds=i * DT_SECONDS) for i in range(steps)]
    jd_fr = [jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6) for t in times]
    jd_list = [jf[0] for jf in jd_fr]
    fr_list = [jf[1] for jf in jd_fr]

    def propagate_sat_all_steps(sat: Satrec):
        arr = np.zeros((steps, 3), dtype=np.float32)
        for i in range(steps):
            jd = jd_list[i]
            fr = fr_list[i]
            e, r, _v = sat.sgp4(jd, fr)
            if e != 0:
                arr[i, :] = np.nan
                continue
            gmst = gmst_from_jd(jd + fr)
            lat, lng, altf = to_lat_lng_altfrac_from_eci_km(r, gmst)
            arr[i, 0] = lat
            arr[i, 1] = lng
            arr[i, 2] = altf
        return arr

    total_chunks = math.ceil(sat_count / CHUNK_SATS)

    for c in range(total_chunks):
        start = c * CHUNK_SATS
        end = min(sat_count, (c + 1) * CHUNK_SATS)
        chunk_count = end - start

        fname = f"tracks_{c:03d}.bin"
        fpath = os.path.join(OUTPUT_DIR, fname)

        chunk = np.zeros((chunk_count, steps, 3), dtype=np.float32)

        t_chunk_start = time.time()
        for si, sat_idx in enumerate(range(start, end)):
            chunk[si] = propagate_sat_all_steps(satrecs[sat_idx])

        chunk.tofile(fpath)

        meta["chunks"].append(
            {
                "file": fname,
                "start_index": start,
                "count": chunk_count,
                "satellites": sats[start:end],
            }
        )

        print(f"Chunk {c+1}/{total_chunks} -> {fname} ({chunk_count} sats) in {time.time()-t_chunk_start:.1f}s")

    meta_path = os.path.join(OUTPUT_DIR, "meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f)

    print("\nDONE ✅")
    print(f"Output folder: {OUTPUT_DIR}/")
    print("Put public_data/ next to index.html and serve with a local server.")


if __name__ == "__main__":
    main()