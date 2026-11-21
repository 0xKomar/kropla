"""Per-parcel crop type lookup.

Primary source: ARiMR GSA (geospatial aid application) crop declarations, published openly
(no login) by ARiMR on geoportal.arimr.gov.pl:

* WFS (current campaigns, 2025 and 2026):
  https://geoportal-w2.arimr.gov.pl/geoserver/gsa_public/uprawy_{year}/wfs
  layer ``gsa_public:uprawy_rolne_{year}`` (all agricultural crops incl. grassland TUZ),
  attributes ``roslina`` (declared crop, Polish), ``roslina_skrocona``, ``grupa_roslin``,
  ``gr_upraw``, ``pow``. 50 000 features per request limit.
* Shapefile zips per voivodeship (2020-2026), ArcGIS portal items
  "Deklaracje rolne {year} - uprawy (GSA) - woj. {name}" downloadable anonymously from
  https://geoportal.arimr.gov.pl/mapy/sharing/rest/content/items/{id}/data (~130 MB each).

Fallback (parcels without a declaration): JRC EUCROPMAP 2022 (10 m, EU27) read as a small
window over HTTP range requests from
https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/EUCROPMAP/2022/EU_CropMap_22_v1_stratum_EU27-HR.tif
(requires rasterio; skipped silently if rasterio is not installed).

Everything downloaded is cached under data/crops/ (raw/ for downloads).
Main entry point: :func:`crop_for_parcels`.
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from pyproj import Transformer
from shapely import STRtree
from shapely.geometry import box, mapping, shape
from shapely.ops import transform as shp_transform
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parent.parent
CROPS_DIR = ROOT / "data" / "crops"
RAW_DIR = CROPS_DIR / "raw"
CACHE_DIR = CROPS_DIR / "cache"

UA = {"User-Agent": "dzialki-crops/0.1 (research script)"}
GSA_WFS = "https://geoportal-w2.arimr.gov.pl/geoserver/gsa_public/uprawy_{year}/wfs"
GSA_WFS_YEARS = (2025, 2026)
GSA_SHP_YEARS = range(2020, 2027)
ARIMR_PORTAL = "https://geoportal.arimr.gov.pl/mapy/sharing/rest"
EUCROPMAP_2022 = ("https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/EUCROPMAP/2022/"
                  "EU_CropMap_22_v1_stratum_EU27-HR.tif")

TILE_M = 1000  # WFS tile size in EPSG:2180 metres
REQUEST_PAUSE_S = 0.5

VOIVODESHIPS = {
    "02": "dolnośląskie", "04": "kujawsko-pomorskie", "06": "lubelskie", "08": "lubuskie",
    "10": "łódzkie", "12": "małopolskie", "14": "mazowieckie", "16": "opolskie",
    "18": "podkarpackie", "20": "podlaskie", "22": "pomorskie", "24": "śląskie",
    "26": "świętokrzyskie", "28": "warmińsko-mazurskie", "30": "wielkopolskie",
    "32": "zachodniopomorskie",
}

# --------------------------------------------------------------------------------------
# Crop classes. Codes are our own short slugs; ordered rules (regex on the normalised
# Polish ``roslina`` name) map ARiMR declared crop names onto them.
# --------------------------------------------------------------------------------------
CROP_CLASSES = {
    # code: (English, Polish)
    "winter_wheat": ("winter wheat", "pszenica ozima"),
    "spring_wheat": ("spring wheat", "pszenica jara"),
    "winter_barley": ("winter barley", "jęczmień ozimy"),
    "spring_barley": ("spring barley", "jęczmień jary"),
    "winter_triticale": ("winter triticale", "pszenżyto ozime"),
    "spring_triticale": ("spring triticale", "pszenżyto jare"),
    "wheat": ("wheat (season unknown)", "pszenica"),
    "barley": ("barley (season unknown)", "jęczmień"),
    "triticale": ("triticale (season unknown)", "pszenżyto"),
    "rye": ("rye", "żyto"),
    "oats": ("oats", "owies"),
    "mixed_cereals": ("mixed cereals", "mieszanka zbożowa"),
    "other_cereals": ("other cereals", "inne zboża"),
    "maize_grain": ("grain maize", "kukurydza na ziarno"),
    "maize_silage": ("silage maize", "kukurydza na kiszonkę"),
    "winter_rapeseed": ("winter rapeseed", "rzepak ozimy"),
    "spring_rapeseed": ("spring rapeseed", "rzepak jary"),
    "sunflower": ("sunflower", "słonecznik"),
    "sugar_beet": ("sugar beet", "burak cukrowy"),
    "potato": ("potato", "ziemniak"),
    "soybean": ("soybean", "soja"),
    "pulses": ("pulses / legumes", "strączkowe / motylkowate"),
    "fodder_legumes": ("fodder legumes (alfalfa, clover)", "motylkowate pastewne"),
    "vegetables": ("vegetables", "warzywa"),
    "tobacco": ("tobacco", "tytoń"),
    "other_arable": ("other arable crop", "inna uprawa polowa"),
    "temporary_grass": ("temporary grass on arable land", "trawy na gruntach ornych"),
    "grassland": ("permanent grassland", "trwałe użytki zielone"),
    "orchard": ("orchard / permanent crop", "sad / uprawa trwała"),
    "fallow": ("fallow", "ugór"),
    "woodland": ("woodland / shrubland", "las / zadrzewienia"),
    "artificial": ("artificial land", "tereny zabudowane"),
    "bare": ("bare land", "grunt odsłonięty"),
    "water": ("water", "woda"),
    "wetland": ("wetland", "mokradła"),
    "unknown": ("unknown", "nieznana"),
}

_RULES = [
    (r"\bugor|odlog|grunt wylaczony", "fallow"),
    (r"^tuz\b|trwale uzytki|pastwisk|lak[ai]?\b", "grassland"),
    (r"trawy na gruntach ornych|mieszanka wieloletnia traw|^trawa|^trawy", "temporary_grass"),
    (r"^sad|plantacj|winorosl|krzew|borowk|malin|porzeczk|truskawk|aronia|leszczyn|chmiel",
     "orchard"),
    (r"pszenzyto ozime", "winter_triticale"),
    (r"pszenzyto jare", "spring_triticale"),
    (r"pszenzyto", "winter_triticale"),
    (r"pszenica.*ozima|orkisz", "winter_wheat"),
    (r"pszenica.*jara", "spring_wheat"),
    (r"pszenica", "winter_wheat"),
    (r"jeczmien.*ozimy", "winter_barley"),
    (r"jeczmien", "spring_barley"),
    (r"\bzyto", "rye"),
    (r"owies", "oats"),
    (r"mieszanka zboz|mieszanki zboz", "mixed_cereals"),
    (r"gryka|proso|sorgo|kukurydza cukrowa", "other_cereals"),
    (r"kukurydza.*kiszon|kukurydza.*biogaz", "maize_silage"),
    (r"kukurydza", "maize_grain"),
    (r"rzepak.*jary|rzepik", "spring_rapeseed"),
    (r"rzepak", "winter_rapeseed"),
    (r"slonecznik", "sunflower"),
    (r"burak cukrowy", "sugar_beet"),
    (r"burak pastewny", "other_arable"),
    (r"ziemniak", "potato"),
    (r"soja", "soybean"),
    (r"lucern|koniczyn|esparcet|komonica|seradel|nostrzyk", "fodder_legumes"),
    (r"groch|bobik|bob\b|fasol|lubin|wyka|soczewic|ciecierzyc|peluszk", "pulses"),
    (r"tyton", "tobacco"),
    (r"marchew|pietruszk|pasternak|cebul|ogorek|burak cwiklowy|seler|czosnek|kapust|"
     r"kalafior|brokul|por\b|pomidor|papryk|dyni|cukinia|kabaczek|salat|szpinak|rzodkiew|"
     r"chrzan|szparag|koper|warzyw|fasola szparagowa|kalarep|brukselk", "vegetables"),
]


def _norm(s: str) -> str:
    s = (s or "").strip().lower().replace("ł", "l")
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


def classify_crop(roslina: str | None, grupa: str | None = None) -> str:
    """Map an ARiMR declared crop name (``roslina``) to a crop class code."""
    if not roslina:
        return "unknown"
    n = _norm(roslina)
    for pat, code in _RULES:
        if re.search(pat, n):
            return code
    g = _norm(grupa or "")
    if "zboza" in g:
        return "other_cereals"
    if "warzywa" in g:
        return "vegetables"
    if "motylkowate" in g or "straczkowe" in g:
        return "pulses"
    if "uzytki zielone" in g:
        return "temporary_grass"
    if "sady" in g or "trwale" in g:
        return "orchard"
    return "other_arable"


# --------------------------------------------------------------------------------------
# HTTP helpers with on-disk cache
# --------------------------------------------------------------------------------------
_session = requests.Session()
_session.headers.update(UA)


def _get(url, params=None, timeout=180, retries=4, stream=False):
    last = None
    for i in range(retries):
        try:
            r = _session.get(url, params=params, timeout=timeout, stream=stream)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code} for {r.url}")
            if r.status_code in (400, 401, 403, 404):
                break
        except requests.RequestException as e:  # network hiccup -> retry
            last = e
        time.sleep(2 * (i + 1))
    raise last


def _atomic_write_bytes(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


# --------------------------------------------------------------------------------------
# Parcels input
# --------------------------------------------------------------------------------------
_to2180 = Transformer.from_crs("EPSG:4326", "EPSG:2180", always_xy=True).transform
_from2180 = Transformer.from_crs("EPSG:2180", "EPSG:4326", always_xy=True).transform


def _load_parcels(geojson_path_or_features):
    """Return list of (parcel_id, shapely geometry in EPSG:2180, properties)."""
    src = geojson_path_or_features
    if isinstance(src, (str, Path)):
        src = json.loads(Path(src).read_text())
    if isinstance(src, dict):
        src = src.get("features", [src])
    out = []
    for i, f in enumerate(src):
        props = dict(f.get("properties") or {})
        geom = shape(f["geometry"])
        g = shp_transform(_to2180, geom)
        if not g.is_valid:
            g = make_valid(g)
        out.append((props.get("parcel_id", str(i)), g, props))
    return out


# --------------------------------------------------------------------------------------
# GSA declarations: WFS (tiled + cached)
# --------------------------------------------------------------------------------------
def _tiles_for(geoms, size=TILE_M):
    tiles = set()
    for g in geoms:
        x0, y0, x1, y1 = g.buffer(20).bounds
        for tx in range(int(x0 // size), int(x1 // size) + 1):
            for ty in range(int(y0 // size), int(y1 // size) + 1):
                tiles.add((tx, ty))
    return sorted(tiles)


def _fetch_wfs_tile(year: int, tx: int, ty: int, size=TILE_M) -> list[dict]:
    cache = CACHE_DIR / f"gsa_wfs_{year}" / f"{tx}_{ty}_{size}.json"
    if cache.exists():
        return json.loads(cache.read_text())["features"]
    bbox = (tx * size, ty * size, (tx + 1) * size, (ty + 1) * size)
    params = {
        "service": "WFS", "version": "1.1.0", "request": "GetFeature",
        "typeName": f"gsa_public:uprawy_rolne_{year}",
        "outputFormat": "application/json", "srsName": "EPSG:2180",  # x=easting, y=northing
        "bbox": ",".join(str(v) for v in bbox) + ",EPSG:2180",
    }
    r = _get(GSA_WFS.format(year=year), params=params)
    data = r.json()  # raises on non-JSON (e.g. service exception XML)
    feats = data.get("features", [])
    if len(feats) >= 50000:
        raise RuntimeError("WFS feature limit hit; reduce TILE_M")
    _atomic_write_bytes(cache, json.dumps({"type": "FeatureCollection", "features": feats}).encode())
    time.sleep(REQUEST_PAUSE_S)
    return feats


def gsa_features_wfs(year: int, geoms, verbose=False) -> list[dict]:
    tiles = _tiles_for(geoms)
    seen, feats = set(), []
    for k, (tx, ty) in enumerate(tiles):
        if verbose:
            print(f"  GSA WFS {year} tile {k + 1}/{len(tiles)} ({tx},{ty})", flush=True)
        for f in _fetch_wfs_tile(year, tx, ty):
            fid = f.get("id")
            if fid in seen:
                continue
            seen.add(fid)
            feats.append(f)
    return feats


# --------------------------------------------------------------------------------------
# GSA declarations: voivodeship shapefile zips (older years 2020-2024)
# --------------------------------------------------------------------------------------
def _find_shp_item(year: int, woj_code: str) -> str:
    name = VOIVODESHIPS[woj_code]
    title = f"Deklaracje rolne {year} - uprawy (GSA) - woj. {name}"
    cache = CACHE_DIR / "arimr_items.json"
    items = json.loads(cache.read_text()) if cache.exists() else {}
    if title in items:
        return items[title]
    r = _get(f"{ARIMR_PORTAL}/search", params={"q": f'title:"{title}"', "f": "json", "num": 20})
    hits = [x for x in r.json().get("results", []) if x.get("title") == title]
    if not hits:
        raise RuntimeError(f"ARiMR portal item not found: {title}")
    items[title] = hits[0]["id"]
    _atomic_write_bytes(cache, json.dumps(items, ensure_ascii=False, indent=1).encode())
    return items[title]


def gsa_features_shapefile(year: int, woj_code: str, geoms, verbose=False) -> list[dict]:
    """Download (once) the voivodeship GSA zip and return features intersecting geoms."""
    import shapefile  # pyshp

    item = _find_shp_item(year, woj_code)
    zpath = RAW_DIR / f"gsa_{year}_woj{woj_code}.zip"
    if not zpath.exists():
        if verbose:
            print(f"  downloading GSA shapefile {year} woj {woj_code} (~130 MB)...", flush=True)
        r = _get(f"{ARIMR_PORTAL}/content/items/{item}/data", stream=True, timeout=600)
        tmp = zpath.with_suffix(".zip.part")
        zpath.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
        os.replace(tmp, zpath)
    # Read straight from the zip (no extraction of untrusted archive members to disk).
    zf = zipfile.ZipFile(zpath)
    shp_name = next(n for n in zf.namelist() if n.lower().endswith(".shp"))
    stem = shp_name[:-4]
    names = {n.lower(): n for n in zf.namelist()}

    def member(ext):
        return zf.open(names[(stem + ext).lower()])

    xs = np.array([g.bounds for g in geoms])
    bbox = [xs[:, 0].min() - 20, xs[:, 1].min() - 20, xs[:, 2].max() + 20, xs[:, 3].max() + 20]
    prj = names.get((stem + ".prj").lower())
    prj_txt = zf.read(prj).decode("latin-1", "replace") if prj else ""
    if prj and not any(k in prj_txt for k in ("1992", "CS92", "\"2180\"")):
        raise RuntimeError("unexpected CRS in GSA shapefile (expected EPSG:2180)")
    rdr = shapefile.Reader(shp=member(".shp"), shx=member(".shx"), dbf=member(".dbf"),
                           encoding="utf-8", encodingErrors="replace")
    fields = [f[0] for f in rdr.fields[1:]]
    feats = []
    for i, sr in enumerate(rdr.iterShapeRecords(bbox=bbox)):
        props = dict(zip(fields, sr.record))
        props = {k.lower(): v for k, v in props.items()}
        feats.append({"type": "Feature", "id": f"shp{year}.{i}",
                      "geometry": sr.shape.__geo_interface__, "properties": props})
    return feats


# --------------------------------------------------------------------------------------
# Overlay
# --------------------------------------------------------------------------------------
def _overlay_declarations(parcels, feats):
    geoms, props = [], []
    for f in feats:
        try:
            g = shape(f["geometry"])
        except Exception:
            continue
        if not g.is_valid:
            g = make_valid(g)
        p = f.get("properties") or {}
        geoms.append(g)
        props.append(p)
    tree = STRtree(geoms) if geoms else None
    res = {}
    for pid, pg, _ in parcels:
        area = pg.area
        by_crop = defaultdict(float)
        names = defaultdict(lambda: defaultdict(float))
        n_fields = 0
        if tree is not None and area > 0:
            for j in tree.query(pg, predicate="intersects"):
                a = pg.intersection(geoms[j]).area
                if a <= 0.5:  # sliver (<0.5 m2)
                    continue
                p = props[j]
                roslina = p.get("roslina") or p.get("uprawa")
                code = classify_crop(roslina, p.get("grupa_roslin") or p.get("grupa_rosl"))
                by_crop[code] += a
                names[code][roslina] += a
                n_fields += 1
        declared = sum(by_crop.values())
        if declared > 0:
            code = max(by_crop, key=by_crop.get)
            pl = max(names[code], key=names[code].get)
            second = sorted(by_crop.items(), key=lambda kv: -kv[1])[1:2]
            res[pid] = dict(
                crop_code=code, crop_declared_pl=pl,
                share=min(by_crop[code] / area, 1.0),
                declared_share=min(declared / area, 1.0),
                n_fields=n_fields,
                second_crop=second[0][0] if second else None,
                second_share=min(second[0][1] / area, 1.0) if second else 0.0,
            )
        else:
            res[pid] = None
    return res


# --------------------------------------------------------------------------------------
# EUCROPMAP 2022 raster fallback
# --------------------------------------------------------------------------------------
# EUCROPMAP 2022 legend (class value -> our crop code)
EUCROPMAP_CLASSES = {
    100: ("artificial", "artificial land"), 211: ("winter_wheat", "common wheat"),
    212: ("winter_wheat", "durum wheat"), 213: ("spring_barley", "barley"),
    214: ("rye", "rye"), 215: ("oats", "oats"), 216: ("maize_grain", "maize"),
    217: ("other_cereals", "rice"), 218: ("triticale", "triticale"),
    219: ("other_cereals", "other cereals"), 221: ("potato", "potatoes"),
    222: ("sugar_beet", "sugar beet"), 223: ("other_arable", "other root crops"),
    230: ("other_arable", "other non-permanent industrial crops"),
    231: ("sunflower", "sunflower"), 232: ("winter_rapeseed", "rapeseed and turnip rapeseed"),
    233: ("soybean", "soya"), 240: ("pulses", "dry pulses"),
    250: ("fodder_legumes", "fodder crops (cereals and leguminous)"),
    290: ("fallow", "bare arable land"), 300: ("woodland", "woodland and shrubland (incl. permanent crops)"),
    500: ("grassland", "grasslands"), 600: ("bare", "bare land"),
    700: ("water", "water"), 800: ("wetland", "wetlands"),
}


def eucropmap_window(geoms, verbose=False) -> Path | None:
    """Cache a GeoTIFF window of EUCROPMAP 2022 covering geoms; return its path."""
    try:
        import rasterio
        from rasterio.windows import from_bounds
        from rasterio.warp import transform_bounds
    except ImportError:
        return None
    xs = np.array([g.bounds for g in geoms])
    b = (xs[:, 0].min() - 100, xs[:, 1].min() - 100, xs[:, 2].max() + 100, xs[:, 3].max() + 100)
    key = "_".join(str(int(v // 1000)) for v in b)
    out = RAW_DIR / f"eucropmap2022_{key}.tif"
    if out.exists():
        return out
    if verbose:
        print("  reading EUCROPMAP 2022 window via HTTP range requests...", flush=True)
    env = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
               GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="2")
    with rasterio.Env(**env), rasterio.open("/vsicurl/" + EUCROPMAP_2022) as src:
        rb = transform_bounds("EPSG:2180", src.crs, *b, densify_pts=21)
        win = from_bounds(*rb, transform=src.transform).round_offsets().round_lengths()
        arr = src.read(1, window=win)
        prof = src.profile.copy()
        prof.update(width=arr.shape[1], height=arr.shape[0], transform=src.window_transform(win),
                    driver="GTiff", compress="deflate", tiled=False)
        for k in ("blockxsize", "blockysize", "interleave"):
            prof.pop(k, None)
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out, "w", **prof) as dst:
        dst.write(arr, 1)
    return out


def _eucropmap_zonal(parcels, tif: Path):
    import rasterio
    from rasterio.features import geometry_mask

    res = {}
    with rasterio.open(tif) as src:
        arr = src.read(1)
        to_src = Transformer.from_crs("EPSG:2180", src.crs, always_xy=True).transform
        for pid, pg, _ in parcels:
            g = shp_transform(to_src, pg)
            inside = ~geometry_mask([mapping(g)], out_shape=arr.shape, transform=src.transform,
                                    all_touched=False)
            if inside.sum() == 0:  # tiny parcel: use pixels touched
                inside = ~geometry_mask([mapping(g)], out_shape=arr.shape,
                                        transform=src.transform, all_touched=True)
            vals = arr[inside]
            vals = vals[(vals > 0) & (vals != (src.nodata if src.nodata is not None else -1))]
            if vals.size == 0:
                res[pid] = None
                continue
            u, c = np.unique(vals, return_counts=True)
            k = int(np.argmax(c))
            v = int(u[k])
            code, name = EUCROPMAP_CLASSES.get(v, ("unknown", f"class {v}"))
            res[pid] = dict(crop_code=code, crop_declared_pl=None, raster_class=v,
                            raster_class_name=name, share=float(c[k] / vals.size),
                            n_pixels=int(vals.size))
    return res


# --------------------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------------------
def _woj_code(parcels) -> str:
    for pid, _, props in parcels:
        m = re.match(r"(\d{2})", str(pid))
        if m and m.group(1) in VOIVODESHIPS:
            return m.group(1)
    raise ValueError("cannot infer voivodeship TERYT code from parcel_id; pass woj_code=")


def crop_for_parcels(geojson_path_or_features, year: int | None = None, *,
                     fallback_raster: bool = True, min_declared_share: float = 0.2,
                     woj_code: str | None = None, verbose: bool = False) -> pd.DataFrame:
    """Return the crop on each parcel.

    Parameters
    ----------
    geojson_path_or_features : path to a WGS84 GeoJSON FeatureCollection, a FeatureCollection
        dict, or a list of GeoJSON features. Features need a ``parcel_id`` property.
    year : declaration campaign year (2020-2026). Default 2025. 2025/2026 use the ARiMR WFS
        (tiled, cached); older years download the voivodeship GSA shapefile zip once.
    fallback_raster : for parcels with < ``min_declared_share`` of their area declared, use the
        JRC EUCROPMAP 2022 zonal majority instead (needs rasterio).

    Returns
    -------
    DataFrame indexed by row with columns: parcel_id, crop_code, crop_en, crop_pl,
    crop_declared_pl (raw ARiMR ``roslina``), share (fraction of the parcel area covered by the
    dominant class), declared_share, n_fields, second_crop, second_share, source, year.
    """
    year = int(year or 2025)
    parcels = _load_parcels(geojson_path_or_features)
    geoms = [g for _, g, _ in parcels]

    if year in GSA_WFS_YEARS:
        feats = gsa_features_wfs(year, geoms, verbose=verbose)
        src_name = f"ARiMR GSA declarations (WFS uprawy_rolne_{year})"
    elif year in GSA_SHP_YEARS:
        feats = gsa_features_shapefile(year, woj_code or _woj_code(parcels), geoms, verbose)
        src_name = f"ARiMR GSA declarations (shapefile {year})"
    else:
        raise ValueError(f"no GSA declarations for year {year} (available 2020-2026)")
    decl = _overlay_declarations(parcels, feats)

    rows = []
    need_raster = []
    for pid, pg, props in parcels:
        d = decl.get(pid)
        if d and d["declared_share"] >= min_declared_share:
            rows.append(dict(parcel_id=pid, **d, source=src_name, year=year))
        else:
            need_raster.append((pid, pg, props))
            rows.append(dict(parcel_id=pid, **(d or dict(crop_code="unknown", share=0.0,
                                                          declared_share=0.0, n_fields=0)),
                             source=src_name if d else "none", year=year))

    if need_raster and fallback_raster:
        try:
            tif = eucropmap_window([g for _, g, _ in need_raster], verbose=verbose)
            ras = _eucropmap_zonal(need_raster, tif) if tif else {}
        except Exception as e:  # network/raster problems shouldn't kill the run
            if verbose:
                print(f"  EUCROPMAP fallback failed: {e}")
            ras = {}
        for r in rows:
            x = ras.get(r["parcel_id"])
            if x and r["parcel_id"] in {p for p, _, _ in need_raster}:
                decl_share = r.get("declared_share", 0.0)
                r.update(x, declared_share=decl_share,
                         source="JRC EUCROPMAP 2022 (10 m raster, zonal majority)", year=2022)

    df = pd.DataFrame(rows)
    df["crop_en"] = df["crop_code"].map(lambda c: CROP_CLASSES.get(c, (c, c))[0])
    df["crop_pl"] = df["crop_code"].map(lambda c: CROP_CLASSES.get(c, (c, c))[1])
    cols = ["parcel_id", "crop_code", "crop_en", "crop_pl", "crop_declared_pl", "share",
            "declared_share", "n_fields", "second_crop", "second_share",
            "raster_class", "raster_class_name", "source", "year"]
    for c in cols:
        if c not in df:
            df[c] = None
    for c in ("share", "declared_share", "second_share"):
        df[c] = pd.to_numeric(df[c], errors="coerce").round(3)
    return df[cols]
