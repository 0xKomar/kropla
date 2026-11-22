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
    "Water-table depth from the head model (median abs error 2.1 m on held-out wells; the local error "
    "from the neighbouring wells is used for the uncertainty band). The wells tap the main aquifer: "
    "perched water above till (Brody: 1.7 m measured vs 10.7 m modelled) and the seasonal swing "
    "(~0.8 m at Brody) are not represented; drains and ditches are not represented.",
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


def topsoil_unknown(textures) -> bool:
    """True when the 0-25 cm slot has no usable texture but a deeper slot has one: the profile is then
    filled upward from the subsoil (code review 3.7) and its soil term is uncertain."""
    known = [norm_texture(t) is not None for t in (textures or [])]
    return bool(known) and not known[0] and any(known)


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


# SCS hydrologic group by USDA texture of the topsoil code (NRCS NEH-630 ch. 7): sands and loamy sands A;
# sandy loam, loam, silt loam, silt B; sandy clay loam / clay loam / silty clay loam C; clays D.
# (Was mapped from the IUNG drought category, which put loams and silts in C: runoff on loess was
# ~3x the measured 3.7 % of rain, see pond_supply.py.)
HYDRO_BY_TEXTURE = {"pl": "A", "ps": "A", "ż": "A", "ż_p": "A", "pgl": "A", "pgm": "A",
                    "gp": "B", "gl": "B", "gpl": "B", "płg": "B", "pł": "B", "płi": "B",
                    "gs": "C", "gc": "D", "i": "D", "ip": "D", "org": "C"}


def hydro_group(layers) -> str:
    """SCS hydrologic group (A-D) from the topsoil texture."""
    return HYDRO_BY_TEXTURE.get(layers[0][0], "B")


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
    # winter cereal: Kc ini 0.4 (dormant early spring, FAO-56 Table 12); first calibrated on IUNG probes
    # (obs_experiments.py: old curve 0.7/1.15/0.4 to 20 Jul over-stressed ~2x), then
    # (2026-11-21, crop_yield_calibration.py) hybrid: keeps the IUNG fit (stress days 31 vs 25 obs, daily
    # r 0.493) and improves regional yield skill (wheat 13 -> 16 %, triticale 7 -> 11 %): senescence from 20 Jun,
    # end 20 Jul
    "winter_cereal": dict(nodes=[(3, 1), (4, 10), (5, 10), (6, 20), (7, 20)], kc=(0.4, 1.10, 0.3),
                          root_cm=150, p=0.55, ky=1.05, cover="small_grain", name="winter cereal"),
    "winter_barley": dict(nodes=[(3, 1), (4, 5), (5, 10), (6, 15), (7, 5)], kc=(0.7, 1.15, 0.3),
                          root_cm=130, p=0.55, ky=1.0, cover="small_grain", name="winter barley"),
    # GUS regional yields 2005-25: Kc ini 0.4, end 20 Jul -> barley skill 18 -> 20 %, oats 18 -> 25 %
    "spring_cereal": dict(nodes=[(4, 1), (4, 25), (5, 25), (6, 30), (7, 20)], kc=(0.4, 1.15, 0.25),
                          root_cm=100, p=0.55, ky=1.0, cover="small_grain", name="spring cereal"),
    # GUS grain-maize yields: Kc mid 1.15, maturity 15 Sep -> skill 12 -> 22 %
    "maize": dict(nodes=[(5, 1), (5, 31), (7, 5), (8, 20), (9, 15)], kc=(0.3, 1.15, 0.5),
                  root_cm=120, p=0.55, ky=1.25, cover="row", name="maize"),
    "winter_rapeseed": dict(nodes=[(3, 1), (3, 25), (4, 25), (6, 20), (7, 15)], kc=(0.7, 1.1, 0.35),
                            root_cm=150, p=0.6, ky=1.0, cover="small_grain", name="winter rapeseed"),
    # GUS sugar-beet yields: Kc mid 1.1, roots 150 cm -> skill -1 -> 6 %
    "sugar_beet": dict(nodes=[(4, 10), (5, 15), (6, 30), (9, 10), (10, 15)], kc=(0.35, 1.1, 0.7),
                       root_cm=150, p=0.55, ky=1.1, cover="row", name="sugar beet"),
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


