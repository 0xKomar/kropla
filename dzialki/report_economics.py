"""Money view of one parcel for the live web report: yield and gross margin in each past season, why
water runs short (in mm), what the retention / agrotechnical options earn, and which crop pays best.

Input is the water history of `waterhistory.history` (its `scenarios` block: the same weather and
soil re-run for other crops, a reference soil, +10 mm of soil storage, sheltered wind, and an
automatic irrigation rule). Nothing here calls the network: prices and typical yields come from
`data/economics/market.json` (GUS, frozen by prepare_market.py), the yield response from
`data/economics/yield_response.json` (farm_economics.py fit). Method and limits:
docs/farm_economics.md.

    x_t   = 1 - ETa/ETc of season t                     (water history)
    Y_t   = Ym (1 - Ky x_t)                              Ky: central of GUS fit and FAO-33
    GM_t  = Y_t (price - per-dt costs) - direct costs + area payments
    gain  = GM with the option - GM without - its running costs - capital annuity
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import economics as ec

MARKET_FILE = Path(__file__).resolve().parent.parent / "data/economics/market.json"
LOSS_SHARE = 0.20          # a season "with a loss": the water deficit took more than 20 % of the yield
DRY_SHARE = 1 / 3          # dry years for the cause split: the worst third of the seasons (at least 3)
SHELTER_LAND_SHARE = 1 / 15  # land under a tree row per sheltered field (farm_economics.MEASURE_COSTS)
SHELTER_UPKEEP_ZL_HA = 60.0


def load_market(path: Path = MARKET_FILE) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def market_for(crop: str, voivodeship: str, market: dict) -> dict | None:
    c = market.get("crops", {}).get(crop) or {}
    return c.get("by_voivodeship", {}).get(voivodeship) or c.get("national")


def _series(runs: dict) -> tuple[list[int], np.ndarray]:
    years = sorted(int(y) for y in runs)
    return years, np.array([runs[str(y)]["x"] for y in years], float)


def _crop_money(crop: str, x: np.ndarray, m: dict, response: dict, ky_key: int = 1):
    """Yields (dt/ha) and gross margins (zł/ha) of an economics crop for the season deficits x."""
    ky = ec.ky_range(crop, response)[ky_key]
    ym = ec.potential_yield(crop, m["typical_yield_dt_ha"], response.get(crop, {}).get("x_mean", 0.15), ky)
    y = ec.yields(x, ym, ky)
    return y, ec.margin(y, crop, m["price_zl_dt"]), ky


def _option(key: str, title: str, years: list[int], base: dict[str, np.ndarray],
            option: dict[str, np.ndarray], running: np.ndarray | float = 0.0, capex: float = 0.0,
            annuity: float = 0.0, maintenance: float = 0.0) -> dict:
    """Net gain per hectare and year of one option, for the low / central / high yield response
    (each option compared with the base of the same response)."""
    nets = {lab: option[lab] - running - base[lab] - annuity - maintenance for lab in base}
    c = nets["central"]
    lo, hi = sorted((float(nets["low"].mean()), float(nets["high"].mean())))
    lo, hi = min(lo, float(c.mean())), max(hi, float(c.mean()))
    return {
        "id": key, "title": title, "capex_zl_ha": round(capex),
        "gain_zl_ha_year": round(float(c.mean())),
        "gain_low_zl_ha_year": round(lo), "gain_high_zl_ha_year": round(hi),
        "years_positive": int((c > 0).sum()), "n_years": len(years),
        "worst_year": {"year": years[int(c.argmin())], "zl_ha": round(float(c.min()))},
        "verdict": "pays" if lo > 0 else "loses" if hi < 0 else "uncertain",
    }


def evaluate(water: dict, crop_code: str, parcel_id: str, area_ha: float,
             market: dict | None = None, response: dict | None = None) -> dict:
    sc = water.get("scenarios") or {}
    crop = ec.FROM_CODE.get(crop_code)
    if water.get("status") != "available" or not sc:
        return {"status": "unavailable", "reason": "no_water_history"}
    if crop is None:
        return {"status": "unavailable", "reason": "crop_without_market"}
    market = market if market is not None else load_market()
    response = response if response is not None else ec.load_response()
    voiv = str(parcel_id)[:2]
    m = market_for(crop, voiv, market)
    years, x = _series(sc.get("crops", {}).get(crop_code, {}))
    if m is None or len(years) < 3:
        return {"status": "unavailable", "reason": "too_few_seasons" if m else "no_market_data"}

    y, gm, ky = _crop_money(crop, x, m, response)
    _, gm_lo, _ = _crop_money(crop, x, m, response, 0)
    _, gm_hi, _ = _crop_money(crop, x, m, response, 2)
    loss = np.clip(ky * x, 0, 1)

    def gms(runs: dict) -> dict[str, np.ndarray]:
        yrs, xo = _series(runs)
        if yrs != years:
            raise ValueError("scenario seasons differ")
        return {lab: _crop_money(crop, xo, m, response, k)[1] for lab, k in (("low", 0), ("central", 1), ("high", 2))}

    base = {"low": gm_lo, "central": gm, "high": gm_hi}
    measures = []

    def add(key, title, runs, **costs):
        try:
            measures.append(_option(key, title, years, base, gms(runs), **costs))
        except (ValueError, KeyError):
            pass

    add("organic_matter", "Międzyplon i obornik", sc.get("organic_matter", {}))
    shelter_cost = max(float(gm.mean()), 0.0) * SHELTER_LAND_SHARE + SHELTER_UPKEEP_ZL_HA
    add("shelterbelt", "Pas drzew od wiatru", sc.get("shelter", {}), running=shelter_cost)
    irr = sc.get("irrigation", {})
    if irr:
        a = ec.A0
        # one hose reel serves ~12 ha of the farm: a small parcel does not carry a whole machine
        cost = ec.irrigation_costs(max(area_ha, ec.irrigation_capacity_ha(a)), a)
        water_m3 = np.array([irr[str(yy)]["irrigation_mm"] for yy in years]) * 10 / a.efficiency
        passes = np.array([irr[str(yy)]["irrigation_mm"] for yy in years]) / 25.0
        running = water_m3 * cost["variable_zl_m3"] + passes * a.labour_h_per_ha_event * a.labour_zl_h
        add("irrigation", "Deszczownia", irr, running=running, capex=cost["capex_zl_ha"],
            annuity=cost["annuity_zl_ha_year"], maintenance=cost["maintenance_zl_ha_year"])
        for res in measures:
            if res["id"] == "irrigation":
                res["water_m3_ha_year"] = round(float(water_m3.mean()))

    # crops on the same soil and weather
    options = []
    for code, runs in sc.get("crops", {}).items():
        other = ec.FROM_CODE.get(code)
        mo = market_for(other, voiv, market) if other else None
        yrs, xo = _series(runs)
        if mo is None or len(yrs) < 3:
            continue
        _, gmo, _ = _crop_money(other, xo, mo, response)
        options.append({"crop": code, "margin_zl_ha_mean": round(float(gmo.mean())),
                        "margin_zl_ha_worst": round(float(gmo.min())), "current": code == crop_code})
    options.sort(key=lambda o: -o["margin_zl_ha_mean"])

    # why water runs short in dry years: 2-factor Shapley split against deep loam + winter wheat
    causes = None
    ref = sc.get("reference_soil", {})
    try:
        runs = {"11": sc["crops"][crop_code], "10": sc["crops"]["winter_wheat"],
                "01": ref[crop_code], "00": ref["winter_wheat"]}
        common = sorted(set.intersection(*(set(v) for v in runs.values())), key=int)
        if len(common) < 3:
            raise ValueError("too few common seasons")
        d = {k: np.array([v[yy]["deficit_mm"] for yy in common]) for k, v in runs.items()}
        n_dry = max(3, round(len(common) * DRY_SHARE))
        dry = np.argsort(-d["11"])[:n_dry]
        dm = {k: float(v[dry].mean()) for k, v in d.items()}
        causes = {"dry_years": sorted(int(common[i]) for i in dry), "deficit_mm": round(dm["11"], 1),
                  "weather_mm": round(dm["00"], 1),
                  "soil_mm": round(0.5 * ((dm["10"] - dm["00"]) + (dm["11"] - dm["01"])), 1),
                  "crop_mm": round(0.5 * ((dm["01"] - dm["00"]) + (dm["11"] - dm["10"])), 1)}
    except (KeyError, ValueError):
        pass

    worst = int(gm.argmin())
    return {
        "status": "available", "crop": crop, "crop_label": ec.CROPS[crop]["label"],
        "price_zl_dt": m["price_zl_dt"], "price_range_zl_dt": [m["price_low_zl_dt"], m["price_high_zl_dt"]],
        "price_years": m["price_years"], "typical_yield_dt_ha": m["typical_yield_dt_ha"],
        "ky": round(ky, 2), "ky_range": [round(v, 2) for v in ec.ky_range(crop, response)],
        "direct_costs_zl_ha": ec.CROPS[crop]["direct_zl_ha"], "area_payments_zl_ha": ec.A0.subsidy_zl_ha,
        "budget_source": ec.CROPS[crop]["budget"], "market_as_of": market.get("as_of"),
        "seasons": [{"year": yy, "yield_dt_ha": round(float(v), 1), "margin_zl_ha": round(float(g)),
                     "loss_pct": round(100 * float(lo), 1)}
                    for yy, v, g, lo in zip(years, y, gm, loss)],
        "margin_zl_ha_mean": round(float(gm.mean())),
        "margin_zl_ha_worst": round(float(gm[worst])), "worst_year": years[worst],
        "yield_dt_ha_mean": round(float(y.mean()), 1),
        "loss_years": int((loss > LOSS_SHARE).sum()), "n_years": len(years),
        "causes": causes, "measures": measures, "crop_options": options,
    }
