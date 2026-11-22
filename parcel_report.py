"""Raw numbers of the live parcel report: terrain, risk zones, soil and 10-season water history.

    .venv/bin/python parcel_report.py 260305_5.0022.271/2 --date 2026-06-15 --crop winter_wheat

Prints ONE JSON object to stdout (raw values, no prose; the web backend turns it into the
farmer-facing report). Logs go to stderr. Exit codes: 0 ok, 3 parcel not found,
4 terrain data unavailable, 2 bad arguments.

The report overlaps weather and soil acquisition with terrain analysis. Timing depends on
which regional source data are available locally and on provider response times.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time

process_started = time.perf_counter()

import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
from pyproj.enums import TransformDirection
from shapely import transform, wkt
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, mapping
from shapely.ops import unary_union

from dzialki import bdot, drought, imgw, model, natura2000, nmt_overview, nmt_tiles, risk, soilgrids, sources, terrain, waterhistory, webmap

ULDK_INFO = "teryt,voivodeship,county,commune,region,parcel,geom_wkt"


def log(*a) -> None:
    print(*a, file=sys.stderr, flush=True)


def wgs_geom(g) -> dict:
    return webmap._round(mapping(webmap._wgs(g)))


def wgs_pt(x: float, y: float) -> list[float]:
    lon, lat = webmap.TO_WGS.transform(x, y)
    return [round(lon, 6), round(lat, 6)]


def parcel_info(parcel_id: str) -> dict | None:
    rows = sources._uldk({"request": "GetParcelById", "id": parcel_id, "result": ULDK_INFO, "srid": "2180"})
    if not rows:
        return None
    teryt, voiv, county, commune, region, number, geom_txt = rows[0].split("|")[:7]
    geom = wkt.loads(geom_txt.split(";", 1)[1])
    return {"id": teryt, "voivodeship": voiv, "county": county, "commune": commune,
            "precinct": region, "number": number, "geom": geom}


MAX_COMBINED_WINDOW_M2 = 4_000_000


class CombinedAreaError(ValueError):
    """The selected parcels cannot safely be analyzed in one terrain window."""


def selected_parcel_info(parcel_id: str, path: Path, buffer: float = 300.0) -> dict:
    """Restore the API's authoritative WGS84 selection for the metre-based model."""
    selection = json.loads(path.read_text(encoding="utf-8"))
    if selection["id"] != parcel_id:
        raise ValueError("Selected parcel ID does not match the requested ID")
    members = selection.get("members")
    selected = members if members is not None else [selection]
    if not isinstance(selected, list) or not selected:
        raise ValueError("Selected parcels are missing")
    projected_members = []
    for member in selected:
        polygons = [Polygon(shell, holes) for shell, *holes in member["polygons"]]
        geometry = polygons[0] if len(polygons) == 1 else MultiPolygon(polygons)
        if geometry.is_empty or not geometry.is_valid:
            raise ValueError("Selected parcel does not have a valid polygon")
        projected = transform(
            geometry,
            lambda x, y: webmap.TO_WGS.transform(x, y, direction=TransformDirection.INVERSE),
            interleaved=False,
        )
        if not np.isfinite(projected.bounds).all() or not projected.is_valid:
            raise ValueError("Selected parcel could not be projected to EPSG:2180")
        projected_members.append((member["id"], projected))
    if members is None:
        return {**selection, "geom": projected_members[0][1]}

    ids = [member["id"] for member in selected]
    if len(ids) < 2 or len(ids) != len(set(ids)) or ids[0] != parcel_id:
        raise CombinedAreaError("Wybierz co najmniej dwie różne działki.")
    combined = unary_union([geom for _, geom in projected_members])
    if combined.is_empty or not combined.is_valid or combined.geom_type not in {"Polygon", "MultiPolygon"}:
        raise CombinedAreaError("Nie udało się połączyć granic wybranych działek.")
    x0, y0, x1, y1 = combined.bounds
    if (x1 - x0 + 2 * buffer) * (y1 - y0 + 2 * buffer) > MAX_COMBINED_WINDOW_M2:
        raise CombinedAreaError(
            "Wybrane działki zajmują zbyt duży obszar do jednej analizy. "
            "Wybierz działki położone bliżej siebie."
        )

    def common(field: str) -> str:
        values = {str(member.get(field) or "") for member in selected}
        return values.pop() if len(values) == 1 else ""

    return {
        **selection,
        "number": ", ".join(str(member.get("number") or member["id"]) for member in selected),
        "precinct": common("precinct"),
        "commune": common("commune"),
        "county": common("county"),
        "voivodeship": common("voivodeship"),
        "parcel_ids": ids,
        "member_geometries": projected_members,
        "geom": combined,
    }


def number_of(parcel_id: str) -> str:
    return parcel_id.rsplit(".", 1)[-1] if "." in parcel_id else parcel_id