ROOT_START_CM = {"winter_cereal": 50, "winter_barley": 50, "winter_rapeseed": 50, "grass": 60}   # established in autumn
ROOT_DEFAULT_START_CM, ROOT_OFFSEASON_CM = 20, 30


def root_depth_matrix(groups: list[str], dates: pd.DatetimeIndex) -> np.ndarray:
    """Rooting depth [cm, n_groups x n_days]: linear from the start depth at season start to the
    maximum at the end of crop development (FAO-56), held to harvest; 30 cm off-season."""
    zr = np.full((len(groups), len(dates)), float(ROOT_OFFSEASON_CM))
    for g, name in enumerate(groups):
        c = CROPS[name]
        z0 = ROOT_START_CM.get(name, ROOT_DEFAULT_START_CM)
        for yr in np.unique(dates.year):
            xs = [pd.Timestamp(yr, m, d) for m, d in c["nodes"]]
            sel = (dates >= xs[0]) & (dates <= xs[-1])
            t = ((dates[sel] - xs[0]) / pd.Timedelta(days=1)).to_numpy(float)
            t_full = (xs[2] - xs[0]) / pd.Timedelta(days=1)
            zr[g, sel] = z0 + (c["root_cm"] - z0) * np.clip(t / t_full, 0, 1)
    return zr


def cn_slope(cn2: np.ndarray, slope: np.ndarray) -> np.ndarray:
    """Williams (1995) slope adjustment of CN II (slope in m/m; tables assume ~5 %)."""
    cn3 = cn2 * np.exp(0.00673 * (100 - cn2))
    return np.clip((cn3 - cn2) / 3 * (1 - 2 * np.exp(-13.86 * slope)) + cn2, 30, 98)


def _cn1_cn3(cn2):
    cn1 = cn2 - 20 * (100 - cn2) / (100 - cn2 + np.exp(2.533 - 0.0636 * (100 - cn2)))
    cn3 = cn2 * np.exp(0.00673 * (100 - cn2))
    return cn1, np.minimum(cn3, 99)


UPTAKE = "total"       # default uptake rule of the two-layer bucket (see simulate)
TOP_CM = 30            # upper layer of the two-layer bucket: tillage / dense-root / evaporation layer
REW_FRAC = 0.2         # off-season soil evaporation at the full rate until 20 % of the top layer is used
SNOW_T_C = 0.0         # precipitation on days with Tmean <= 0 C falls as snow
DDF_MM_C = 3.0         # degree-day melt factor [mm / C / day] (FAO / HBV order for open fields)
OMEGA_C = 0.8          # uptake compensation threshold (SWAP / Jarvis 1989): root-weighted stress
ROOT_QUARTERS = [0.0, 0.4, 0.7, 0.9, 1.0]   # 40-30-20-10 rule: cumulative uptake by quarter of root depth


def top_uptake_share(root_cm, top_cm: float = TOP_CM) -> np.ndarray:
    """Share of root water uptake from the upper layer (40-30-20-10 rule, FAO / USDA)."""
    x = np.clip(top_cm / np.maximum(np.asarray(root_cm, float), 1e-6), 0, 1)
    return np.interp(x, [0, 0.25, 0.5, 0.75, 1.0], ROOT_QUARTERS)


