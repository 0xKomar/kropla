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
import os
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from datetime import date, timedelta
from pathlib import Path
from threading import Lock

import numpy as np
import pandas as pd
import requests

from . import sources

BASE = "https://danepubliczne.imgw.pl/data/dane_pomiarowo_obserwacyjne/dane_meteorologiczne/"
DAILY = BASE + "dobowe/synop/"
HOURLY = BASE + "terminowe/synop/"
PREPARED_ENV = "PARCELS_IMGW_PREPARED"
PREPARED_FORMAT = "v1"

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



_archive_deadline: ContextVar[float | None] = ContextVar("imgw_archive_deadline", default=None)


@contextmanager
def archive_budget(seconds: float):
    token = _archive_deadline.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _archive_deadline.reset(token)

def _get(url: str) -> bytes | None:
    """Cached download; None when the file does not exist (404) or the server fails."""
    deadline = _archive_deadline.get()
    try:
        if deadline is not None:
            return sources.cached_get(
                url, binary=True, retries=1, timeout=(2.0, 4.0), deadline=deadline,
            )
        return sources.cached_get(url, binary=True, retries=2, timeout=30, backoff=2.0)
    except (requests.HTTPError, TimeoutError):
        return None
    except (OSError, RuntimeError, requests.RequestException) as e:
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
    out.index = pd.to_datetime({"year": df[2], "month": df[3], "day": df[4]})
    return out


def _parse_t(df: pd.DataFrame) -> pd.DataFrame:
    """s_d_t_* columns: 7 FWS mean wind [m/s], 11 CPW vapour pressure [hPa], 13 WLGS RH [%]."""
    out = pd.DataFrame({"wind10": _num(df[7]), "vp_kpa": _num(df[11]) / 10, "rh": _num(df[13])})
    out.index = pd.to_datetime({"year": df[2], "month": df[3], "day": df[4]})
    return out


def _read(z: zipfile.ZipFile, name: str) -> pd.DataFrame:
    return pd.read_csv(z.open(name), header=None, encoding="cp1250", low_memory=False)


def station_archive_url(kind: str, code: int, year: int) -> str:
    return f"{DAILY if kind == 'daily' else HOURLY}{year}/{year}_{code}_s.zip"


def prepared_path(root: Path, kind: str, code: int, year: int) -> Path:
    return root / PREPARED_FORMAT / kind / str(year) / f"{code}.npz"



