"""Digitise IUNG-PIB soil-moisture monitoring charts (ADMS / SMSR, 21 stations, 2020-).

IUNG publishes the station series only as PNG contour charts (depth 10-100 cm x day,
20 March - 30 September); raw data are available on request (form on susza.iung.pulawy.pl).
Each chart uses a fixed axis template and a 7-colour discrete legend, so every pixel maps
to one class. We sample every day x every 5 cm and keep the class bounds, not a fake value.

Indicators:
  w  - volumetric soil moisture [%]: <5, 5-10, 10-15, 15-20, 20-30, 30-40, >40
  p  - pF (log10 |h| in cm):         >6, 5-6, 4-5, 3-4, 2-3, 1-2, <=1

Outputs (data/poland_obs/iung_adms/):
  charts_index.csv  - station, point, year, indicator, chart URL, axis check
  daily.csv.gz      - one row per station/point/year/indicator/date/depth with class bounds
  storage.csv       - daily 10-100 cm water storage [mm] from moisture class bounds (lo/mid/hi)

Usage: uv run python iung_soil_moisture.py [--years 2020-2026] [--stations 3,4]
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import re
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from dzialki.sources import cached_get

BASE = "https://susza.iung.pulawy.pl"
OUT = Path(__file__).resolve().parent / "data" / "poland_obs" / "iung_adms"

STATIONS = {
    1: "RZD Błonie-Topola", 2: "SD Baborówko", 3: "SD Osiny", 4: "SD Jelcz-Laskowice",
    5: "RZD Werbkowice", 6: "RZD Żelisławki", 8: "IHAR Małyszyn", 9: "Bodaczki",
    10: "Annosław", 11: "Królikowo", 12: "Słodkowo", 13: "Płońsk", 14: "Chełchy",
    15: "Dobra", 16: "Giewartów - Holendry", 17: "Polskie Olędry", 20: "Kruszyny",
    21: "Skieblewo", 23: "Solec k/W-wy", 24: "Kożuchy Małe", 25: "Czeberaki",
}

# legend colour -> class index 0..6 (same palette for both indicators)
PALETTE = {
    (0, 11, 188): 0, (0, 191, 243): 1, (255, 242, 0): 2, (251, 175, 92): 3,
    (255, 0, 0): 4, (121, 0, 0): 5, (102, 45, 145): 6,
}
CLASSES = {  # (lo, hi) per class index; None = open bound
    "w": [(40, None), (30, 40), (20, 30), (15, 20), (10, 15), (5, 10), (None, 5)],
    "p": [(None, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, None)],
}
OPEN_BOUND = {"w": (0.0, 50.0), "p": (0.0, 7.0)}  # used only to close open classes for midpoints

# axis template, checked against the dashed grid of every chart
X0, PX_PER_DAY = 58.0, 4.5            # x of 20 March, pixels per day
Y10, PX_PER_CM = 29.25, 3.05          # y of 10 cm depth, pixels per cm
VGRID = [58, 107, 152, 197, 242, 287, 332, 382, 427, 472, 517, 562, 607, 656, 701, 746, 796, 841, 886, 931]
HGRID = [75, 121, 167, 212, 258]
DEPTHS = list(range(10, 101, 5))


def chart_urls(station: int, year: int, ind: str) -> list[str]:
    html = cached_get(f"{BASE}/mwgst/{station},{year},{ind}/", min_interval=1.0)
    return [BASE + u for u in re.findall(r'<img class="img-fluid" src="(/charts/[^"]+\.png)"', html)]


def grid_ok(a: np.ndarray) -> bool:
    g = ((np.abs(a[:, :, 0] - a[:, :, 1]) < 8) & (np.abs(a[:, :, 1] - a[:, :, 2]) < 15)
         & (a[:, :, 0] > 100) & (a[:, :, 0] < 200))
    v = [x for x in range(a.shape[1]) if g[30:300, x].sum() > 40]
    h = [y for y in range(a.shape[0]) if g[y, 60:930].sum() > 150]
    return v == VGRID and h == HGRID


def classify(a: np.ndarray, x: int, y: int) -> int | None:
    """Class at pixel; on grid lines/antialiasing look sideways for the nearest legend colour."""
    for dx in (0, -1, 1, -2, 2, -3, 3):
        c = PALETTE.get(tuple(int(v) for v in a[y, x + dx]))
        if c is not None:
            return c
    return None


def digitise(png: bytes, year: int):
    a = np.array(Image.open(io.BytesIO(png)).convert("RGB")).astype(int)
    ok = grid_ok(a)
    start = dt.date(year, 3, 20)
    rows = []
    for d in range(0, 195):
        x = int(round(X0 + PX_PER_DAY * d))
        for depth in DEPTHS:
            y = int(round(Y10 + PX_PER_CM * (depth - 10)))
            y = min(max(y, 31), a.shape[0] - 56)   # keep 10 cm and 100 cm inside the plot frame
            c = classify(a, x, y)
            if c is not None:
                rows.append((start + dt.timedelta(days=d), depth, c))
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", default="2020-2026")
    ap.add_argument("--stations", default=",".join(map(str, STATIONS)))
    args = ap.parse_args()
    y0, y1 = map(int, args.years.split("-"))
    stations = [int(s) for s in args.stations.split(",")]
    OUT.mkdir(parents=True, exist_ok=True)

    index, daily = [], []
    for st in stations:
        for year in range(y0, y1 + 1):
            for ind in ("w", "p"):
                for url in chart_urls(st, year, ind):
                    m = re.search(r"_(\d+)_([A-Z]+)_([A-Z0-9]+)_[A-Za-z0-9]+\.png$", url)
                    point = m.group(3) if m else "?"
                    png = cached_get(url, binary=True, min_interval=1.0,
                                     validate=lambda b: b[:4] == b"\x89PNG")
                    ok, rows = digitise(png, year)
                    index.append(dict(station_id=st, station=STATIONS[st], point=point, year=year,
                                      indicator=ind, url=url, axis_ok=ok, n_cells=len(rows)))
                    if not ok:
                        print(f"axis mismatch, skipped: {url}")
                        continue
                    for date, depth, c in rows:
                        lo, hi = CLASSES[ind][c]
                        daily.append((st, STATIONS[st], point, ind, date, depth, c, lo, hi))
            print(f"station {st} {STATIONS[st]} {year}: {sum(1 for r in index if r['station_id']==st and r['year']==year)} charts")

    idx = pd.DataFrame(index)
    idx.to_csv(OUT / "charts_index.csv", index=False)
    df = pd.DataFrame(daily, columns=["station_id", "station", "point", "indicator", "date",
                                      "depth_cm", "class", "lo", "hi"])
    df.to_csv(OUT / "daily.csv.gz", index=False)

    # 10-100 cm storage from moisture classes: each 5 cm sample represents 5 cm of soil
    w = df[df.indicator == "w"].copy()
    lo_open, hi_open = OPEN_BOUND["w"]
    w["lo_f"] = w.lo.fillna(lo_open)
    w["hi_f"] = w.hi.fillna(hi_open)
    thick_mm = np.where(w.depth_cm.isin([10, 100]), 25.0, 50.0)   # end samples cover 2.5 cm
    for k in ("lo_f", "hi_f"):
        w[k + "_mm"] = w[k] / 100 * thick_mm
    g = w.groupby(["station_id", "station", "point", "date"])
    st = g.agg(n_depths=("depth_cm", "size"), storage_lo_mm=("lo_f_mm", "sum"),
               storage_hi_mm=("hi_f_mm", "sum")).reset_index()
    st = st[st.n_depths == len(DEPTHS)]
    st["storage_mid_mm"] = (st.storage_lo_mm + st.storage_hi_mm) / 2
    st.to_csv(OUT / "storage.csv", index=False)
    print(f"{len(idx)} charts, {int((~idx.axis_ok).sum()) if len(idx) else 0} axis mismatches, "
          f"{len(df)} cells, {len(st)} complete profile-days -> {OUT}")


if __name__ == "__main__":
    main()
