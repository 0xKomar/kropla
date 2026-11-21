"""Drought risk and its CAUSES per parcel: a daily FAO-56 root-zone water balance with
surface runoff (SCS-CN) and capillary rise, plus an exact Shapley decomposition.

Follows the KOWR / HackNation sequence:
    assess the water situation -> identify causes -> retention measures -> agrotechnics -> irrigation

Deficit = sum over the crop's season of (ETc - ETa) [mm]: water the crop wanted but could not get.

Decomposition (per parcel, per year). The parcel's deficit is split into
    climate baseline  = deficit of a WELL-BUFFERED REFERENCE parcel under the same weather
                        (medium loam 'gl' soil, no runoff loss, no groundwater help, winter wheat)
  + soil storage      : actual soil vs the reference soil (texture/depth -> available water)
  + surface runoff    : rain lost as runoff (slope, soil group, crop cover) vs all rain retained
  + groundwater       : capillary rise from a shallow water table (usually NEGATIVE = helps)
  + crop              : the declared crop's water demand/timing/rooting vs winter wheat
Contributions are exact Shapley values over the 4 structural factors (16 runs), so they add
up to the actual deficit and do not depend on the order in which factors are switched.

All parameters are literature values (FAO-56 tables 11/12/17/22, FAO-33 Ky, USDA TR-55 CN,
Williams 1995 slope correction); soil water from the 1:5000 soil-map texture via Rosetta 3.
This is a SCREENING model: see LIMITATIONS.
"""
from __future__ import annotations

import itertools
import math

import numpy as np
import pandas as pd

LIMITATIONS = [
    "Single-bucket FAO-56 water balance (no Richards flow); capillary rise is an exponential "
    "approximation; runoff is SCS-CN on daily rain (no rainfall intensity, no run-on between parcels).",
    "The 2025 declared crop is applied to every year 2005-2025 (rotation history not used).",
    "Soil water from the 1960s-70s 1:5000 soil-map texture codes via assumed sand/silt/clay per code "
    "and Rosetta 3; texture purity of the map is 5-79% in field checks (Stępień et al. 2024).",
    "Water-table depth from the head model (median abs error 2.1 m on held-out wells); drains and "
    "ditches are not represented.",
    "Weather: inverse-distance mix of the 3 nearest IMGW synop stations; local convective rain is missed.",
    "Cause shares are model attributions, not observations: no open dataset measures them per parcel.",
    "Measure effects are screening hypotheses (literature rules of thumb), not calibrated predictions.",
]

# ------------------------------------------------------------------------------------------
# Soil: texture codes of the Polish soil-agricultural map (BN-78 / PTG) -> USDA-like texture
# ASSUMED representative (sand, silt, clay %, bulk density g/cm3, coarse fragments vol %)
# ------------------------------------------------------------------------------------------
TEXTURE = {
    "pl": (93, 5, 2, 1.62, 0), "ps": (87, 8, 5, 1.60, 0), "pgl": (78, 13, 9, 1.58, 0),
    "pgm": (70, 16, 14, 1.56, 0), "gp": (62, 18, 20, 1.55, 0), "gl": (55, 27, 18, 1.52, 0),
    "gs": (45, 30, 25, 1.50, 0), "gc": (35, 28, 37, 1.45, 0), "gpl": (40, 40, 20, 1.50, 0),
    "płg": (35, 53, 12, 1.45, 0), "pł": (15, 75, 10, 1.42, 0), "płi": (8, 72, 20, 1.40, 0),
    "i": (20, 30, 50, 1.38, 0), "ip": (10, 45, 45, 1.38, 0), "ż": (90, 6, 4, 1.65, 50),
    "ż_p": (88, 7, 5, 1.62, 25),
}
ORGANIC_AWC = 0.30            # peat / muck: volumetric available water (assumed, organic soils)
REFERENCE_SOIL = [("gl", 0, 250)]       # well-buffered reference: medium loam, deep
# agronomic soil category as used by IUNG-PIB SMSR (1 very light ... 4 heavy) and SCS hydrologic group
CATEGORY = {"pl": 1, "ps": 1, "ż": 1, "ż_p": 1, "pgl": 2, "pgm": 2, "gp": 3, "gl": 3, "gpl": 3,
            "płg": 3, "pł": 3, "płi": 3, "gs": 4, "gc": 4, "i": 4, "ip": 4, "org": 3}
