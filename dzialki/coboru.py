"""Parse COBORU post-registration variety trial (PDO) reports for winter wheat.

Per voivodeship report (coboru.gov.pl/PlikiWynikow/<code>_<year>_WPDO_<n>_PSZO.pdf) we extract,
for every trial site: name, county, soil complex, soil class, sowing & harvest dates,
heading & wax-ripeness dates and the mean grain yield at a1 (standard) and a2 (intensive)
input levels.

Layout varies between regions and years, so parsing is positional: the sowing-date row
gives one anchor (character column) per site; cells in other rows are assigned to the
nearest anchor (a1/a2 pairs to the anchor between them).
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

DATE = re.compile(r"\d{1,2}[.\-]\d{1,2}(?:[.\-]\d{2,4})?")
NUM = re.compile(r"\d{1,3},\d")


def pdf_text(path: Path) -> list[str]:
    out = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True)
    return out.stdout.splitlines()


def tokens(line: str, pat=None):
    """(start, end, text) for cells separated by 2+ spaces (or regex pattern)."""
    if pat is not None:
        return [(m.start(), m.end(), m.group()) for m in pat.finditer(line)]
    return [(m.start(), m.end(), m.group().strip()) for m in re.finditer(r"\S+(?: \S+)*", line)]


def find(lines, pattern, start=0, stop=None):
    rx = re.compile(pattern, re.I)
    for i in range(start, stop or len(lines)):
        if rx.search(lines[i]):
            return i
    return None


def to_date(s: str, year_default: int):
    p = re.split(r"[.\-]", s)
    d, m = int(p[0]), int(p[1])
    y = int(p[2]) if len(p) > 2 else year_default
    if y < 100:
        y += 2000
    try:
        return pd.Timestamp(y, m, d)
    except ValueError:
        return pd.NaT


def assign(cells, anchors, label_end):
    """Map cells (start,end,text) right of the label to nearest anchor index."""
    out = {}
    for s, e, t in cells:
        if e <= label_end:
            continue
        c = (s + e) / 2
        k = int(np.argmin([abs(c - a) for a in anchors]))
        out.setdefault(k, []).append(t)
    return {k: " ".join(v) for k, v in out.items()}


def _num(pair):
    """First (a1) value of an (a1, a2) pair -> float, '-' -> NaN."""
    if not pair or pair[0] == "-":
        return np.nan
    return float(pair[0].replace(",", "."))


def parse_report(path: Path) -> pd.DataFrame:
    year = int(path.name.split("_")[1])
    L = pdf_text(path)
    # ---- conditions table
    i_sow = find(L, r"^\s*Data siewu")
    if i_sow is None:
        return pd.DataFrame()
    i_head = None
    for j in range(i_sow, max(i_sow - 40, 0), -1):
        if re.search(r"Miejscowo|Punkt do", L[j]):
            i_head = j; break
    sow_cells = tokens(L[i_sow], DATE)
    if len(sow_cells) < 1 or i_head is None:
        return pd.DataFrame()
    anchors = [(s + e) / 2 for s, e, _ in sow_cells]
    label_end = sow_cells[0][0] - 2
    n = len(anchors)
    # names: header line +/- wrapped lines until 'Powiat'/'Kompleks'
    names = {k: [] for k in range(n)}
    j_end = find(L, r"Powiat|Kompleks|Klasa", i_head + 1, i_sow) or i_sow
    for j in range(max(i_head - 1, 0), j_end):
        line = L[j]
        lab = re.search(r"Miejscowo\S*|Punkt do\S* *\S*", line)
        le = lab.end() if lab else 0
        if (j == i_head - 1 and not line.strip()) or re.search(r"Tabela|Rok zbioru|Warunki", line):
            continue
        for k, t in assign(tokens(line), anchors, max(le, label_end if j != i_head else le)).items():
            names[k].append(t)

    def row(pattern, pat=None, start=i_head, stop=i_sow + 6):
        j = find(L, pattern, start, stop)
        if j is None:
            return {}
        cells = tokens(L[j], pat) if pat else tokens(L[j])
        lab = re.match(r"\s*\S.*?(?=\s{2,}|$)", L[j])
        le = lab.end() if lab else 0
        return assign(cells, anchors, le)

    powiat = row(r"^\s*Powiat")
    klasa = row(r"Klasa bonit")
    komp = row(r"Kompleks")
    harvest = row(r"^\s*Data zbioru", DATE)
    # ---- results table (a1/a2 pairs): search after conditions table
    i_res = find(L, r"Wyniki og[oó]lne|Termin k[lł]oszenia\s*\(|^\s*\d+\s+Termin k[lł]oszenia", i_sow)
    res = {}
    if i_res is not None:
        def pairs(pattern, pat):
            j = find(L, pattern, i_res, i_res + 80)
            if j is None:
                return {}
            cells = tokens(L[j], pat)
            if len(cells) < 2 * n:
                return {}
            cells = cells[-2 * n:]
            return {k: (cells[2 * k][2], cells[2 * k + 1][2]) for k in range(n)}
        res["yield"] = pairs(r"Plon ziarna", NUM)
        VAL = re.compile(r"(?<![\S])(\d{1,3},\d|\d{1,3}|-)(?![\S])")
        for key, pat in (("winter_state", r"Stan ro[sś]lin po zimie"), ("dead_pct", r"Martwe ro[sś]liny"),
                         ("lodging", r"Wyleganie ro[sś]lin przed zbiorem"), ("brown_rust", r"Rdza brunatna"),
                         ("yellow_rust", r"Rdza [zż][oó][lł]ta"), ("septoria", r"Septorioz"),
                         ("tan_spot", r"Brunatna plamisto"), ("mildew", r"M[aą]czniak"),
                         ("fusarium", r"Fuzarioz"), ("eyespot", r"[lL]amliwo[sś][cć] podstawy|podstawy [zź]d[zź]b")):
            res[key] = pairs(pat, VAL)
        res["heading"] = pairs(r"Termin k[lł]oszenia", DATE)
        res["wax"] = pairs(r"dojrza[lł]o[sś]ci woskowej", DATE)
    rows = []
    for k in range(n):
        y = res.get("yield", {}).get(k)
        hd = res.get("heading", {}).get(k)
        wx = res.get("wax", {}).get(k)
        rows.append({
            "year": year, "report": path.name,
            "site": re.sub(r"\s+", " ", " ".join(names[k])).replace("*", "").strip(),
            "powiat": powiat.get(k), "kompleks": komp.get(k), "klasa": klasa.get(k),
            "sowing": to_date(sow_cells[k][2], year - 1),
            "harvest": to_date(harvest[k], year) if k in harvest else pd.NaT,
            "heading_a1": to_date(hd[0], year) if hd else pd.NaT,
            "wax_a1": to_date(wx[0], year) if wx else pd.NaT,
            **{f"{k}_a1": _num(res.get(k, {}).get(k_)) for k, k_ in
               [(x, k) for x in ("winter_state", "dead_pct", "lodging", "brown_rust", "yellow_rust",
                                 "septoria", "tan_spot", "mildew", "fusarium", "eyespot")]},
            "yield_a1": float(y[0].replace(",", ".")) if y else np.nan,
            "yield_a2": float(y[1].replace(",", ".")) if y else np.nan,
        })
    return pd.DataFrame(rows)


def parse_all(folder: Path) -> pd.DataFrame:
    frames = []
    for p in sorted(folder.glob("*_WPDO_*_PSZO.pdf")):
        try:
            frames.append(parse_report(p))
        except Exception as e:
            print(f"  ! {p.name}: {e}")
    df = pd.concat(frames, ignore_index=True)
    df = df[df.yield_a1.notna()]
    # one row per site-year (some years have several report files)
    return df.sort_values("report").drop_duplicates(["year", "site"], keep="last").reset_index(drop=True)


VOIV = {"1": "pomorskie", "5": "zachodniopomorskie", "8": "warmińsko-mazurskie", "14": "kujawsko-pomorskie",
        "19": "wielkopolskie", "26": "łódzkie", "28": "mazowieckie", "29": "dolnośląskie",
        "41": "śląskie", "43": "świętokrzyskie", "44": "podkarpackie", "48": "lubelskie"}
PREFIX = re.compile(r"\b(SDOO|ZDOO|SHR|HR|ODR|LODR|ŚODR|MODR|ZSCKR|ZSR|RZD|UP|IUNG|ZD|ZDiTRP|"
                    r"DANKO|ZHR|PHR|SGGW|O/[\w-]+|Wrocław|Poznań|Sp\.?|z\s?o\.?o\.?|Oddział)\b\.?", re.I)


def clean_site(name: str) -> str:
    s = PREFIX.sub(" ", name or "")
    s = re.sub(r"[\"()*,]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def geocode(site: str, powiat: str | None, voiv: str, cache_dir: Path = None):
    """Village location from the GUGiK UUG geocoder (official PRNG/TERYT names).
    Prefers a match in the report's voivodeship (and county, if known)."""
    import json
    from pyproj import Transformer
    from . import sources
    q = clean_site(site)
    words = q.split()
    for n in range(len(words), 0, -1):              # try full name, then shorter
        cand = " ".join(words[:n])
        try:
            js = json.loads(sources.cached_get("https://services.gugik.gov.pl/uug/",
                                               {"request": "GetAddress", "address": cand, "srid": "4326"},
                                               min_interval=0.2))
        except Exception:
            continue
        hits = [h for h in (js.get("results") or {}).values() if h.get("voivodeship") == voiv]
        if powiat and len(hits) > 1:
            pk = powiat.lower()[:5]
            hits = [h for h in hits if pk in (h.get("county") or "").lower()] or hits
        if hits:
            h = hits[0]
            return {"lat": float(h["y"]), "lon": float(h["x"]), "match": f"{h['city']} ({h['county']}, {h['voivodeship']})",
                    "query": cand}
    return None