def simulate(P: np.ndarray, et0: np.ndarray, years: np.ndarray, kc: np.ndarray, season: np.ndarray,
             taw: np.ndarray, p: np.ndarray, cn2: np.ndarray | None, cr_pot: np.ndarray | None,
             year_list: list[int], record: bool = False, frac: np.ndarray | None = None,
             irrigation: dict | None = None, taw_top: np.ndarray | None = None,
             top_share: np.ndarray | None = None, tmean: np.ndarray | None = None,
             d0_share=0.5, uptake: str = "total") -> dict[str, np.ndarray]:
    """Vectorised daily bucket for M runs at once.

    P, et0, years: [n_days]; kc, season: [M, n_days]; taw, p, cn2, cr_pot: [M] (cn2/cr_pot may hold
    NaN = process switched off). Returns per-run, per-year season sums [M, n_years] of
    etc, eta, deficit, runoff, capillary rise, plus stress days.

    taw_top [M] (optional, default model) = available water of the upper TOP_CM layer. TWO LAYERS:
    rain fills the top layer first, the overflow fills the subsoil, the overflow of both drains.
    In the season the crop's ETa follows the Ks of the whole root zone (as in the single bucket, so the
    calibrated Kc keep their meaning); the uptake is split between the layers by the 40-30-20-10 root
    distribution (top_share [M]) weighted by each layer's available water, so the topsoil dries first.
    Outside the season only soil evaporation acts, from the top layer and slowing as it dries (stage 1
    to REW_FRAC, then proportional; FAO-56 ch. 7): the off-season Kc no longer empties 1.5 m of soil
    (code review 3.2). Runoff CN follows the TOP layer wetness (3.6).
    tmean [n_days] (optional) = daily mean temperature: snow store (Tmean <= 0 C accumulates,
    degree-day melt), no soil evaporation under snow (3.3).

    frac [M, n_days] (optional) = share of the profile's TAW inside the CURRENT root zone (root growth,
    FAO-56 ch. 8). Two reservoirs: the crop draws only on the root zone; water draining from it
    recharges the subsoil reservoir; when roots deepen they take over that reservoir's share of
    water (and depletion). Without frac the whole TAW is available from day 1 (one reservoir).
    frac and taw_top are exclusive (frac wins).

    irrigation (optional) = {"dose_mm": net max per event, "min_interval_d": machine return time}:
    inside the crop season, when the root-zone depletion passes RAW (the FAO-56 / Polish 'keep
    readily available water' trigger), the bucket is refilled by min(Dr, dose) at most once every
    min_interval_d days. "refill_frac" (default 0) leaves that share of RAW depleted so that rain
    after a pass is not lost to drainage (practice: stop at ~80-90 % of field capacity).
    "stop_before_end_d" (default 0): no irrigation in the last N days of the season (practice: stop
    2-3 weeks before harvest / haulm killing). "skip_if_rain_mm" (default inf): no pass on a day with at
    least that much rain (the farmer sees it coming).
    Adds per-year sums "irr" [mm net] and "irr_events".

    d0_share (scalar or [M]) = depletion share of the profile on the first day (initial condition).
    uptake (two layers only): "total" = Ks from the depletion of the whole root zone (full
    compensation from the subsoil); "root_weighted" = Ks = (s1 Ks_top + (1 - s1) Ks_sub) / OMEGA_C,
    capped at 1 (partial compensation, Jarvis 1989 / SWAP), so a dry topsoil stresses the crop
    even over a wet subsoil.

    Days whose year is not in year_list (the spin-up year before the first analysed season) run the
    bucket but are not counted in any season sum.
    """
    M, T = kc.shape
    years = np.asarray(years)
    counted = np.isin(years, year_list)
    yi = np.clip(np.searchsorted(year_list, years), 0, len(year_list) - 1)
    out = {k: np.zeros((M, len(year_list))) for k in ("etc", "eta", "runoff", "cr", "stress_days", "rain",
                                                      "irr", "irr_events", "snowmelt")}
    if irrigation:
        dose = float(irrigation.get("dose_mm", 30.0))
        gap_d = int(irrigation.get("min_interval_d", 5))
        keep = float(irrigation.get("refill_frac", 0.0))
        skip_rain = float(irrigation.get("skip_if_rain_mm", np.inf))
        stop_d = int(irrigation.get("stop_before_end_d", 0))
        last = np.full(M, -10 ** 6)
        to_end = np.zeros((M, T), np.int32)       # days left in the current season run
        run = np.zeros(M, np.int32)
        for t in range(T - 1, -1, -1):
            run = np.where(season[:, t] > 0, run + 1, 0)
            to_end[:, t] = run
    layered = taw_top is not None and frac is None
    dr = np.asarray(d0_share, float) * taw * np.ones(M)       # spin-up start
    if frac is not None:
        f_prev = frac[:, 0].copy()
        dl = dr * (1 - f_prev)                      # subsoil-reservoir depletion
        dr = dr * f_prev                            # root-zone depletion
    if layered:
        t1 = np.clip(np.asarray(taw_top, float), 1e-6, taw)
        t2 = np.maximum(taw - t1, 0.0)
        s1 = np.asarray(top_share if top_share is not None else np.full(M, 0.4), float)
        d1, d2 = dr * t1 / np.maximum(taw, 1e-6), dr * t2 / np.maximum(taw, 1e-6)
    swe = np.zeros(M)
    use_q = ~np.isnan(cn2) if cn2 is not None else np.zeros(M, bool)
    cn1, cn3 = _cn1_cn3(np.nan_to_num(cn2 if cn2 is not None else np.full(M, 70.0), nan=70.0))
    crp = np.nan_to_num(cr_pot if cr_pot is not None else np.zeros(M), nan=0.0)
    if record:                                   # daily state for validation against probes
        for k in ("dr_daily", "ks_daily", "drain_daily", "eta_daily", "q_daily", "cr_daily",
                  "dr_root_daily", "taw_root_daily", "dr_top_daily", "swe_daily"):
            out[k] = np.zeros((M, T))
    for t in range(T):
        if frac is not None:                     # move water/depletion between reservoirs as roots change
            f = frac[:, t]
            grow = f > f_prev
            moved = np.where(grow, dl * (f - f_prev) / np.maximum(1 - f_prev, 1e-6),
                             -dr * (f_prev - f) / np.maximum(f_prev, 1e-6))
            dr = dr + moved; dl = dl - moved; f_prev = f
            tu = np.maximum(taw * f, 1e-6)
        else:
            tu = taw
        if layered:
            dr = d1 + d2
        # precipitation -> snow store / liquid water reaching the soil
        rain = P[t]
        if tmean is not None:
            tm = tmean[t]
            snowing = bool(tm <= SNOW_T_C)              # NaN temperature: no snow, no melt
            swe = swe + (rain if snowing else 0.0)
            melt = np.minimum(swe, DDF_MM_C * max(tm - SNOW_T_C, 0.0)) if np.isfinite(tm) else np.zeros(M)
            swe = swe - melt
            water = (0.0 if snowing else rain) + melt
        else:
            melt = np.zeros(M)
            water = rain + np.zeros(M)
        etc = kc[:, t] * et0[t]
        in_s = season[:, t] > 0
        pt = np.clip(p + 0.04 * (5 - etc), 0.1, 0.8)          # FAO-56 p adjustment
        raw = pt * tu
        if irrigation:
            on = ((season[:, t] > 0) & (dr > raw) & (t - last >= gap_d) & (to_end[:, t] > stop_d)
                  & (P[t] < skip_rain) & counted[t])
            add = np.where(on, np.minimum(dr - keep * raw, dose), 0.0)
            if layered:                           # irrigation wets the top layer first
                a1 = np.minimum(add, d1); d1 = d1 - a1; d2 = np.maximum(d2 - (add - a1), 0.0)
                dr = d1 + d2
            else:
                dr = dr - add
            last = np.where(on, t, last)
            out["irr"][:, yi[t]] += add
            out["irr_events"][:, yi[t]] += on
        ks = np.where(dr <= raw, 1.0, np.clip((tu - dr) / np.maximum((1 - pt) * tu, 1e-6), 0, 1))
        if layered and uptake == "root_weighted":
            k1 = np.clip((t1 - d1) / np.maximum((1 - pt) * t1, 1e-6), 0, 1)
            k2 = np.where(t2 > 0, np.clip((t2 - d2) / np.maximum((1 - pt) * t2, 1e-6), 0, 1), k1)
            ks = np.minimum(1.0, (s1 * k1 + (1 - s1) * k2) / OMEGA_C)
        if layered:
            # off-season: soil evaporation from the top layer only, slowing as it dries; none under snow
            kr = np.clip((t1 - d1) / np.maximum((1 - REW_FRAC) * t1, 1e-6), 0, 1)
            evap = np.where(swe > 0, 0.0, etc * kr)
            eta = np.where(in_s, ks * etc, evap)
            ks = np.where(in_s, ks, 1.0)
        else:
            eta = ks * etc
        if water.any() and use_q.any():
            state = (1 - d1 / t1) if layered else (1 - dr / np.maximum(tu, 1e-6))   # 1 = field capacity
            cn = cn1 + (cn3 - cn1) * state
            s = 25400 / cn - 254
            q = np.where(water > 0.2 * s, (water - 0.2 * s) ** 2 / (water + 0.8 * s), 0.0) * use_q
        else:
            q = np.zeros(M)
        cr = crp * dr / np.maximum(tu, 1e-6)                  # more upward flux when the root zone is drier
        if layered:
            inf = water - q
            d1 = d1 - inf
            over = np.maximum(-d1, 0.0); d1 = np.maximum(d1, 0.0)
            d2 = d2 - over
            drain = np.maximum(-d2, 0.0); d2 = np.maximum(d2, 0.0)
            # capillary rise refills the subsoil, then the top layer; it never drains away
            c2 = np.minimum(cr, d2); d2 = d2 - c2
            c1 = np.minimum(cr - c2, d1); d1 = d1 - c1
            cr = c2 + c1
            # split the uptake: root distribution x available water; out-of-season ET is top-only
            av1, av2 = (t1 - d1) / t1, np.where(t2 > 0, (t2 - d2) / np.maximum(t2, 1e-6), 0.0)
            w1, w2 = s1 * av1, (1 - s1) * av2
            a1 = np.where(in_s, eta * w1 / np.maximum(w1 + w2, 1e-9), eta)
            a1 = np.minimum(a1, t1 - d1)
            a2 = np.minimum(eta - a1, t2 - d2) * in_s
            a1 = np.minimum(a1 + np.maximum(eta - a1 - a2, 0) * in_s, t1 - d1)   # remainder from the top
            eta = a1 + a2
            d1, d2 = d1 + a1, d2 + a2
            dr = d1 + d2
        else:
            new = dr - (water - q) - cr + eta
            drain = np.maximum(-new, 0)
            if frac is not None:                 # surplus drains into the subsoil reservoir
                dl = np.clip(dl - np.maximum(-new, 0), 0, taw * (1 - f_prev))
            dr = np.clip(new, 0, tu)
        if record:
            out["dr_daily"][:, t] = dr + (dl if frac is not None else 0)
            out["dr_root_daily"][:, t] = dr
            out["taw_root_daily"][:, t] = tu
            out["dr_top_daily"][:, t] = d1 if layered else np.nan
            out["swe_daily"][:, t] = swe
            out["ks_daily"][:, t] = ks
            # water pushed below the root zone (rain beyond field capacity) = deep percolation
            out["drain_daily"][:, t] = drain if frac is None else 0.0
            out["eta_daily"][:, t] = eta; out["q_daily"][:, t] = q; out["cr_daily"][:, t] = cr
        s_on = season[:, t] & counted[t]
        j = yi[t]
        out["etc"][:, j] += etc * s_on
        out["eta"][:, j] += eta * s_on
        out["runoff"][:, j] += q * s_on
        out["cr"][:, j] += cr * s_on
        out["stress_days"][:, j] += (ks < 1) * s_on
        out["rain"][:, j] += rain * s_on
        out["snowmelt"][:, j] += melt * s_on
    out["deficit"] = out["etc"] - out["eta"]
    return out