CATEGORY_NAME = {1: "very light (pl/ps): very drought-susceptible",
                 2: "light (pgl/pgm): drought-susceptible", 3: "medium (gl/pyły): moderately susceptible",
                 4: "heavy (gs/gc/iły): weakly susceptible"}
HYDRO_GROUP = {1: "A", 2: "B", 3: "C", 4: "D"}
SLOT_TOP_CM = [0, 25, 50, 100, 150]   # depth slots of PODLOZE1..5


def norm_texture(code: str | None) -> str | None:
    """Map a raw soil-map texture code to a TEXTURE key ('org' for organic, None if unknown)."""
    if not code:
        return None
    c = code.strip().lower()
    c = c.split("(")[0].split("/")[0].strip()
    if c in TEXTURE:
        return c
    # loess (less) codes of the southern soil maps: l / lz = loess (silt), li = clayey loess
    if c in ("l", "lz", "lp", "lg"):
        return "pł"
    if c in ("li", "lil"):
        return "płi"
    # trailing 'p' = silty variant ('pylasty'): pgmp, glp, gsp, gcp -> base texture
    if len(c) > 2 and c.endswith("p") and c[:-1] in TEXTURE:
        return c[:-1]
    if c.startswith(("t", "m", "ns", "nm")):          # torf, mursz, namuły
        return "org"
    if c.startswith("ż") or c.startswith("z"):
        return "ż_p"
    if c.startswith("pł") or c.startswith("pl") and len(c) > 2 and c[2] in "gi":
        return {"płg": "płg", "płi": "płi"}.get(c[:3], "pł")
    for k in ("pgm", "pgl", "ps", "pl", "gp", "gl", "gs", "gc", "ip"):
        if c.startswith(k):
            return k
    if c.startswith("p"):
        return "ps"
    if c.startswith("g"):
        return "gl"
    if c.startswith("i"):
        return "i"
    return None


MAPPED_DEPTH_CM = 150   # the soil-agricultural map describes the profile to 150 cm


def profile_from_soil_map(textures, markers=None) -> list[tuple[str, int, int]] | None:
    """Layered profile [(texture, top_cm, bot_cm)] from the PODLOZE1..5 depth slots.

    Map convention: a symbol without an underlay (e.g. 'ps') means the same texture through the
    mapped profile (0-150 cm); an underlay in slot k starts at that slot's depth (the MIAZSZOSC
    markers '.'/':' repeat the slot information). Below 150 cm nothing is mapped: the last texture
    is carried on only as the medium below the roots for capillary rise, never for root-zone water
    (all crop rooting depths are <= 150 cm)."""
    layers = []
    for i, raw in enumerate(textures or []):
        t = norm_texture(raw)
        if t is None:
            continue
        top = SLOT_TOP_CM[i]
        if layers:
            layers[-1] = (layers[-1][0], layers[-1][1], top)
        layers.append((t, top, 250))
    if not layers:
        return None
    layers[0] = (layers[0][0], 0, layers[0][2])
    return layers


_AWC_CACHE: dict[tuple[str, int], float] = {}
FC_H_CM = 100        # field capacity at pF 2.0 (-100 cm), Polish convention; pF 2.2 (-160 cm) = dry bound


def awc_vol(texture: str, fc_h: int = FC_H_CM) -> float:
    """Volumetric plant-available water [m3/m3] of a texture code: theta(fc_h) - theta(pF 4.2),
    van Genuchten parameters from Rosetta 3 for the code's assumed texture and bulk density."""
    if texture == "org":
        return ORGANIC_AWC * (1.0 if fc_h <= 100 else 0.85)
    key = (texture, fc_h)
    if key not in _AWC_CACHE:
        from . import soilhydro
        sa, si, cl, bd, cf = TEXTURE[texture]
        t = soilhydro.van_genuchten(pd.DataFrame([{"sand": sa, "silt": si, "clay": cl, "bdod": bd,
                                                   "cfvo": cf, "top_cm": 0, "bot_cm": 1}]))
        fine = 1 - cf / 100
        v = float((soilhydro.theta(fc_h, t) * fine - t.theta_wp).iloc[0])
        if fc_h <= FC_H_CM and sa >= 85:
            # Rosetta gives very loose sands almost no storage at pF 2.0 (0.03); FAO-56 Table 19
            # lists 0.05-0.11 for sand. Central estimate: not below the FAO-56 minimum (the
            # pF 2.2 dry bound keeps the Rosetta value).
            v = max(v, 0.05 * fine)
        _AWC_CACHE[key] = v
    return _AWC_CACHE[key]


