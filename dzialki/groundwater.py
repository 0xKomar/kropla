"""Groundwater (water-table) depth for Polish sites from open sources.

1. Modelled, full coverage: Fan et al. (2013, Science; updated 2017, PNAS) equilibrium
   water-table depth, ~1 km (0.0083°), annual mean. Served by the authors' THREDDS
   (Univ. Santiago de Compostela). We fetch the Poland window once via OPeNDAP.
   Cite: Fan, Miguez-Macho, Jobbágy, Jackson, Otero-Casal (2017) PNAS 114:10572.
2. Measured, sparse: PIG-PIB groundwater monitoring network (MWP), ArcGIS REST
   (hydrogeologia/mwp): static water level and latest measured depth per well.
"""
from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd
import requests

from . import sources

RAW = sources.ROOT / "data" / "raw" / "wtd"
RAW.mkdir(parents=True, exist_ok=True)
DAP = "http://thredds-gfnl.usc.es/thredds/dodsC/GLOBALWTDFTP/annualmeans/EURASIA_WTD_annualmean.nc"
SCALE, OFFSET = 0.015259021896696421, -499.99237048905167
PL = (48.9, 55.0, 14.0, 24.2)          # lat0, lat1, lon0, lon1
MWP = "https://cbdgmapa.pgi.gov.pl/arcgis/rest/services/hydrogeologia/mwp/MapServer/0/query"


def _axis(name):
    t = requests.get(f"{DAP}.ascii?{name}", timeout=120).text
    body = t.split("-" * 45, 1)[-1].split("\n", 2)[-1]
    return np.array(re.findall(r"-?\d+\.\d+(?:[eE][-+]?\d+)?", body), float)


def poland_wtd():
    """(wtd_m [lat, lon] positive = depth below surface, lat, lon). Cached as .npz."""
    f = RAW / "poland_wtd.npz"
    if f.exists():
        z = np.load(f)
        return z["wtd"], z["lat"], z["lon"]
    lat, lon = _axis("lat"), _axis("lon")
    i = np.where((lat >= PL[0]) & (lat <= PL[1]))[0]
    j = np.where((lon >= PL[2]) & (lon <= PL[3]))[0]
    rows = []
    step = 60
    for r0 in range(i.min(), i.max() + 1, step):
        r1 = min(r0 + step - 1, i.max())
        txt = requests.get(f"{DAP}.ascii?WTD[0][{r0}:{r1}][{j.min()}:{j.max()}]", timeout=300).text
        block = txt.split("-" * 28, 1)[-1]
        for line in block.splitlines():
            m = re.match(r"\[0\]\[\d+\], (.*)", line)
            if m:
                rows.append(np.array(m.group(1).split(", "), dtype=np.int32))
    raw = np.vstack(rows).astype(float)
    wtd = -(raw * SCALE + OFFSET)                      # stored negative below surface -> positive depth
    wtd[raw <= -32768] = np.nan
    wtd = np.clip(wtd, 0, None)
    np.savez_compressed(f, wtd=wtd.astype(np.float32), lat=lat[i], lon=lon[j])
    return wtd, lat[i], lon[j]


def wtd_at(lons, lats, radius_cells=0, stat="median"):
    """Modelled water-table depth [m] at points (nearest cell, or median of a window)."""
    wtd, lat, lon = poland_wtd()
    out = []
    for lo, la in zip(np.atleast_1d(lons), np.atleast_1d(lats)):
        ii, jj = int(np.argmin(abs(lat - la))), int(np.argmin(abs(lon - lo)))
        win = wtd[max(ii - radius_cells, 0):ii + radius_cells + 1, max(jj - radius_cells, 0):jj + radius_cells + 1]
        out.append(float(np.nanmedian(win) if stat == "median" else np.nanmin(win)))
    return np.array(out)


def mwp_wells() -> pd.DataFrame:
    """All PIG-PIB monitoring wells with a water-level value (EPSG:2180 coords)."""
    f = RAW / "mwp_wells.json"
    if f.exists():
        return pd.DataFrame(json.loads(f.read_text()))
    feats, off = [], 0
    fields = ("ID,MIEJSCOWOSC,WOJEWODZTWO,WSP_X_1992,WSP_Y_1992,RZEDNA_TERENU,GLEBOKOSC_OTWORU,"
              "ZWIERCIADLO_SWOBODNE,GLEBOKOSC_ZWIERCIADLA,DATA_POMIARU,CHARAKTER_PUNKTU,TYP_OSRODKA,"
              "GLEBOKOSC_W_OD,LITOLOGIA,AKTUALNIE_OBSERWOWANY")
    while True:
        js = requests.get(MWP, params={"where": "GLEBOKOSC_ZWIERCIADLA IS NOT NULL OR ZWIERCIADLO_SWOBODNE IS NOT NULL",
                                       "outFields": fields, "returnGeometry": "false", "f": "json",
                                       "resultOffset": off, "resultRecordCount": 1000}, timeout=120).json()
        batch = [x["attributes"] for x in js.get("features", [])]
        feats += batch
        if len(batch) < 1000:
            break
        off += 1000
    f.write_text(json.dumps(feats, ensure_ascii=False))
    return pd.DataFrame(feats)