def filled_days(weather: pd.DataFrame, min_run: int = 5) -> pd.Series:
    """Days that are gap-filled, not measured: runs of >= min_run days where Tmax and Tmin change by
    exactly the same step every day (linear interpolation; a constant run is the tail of
    interpolate(limit_direction='both') after the last station record). Measured Polish weather
    never does this for 5 days in a row. Uses the 'filled' column when the source provides it."""
    if "filled" in weather:
        return weather["filled"].astype(bool)
    flag = pd.Series(True, index=weather.index)
    for c in ("tmax", "tmin"):
        if c not in weather:
            return pd.Series(False, index=weather.index)
        d2 = weather[c].diff().diff().abs() < 1e-6
        flag &= d2
    # a run of k flagged second differences covers k + 2 days
    grp = (flag != flag.shift()).cumsum()
    length = flag.groupby(grp).transform("size")
    core = flag & (length >= min_run - 2)
    out = core | core.shift(-1, fill_value=False) | core.shift(-2, fill_value=False)
    return out


def usable_years(weather: pd.DataFrame, years: list[int], months=(4, 9), max_filled_days: int = 5) -> list[int]:
    """Seasons with at most max_filled_days gap-filled days in April-September."""
    f = filled_days(weather)
    sel = (weather.index.month >= months[0]) & (weather.index.month <= months[1])
    bad = f[sel].groupby(weather.index[sel].year).sum()
    return [y for y in years if bad.get(y, 0) <= max_filled_days and y in set(weather.index.year)]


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
    scenario keys: fc_h, awc_scale, wtd_shift_m, wtd_err_mult (shift by this many local water-table
    errors, parcel column wtd_err_m, default 2.1 m), cn_shift, taw_add_mm, no_runoff, et0_scale,
    root_add_cm (deeper rooting after loosening a compacted subsoil), evap_cut (share of soil
    evaporation saved by a residue mulch: applied to Kc off-season and while the crop Kc is below
    0.6, i.e. when ET is mostly soil evaporation; FAO-56 ch. 7: ~5 % per 10 % of surface covered)
    (soil-side keys are applied to the ACTUAL states only, so the reference parcel stays fixed).
    P1 keys: reference_soil (layers of the reference parcel, default REFERENCE_SOIL), kc_scale
    (in-season Kc multiplier, uncertainty band), single_bucket (True = the old one-layer bucket),
    no_snow (True = rain and snow both enter the soil on the day), d0_share (initial depletion).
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
            layers = r.layers if act["soil"] else sc.get("reference_soil", REFERENCE_SOIL)
            root = c["root_cm"] + (sc.get("root_add_cm", 0.0) if act["soil"] else 0.0)
            taw = (taw_mm(layers, root, sc.get("fc_h", FC_H_CM)) if act["soil"] else taw_mm(layers, root))
            taw *= sc.get("awc_scale", 1.0) if act["soil"] else 1.0
            taw += sc.get("taw_add_mm", 0.0) if act["soil"] else 0.0
            # upper layer of the two-layer bucket (soil organic matter adds its water there)
            top = min(TOP_CM, root)
            taw_top = (taw_mm(layers, top, sc.get("fc_h", FC_H_CM)) if act["soil"] else taw_mm(layers, top))
            taw_top *= sc.get("awc_scale", 1.0) if act["soil"] else 1.0
            taw_top += sc.get("taw_add_mm", 0.0) if act["soil"] else 0.0
            taw_top = min(taw_top, taw)
            if act["runoff"]:
                # hydrologic group follows the soil STATE (reference soil when the soil factor is off),
                # slope follows the runoff factor (landform)
                hg = "ABCD".index(hydro_group(layers))
                cn2 = cn_slope(np.array(float(CN2[c["cover"]][hg])), np.array(r.slope)) + sc.get("cn_shift", 0.0)
                cn2 = float(np.clip(cn2, 30, 98)) if not sc.get("no_runoff") else np.nan
            else:
                cn2 = np.nan
            if act["groundwater"] and np.isfinite(r.wtd_m):
                # wtd_err_mult x the parcel's local water-table error (column wtd_err_m, if present)
                err = getattr(r, "wtd_err_m", 2.1)
                err = 2.1 if err is None or not np.isfinite(err) else err
                wtd = max(r.wtd_m + sc.get("wtd_shift_m", 0.0) + sc.get("wtd_err_mult", 0.0) * err, 0.0)
                gap = max(wtd - c["root_cm"] / 100, 0.0)
                crp = CR_MAX_MM_D * math.exp(-gap / capillary_lambda_m(layers, c["root_cm"]))
            else:
                crp = 0.0
            rows.append((pi, mask, gi[crop], taw, c["p"], cn2, crp, c["ky"], tuple(map(tuple, layers)),
                         taw_top, float(top_uptake_share(root))))
    idx = pd.DataFrame(rows, columns=["parcel", "mask", "g", "taw", "p", "cn2", "crp", "ky", "layers",
                                      "taw_top", "top_share"])
    kc = kc_all[idx.g.to_numpy()]
    season = season_all[idx.g.to_numpy()]
    if sc.get("evap_cut"):
        kc = np.where(~season | (kc < 0.6), kc * (1 - sc["evap_cut"]), kc)
    if sc.get("kc_scale"):
        kc = np.where(season, kc * sc["kc_scale"], kc)
    frac = None
    if sc.get("root_growth"):
        zr_all = root_depth_matrix(groups, dates)
        frac = np.empty_like(kc)
        cache = {}
        for i, (g, L) in enumerate(zip(idx.g, idx.layers)):
            zmax = CROPS[groups[g]]["root_cm"]
            key = (g, L)
            if key not in cache:
                depths = np.arange(0, zmax + 1, 5.0)
                tg = np.array([taw_mm(L, d, sc.get("fc_h", FC_H_CM)) for d in depths])
                cache[key] = np.interp(np.minimum(zr_all[g], zmax), depths, tg) / max(tg[-1], 1e-6)
            frac[i] = cache[key]
    return idx, kc, season, frac