def hydro_group(layers) -> str:
    """SCS hydrologic group (A-D) from the topsoil texture category."""
    return HYDRO_GROUP[CATEGORY.get(layers[0][0], 3)]


def taw_mm(layers, root_cm: float, fc_h: int = FC_H_CM) -> float:
    """Total available water in the root zone [mm]."""
    return float(sum(awc_vol(t, fc_h) * max(0.0, min(b, root_cm) - a) * 10
                     for t, a, b in layers if a < root_cm))


def capillary_lambda_m(layers, root_cm: float) -> float:
    """e-folding distance of capillary rise below the root zone (texture just below roots).
    Coarse sands lift water little, silts most (cf. Rijtema 1965 / SWAP steady-state curves)."""
    below = [t for t, a, b in layers if b > root_cm] or [layers[-1][0]]
    t = below[0]
    if t == "org":
        return 0.6
    sa, si, cl = TEXTURE[t][:3]
    if sa >= 85:
        return 0.20
    if sa >= 65:
        return 0.35
    if si >= 50:
        return 0.75
    return 0.50


CR_MAX_MM_D = 4.0     # capillary rise when the water table touches the root zone (FAO-56 / Liu 2006 order)

# ------------------------------------------------------------------------------------------
# Crops: FAO-56 Kc nodes on Polish calendar dates, max rooting depth, p, Ky (FAO-33), CN cover
# nodes: (start, end of initial, end of development, end of mid, harvest) as (month, day)
# ------------------------------------------------------------------------------------------
CROPS = {
    "winter_cereal": dict(nodes=[(3, 1), (4, 10), (5, 15), (6, 25), (7, 20)], kc=(0.7, 1.15, 0.4),
                          root_cm=150, p=0.55, ky=1.05, cover="small_grain", name="winter cereal"),
    "winter_barley": dict(nodes=[(3, 1), (4, 5), (5, 10), (6, 15), (7, 5)], kc=(0.7, 1.15, 0.3),
                          root_cm=130, p=0.55, ky=1.0, cover="small_grain", name="winter barley"),
    "spring_cereal": dict(nodes=[(4, 1), (4, 25), (5, 25), (7, 5), (7, 31)], kc=(0.3, 1.15, 0.25),
                          root_cm=100, p=0.55, ky=1.0, cover="small_grain", name="spring cereal"),
    "maize": dict(nodes=[(5, 1), (5, 31), (7, 5), (8, 25), (9, 30)], kc=(0.3, 1.2, 0.5),
                  root_cm=120, p=0.55, ky=1.25, cover="row", name="maize"),
    "winter_rapeseed": dict(nodes=[(3, 1), (3, 25), (4, 25), (6, 20), (7, 15)], kc=(0.7, 1.1, 0.35),
                            root_cm=150, p=0.6, ky=1.0, cover="small_grain", name="winter rapeseed"),
    "sugar_beet": dict(nodes=[(4, 10), (5, 15), (6, 30), (9, 10), (10, 15)], kc=(0.35, 1.2, 0.7),
                       root_cm=120, p=0.55, ky=1.1, cover="row", name="sugar beet"),
    "potato": dict(nodes=[(4, 25), (5, 20), (6, 25), (8, 5), (9, 5)], kc=(0.5, 1.15, 0.75),
                   root_cm=60, p=0.35, ky=1.1, cover="row", name="potato"),
    "pulses": dict(nodes=[(4, 1), (4, 25), (5, 25), (7, 5), (7, 31)], kc=(0.4, 1.1, 0.35),
                   root_cm=80, p=0.45, ky=1.15, cover="small_grain", name="pulses"),
    "grass": dict(nodes=[(4, 1), (4, 15), (5, 1), (9, 30), (10, 15)], kc=(0.9, 0.95, 0.9),
                  root_cm=80, p=0.6, ky=1.0, cover="grass", name="grass / fodder legumes"),
    "vegetables": dict(nodes=[(5, 1), (5, 25), (6, 25), (8, 20), (9, 15)], kc=(0.5, 1.05, 0.9),
                       root_cm=50, p=0.4, ky=1.1, cover="row", name="vegetables"),
}
REFERENCE_CROP = "winter_cereal"
CROP_GROUP = {
    "winter_wheat": "winter_cereal", "wheat": "winter_cereal", "winter_triticale": "winter_cereal",
    "triticale": "winter_cereal", "rye": "winter_cereal", "winter_barley": "winter_barley",
    "spring_wheat": "spring_cereal", "spring_barley": "spring_cereal", "barley": "spring_cereal",
    "spring_triticale": "spring_cereal", "oats": "spring_cereal", "mixed_cereals": "spring_cereal",
    "other_cereals": "spring_cereal", "spring_rapeseed": "spring_cereal",
    "maize_grain": "maize", "maize_silage": "maize", "sunflower": "maize", "soybean": "pulses",
    "winter_rapeseed": "winter_rapeseed", "sugar_beet": "sugar_beet", "potato": "potato",
    "pulses": "pulses", "fodder_legumes": "grass", "temporary_grass": "grass", "grassland": "grass",
    "vegetables": "vegetables", "tobacco": "vegetables", "other_arable": "spring_cereal",
}
OFFSEASON_KC = 0.35          # stubble / bare soil / dormant crop outside the active season
# USDA TR-55 curve numbers (AMC II) by cover and hydrologic group A-D, good condition, straight row
CN2 = {"small_grain": (63, 75, 83, 87), "row": (67, 78, 85, 89), "grass": (39, 61, 74, 80)}