def known_archive_absent(kind: str, code: int, year: int) -> bool:
    """Only trust a recent official, closed-year catalog check."""
    root = os.environ.get(PREPARED_ENV)
    today = date.today()
    if not root or year >= today.year:
        return False
    path = prepared_path(Path(root), kind, code, year).with_suffix(".absent")
    try:
        checked = date.fromisoformat(path.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return False
    return today - timedelta(days=30) <= checked <= today

def write_prepared(path: Path, kind: str, frame: pd.DataFrame, *, checked_on: date | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    arrays = {"values": frame.to_numpy(dtype=np.float64), "columns": np.asarray(frame.columns, dtype=str)}
    if kind == "daily":
        arrays["dates"] = frame.index.to_numpy(dtype="datetime64[D]")
    if checked_on is not None:
        arrays["checked_on"] = np.asarray(checked_on.isoformat())
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            np.savez_compressed(stream, **arrays)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def read_prepared(path: Path, kind: str, year: int, *, checked_on: date | None = None) -> pd.DataFrame | None:
    if not path.is_file():
        return None
    try:
        with np.load(path, allow_pickle=False) as partition:
            if checked_on is not None and (
                    "checked_on" not in partition or str(partition["checked_on"]) != checked_on.isoformat()):
                return None
            columns = partition["columns"]
            values = partition["values"]
            if values.dtype != np.float64 or len(set(columns)) != len(columns):
                raise ValueError("invalid IMGW partition")
            if kind == "daily":
                dates = pd.DatetimeIndex(partition["dates"])
                if not {"tmin", "tmax", "tmean", "precip", "sun_h"}.issubset(columns) or not (dates.year == year).all():
                    raise ValueError("invalid daily partition schema")
                frame = pd.DataFrame(values, index=dates, columns=columns)
            else:
                if set(columns) != {"month", "dir", "speed"}:
                    raise ValueError("invalid hourly partition schema")
                frame = pd.DataFrame(values, columns=columns)
        return frame if not frame.empty else None
    except (OSError, EOFError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        log(f"  ! IMGW index {path}: {exc}; trying the source archive")
        return None


def _prepared(kind: str, code: int, year: int) -> pd.DataFrame | None:
    root = os.environ.get(PREPARED_ENV)
    today = date.today()
    if not root or year > today.year or (kind != "daily" and year == today.year):
        return None
    path = prepared_path(Path(root), kind, code, year)
    return read_prepared(path, kind, year, checked_on=today if year == today.year else None)


def _decode_daily_archive(raw: bytes) -> pd.DataFrame | None:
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


def _station_year(code: int, year: int) -> pd.DataFrame | None:
    raw = _get(station_archive_url("daily", code, year))
    return _decode_daily_archive(raw) if raw is not None else None


def monthly_archive_url(year: int, month: int) -> str:
    return f"{DAILY}{year}/{year}_{month:02d}_s.zip"


def decode_monthly_archive(raw: bytes) -> pd.DataFrame | None:
    """Decode the current-year, mixed-station archive before selecting stations."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        main = [n for n in z.namelist() if n.startswith("s_d_") and not n.startswith("s_d_t_")]
        if not main:
            return None
        df = _read(z, main[0])
    out = _parse_main(df)
    out["code"] = df[0].astype(str).str.strip().str[-3:].astype(int).values
    return out


def _month_all(year: int, month: int) -> pd.DataFrame | None:
    raw = _get(monthly_archive_url(year, month))
    return decode_monthly_archive(raw) if raw is not None else None


def station_daily(code: int, year: int, until: date, monthly_frames=None) -> pd.DataFrame | None:
    """Daily weather of one station for one year (per-station yearly file, else the monthly
    all-station files of a year that is still being published)."""
    df = _prepared("daily", code, year)
    if df is None:
        if known_archive_absent("daily", code, year):
            return None
        df = _station_year(code, year)
    if df is None:
        months = [month for month in range(1, 13) if date(year, month, 1) <= until]
        archives = (monthly_frames(year, months) if monthly_frames and year == date.today().year
                    else (_month_all(year, month) for month in months))
        parts = [mon[mon.code == code].drop(columns="code") for mon in archives if mon is not None]
        df = pd.concat(parts) if parts else None
    if df is None or df.empty:
        return None
    df = df.loc[df.index.date <= until]
    return df[~df.index.duplicated()].sort_index() if not df.empty else None


def _station_blocks(candidates, need, years, read):
    """Read the closest stations first and try backups only when fewer have observations."""
    deadline = _archive_deadline.get()

    def run(job):
        token = _archive_deadline.set(deadline)
        try:
            return read(*job)
        finally:
            _archive_deadline.reset(token)

    with ThreadPoolExecutor(max_workers=8) as executor:
        remaining = candidates
        while remaining and need > 0:
            primary, remaining = remaining[:need], remaining[need:]
            jobs = [(code, year) for code, _ in primary for year in years]
            loaded = dict(zip(jobs, executor.map(run, jobs)))
            for code, distance in primary:
                frames = {year: loaded[(code, year)] for year in years
                          if loaded[(code, year)] is not None}
                if frames:
                    yield code, distance, frames
                    need -= 1


def weighted_daily(lat: float, lon: float, years: list[int], until: date, n: int = 3):
    """Inverse-distance-squared weighted daily weather from the n nearest stations that have
    data. Returns (DataFrame, stations used [{code, name, distance_km, years}])."""
    cand = nearest(lat, lon, n + 2)
    used, frames = [], []
    # The current-year monthly ZIPs each contain all stations. Fetch and decode
    # each month once per report, only if the station/year partition was absent.
    with ThreadPoolExecutor(max_workers=4) as monthly_pool:
        lock = Lock()
        monthly_jobs = []

        def monthly_frames(year, months):
            with lock:
                first_reader = not monthly_jobs
                if first_reader:
                    for month in months:
                        job = monthly_pool.submit(copy_context().run, _month_all, year, month)
                        monthly_jobs.append(job)
            for month, job in zip(months, monthly_jobs):
                frame = job.result()
                # An unavailable archive may be a transient failure. Other stations
                # retain their own attempt in the original source deadline.
                if frame is None and not first_reader:
                    frame = _month_all(year, month)
                yield frame

        def read(code, year):
            return station_daily(code, year, until, monthly_frames)

        for c, dist, by_year in _station_blocks(cand, n, years, read):
            df = pd.concat(by_year.values())
            frames.append((df, 1 / max(dist, 1.0) ** 2))
            used.append({"code": c, "name": STATIONS[c][0], "distance_km": round(dist, 1),
                         "years": list(by_year), "altitude_m": STATIONS[c][3]})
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


def _decode_hourly_archive(raw: bytes) -> pd.DataFrame | None:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        name = next((member for member in archive.namelist() if member.startswith("s_t_")), None)
        if name is None:
            return None
        frame = pd.read_csv(archive.open(name), header=None, encoding="cp1250",
                            usecols=[3, 23, 25], low_memory=False)
    frame.columns = ["month", "dir", "speed"]
    return frame.apply(pd.to_numeric, errors="coerce")


def _hourly_station_year(code: int, year: int) -> pd.DataFrame | None:
    raw = _get(station_archive_url("hourly", code, year))
    return _decode_hourly_archive(raw) if raw is not None else None


def wind_rose(lat: float, lon: float, years: list[int], months=range(4, 8), n: int = 2):
    """April–July (by default) measured wind, with contributing stations and years."""
    rows, names, observed_years = [], [], set()
    selected_months = list(months)

    def observed(code, year):
        frame = _prepared("hourly", code, year)
        if frame is None and not known_archive_absent("hourly", code, year):
            frame = _hourly_station_year(code, year)
        if frame is None:
            return None
        valid = frame.loc[
            frame.month.isin(selected_months)
            & frame.dir.gt(0) & frame.dir.le(360)
            & frame.speed.gt(0) & frame.speed.lt(float("inf"))
        ]
        return valid if not valid.empty else None

    for code, _, by_year in _station_blocks(nearest(lat, lon, n + 3), n, years, observed):
        rows.extend(by_year.values())
        observed_years.update(by_year)
        names.append(STATIONS[code][0])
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