# ------------------------------------------------------------------------------- soil
def soil_info(geom, lon: float, lat: float) -> dict:
    """Soil-map complex at the centroid and 4 more points inside the parcel (majority wins),
    plus one SoilGrids query (rate-limited service: a single try with a short timeout)."""
    pts = [geom.representative_point()]
    minx, miny, maxx, maxy = geom.bounds
    for fx, fy in ((0.3, 0.3), (0.7, 0.3), (0.3, 0.7), (0.7, 0.7)):
        p = Point(minx + fx * (maxx - minx), miny + fy * (maxy - miny))
        if geom.contains(p):
            pts.append(p)
    def probe(point):
        return _safe(sources.soil_at, point.x, point.y, retries=1, timeout=(2.0, 5.0))

    found = []
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=5) as ex:
        for res in ex.map(probe, pts):
            if res and res.get("kompleks"):
                found.append(res)
    out = {"probes": len(pts), "hits": len(found), "soil_map_s": round(time.perf_counter() - started, 2), "complex": None, "complex_name": None,
           "soil_type": None, "parent_rock": None, "soilgrids": None}
    if found:
        k = Counter(s["kompleks"] for s in found).most_common(1)[0][0]
        best = next(s for s in found if s["kompleks"] == k)
        out.update({"complex": k, "complex_name": model.KOMPLEKS_NAME.get(k), "soil_type": best.get("typ"),
                    "parent_rock": best.get("podloze"),
                    "complex_share": round(sum(s["kompleks"] == k for s in found) / len(found), 2)})
    k = out["complex"]
    # 1) mapped texture profile (same soil function as dzialki/drought.py); 2) SoilGrids;
    # 3) hand-set complex lookup (labelled fallback); 4) default
    layers = None
    if found:
        prof = Counter(tuple(L) for s in found if s["kompleks"] == k
                       for L in [drought.profile_from_soil_map(s.get("textures"), s.get("markers"))] if L)
        if prof:
            layers = [list(x) for x in prof.most_common(1)[0][0]]
    out["soil_layers"] = layers
    if layers:
        out["awc_mm"], out["awc_source"] = drought.taw_mm(layers, 100), "soil_map_texture"
        out["awc_range_mm"] = [round(drought.taw_mm(layers, 100, fc_h=160), 1),
                               round(drought.taw_mm(layers, 100) * waterhistory.TAW_HIGH_SCALE, 1)]
        out["awc_mm"] = round(out["awc_mm"], 1)
    else:
        started = time.perf_counter()
        sg = _safe(soilgrids.prepared_awc, lon, lat)       # prepared local tiles: fast
        if sg is None and k not in waterhistory.AWC_BY_COMPLEX:
            # the online service only when there is not even a complex: it can take seconds
            sg = _safe(sources.soilgrids_awc, lon, lat, retries=1, timeout=(2.0, 6.0))
        out["soilgrids"] = {
            key: round(value, 1) if isinstance(value, float) else value for key, value in sg.items()
        } if sg else None
        out["soilgrids_s"] = round(time.perf_counter() - started, 2)
        if sg and sg.get("awc_mm"):
            out["awc_mm"], out["awc_source"] = float(sg["awc_mm"]), "soilgrids"
        elif k in waterhistory.AWC_BY_COMPLEX:
            out["awc_mm"], out["awc_source"] = float(waterhistory.AWC_BY_COMPLEX[k]), "soil_map_complex"
        else:
            out["awc_mm"], out["awc_source"] = waterhistory.AWC_DEFAULT, "default"
        lo, hi = waterhistory.TAW_BAND.get(out["awc_source"], waterhistory.TAW_BAND["default"])
        out["awc_range_mm"] = [round(out["awc_mm"] * lo, 1), round(out["awc_mm"] * hi, 1)]
    out["awc_class"] = waterhistory.awc_class(out["awc_mm"])
    return out


