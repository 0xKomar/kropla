"""Farm economics on top of the water models: yield, revenue, gross margin, and what an investment
(irrigation, retention measure, crop change) gains or loses, year by year over the last seasons.

Chain, all per hectare unless stated:

    season water deficit x_t = 1 - ETa/ETc   (dzialki/drought.py or dzialki/waterhistory.py)
    -> yield     Y_t = Ym * (1 - Ky_emp * x_t)                       Ky_emp fitted on GUS yields
    -> revenue   R_t = Y_t * price
    -> margin    GM_t = R_t - direct costs (fixed per ha + per dt harvested)
    -> investment: gain_t = margin with the measure - margin without - its yearly costs
                  NPV, payback, share of years it pays, worst / best year

Ky_emp is the empirical yield response to the relative water deficit, fitted by farm_economics.py
on GUS voivodeship yields 2005-2025 of 9 crops (data/economics/yield_response.json). It is 0.3-0.7
of the FAO-33 Ky; field trials sit near FAO-33, so results use low = GUS fit, high = FAO-33 and
central = their mean (ky_range).

Prices: GUS average purchase prices (BDL subject P1458 'Przeciętne ceny skupu produktów rolnych',
maize P2967), per voivodeship. Direct costs: WODR Poznań production budgets, October 2025, and PODR
Lubań June 2025 for rye / triticale / spring barley. Investment costs: sourced ranges in
docs/farm_economics.md; every number is an editable assumption in ASSUMPTIONS.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np

from . import sources

RESPONSE_FILE = Path(__file__).resolve().parent.parent / "data/economics/yield_response.json"

# crop key -> GUS price variable, drought-model group, waterhistory crop, Polish label,
# direct costs (zł/ha, without subsidies), costs that scale with the harvested amount (zł/dt),
# budget yield (dt/ha) and source.
WODR = "WODR Poznań, kalkulacje rolnicze, październik 2025"
PODR = "PODR Lubań, kalkulacje 2025 (wariant intensywny) + maszyny/usługi z budżetu pszenicy WODR 2025"
CROPS: dict[str, dict] = {
    "wheat": dict(price_var=4859, group="winter_cereal", wh="winter_wheat", label="pszenica ozima",
                  direct_zl_ha=4417, per_dt_zl=0.6, budget_dt_ha=60, budget=WODR),
    "rye": dict(price_var=4860, group="winter_cereal", wh="winter_wheat", label="żyto",
                direct_zl_ha=3963, per_dt_zl=0.6, budget_dt_ha=55, budget=PODR),
    "triticale": dict(price_var=4863, group="winter_cereal", wh="winter_wheat", label="pszenżyto ozime",
                      direct_zl_ha=4299, per_dt_zl=0.6, budget_dt_ha=60, budget=PODR),
    "barley": dict(price_var=4861, group="spring_cereal", wh="spring_barley", label="jęczmień jary",
                   direct_zl_ha=4076, per_dt_zl=0.6, budget_dt_ha=55, budget=PODR),
    "oats": dict(price_var=4862, group="spring_cereal", wh="spring_barley", label="owies",
                 direct_zl_ha=3031, per_dt_zl=1.0, budget_dt_ha=35, budget=WODR),
    "maize_grain": dict(price_var=284047, group="maize", wh="maize", label="kukurydza na ziarno",
                        direct_zl_ha=7035, per_dt_zl=25.4, budget_dt_ha=85,
                        budget=WODR + " (suszenie 25 zł/dt)"),
    # per dt: transport, sorting, storage losses (WODR: transport+sorting 1.4 zł/dt; storage and handling
    # of a stored crop ~6-10 zł/dt [U]) -> 8 zł/dt
    "potatoes": dict(price_var=4864, group="potato", wh="potato", label="ziemniaki",
                     direct_zl_ha=15391, per_dt_zl=8.0, budget_dt_ha=300, budget=WODR + " (ziemniaki jadalne)"),
    "sugar_beet": dict(price_var=4867, group="sugar_beet", wh="sugar_beet", label="buraki cukrowe",
                       direct_zl_ha=8164, per_dt_zl=0.9, budget_dt_ha=510, budget=WODR),
    "rapeseed": dict(price_var=4868, group="winter_rapeseed", wh="winter_rapeseed", label="rzepak ozimy",
                     direct_zl_ha=5967, per_dt_zl=0.8, budget_dt_ha=40, budget=WODR),
}
YIELD_VAR = {"wheat": 4332, "rye": 4338, "triticale": 4356, "barley": 4344, "oats": 4350,
             "maize_grain": 47752, "potatoes": 4368, "sugar_beet": 4374, "rapeseed": 4380}
# declared-crop codes (dzialki/crops.py, waterhistory) -> economics crop
FROM_CODE = {"winter_wheat": "wheat", "wheat": "wheat", "spring_wheat": "wheat", "rye": "rye",
             "winter_triticale": "triticale", "triticale": "triticale", "spring_triticale": "triticale",
             "spring_barley": "barley", "barley": "barley", "winter_barley": "barley", "oats": "oats",
             "mixed_cereals": "oats", "maize_grain": "maize_grain", "maize": "maize_grain",
             "potato": "potatoes", "potatoes": "potatoes", "sugar_beet": "sugar_beet",
             "winter_rapeseed": "rapeseed", "rapeseed": "rapeseed"}


@dataclass
class Assumptions:
    """Editable economic assumptions (defaults: sources in docs/farm_economics.md)."""
    discount_rate: float = 0.06            # real, ~ farm loan cost minus inflation
    price_years: int = 10                  # price = median of the last N GUS years in today's money (CPI)
    # hose-reel irrigation set (new 90-110 mm class reel, well, pump, mains, permit)
    reel_zl: float = 150_000               # new reel 130-200 k zł gross; used 20-35 k zł
    well_depth_m: float = 40
    well_zl_per_m: float = 400             # 100-400 zł/m (kb.pl, muratordom 2025-26): upper end, 40 m3/h well
    hydrogeo_doc_zl: float = 6_000         # hydrogeological documentation / pumping test [U]
    pump_zl: float = 25_000                # high-pressure PTO / electric pump, 30-60 m3/h at 8-10 bar [U]
    mains_zl: float = 20_000               # buried main + hydrants to the fields of a 3-4 year rotation [U]
    permit_zl: float = 5_000               # operat wodnoprawny 1.5-5 k zł, complex 10-20 k zł
    grant_share: float = 0.0               # ARiMR / KPO grant share of capex (0 unless the farmer has one)
    life_reel_y: int = 15
    life_well_y: int = 30
    maintenance_share: float = 0.02        # of equipment capex per year
    flow_m3h: float = 40.0                 # machine flow
    hours_per_day: float = 20.0            # productive hours incl. moves
    efficiency: float = 0.70               # application efficiency hose reel + big gun (0.65-0.75)
    peak_etc_mm_d: float = 4.5             # July design demand in Poland
    head_m: float = 90.0                   # 7-8 bar at the reel + lift + losses
    pump_eff: float = 0.55
    energy: str = "diesel"                 # 'diesel' (tractor PTO) or 'electric' (400 V)
    diesel_l_per_kwh: float = 0.25         # specific fuel use of a tractor engine at part load
    diesel_zl_l: float = 6.2
    electricity_zl_kwh: float = 0.90
    water_fee_zl_m3: float = 0.05          # opłata zmienna, wody podziemne do nawadniania (Dz.U. 2023 poz. 2471)
    labour_h_per_ha_event: float = 0.7     # moving the reel/lane per hectare and application
    labour_zl_h: float = 35.0
    tractor_zl_h: float = 25.0             # PTO pump: wear, repairs, depreciation per engine hour [U]
    extra_yield_cost_share: float = 0.25   # costs of the irrigated extra yield (harvest, sorting, storage,
                                           # more N and fungicide): 30 % in Rolbiecki et al. 2019 (Bydgoszcz)
    years_horizon: int = 15
    subsidy_zl_ha: float = 665             # area payments JPO + redistributive (WODR 2025 budgets); same with/without options


A0 = Assumptions()


def load_response(path: Path = RESPONSE_FILE) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def ky_range(crop: str, response: dict | None = None) -> tuple[float, float, float]:
    """(low, central, high) yield response to the relative deficit.
    low = fit on GUS voivodeship yields; high = FAO-33 Ky; central = their mean. The GUS fit is biased
    low (errors in variables: station weather and sampled soils stand in for the real fields, which
    flattens the slope); Polish irrigation trials sit near the FAO end (sugar beet +23 % irrigated at
    Bydgoszcz vs +22 % with FAO-33 and +6 % with the GUS fit; see docs/farm_economics.md)."""
    from . import drought as dr
    r = (response if response is not None else load_response()).get(crop)
    fao = dr.CROPS[CROPS[crop]["group"]]["ky"]
    low = r["ky"] if r else 0.6 * fao
    return low, 0.5 * (low + fao), fao


# --- GUS data ------------------------------------------------------------------------------
# NUTS-1 macroregion (BDL level 1) of each voivodeship; BDL level-2 id = macro + TERYT + zeros
MACRO = {"12": "01", "24": "01", "08": "02", "30": "02", "32": "02", "02": "03", "16": "03", "04": "04",
         "22": "04", "28": "04", "10": "05", "26": "05", "06": "06", "18": "06", "20": "06", "14": "07"}


def voivodeship_unit(woj_teryt: str) -> str | None:
    """BDL unit id (level 2) of a voivodeship from its 2-digit TERYT code, e.g. '30' -> '023000000000'
    (Wielkopolskie). Matches the ids used in yield_links.REGIONS at level 3."""
    w = str(woj_teryt)[:2]
    return f"{MACRO[w]}{w}00000000" if w in MACRO else None


def price_series(crop: str, unit: str | None) -> dict[int, float]:
    var = CROPS[crop]["price_var"]
    p = sources.bdl_values(unit, var) if unit else {}
    return p or sources.bdl_values("000000000000", var)


# GUS annual consumer price index (previous year = 100), Poland; 2025 provisional [U: check GUS]
CPI = {2015: 99.1, 2016: 99.4, 2017: 102.0, 2018: 101.6, 2019: 102.3, 2020: 103.4, 2021: 105.1,
       2022: 114.4, 2023: 111.4, 2024: 103.6, 2025: 103.7}


def real_prices(s: dict[int, float]) -> dict[int, float]:
    """Nominal yearly prices -> money of the last year with a CPI entry."""
    base = max(y for y in CPI if y <= max(s))
    out = {}
    for y, v in s.items():
        if y < min(CPI) - 1 or y > base:
            continue
        f = 1.0
        for k in range(y + 1, base + 1):
            f *= CPI[k] / 100
        out[y] = v * f
    return out


def price_now(crop: str, unit: str | None, a: Assumptions = A0) -> dict:
    """Prudent price for an investment decision (zł/dt, today's money): the lower of the latest GUS
    price and the real (CPI) median of the last N years. A long median, because single years swing
    2-3x (potatoes 2014-17 ~40 zł/dt, 2023-24 ~95); capped by today's price, because real grain
    prices fell after 2022 while the WODR 2025 costs are today's. Range = 10-90 % of the real prices."""
    nominal = price_series(crop, unit)
    s = real_prices(nominal)
    ys = sorted(s)[-a.price_years:]
    vals = [s[y] for y in ys]
    last = nominal[max(nominal)]
    med = float(np.median(vals))
    return {"zl_dt": round(min(last, med), 2), "latest_zl_dt": round(last, 2), "real_median_zl_dt": round(med, 2),
            "low": round(float(np.percentile(vals, 10)), 2), "high": round(float(np.percentile(vals, 90)), 2),
            "years": f"{ys[0]}-{ys[-1]}", "basis": "min(latest, real 10-year median); range real 10-90 %",
            "source": f"GUS BDL var {CROPS[crop]['price_var']}"}


def trend_yield(crop: str, unit: str | None, year: int, n: int = 5) -> float | None:
    """Typical yield of the voivodeship today (dt/ha): mean of the last n GUS years (a quadratic trend
    extrapolated to the end of the series overshoots for potatoes)."""
    s = sources.bdl_values(unit, YIELD_VAR[crop]) if unit else {}
    s = s or sources.bdl_values("000000000000", YIELD_VAR[crop])
    ys = sorted(k for k in s if k <= year)[-n:]
    return float(np.mean([s[k] for k in ys])) if len(ys) >= 3 else None


def typical_x(crop: str, response: dict, woj_teryt: str | None = None) -> float:
    """Typical relative deficit behind the voivodeship's yields: its own mean from the fit when the
    voivodeship was one of the fit regions, else the pooled mean."""
    from .crops import VOIVODESHIPS
    r = response.get(crop, {})
    name = VOIVODESHIPS.get(str(woj_teryt)[:2]) if woj_teryt else None
    return r.get("x_mean_by_region", {}).get(name, r.get("x_mean", 0.15))


# --- per-hectare money ----------------------------------------------------------------------
def yields(x: np.ndarray, ym: float, ky: float) -> np.ndarray:
    return ym * np.clip(1 - ky * np.asarray(x, float), 0, 1)


def parcel_yields(x_base: np.ndarray, x: np.ndarray, typical: float, x_region: float, k_level: float,
                  ky: float) -> np.ndarray:
    """Yield [dt/ha] per season with an option that turns the rainfed deficit x_base into x.

    Level: the parcel's rainfed yield is the voivodeship's typical yield moved by the GUS-fitted
    response (k_level) for how much drier or wetter the parcel is than the region, so levels stay
    consistent with GUS yields (a well-watered loess parcel is not 40 % above the regional mean).
    Response: the option's effect uses the (uncertain) Ky of the low / central / high variant on the
    change of deficit, scaled by that variant's water-unlimited yield Ym = typical / (1 - ky x_region)
    (a steeper response implies a higher Ym behind the same regional yields), and capped at Ym."""
    x_base, x = np.asarray(x_base, float), np.asarray(x, float)
    ym = typical / max(1 - ky * x_region, 0.3)
    level = typical * (1 - k_level * (x_base - x_region))
    return np.clip(level + ym * ky * (x_base - x), 0, max(ym, float(np.max(level, initial=0))))


def margin(y_dt: np.ndarray, crop: str, price: float, a: "Assumptions | None" = None) -> np.ndarray:
    """Gross margin with area payments ('nadwyżka bezpośrednia z dopłatami', as in ODR budgets):
    before fixed costs, land and own labour."""
    c = CROPS[crop]
    return y_dt * (price - c["per_dt_zl"]) - c["direct_zl_ha"] + (a or A0).subsidy_zl_ha


def potential_yield(crop: str, typical_yield: float, x_typical: float, ky: float) -> float:
    """Water-unlimited yield Ym from a typical (trend / farmer's own) yield and its typical deficit."""
    return typical_yield / max(1 - ky * x_typical, 0.3)


def annuity(capex: float, rate: float, years: int) -> float:
    return capex * rate / (1 - (1 + rate) ** -years) if rate > 0 else capex / years


def npv(flows: list[float], rate: float) -> float:
    return float(sum(f / (1 + rate) ** t for t, f in enumerate(flows)))


# --- irrigation set --------------------------------------------------------------------------
def irrigation_capacity_ha(a: Assumptions = A0) -> float:
    """Area one machine keeps up with at peak demand: A = Q h Ea / (10 ETc)."""
    return a.flow_m3h * a.hours_per_day * a.efficiency / (10 * a.peak_etc_mm_d)


def irrigation_costs(area_ha: float, a: Assumptions = A0) -> dict:
    """Capital cost of one hose-reel set (scaled by number of machines) and running cost per m3."""
    n_mach = max(1, math.ceil(area_ha / irrigation_capacity_ha(a)))
    equip = n_mach * (a.reel_zl + a.pump_zl) + a.mains_zl
    well = (a.well_depth_m * a.well_zl_per_m + a.hydrogeo_doc_zl) * n_mach
    capex = (equip + well + a.permit_zl) * (1 - a.grant_share)
    kwh_m3 = a.head_m / (367 * a.pump_eff)               # shaft energy per m3
    energy_zl_m3 = (kwh_m3 * a.diesel_l_per_kwh * a.diesel_zl_l if a.energy == "diesel"
                    else kwh_m3 / 0.9 * a.electricity_zl_kwh)
    ann = (annuity(equip * (1 - a.grant_share), a.discount_rate, a.life_reel_y)
           + annuity((well + a.permit_zl) * (1 - a.grant_share), a.discount_rate, a.life_well_y))
    maint = a.maintenance_share * equip
    tractor_zl_m3 = a.tractor_zl_h / a.flow_m3h if a.energy == "diesel" else 0.0
    return {"machines": n_mach, "capex_zl": round(capex), "capex_zl_ha": round(capex / area_ha),
            "tractor_zl_m3": round(tractor_zl_m3, 2),
            "annuity_zl_ha_year": round(ann / area_ha), "maintenance_zl_ha_year": round(maint / area_ha),
            "energy_kwh_m3": round(kwh_m3, 3), "energy_zl_m3": round(energy_zl_m3, 2),
            "water_fee_zl_m3": a.water_fee_zl_m3,
            "variable_zl_m3": round(energy_zl_m3 + a.water_fee_zl_m3 + tractor_zl_m3, 2),
            "capacity_ha_per_machine": round(irrigation_capacity_ha(a), 1)}


@dataclass
class Case:
    """Year-by-year result of one option on one parcel (per hectare)."""
    name: str
    years: list[int]
    yield_dt: list[float]
    margin_zl: list[float]
    extra_cost_zl: list[float] = field(default_factory=list)   # running cost of the option
    water_m3: list[float] = field(default_factory=list)


def evaluate_investment(base: Case, option: Case, capex_zl_ha: float, annuity_zl_ha: float,
                        maintenance_zl_ha: float = 0.0, a: Assumptions = A0) -> dict:
    """Gain per hectare and year = option margin - its running costs - base margin; each historical
    season is one weather scenario. Net = gain - maintenance - capital annuity (capex spread over the
    equipment life at the discount rate). NPV = present value of the mean net over the horizon (and
    of the 10 / 90 % year), i.e. 0 means the investment just earns the discount rate."""
    gm_b, gm_o = np.array(base.margin_zl), np.array(option.margin_zl)
    run = np.array(option.extra_cost_zl or [0.0] * len(gm_o))
    gain = gm_o - run - gm_b
    net = gain - maintenance_zl_ha - annuity_zl_ha
    pv = sum(1 / (1 + a.discount_rate) ** t for t in range(1, a.years_horizon + 1))
    cash = float(gain.mean()) - maintenance_zl_ha
    return {
        "option": option.name,
        "capex_zl_ha": round(capex_zl_ha),
        "mean_gain_before_capital_zl_ha": round(float(gain.mean())),
        "mean_net_gain_zl_ha": round(float(net.mean())),
        "years_paying_off": int((net > 0).sum()), "n_years": len(net),
        "worst_year": {"year": base.years[int(net.argmin())], "zl_ha": round(float(net.min()))},
        "best_year": {"year": base.years[int(net.argmax())], "zl_ha": round(float(net.max()))},
        "npv_zl_ha": round(pv * float(net.mean())),
        "npv_p10_zl_ha": round(pv * float(np.percentile(net, 10))),
        "npv_p90_zl_ha": round(pv * float(np.percentile(net, 90))),
        "payback_years": round(capex_zl_ha / cash, 1) if cash > 0 and capex_zl_ha / cash <= 50 else None,
        "by_year": [{"year": y, "gain_zl_ha": round(float(g)), "net_zl_ha": round(float(n))}
                    for y, g, n in zip(base.years, gain, net)],
    }


def break_even_price(base: Case, option: Case, crop: str, fixed_zl_ha_year: float) -> float | None:
    """Crop price (zł/dt) at which the option's mean net gain is zero."""
    dy = float(np.mean(np.array(option.yield_dt) - np.array(base.yield_dt)))
    if dy <= 0:
        return None
    run = float(np.mean(option.extra_cost_zl or [0.0]))
    return round((fixed_zl_ha_year + run) / dy + CROPS[crop]["per_dt_zl"], 1)


def to_dict(c: Case) -> dict:
    return asdict(c)