def weather_tmean(weather: pd.DataFrame) -> np.ndarray | None:
    if "tmean" in weather:
        return weather.tmean.to_numpy(float)
    if "tmax" in weather and "tmin" in weather:
        return ((weather.tmax + weather.tmin) / 2).to_numpy(float)
    return None


def _simulate_runs(idx, kc, season, frac, weather, scenario, year_list, sel=None, **kw):
    """simulate() for the rows sel of build_runs() output, with the scenario's model switches."""
    sc = scenario or {}
    sel = np.ones(len(idx), bool) if sel is None else sel
    et0 = weather.et0.to_numpy(float) * sc.get("et0_scale", 1.0)
    layered = not sc.get("single_bucket")
    return simulate(weather.precip.to_numpy(float), et0, weather.index.year.to_numpy(), kc[sel], season[sel],
                    idx.taw.to_numpy()[sel], idx.p.to_numpy()[sel], idx.cn2.to_numpy()[sel],
                    idx.crp.to_numpy()[sel], year_list, frac=frac[sel] if frac is not None else None,
                    taw_top=idx.taw_top.to_numpy()[sel] if layered else None,
                    top_share=idx.top_share.to_numpy()[sel],
                    tmean=None if sc.get("no_snow") else weather_tmean(weather),
                    d0_share=sc.get("d0_share", 0.5), uptake=sc.get("uptake", UPTAKE), **kw)


