"""IMGW-PIB synoptic stations and daily / hourly weather for any place in Poland.

Station codes are the 3-digit synop codes used in the IMGW open-data file names
(`dobowe/synop/{year}/{year}_{code}_s.zip`, verified against the 2025 directory listing and
`wykaz_stacji.csv`). Coordinates are the published station positions rounded to 0.01°.
Mountain-top stations (Śnieżka, Kasprowy Wierch, Hala Gąsienicowa) are left out: their
weather says nothing about farmland.

Data layout on danepubliczne.imgw.pl:
  * past years: one zip per station and year, with `s_d_*` (Tmax, Tmin, rain, sunshine) and
    `s_d_t_*` (daily mean wind at 10 m, vapour pressure, relative humidity);
  * current year: one zip per month with all stations, `s_d_*` only (no wind/humidity),
    station given by its 9-digit id whose last three digits are the synop code.
Missing years, months or stations are skipped; the caller interpolates between stations.
"""
from __future__ import annotations

import io
import math
import sys
import zipfile
from datetime import date

import pandas as pd
import requests

from . import sources

BASE = "https://danepubliczne.imgw.pl/data/dane_pomiarowo_obserwacyjne/dane_meteorologiczne/"
DAILY = BASE + "dobowe/synop/"
HOURLY = BASE + "terminowe/synop/"

# code: (name, lat, lon, altitude m)
STATIONS: dict[int, tuple[str, float, float, int]] = {
    100: ("Kołobrzeg-Dźwirzyno", 54.16, 15.39, 3),
    105: ("Koszalin", 54.20, 16.16, 32),
    115: ("Ustka", 54.59, 16.85, 6),
    120: ("Łeba", 54.75, 17.53, 2),
    125: ("Lębork", 54.55, 17.76, 32),
    135: ("Hel", 54.60, 18.81, 1),
    155: ("Gdańsk-Świbno", 54.33, 18.93, 7),
    160: ("Elbląg-Milejewo", 54.22, 19.54, 189),
    185: ("Kętrzyn", 54.07, 21.37, 108),
    195: ("Suwałki", 54.13, 22.95, 184),
    200: ("Świnoujście", 53.92, 14.24, 6),
    205: ("Szczecin", 53.40, 14.62, 1),
    210: ("Resko-Smólsko", 53.77, 15.41, 51),
    230: ("Piła", 53.13, 16.75, 72),
    235: ("Chojnice", 53.72, 17.53, 164),
    250: ("Toruń", 53.04, 18.60, 69),
    270: ("Mława", 53.10, 20.36, 147),
    272: ("Olsztyn", 53.77, 20.42, 133),
    280: ("Mikołajki", 53.79, 21.59, 127),
    295: ("Białystok", 53.11, 23.16, 148),
    300: ("Gorzów Wielkopolski", 52.74, 15.28, 72),
    310: ("Słubice", 52.35, 14.62, 21),
    330: ("Poznań-Ławica", 52.42, 16.83, 84),
    345: ("Koło", 52.20, 18.66, 116),
    360: ("Płock", 52.59, 19.73, 106),
    375: ("Warszawa-Okęcie", 52.16, 20.96, 106),
    385: ("Siedlce", 52.18, 22.25, 146),
    399: ("Terespol", 52.08, 23.62, 133),
    400: ("Zielona Góra", 51.93, 15.53, 192),
    415: ("Legnica", 51.19, 16.21, 122),
    418: ("Leszno", 51.84, 16.53, 91),
    424: ("Wrocław-Strachowice", 51.10, 16.90, 120),
    435: ("Kalisz", 51.78, 18.08, 138),
    455: ("Wieluń", 51.21, 18.56, 201),
    465: ("Łódź-Lublinek", 51.72, 19.40, 187),
    469: ("Sulejów", 51.35, 19.87, 188),
    488: ("Kozienice", 51.56, 21.54, 111),
    495: ("Lublin-Radawiec", 51.22, 22.39, 238),
    497: ("Włodawa", 51.55, 23.53, 177),
    500: ("Jelenia Góra", 50.90, 15.79, 342),
    520: ("Kłodzko", 50.44, 16.61, 356),
    530: ("Opole", 50.63, 17.97, 163),
    540: ("Racibórz", 50.06, 18.19, 190),
    550: ("Częstochowa", 50.81, 19.09, 293),
    560: ("Katowice-Muchowiec", 50.24, 19.03, 278),
    566: ("Kraków-Balice", 50.08, 19.79, 237),
    570: ("Kielce-Suków", 50.81, 20.69, 261),
    575: ("Tarnów", 50.03, 20.98, 209),
    580: ("Rzeszów-Jasionka", 50.11, 22.04, 200),
    585: ("Sandomierz", 50.70, 21.72, 217),
    595: ("Zamość", 50.70, 23.21, 213),
    600: ("Bielsko-Biała", 49.81, 19.00, 396),
    625: ("Zakopane", 49.29, 19.96, 855),
    660: ("Nowy Sącz", 49.63, 20.69, 292),
    670: ("Krosno", 49.71, 21.77, 327),
    690: ("Lesko", 49.47, 22.34, 420),
}