def _safe(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception as e:
        log(f"  ! {getattr(fn, '__name__', fn)}: {e}")
        return None


# ------------------------------------------------------------------------------- layers
def fc(items):
    return webmap._fc(items)


def props(d: dict) -> dict:
    """GeoJSON properties: scalars only."""
    return {k: (v if isinstance(v, (str, int, float, bool)) or v is None else str(v)) for k, v in d.items()}


def pond_relations(g: dict, ponds: list[dict]) -> None:
    """For each pond: does water from the pond site run on into the parcel (pond is upslope =
    it protects the parcel), and which share of the parcel drains through the pond site
    (pond is downslope = it catches the parcel's own runoff)."""
    if not ponds:
        return
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra

    rec = g["rec"].ravel()
    nx = g["rec"].shape[1]
    pm = g["pmask"].ravel()
    parcel_cells = np.count_nonzero(pm)
    donors = np.flatnonzero(rec >= 0)
    # Reverse the D8 edges so one bounded search finds all cells draining to each pond.
    upstream = csr_matrix((np.ones(donors.size), (rec[donors], donors)), shape=(rec.size, rec.size))
    for p in ponds:
        c = int((p["x"] - g["x0"]) / g["cell"])
        rr = int((g["ytop"] - p["y"]) / g["cell"])
        i = rr * nx + c
        j, into = i, False
        for _ in range(4000):
            j = rec[j]
            if j < 0:
                break
            if pm[j]:
                into = True
                break
        steps = dijkstra(upstream, indices=i, limit=4000)
        hits = np.count_nonzero(pm & (steps > 0) & np.isfinite(steps))
        p["drains_into_parcel"] = bool(into) and not bool(pm[i])
        p["parcel_share_draining_here_pct"] = round(100 * (hits / parcel_cells), 1) if parcel_cells else 0.0


def depression_parts(geom, min_m2: float = 30.0, max_n: int = 250):
    """Closed depressions for the map: drop specks < 30 m², keep the 250 largest."""
    if geom is None or geom.is_empty:
        return []
    parts = [g for g in getattr(geom, "geoms", [geom]) if g.geom_type == "Polygon" and g.area >= min_m2]
    parts = sorted(parts, key=lambda g: -g.area)[:max_n]
    return [(g.simplify(1.0), {"area_m2": round(g.area)}) for g in parts]


BACKWATER_SAMPLE_M = 25.0
BACKWATER_MAX_LOOKUPS = 8


def weir_backwater(w: dict, geom, own_ids: set[str], ex) -> dict | None:
    """Who the water held by a weir reaches: metres of the backwater (the ditch reach upstream of the
    weir that fills to the weir crest) on the farmer's land and on each neighbouring parcel. This is
    what decides the procedure: no permit when the backwater stays on own land or its owners agree in
    writing (Prawo wodne art. 395 pkt 11)."""
    xy = w.get("backwater_xy") or []
    if len(xy) < 2:
        return None
    line = LineString(xy)
    own_m = line.intersection(geom).length
    outside = line.difference(geom)
    parts = [g for g in getattr(outside, "geoms", [outside]) if g.length > 1.0]
    points = []
    for part in parts:
        n = max(1, int(part.length // BACKWATER_SAMPLE_M))
        points += [part.interpolate((k + 0.5) * part.length / n) for k in range(n)]
    if len(points) > BACKWATER_MAX_LOOKUPS:
        step = len(points) / BACKWATER_MAX_LOOKUPS
        points = [points[int(k * step)] for k in range(BACKWATER_MAX_LOOKUPS)]
    hits = list(ex.map(lambda p: parcel_terrain_neighbour(p.x, p.y), points)) if points else []
    found: dict[str, object] = {}
    for hit in hits:
        if hit and hit[0] not in own_ids:
            found.setdefault(hit[0], hit[1])
    neighbours = []
    attributed = 0.0
    for pid, pg in found.items():
        length = outside.intersection(pg).length
        if length >= 1.0:
            attributed += length
            neighbours.append({"id": pid, "number": number_of(pid), "length_m": round(length)})
    neighbours.sort(key=lambda n: -n["length_m"])
    return {"length_m": round(line.length), "own_m": round(own_m), "neighbours": neighbours,
            "unattributed_m": round(max(0.0, outside.length - attributed)),
            "line": [wgs_pt(x, y) for x, y in xy]}


def parcel_terrain_neighbour(x: float, y: float):
    import parcel_terrain
    return parcel_terrain.neighbouring_parcel_at(x, y)


def build_layers(r: dict, zones: dict, neighbours: dict, inflow: list[dict]) -> dict:
    view = r["view"]
    clip = lambda g: g.intersection(view) if g is not None else None   # noqa: E731
    st = r["stats"]
    feats = r["feats"]
    attributed_ponds = {p["id"] for p in st["pond_candidates"] if p["on_parcel"]}

    def kind(*kinds, simplify=0.5):
        out = []
        for f in feats:
            if f["kind"] not in kinds:
                continue
            g = clip(f["geom"])
            if g is None or g.is_empty:
                continue
            a = f["attrs"]
            out.append((g.simplify(simplify), props({
                "kind": f["kind"], "label": f["label"], "name": f["name"],
                "manager": a.get("zarządca"), "road_number": a.get("nr drogi"),
                "road_class": a.get("klasa drogi"), "subtype": a.get("rodzaj")})))
        return fc(out)

    layers = {
        "parcel": fc([(r["geom"], {"id": st["parcel_id"]})]),
        "search_radius": fc([(r["search"].boundary, {"radius_m": st["search_radius_m"]})]),
        "neighbours": fc([(g, {"id": pid, "number": number_of(pid), "role": role})
                          for pid, (g, role) in neighbours.items()]),
        "flow": fc([(ls, {"cls": k, "ha": round(a / 1e4, 2)}) for ls, k, a in r["flow"]]),
        "depressions": fc(depression_parts(clip(r["depressions"]))),
        "pond_basins": fc([(g.simplify(0.5), {"id": pid, "dam_h_m": 1.5})
                          for pid, g in r["basins"] if g is not None and pid in attributed_ponds]),
        "exclusion": fc([(clip(r["exclusion"]).simplify(1.0) if r["exclusion"] is not None else None, {})]),
        "watercourses": kind("ditch", "stream", "canal"),
        "roads": kind("road", simplify=1.0),
        "railways": kind("rail", simplify=1.0),
        "forest": kind("forest", simplify=1.5),
        "water": kind("water", simplify=1.0),
        "buildings": kind("building", simplify=0.5),
        "windbreak": fc([(r["windbreak"], {"tree_height_m": 10.0})]),
        "shelter": fc([(r["shelter"], {"reach_m": 150.0})]),
        "risk_erosion": fc([(zones["erosion"]["geom"], {"share_pct": zones["erosion"]["share_pct"]})]),
        "risk_waterlogging": fc([(zones["waterlogging"]["geom"], {"share_pct": zones["waterlogging"]["share_pct"]})]),
        "risk_drying": fc([(zones["drying"]["geom"], {"share_pct": zones["drying"]["share_pct"]})]),
        "ponds": fc([(Point(p["x"], p["y"]), props({
            "id": p["id"], "contributing_area_ha": p["contributing_area_ha"],
            "volume_1_5m_m3": p["basin"][1]["volume_m3"], "runoff_35mm_m3": p["storm_runoff_m3"]["35mm"],
            "in_parcel": p["in_parcel"], "on_parcel": p["on_parcel"]})) for p in st["pond_candidates"]]),
        "weirs": fc([(Point(w["x"], w["y"]), props({
            "id": w["id"], "storage_m3": w["storage_m3"], "watercourse": w["watercourse"],
            "name": w["name"], "in_parcel": w["in_parcel"]})) for w in st["weir_candidates"]]),
        "inflow_points": fc([(Point(p["x"], p["y"]), props({
            "contributing_area_ha": p["contributing_area_ha"], "from_parcel": p.get("from_parcel")}))
            for p in inflow]),
    }
    return layers


def bdot_objects(r: dict, radius: float) -> list[dict]:
    """BDOT10k objects within the radius, grouped (one row per road / stream / forest piece),
    with the distance to the parcel and how many modelled flow lines (>= 1 ha) cross them."""
    geom = r["geom"]
    big_flow = [ls for ls, k, a in r["flow"] if a >= 1e4]
    groups: dict[tuple, dict] = {}
    for f in r["feats"]:
        d = f["geom"].distance(geom)
        if d > radius or f["kind"] in ("builtup",):
            continue
        a = f["attrs"]
        key = (f["kind"], f["name"], a.get("zarządca"), a.get("nr drogi"))
        gr = groups.setdefault(key, {"kind": f["kind"], "label": f["label"], "name": f["name"],
                                     "manager": a.get("zarządca"), "road_number": a.get("nr drogi"),
                                     "road_class": a.get("klasa drogi"), "subtype": a.get("rodzaj"),
                                     "count": 0, "distance_m": d, "length_m": 0.0, "area_m2": 0.0,
                                     "flow_crossings": 0, "touches_parcel": False, "_geoms": []})
        gr["count"] += 1
        gr["distance_m"] = min(gr["distance_m"], d)
        gr["touches_parcel"] |= d <= 2.0
        gr["length_m"] += f["geom"].length if f["geom"].geom_type.endswith("LineString") else 0.0
        gr["area_m2"] += f["geom"].area
        gr["_geoms"].append(f["geom"])
    out = []
    for gr in groups.values():
        if gr["kind"] in ("road", "rail", "ditch", "stream", "canal"):
            gr["flow_crossings"] = sum(1 for ls in big_flow for g in gr["_geoms"] if ls.intersects(g))
        gr.pop("_geoms")
        gr["distance_m"] = round(gr["distance_m"], 1)
        gr["length_m"] = round(gr["length_m"])
        gr["area_m2"] = round(gr["area_m2"])
        out.append(gr)
    return sorted(out, key=lambda g: g["distance_m"])


def sources_used(info, r, soil, water, bdot_version, today, *, overview=False) -> list[dict]:
    selected_members = info.get("members") or [info]
    cadastral_urls = list(dict.fromkeys(member.get("source_url") or sources.ULDK for member in selected_members))
    out = []
    ids_used: Counter = Counter()
    for cadastral_url in cadastral_urls:
        cadastral_name = ("Usługa Lokalizacji Działek Katastralnych (ULDK)" if cadastral_url == sources.ULDK
                          else "Ewidencja gruntów i budynków (EGiB)")
        lpis = cadastral_url == sources.uldk_transport.LPIS_WFS_URL
        base_id = "lpis" if lpis else "uldk"
        ids_used[base_id] += 1
        source_id = base_id if ids_used[base_id] == 1 else f"{base_id}_{ids_used[base_id]}"
        explicit = any(member.get("source_url") == cadastral_url for member in selected_members)
        out.append({"id": source_id, "name": "Działki referencyjne LPIS" if lpis else cadastral_name,
                    "provider": "ARiMR" if lpis else "GUGiK", "url": cadastral_url,
                    "data_date": "" if explicit else str(today), "used_for": "parcel geometry"})
    if overview:
        if r["dem_meta"].get("overview_source") == "mapterhorn":
            out.append({"id": "nmt_mapterhorn_5m", "name": "Kafle wysokościowe Mapterhorn, przeliczone na siatkę 5 m",
                        "provider": "Mapterhorn", "url": nmt_tiles.ATTRIBUTION_URL, "data_date": "",
                        "used_for": "terrain_overview"})
        else:
            out.append({"id": "nmt_wcs_5m", "name": "Numeryczny Model Terenu (WCS), siatka eksportu 5 m",
                        "provider": "GUGiK", "url": nmt_overview.URL, "data_date": "",
                        "source": "PL-EVRF2007-NH", "resolution": "5 m", "used_for": "terrain_overview"})
    terrain_sources = r["dem_meta"].get("sheets_info", [])
    counts = Counter(s["sheet"] for s in terrain_sources)
    for index, s in enumerate(terrain_sources):
        suffix = f"_{index + 1}" if counts[s["sheet"]] > 1 else ""
        out.append({"id": f"nmt_{s['sheet']}{suffix}", "name": f"Numeryczny Model Terenu, arkusz {s['sheet']}",
                    "provider": "GUGiK", "url": s.get("url") or "https://www.geoportal.gov.pl/",
                    "data_date": str(s["year"]), "source": s.get("source"), "resolution": s.get("resolution"),
                    "registration": s.get("registration"), "used_for": "terrain",
                    "vertical_error_m": s.get("vertical_error_m"),
                    **({"archive_fallback": s["archive_fallback"]}
                       if "archive_fallback" in s else {})})
    if os.environ.get(bdot.PREPARED_ENV):
        bdot_name = "BDOT10k, klasy krajowe GeoParquet"
        bdot_url = bdot.bdot_packs.SOURCE_URL
    elif os.environ.get(bdot.PACKS_ENV):
        bdot_name = "BDOT10k, klasy krajowe GeoParquet w przygotowanych pakietach przestrzennych"
        bdot_url = bdot.bdot_packs.SOURCE_URL
    else:
        bdot_name = bdot_url = None
    if bdot_name:
        out.append({"id": "bdot10k", "name": bdot_name, "provider": "GUGiK", "url": bdot_url,
                    "data_date": bdot_version or "", "used_for": "roads, ditches, forest, buildings"})
    else:
        counties = sorted({pid[:4] for pid in info.get("parcel_ids", [info["id"]])})
        for index, county in enumerate(counties):
            out.append({"id": "bdot10k" if index == 0 else f"bdot10k_{county}",
                        "name": f"BDOT10k, powiat {county}", "provider": "GUGiK",
                        "url": bdot.URL.format(woj=county[:2], pow=county),
                        "data_date": bdot_version or "", "used_for": "roads, ditches, forest, buildings"})
    if water.get("stations"):
        yrs = sorted({y for s in water["stations"] for y in s["years"]})
        out.append({"id": "imgw_daily", "name": "IMGW-PIB, dane synoptyczne dobowe", "provider": "IMGW-PIB",
                    "url": imgw.DAILY, "data_date": f"{yrs[0]}-01-01 – {water.get('data_until')}",
                    "stations": [s["name"] for s in water["stations"]], "used_for": "water history"})
    if r.get("wind_stations"):
        out.append({"id": "imgw_hourly", "name": "IMGW-PIB, dane synoptyczne terminowe (wiatr)",
                    "provider": "IMGW-PIB", "url": imgw.HOURLY,
                    "data_date": f"{', '.join(map(str, r['wind_years']))}, IV–VII",
                    "stations": r["wind_stations"], "used_for": "wind"})
    if soil.get("hits"):
        out.append({"id": "soil_map", "name": "Mapa glebowo-rolnicza 1:5000", "provider": "GUGiK / IUNG",
                    "url": sources.SOIL_WMS, "data_date": "archiwalna (bez daty w usłudze)",
                    "used_for": "soil complex"})
    if grid := soil.get("soilgrids"):
        prepared = grid.get("prepared", False)
        out.append({"id": "soilgrids", "name": "SoilGrids 2.0", "provider": "ISRIC",
                    "url": soilgrids.SOURCE_RECORDS[0] if prepared else "https://soilgrids.org/",
                    "data_date": "2021-11-05" if prepared else "2020", "used_for": "soil water capacity",
                    **({"resolution": "250 m", "source": "CC BY 4.0", "used_for": "regional soil water capacity"}
                       if prepared else {})})
    return out


def natura_source(natura: dict) -> list[dict]:
    if not natura.get("checked"):
        return []
    return [{"id": "natura2000", "name": "Obszary Natura 2000 (OSO i SOO)", "provider": "GDOŚ",
             "url": natura2000.URL, "data_date": "", "used_for": "obszary Natura 2000"}]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("parcel_id")
    ap.add_argument("--date", default=str(date.today()))
    ap.add_argument("--crop", default="winter_wheat", choices=sorted(waterhistory.CROPS))
    ap.add_argument("--radius", type=float, default=150.0)
    ap.add_argument("--buffer", type=float, default=300.0)
    ap.add_argument("--progress-file", type=Path, help=argparse.SUPPRESS)
    ap.add_argument("--selected-parcel", type=Path, help=argparse.SUPPRESS)
    ap.add_argument("--terrain-mode", default="native", choices=("native", "overview"))
    a = ap.parse_args()
    try:
        analysis = date.fromisoformat(a.date)
    except ValueError:
        print(json.dumps({"error": "bad_date"}))
        return 2
    startup_s = time.perf_counter() - process_started
    out_stream = sys.stdout
    with contextlib.redirect_stdout(sys.stderr):       # libraries that print must not spoil stdout
        code, result = run(a.parcel_id, analysis, a.crop, a.radius, a.buffer,
                           a.progress_file, a.selected_parcel, a.terrain_mode)
    if code == 0:
        result["timing_s"]["startup"] = round(startup_s, 3)
    out_stream.write(json.dumps(result, ensure_ascii=False, default=_json_default, separators=(",", ":")))
    out_stream.write("\n")
    return code


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return str(o)


def run(
    parcel_id: str, analysis: date, crop: str, radius: float, buffer: float,
    progress_file: Path | None = None, selected_parcel: Path | None = None, terrain_mode: str = "native",
) -> tuple[int, dict]:
    t0 = time.perf_counter()
    import parcel_terrain

    timing: dict[str, float] = {"terrain_import": round(time.perf_counter() - t0, 3)}
    overview = terrain_mode == "overview"
    try:
        info = selected_parcel_info(parcel_id, selected_parcel, buffer) if selected_parcel else parcel_info(parcel_id)
    except CombinedAreaError as e:
        return 6, {"error": "invalid_selection", "message": str(e)}
    except sources.uldk_transport.UldkError as e:
        return 5, {"error": "source_failed", "source": "uldk", "http_status": e.status}
    except Exception as e:
        return 5, {"error": "source_failed", "source": "uldk", "message": str(e)}
    if info is None:
        return 3, {"error": "not_found", "parcel_id": parcel_id}
    geom = info["geom"]
    lon, lat = webmap.TO_WGS.transform(geom.centroid.x, geom.centroid.y)
    timing["uldk"] = round(time.perf_counter() - t0, 2)

    ex = ThreadPoolExecutor(max_workers=6)
    job_timing: dict[str, float] = {}

    def timed(name, func, *args):
        started = time.perf_counter()
        try:
            return _safe(func, *args)
        finally:
            job_timing[name] = round(time.perf_counter() - started, 2)

    def wind_job():
        with imgw.archive_budget(14.0):
            return imgw.wind_rose(lat, lon, imgw.recent_full_years(3, today=analysis))

    f_wind = ex.submit(timed, "wind", wind_job)
    f_soil = ex.submit(timed, "soil", soil_info, geom, lon, lat)
    counties = sorted({pid[:4] for pid in info.get("parcel_ids", [info["id"]])})
    for county in counties:
        ex.submit(timed, "bdot_prepare" if len(counties) == 1 else f"bdot_prepare_{county}", bdot.prepare, county)
    f_natura = ex.submit(timed, "natura2000", natura2000.check, geom)

    def water_job():
        t = time.perf_counter()
        try:
            with imgw.archive_budget(14.0):
                # the soil query runs while IMGW loads; history() reads AWC, layers and source from it
                res = waterhistory.history(lat, lon, crop, analysis, lambda: f_soil.result())
        except Exception as e:
            log(traceback.format_exc())
            res = {
                "status": "unavailable", "reason": "weather analysis failed", "crop": crop,
                "seasons": [], "omitted_season_years": waterhistory.season_years(crop, analysis),
            }
        res["compute_s"] = round(time.perf_counter() - t, 2)
        return res

    f_water = ex.submit(water_job)

    t = time.perf_counter()
    try:
        terrain_options = {"wind": lambda: (None, None, [], []), "geom": geom, "terrain_mode": terrain_mode}
        if info.get("parcel_ids"):
            terrain_options.update({"county_prefixes": counties, "own_geometries": info["member_geometries"]})
        r = parcel_terrain.analyze(info["id"], radius, buffer, **terrain_options)
    except LookupError:
        ex.shutdown(wait=False, cancel_futures=True)
        return 3, {"error": "not_found", "parcel_id": parcel_id}
    except parcel_terrain.PredominantlyNonAgricultural as e:
        ex.shutdown(wait=False, cancel_futures=True)
        return 2, {"error": "invalid_selection", "message": str(e)}
    except terrain.NmtCoverageUnavailable as e:
        ex.shutdown(wait=False, cancel_futures=True)
        return 4, {"error": "terrain_coverage_unavailable", "message": str(e)}
    except Exception as e:
        log(traceback.format_exc())
        ex.shutdown(wait=False, cancel_futures=True)
        return 4, {"error": "terrain_failed", "message": str(e)}
    timing["terrain"] = round(time.perf_counter() - t, 2)
    st, g = r["stats"], r["grid"]

    t = time.perf_counter()
    to_poly = lambda m: parcel_terrain.mask_to_poly(m, g["x0"], g["ytop"], g["cell"])  # noqa: E731
    zones = ({key: {"geom": None, "share_pct": 0.0} for key in ("erosion", "waterlogging", "drying")}
             if overview else risk.zones(g, to_poly))
    timing["risk"] = round(time.perf_counter() - t, 2)

    # inflow split: through mapped ditches/streams vs. surface runoff from the fields above
    from scipy.ndimage import binary_dilation
    wc_near = binary_dilation(g["wc"], iterations=2).ravel()
    recf, pmf, af = g["rec"].ravel(), g["pmask"].ravel(), g["area_m2"].ravel()
    ent = (~pmf) & (recf >= 0) & pmf[np.clip(recf, 0, None)]
    inflow_wc_ha = float(af[ent & wc_near].sum() / 1e4)
    inflow_surface_ha = float(af[ent & ~wc_near].sum() / 1e4)
    nx = g["rec"].shape[1]
    for p in st.get("inflow_points", []):
        i = int((g["ytop"] - p["y"]) / g["cell"]) * nx + int((p["x"] - g["x0"]) / g["cell"])
        p["on_watercourse"] = bool(wc_near[i])

    # neighbours: parcels holding pond candidates + parcels water flows in from
    t = time.perf_counter()
    neighbours = {pid: (pg, "pond") for pid, pg in r["neighbours"].items()}
    inflow = [] if overview else [dict(p) for p in st.get("inflow_points", [])]
    hits = list(ex.map(lambda p: parcel_terrain.neighbouring_parcel_at(p["x"], p["y"]), inflow))
    for p, hit in zip(inflow, hits):
        if hit and hit[0] not in info.get("parcel_ids", [info["id"]]):
            p["from_parcel"] = hit[0]
            neighbours.setdefault(hit[0], (hit[1], "inflow"))
    timing["neighbours"] = round(time.perf_counter() - t, 2)

    t = time.perf_counter()
    layers = build_layers(r, zones, neighbours, inflow)
    if overview:
        for layer in ("flow", "depressions", "risk_erosion", "risk_waterlogging", "risk_drying",
                      "inflow_points", "ponds", "pond_basins", "weirs", "windbreak", "shelter"):
            layers.pop(layer, None)
    objects = bdot_objects(r, radius)
    versions = [f.get("version") for f in r["feats"] if f.get("version")]
    timing["layers"] = round(time.perf_counter() - t, 2)

    t = time.perf_counter()
    _safe(pond_relations, g, st["pond_candidates"])
    timing["pond_relations"] = round(time.perf_counter() - t, 3)
    ponds = []
    for p in st["pond_candidates"]:
        ponds.append({
            **p,
            "lonlat": wgs_pt(p["x"], p["y"]),
            "on_parcel_number": number_of(p["on_parcel"]) if p["on_parcel"] else None,
        })
    t = time.perf_counter()
    weirs = [{**w, "lonlat": wgs_pt(w["x"], w["y"])} for w in st["weir_candidates"]]
    own_ids = set(info.get("parcel_ids", [info["id"]]))
    for w in weirs:
        w["backwater"] = _safe(weir_backwater, w, geom, own_ids, ex)
    timing["weir_backwater"] = round(time.perf_counter() - t, 2)
    if weirs and not overview:
        lines = [(LineString(w["backwater_xy"]), {"id": w["id"]}) for w in weirs if len(w.get("backwater_xy", [])) > 1]
        if lines:
            layers["weir_backwater"] = fc(lines)
    for p in inflow:
        p["lonlat"] = wgs_pt(p["x"], p["y"])
    today = date.today()
    result = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "analysis_date": str(analysis), "crop": crop,
        "parcel": {"id": info["id"], "number": info["number"], "precinct": info["precinct"],
                   "commune": info["commune"], "county": info["county"], "voivodeship": info["voivodeship"],
                   **({"parcel_ids": info["parcel_ids"]} if info.get("parcel_ids") else {}),
                   "area_ha": round(geom.area / 1e4, 4), "geometry": wgs_geom(geom),
                   "centroid": [round(lon, 6), round(lat, 6)]},
        "terrain": {k: st[k] for k in ("elev_min_max_m", "mean_slope_deg", "inflow_from_upslope_ha",
                                       "total_area_leaving_parcel_ha", "closed_depressions_in_parcel",
                                       "storm_runoff_mm_CN78", "search_radius_m")},
        "inflow_split_ha": {} if overview else {"watercourse": round(inflow_wc_ha, 2), "surface": round(inflow_surface_ha, 2)},
        "scs_cn": parcel_terrain.CN, "storms_mm": parcel_terrain.STORMS, "dam_heights_m": parcel_terrain.DAM_H,
        "inflow_points": inflow,
        "ponds": ponds, "weirs": weirs,
        "weir_height_m": parcel_terrain.WEIR_H,
        "excluded_share_of_search_zone": st["bdot10k"]["excluded_share_of_search_zone"],
        "windbreak": None,
        "wind": {},
        "risk": {} if overview else {k: {kk: vv for kk, vv in v.items() if kk != "geom"} if isinstance(v, dict) and "geom" in v else v
                 for k, v in zones.items()},
        "neighbours": [{"id": pid, "number": number_of(pid), "role": role, "geometry": wgs_geom(pg)}
                       for pid, (pg, role) in neighbours.items()],
        "neighbour_cadastre_incomplete": any(hit is None for hit in hits) or any(
            not p["in_parcel"] and not p["on_parcel"] for p in ponds
        ),
        "bdot_objects": objects,
        "soil": {},
        "water": {"status": "unavailable", "reason": "processing", "seasons": []},
        "layers": layers,
        "sources": sources_used(info, r, {}, {}, max(versions) if versions else None, today, overview=overview),
        **({"terrain_mode": "overview"} if overview else {}),
        "timing_s": {**timing, "terrain_detail": st["timing_s"]},
    }
    if progress_file is not None:
        temporary = progress_file.with_suffix(".tmp")
        try:
            temporary.write_text(
                json.dumps(result, ensure_ascii=False, default=_json_default, allow_nan=False),
                encoding="utf-8",
            )
            temporary.replace(progress_file)
        except (OSError, ValueError) as exc:
            log(f"partial terrain snapshot unavailable: {exc}")

    t = time.perf_counter()
    water, soil = f_water.result(), f_soil.result() or {}
    rose, mean_u, stations, observed_years = f_wind.result() or (None, None, [], [])
    natura = f_natura.result() or natura2000.unchecked("natura2000 check failed")
    timing["wait_water_soil_wind"] = round(time.perf_counter() - t, 2)
    ex.shutdown(wait=False)
    if rose is not None:
        prev_deg = int(rose.power.idxmax()) * 22.5
        r.update(wind_stations=stations, wind_years=observed_years)
        result["wind"] = {
            "prevailing_from_deg": prev_deg, "mean_speed_ms": round(mean_u, 2),
            "stations": stations, "years": observed_years, "months": [4, 5, 6, 7],
            "rose": [{"from_deg": i * 22.5, "freq": round(float(row.freq), 4),
                      "mean_speed_ms": round(float(row["mean"]), 2),
                      "power": round(float(row.power), 4)} for i, row in rose.iterrows()],
        }
        if not overview and not (info.get("parcel_ids") and geom.geom_type == "MultiPolygon"):
            wb, shelter, _, _ = parcel_terrain.windbreak(geom, prev_deg)
            wb_geom, shelter_geom = LineString(wb), Polygon(shelter)
            result["windbreak"] = {
                "line": [wgs_pt(*c) for c in wb_geom.coords], "length_m": round(wb_geom.length),
                "tree_height_m": parcel_terrain.TREE_H, "shelter_reach_m": 15 * parcel_terrain.TREE_H,
                "shelter_share_of_parcel_pct": round(100 * shelter_geom.intersection(geom).area / geom.area, 1),
            }
            layers["windbreak"] = fc([(wb_geom, {"tree_height_m": parcel_terrain.TREE_H})])
            layers["shelter"] = fc([(shelter_geom, {"reach_m": 15 * parcel_terrain.TREE_H})])
    timing.update(job_timing)
    timing["water_including_soil_wait"] = water["compute_s"]
    timing["soil_map"] = soil.get("soil_map_s")
    timing["soilgrids"] = soil.get("soilgrids_s")
    timing["imgw_daily"] = water.get("imgw_daily_s")
    from dzialki import swi_region

    started = time.perf_counter()
    result["regional_swi"] = _safe(swi_region.latest, lon, lat, analysis) or {
        "status": "unavailable", "requested_date": analysis.isoformat(), "reason": "cache_unavailable",
    }
    timing["regional_swi"] = round(time.perf_counter() - started, 3)
    from dzialki import report_economics

    started = time.perf_counter()
    result["economics"] = _safe(report_economics.evaluate, water, crop, info["id"], geom.area / 1e4) or {
        "status": "unavailable", "reason": "economics_failed",
    }
    water.pop("scenarios", None)
    timing["economics"] = round(time.perf_counter() - started, 3)
    timing["total"] = round(time.perf_counter() - t0, 2)
    result.update(
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        soil=soil, water=water,
        sources=sources_used(info, r, soil, water, max(versions) if versions else None, today, overview=overview)
        + natura_source(natura),
        natura2000=natura,
        timing_s={**timing, "terrain_detail": st["timing_s"]},
    )
    return 0, result


if __name__ == "__main__":
    sys.exit(main())