def kc_matrix(groups: list[str], dates: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """(Kc [n_groups, n_days], in-season mask [n_groups, n_days])."""
    kc = np.full((len(groups), len(dates)), OFFSEASON_KC)
    season = np.zeros((len(groups), len(dates)), bool)
    doy_t = dates.year.values * 1000 + dates.dayofyear.values
    for g, name in enumerate(groups):
        c = CROPS[name]
        ini, mid, end = c["kc"]
        for yr in np.unique(dates.year):
            xs = [pd.Timestamp(yr, m, d) for m, d in c["nodes"]]
            sel = (dates >= xs[0]) & (dates <= xs[-1])
            t = ((dates[sel] - xs[0]) / pd.Timedelta(days=1)).to_numpy(float)
            xp = [(x - xs[0]) / pd.Timedelta(days=1) for x in xs]
            kc[g, sel] = np.interp(t, xp, [ini, ini, mid, mid, end])
            season[g, sel] = True
    del doy_t
    return kc, season


def cn_slope(cn2: np.ndarray, slope: np.ndarray) -> np.ndarray:
    """Williams (1995) slope adjustment of CN II (slope in m/m; tables assume ~5 %)."""
    cn3 = cn2 * np.exp(0.00673 * (100 - cn2))
    return np.clip((cn3 - cn2) / 3 * (1 - 2 * np.exp(-13.86 * slope)) + cn2, 30, 98)


def _cn1_cn3(cn2):
    cn1 = cn2 - 20 * (100 - cn2) / (100 - cn2 + np.exp(2.533 - 0.0636 * (100 - cn2)))
    cn3 = cn2 * np.exp(0.00673 * (100 - cn2))
    return cn1, np.minimum(cn3, 99)


def simulate(P: np.ndarray, et0: np.ndarray, years: np.ndarray, kc: np.ndarray, season: np.ndarray,
             taw: np.ndarray, p: np.ndarray, cn2: np.ndarray | None, cr_pot: np.ndarray | None,
             year_list: list[int]) -> dict[str, np.ndarray]:
    """Vectorised daily bucket for M runs at once.

    P, et0, years: [n_days]; kc, season: [M, n_days]; taw, p, cn2, cr_pot: [M] (cn2/cr_pot may hold
    NaN = process switched off). Returns per-run, per-year season sums [M, n_years] of
    etc, eta, deficit, runoff, capillary rise, plus stress days.
    """
    M, T = kc.shape
    yi = np.searchsorted(year_list, years)
    out = {k: np.zeros((M, len(year_list))) for k in ("etc", "eta", "runoff", "cr", "stress_days", "rain")}
    dr = 0.5 * taw                                  # spin-up start: half depleted
    use_q = ~np.isnan(cn2) if cn2 is not None else np.zeros(M, bool)
    cn1, cn3 = _cn1_cn3(np.nan_to_num(cn2 if cn2 is not None else np.full(M, 70.0), nan=70.0))
    crp = np.nan_to_num(cr_pot if cr_pot is not None else np.zeros(M), nan=0.0)
    for t in range(T):
        etc = kc[:, t] * et0[t]
        pt = np.clip(p + 0.04 * (5 - etc), 0.1, 0.8)          # FAO-56 p adjustment
        raw = pt * taw
        ks = np.where(dr <= raw, 1.0, np.clip((taw - dr) / np.maximum((1 - pt) * taw, 1e-6), 0, 1))
        eta = ks * etc
        rain = P[t]
        if rain > 0 and use_q.any():
            wet = 1 - dr / np.maximum(taw, 1e-6)              # 1 = field capacity
            cn = cn1 + (cn3 - cn1) * wet
            s = 25400 / cn - 254
            q = np.where(rain > 0.2 * s, (rain - 0.2 * s) ** 2 / (rain + 0.8 * s), 0.0) * use_q
        else:
            q = np.zeros(M)
        cr = crp * dr / np.maximum(taw, 1e-6)                 # more upward flux when the root zone is drier
        dr = np.clip(dr - (rain - q) - cr + eta, 0, taw)
        s_on = season[:, t]
        j = yi[t]
        out["etc"][:, j] += etc * s_on
        out["eta"][:, j] += eta * s_on
        out["runoff"][:, j] += q * s_on
        out["cr"][:, j] += cr * s_on
        out["stress_days"][:, j] += (ks < 1) * s_on
        out["rain"][:, j] += rain * s_on
    out["deficit"] = out["etc"] - out["eta"]
    return out


FACTORS = ["soil", "runoff", "groundwater", "crop"]


def shapley_weights(n=len(FACTORS)):
    """For each factor i: list of (subset_mask_without_i, weight)."""
    w = {}
    for i in range(n):
        lst = []
        for mask in range(2 ** n):
            if mask >> i & 1:
                continue
            k = bin(mask).count("1")
            lst.append((mask, math.factorial(k) * math.factorial(n - k - 1) / math.factorial(n)))
        w[i] = lst
    return w


def build_runs(parcels: pd.DataFrame, dates: pd.DatetimeIndex, scenario: dict | None = None):
    """Expand each parcel into the 16 factor combinations (+ optional scenario modifiers).

    parcels needs: layers (list), crop_group, slope (m/m), wtd_m. Soil-dependent parameters
    (available water, hydrologic group, capillary lift) are all derived from the soil STATE of each
    run, so the reference parcel is identical for every parcel.
    scenario keys: fc_h, awc_scale, wtd_shift_m, cn_shift, taw_add_mm, no_runoff, et0_scale
    (applied to the ACTUAL states only, so the reference parcel stays fixed).
    Returns arrays for simulate() and the (parcel, mask) index."""
    sc = scenario or {}
    groups = list(CROPS)
    kc_all, season_all = kc_matrix(groups, dates)
    gi = {g: i for i, g in enumerate(groups)}
    rows = []
    for pi, r in enumerate(parcels.itertuples()):
        for mask in range(2 ** len(FACTORS)):
            act = {f: bool(mask >> i & 1) for i, f in enumerate(FACTORS)}
            crop = r.crop_group if act["crop"] else REFERENCE_CROP
            c = CROPS[crop]
            layers = r.layers if act["soil"] else REFERENCE_SOIL
            taw = (taw_mm(layers, c["root_cm"], sc.get("fc_h", FC_H_CM)) if act["soil"] else taw_mm(layers, c["root_cm"]))
            taw *= sc.get("awc_scale", 1.0) if act["soil"] else 1.0
            taw += sc.get("taw_add_mm", 0.0) if act["soil"] else 0.0
            if act["runoff"]:
                # hydrologic group follows the soil STATE (reference soil when the soil factor is off),
                # slope follows the runoff factor (landform)
                hg = "ABCD".index(hydro_group(layers))
                cn2 = cn_slope(np.array(float(CN2[c["cover"]][hg])), np.array(r.slope)) + sc.get("cn_shift", 0.0)
                cn2 = float(np.clip(cn2, 30, 98)) if not sc.get("no_runoff") else np.nan
            else:
                cn2 = np.nan
            if act["groundwater"] and np.isfinite(r.wtd_m):
                wtd = max(r.wtd_m + sc.get("wtd_shift_m", 0.0), 0.0)
                gap = max(wtd - c["root_cm"] / 100, 0.0)
                crp = CR_MAX_MM_D * math.exp(-gap / capillary_lambda_m(layers, c["root_cm"]))
            else:
                crp = 0.0
            rows.append((pi, mask, gi[crop], taw, c["p"], cn2, crp, c["ky"]))
    idx = pd.DataFrame(rows, columns=["parcel", "mask", "g", "taw", "p", "cn2", "crp", "ky"])
    kc = kc_all[idx.g.to_numpy()]
    season = season_all[idx.g.to_numpy()]
    return idx, kc, season


def run_decomposition(parcels: pd.DataFrame, weather: pd.DataFrame, year_list: list[int],
                      scenario: dict | None = None):
    """Per parcel x year: actual deficit, climate baseline and Shapley contributions [mm]."""
    dates = weather.index
    idx, kc, season = build_runs(parcels, dates, scenario)
    et0 = weather.et0.to_numpy(float) * (scenario or {}).get("et0_scale", 1.0)
    res = simulate(weather.precip.to_numpy(float), et0, dates.year.to_numpy(),
                   kc, season, idx.taw.to_numpy(), idx.p.to_numpy(), idx.cn2.to_numpy(),
                   idx.crp.to_numpy(), year_list)
    n, Y = len(parcels), len(year_list)
    full = 2 ** len(FACTORS) - 1
    D = res["deficit"].reshape(n, 2 ** len(FACTORS), Y)            # rows are ordered parcel-major
    out = {"deficit": D[:, full], "baseline": D[:, 0]}
    for i, f in enumerate(FACTORS):
        out[f] = sum(wt * (D[:, m | (1 << i)] - D[:, m]) for m, wt in shapley_weights()[i])
    for k in ("etc", "eta", "runoff", "cr", "stress_days", "rain"):     # season sums of the actual run
        out["sum_" + k] = res[k].reshape(n, 2 ** len(FACTORS), Y)[:, full]
    out["all_runs"] = D                                                   # [parcel, mask, year]
    ky = idx.ky.to_numpy().reshape(n, -1)[:, full][:, None]
    out["rel_yield_loss"] = np.clip(ky * out["deficit"] / np.maximum(out["sum_etc"], 1e-6), 0, 1)
    out["taw"] = idx.taw.to_numpy().reshape(n, -1)[:, full]
    return out


# ------------------------------------------------------------------------------------------
# IUNG-PIB SMSR-style climatic water balance: KBW = P - ET0 over moving 61-day windows
# ------------------------------------------------------------------------------------------
def kbw_61d(weather: pd.DataFrame, year: int, start=(4, 1), end=(9, 30)) -> pd.Series:
    """Climatic water balance (P - ET0, mm) over the 61 days ending each day, Apr-Sep.
    SMSR (Doroszewski et al. 2012) uses 61-day windows ending each dekad and compares KBW with
    soil-category and crop-specific drought thresholds; we use PM ET0 instead of their ETP formula."""
    w = (weather.precip - weather.et0).rolling(61).sum()
    return w.loc[pd.Timestamp(year, *start):pd.Timestamp(year, *end)]