def log(*a) -> None:
    print(*a, file=sys.stderr, flush=True)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2)
         * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(a))


def nearest(lat: float, lon: float, n: int = 3) -> list[tuple[int, float]]:
    """n nearest stations as (code, distance km)."""
    d = [(c, haversine_km(lat, lon, s[1], s[2])) for c, s in STATIONS.items()]
    return sorted(d, key=lambda t: t[1])[:n]


def _get(url: str) -> bytes | None:
    """Cached download; None when the file does not exist (404) or the server fails."""
    try:
        return sources.cached_get(url, binary=True, retries=2, timeout=30, backoff=2.0)
    except requests.HTTPError:
        return None
    except Exception as e:                      # network trouble: skip this file
        log(f"  ! IMGW {url}: {e}")
        return None


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def _parse_main(df: pd.DataFrame) -> pd.DataFrame:
    """s_d_* columns: 2 Y, 3 M, 4 D, 5 TMAX, 7 TMIN, 9 STD, 13 SMDB, 14 status, 20 USL."""
    out = pd.DataFrame({"tmax": _num(df[5]), "tmin": _num(df[7]), "tmean": _num(df[9]),
                        "precip": _num(df[13]), "sun_h": _num(df[20])})
    # rain status "9" = no precipitation that day -> 0 mm; "8" = not measured -> missing
    rain_status = _num(df[14])
    out["precip"] = out.precip.where((out.precip >= 0) & (rain_status != 8))
    out.loc[(rain_status == 9) & out.precip.isna(), "precip"] = 0.0
    out.index = pd.to_datetime(dict(year=df[2], month=df[3], day=df[4]))
    return out


def _parse_t(df: pd.DataFrame) -> pd.DataFrame:
    """s_d_t_* columns: 7 FWS mean wind [m/s], 11 CPW vapour pressure [hPa], 13 WLGS RH [%]."""
    out = pd.DataFrame({"wind10": _num(df[7]), "vp_kpa": _num(df[11]) / 10, "rh": _num(df[13])})
    out.index = pd.to_datetime(dict(year=df[2], month=df[3], day=df[4]))
    return out


def _read(z: zipfile.ZipFile, name: str) -> pd.DataFrame:
    return pd.read_csv(z.open(name), header=None, encoding="cp1250", low_memory=False)


def _station_year(code: int, year: int) -> pd.DataFrame | None:
    raw = _get(f"{DAILY}{year}/{year}_{code}_s.zip")
    if raw is None:
        return None
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        main = [n for n in names if n.startswith("s_d_") and not n.startswith("s_d_t_")]
        tfile = [n for n in names if n.startswith("s_d_t_")]
        if not main:
            return None
        df = _parse_main(_read(z, main[0]))
        if tfile:
            df = df.join(_parse_t(_read(z, tfile[0])), how="left")
    return df


def _month_all(year: int, month: int) -> pd.DataFrame | None:
    raw = _get(f"{DAILY}{year}/{year}_{month:02d}_s.zip")
    if raw is None:
        return None
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        main = [n for n in z.namelist() if n.startswith("s_d_") and not n.startswith("s_d_t_")]
        if not main:
            return None
        df = _read(z, main[0])
    out = _parse_main(df)
    out["code"] = df[0].astype(str).str.strip().str[-3:].astype(int).values
    return out