def run_decomposition(parcels: pd.DataFrame, weather: pd.DataFrame, year_list: list[int],
                      scenario: dict | None = None):
    """Per parcel x year: actual deficit, climate baseline and Shapley contributions [mm]."""
    dates = weather.index
    idx, kc, season, frac = build_runs(parcels, dates, scenario)
    res = _simulate_runs(idx, kc, season, frac, weather, scenario, year_list)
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


def daily_states(parcels: pd.DataFrame, weather: pd.DataFrame, scenario: dict | None = None) -> dict:
    """Daily state of the ACTUAL parcels (no decomposition). Arrays [parcel, day] aligned to
    weather.index: aw / dr = available water / depletion of the whole profile (TAW), aw_root of the
    CURRENT root zone (differs with root growth, code review 3.4), aw_top / taw_top of the upper
    TOP_CM layer (two-layer model), Ks, drainage, ETa, runoff, capillary rise, snow water."""
    dates = weather.index
    idx, kc, season, frac = build_runs(parcels, dates, scenario)
    full = idx["mask"].to_numpy() == 2 ** len(FACTORS) - 1
    r = _simulate_runs(idx, kc, season, frac, weather, scenario, sorted(set(dates.year)), sel=full, record=True)
    taw = idx.taw.to_numpy()[full][:, None]
    taw_top = idx.taw_top.to_numpy()[full]
    layered = not (scenario or {}).get("single_bucket") and frac is None
    return {"aw": taw - r["dr_daily"], "dr": r["dr_daily"], "ks": r["ks_daily"], "taw": taw[:, 0],
            "aw_root": r["taw_root_daily"] - r["dr_root_daily"], "taw_root": r["taw_root_daily"],
            "aw_top": (taw_top[:, None] - r["dr_top_daily"]) if layered else None,
            "taw_top": taw_top if layered else None, "swe": r["swe_daily"],
            "drain": r["drain_daily"], "eta": r["eta_daily"], "runoff": r["q_daily"], "cr": r["cr_daily"]}


def actual_deficit(parcels: pd.DataFrame, weather: pd.DataFrame, year_list: list[int],
                   scenario: dict | None = None) -> dict:
    """Season sums for the ACTUAL parcel states only (no cause decomposition, 16x cheaper):
    deficit, etc, eta, runoff, rain [n_parcels, n_years]."""
    dates = weather.index
    idx, kc, season, frac = build_runs(parcels, dates, scenario)
    full = idx["mask"].to_numpy() == 2 ** len(FACTORS) - 1
    r = _simulate_runs(idx, kc, season, frac, weather, scenario, year_list, sel=full,
                       irrigation=(scenario or {}).get("irrigation"))
    return {k: r[k] for k in ("deficit", "etc", "eta", "runoff", "rain", "irr", "irr_events")}