def station_daily(code: int, year: int, until: date) -> pd.DataFrame | None:
    """Daily weather of one station for one year (per-station yearly file, else the monthly
    all-station files of a year that is still being published)."""
    df = _station_year(code, year)
    if df is None:
        parts = []
        for m in range(1, 13):
            if date(year, m, 1) > until:
                break
            mon = _month_all(year, m)
            if mon is not None:
                parts.append(mon[mon.code == code].drop(columns="code"))
        df = pd.concat(parts) if parts else None
    if df is None or df.empty:
        return None
    df = df.loc[df.index.date <= until]
    return df[~df.index.duplicated()].sort_index() if not df.empty else None


def weighted_daily(lat: float, lon: float, years: list[int], until: date, n: int = 3):
    """Inverse-distance-squared weighted daily weather from the n nearest stations that have
    data. Returns (DataFrame, stations used [{code, name, distance_km, years}])."""
    from concurrent.futures import ThreadPoolExecutor

    cand = nearest(lat, lon, n + 2)
    jobs = [(c, y) for c, _ in cand for y in years]
    with ThreadPoolExecutor(max_workers=8) as ex:
        got = dict(zip(jobs, ex.map(lambda cy: station_daily(cy[0], cy[1], until), jobs)))
    used, frames = [], []
    for c, dist in cand:
        yrs = [y for y in years if got.get((c, y)) is not None]
        if not yrs:
            continue
        df = pd.concat([got[(c, y)] for y in yrs])
        frames.append((df, 1 / max(dist, 1.0) ** 2))
        used.append({"code": c, "name": STATIONS[c][0], "distance_km": round(dist, 1),
                     "years": yrs, "altitude_m": STATIONS[c][3]})
        if len(used) == n:
            break
    if not frames:
        return None, []
    cols = ["tmax", "tmin", "tmean", "precip", "sun_h", "wind10", "vp_kpa"]
    idx = sorted(set().union(*[f.index for f, _ in frames]))
    num = sum(f.reindex(idx, columns=cols).fillna(0) * w for f, w in frames)
    den = sum(f.reindex(idx, columns=cols).notna() * w for f, w in frames)
    w = num / den.where(den > 0)
    w.index = pd.DatetimeIndex(idx)
    w = w[w.index.date <= until]
    return w, used


def wind_rose(lat: float, lon: float, years: list[int], months=range(4, 8), n: int = 2):
    """April–July (by default) measured wind, with contributing stations and years."""
    rows, names, observed_years = [], [], set()
    selected_months = list(months)
    for code, _ in nearest(lat, lon, n + 3):
        got = False
        for year in years:
            raw = _get(f"{HOURLY}{year}/{year}_{code}_s.zip")
            if raw is None:
                continue
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                name = next((x for x in z.namelist() if x.startswith("s_t_")), None)
                if name is None:
                    continue
                df = pd.read_csv(
                    z.open(name), header=None, encoding="cp1250",
                    usecols=[3, 23, 25], low_memory=False,
                )
            df.columns = ["month", "dir", "speed"]
            df = df.apply(pd.to_numeric, errors="coerce")
            df = df[
                df.month.isin(selected_months)
                & df.dir.gt(0) & df.dir.le(360)
                & df.speed.gt(0) & df.speed.lt(float("inf"))
            ]
            if not df.empty:
                rows.append(df)
                observed_years.add(year)
                got = True
        if got:
            names.append(STATIONS[code][0])
        if len(names) == n:
            break
    if not rows:
        return None, None, [], []
    w = pd.concat(rows)
    sectors = ((w.dir % 360) / 22.5 + 0.5).astype(int) % 16
    rose = w.groupby(sectors).agg(freq=("speed", "size"), mean=("speed", "mean"))
    rose["freq"] /= rose.freq.sum()
    rose = rose.reindex(range(16), fill_value=0)
    rose["power"] = rose.freq * rose["mean"] ** 3
    return rose, float(w.speed.mean()), names, sorted(observed_years)


def recent_full_years(k: int, today: date | None = None) -> list[int]:
    t = today or date.today()
    return list(range(t.year - k, t.year))
