"""Physics-based (SWAP 4 + WOFOST) simulation for one parcel, with a figure.

    uv run python swap_parcel.py 260305_5.0022.271/2 --season 2025

Data per parcel (all open, cached):
  ULDK geometry -> soil-map WMS (complex, soil type) -> SoilGrids+Rosetta van Genuchten
  layers 0-200 cm -> ARiMR declared crop -> IMGW weather (3 nearest stations, IDW)
Model: Richards equation (SWAP), free drainage at 2 m (deep loess, no shallow
groundwater), WOFOST winter wheat (Winter_wheat_104) sown in autumn.
"""
from __future__ import annotations

import argparse
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

from dzialki import soilhydro, sources, swapweather

TO_WGS = Transformer.from_crs(2180, 4326, always_xy=True)
STATIONS = {566: ("Kraków-Balice", 50.078, 19.785), 570: ("Kielce-Suków", 50.810, 20.700),
            575: ("Tarnów", 50.030, 20.981), 560: ("Katowice", 50.241, 19.033),
            580: ("Rzeszów-Jasionka", 50.114, 22.042)}
OUT = Path("data/swap")


def km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


# ---------------------------------------------------------------- data
PRESETS = {
    "lit": {"soil": "map_hypres", "rdc": 200, "hlim3h": -8000, "hlim3l": -10000},
    "legacy": {"rdc": 120, "hlim3h": -500, "hlim3l": -900},
}


def map_texture_profile(d: dict):
    """SoilGrids layer geometry, texture replaced by the 1:5000 soil-map texture at each depth,
    hydraulics from HYPRES class PTFs (as the best COBORU variant, which used the trial's soil class).
    Falls back to the SoilGrids profile when the soil map has no texture here."""
    from dzialki import drought as dr
    import coboru_validate as cv
    soil = d.get("soil") or {}
    layers = dr.profile_from_soil_map(soil.get("textures"), soil.get("markers"))
    prof = d["profile"].copy()
    if not layers:
        print("  soil map has no texture here: HYPRES on SoilGrids texture")
        return cv.hypres_profile(prof)
    for i, r in prof.iterrows():
        mid = (r.top_cm + r.bot_cm) / 2
        t = next((t for t, a_, b_ in layers if a_ <= mid < b_), layers[-1][0])
        if t == "org":
            continue
        sa, si, cl, bd, cf = dr.TEXTURE[t]
        prof.loc[i, ["sand", "silt", "clay", "bdod", "cfvo"]] = [sa, si, cl, bd + (0.1 if r.top_cm >= 30 else 0.0), cf]
    return cv.hypres_profile(prof)


def gather(parcel_id: str, season: int, measured: bool = True) -> dict:
    t0 = time.time()
    rows = sources._uldk({"request": "GetParcelById", "id": parcel_id,
                          "result": "geom_wkt", "srid": "2180"})
    from shapely import wkt
    geom = wkt.loads(rows[0].split(";", 1)[1])
    rp = geom.representative_point()
    lon, lat = TO_WGS.transform(rp.x, rp.y)
    near = sorted(STATIONS.items(), key=lambda s: km(lat, lon, s[1][1], s[1][2]))[:3]
    st_w = [(c, 1 / max(km(lat, lon, la, lo), 1) ** 2) for c, (_, la, lo) in near]

    with ThreadPoolExecutor(4) as ex:
        f_soil = ex.submit(sources.soil_at, rp.x, rp.y)
        f_prof = ex.submit(soilhydro.profiles_for_points, [lon], [lat], 0.004)
        f_met = ex.submit(swapweather.weather_for_swap, st_w, [season - 1, season], lat, measured)
        try:
            from dzialki.crops import crop_for_parcels
            from shapely.geometry import mapping
            from shapely.ops import transform
            feat = [{"type": "Feature", "geometry": mapping(transform(TO_WGS.transform, geom)),
                     "properties": {"parcel_id": parcel_id}}]
            f_crop = ex.submit(crop_for_parcels, feat, season)
        except ImportError:
            f_crop = None
        soil, prof, met = f_soil.result(), f_prof.result(), f_met.result()
        crop = f_crop.result() if f_crop else None
    crop_name = crop.iloc[0].crop_en if crop is not None and len(crop) else "unknown"
    return {"parcel_id": parcel_id, "geom": geom, "lon": lon, "lat": lat, "soil": soil,
            "profile": prof, "met": met, "crop": crop_name,
            "stations": [STATIONS[c][0] for c, _ in near], "t_data": time.time() - t0}


# ---------------------------------------------------------------- model
def build_model(d: dict, season: int, alt=250.0, sowing: date | None = None,
                harvest: date | None = None, variety: str = "Winter_wheat_104",
                tsum1_add: float = 0.0, rdc: float = 120.0, hlim3h: float = -500.0, hlim3l: float = -900.0,
                gwl: float | None = None, tsum2_add: float = 0.0):
    import pyswap as psp
    from pyswap.core.defaults import VALIDATIONRULES
    from pyswap.db import WOFOSTCropDB

    # pySWAP 0.3.9 bug: rule for idsl=2 names the SWAP alias 'verntb', but the
    # field is stored as 'vernrtb', so vernalisation (winter crops) never validates.
    for cls_rules in VALIDATIONRULES.values():
        for sw in cls_rules.values():
            for k, req in list(sw.items()) if isinstance(sw, dict) else []:
                if isinstance(req, list) and "verntb" in req:
                    sw[k] = ["vernrtb" if r == "verntb" else r for r in req]
    # ...and it writes the table as VERNTB while SWAP 4.2 reads VERNRTB.
    CF = psp.components.crop.CropFile
    if not getattr(CF, "_vern_patched", False):
        _orig = CF.crp.fget
        CF.crp = property(lambda self: re.sub(r"\bVERNTB\b", "VERNRTB", _orig(self)))
        CF._vern_patched = True

    ml = psp.Model()
    ml.metadata = psp.components.Metadata(author="dzialki", institution="-", email="-",
                                          project=d["parcel_id"], swap_ver="4.2")
    tstart, tend = date(season - 1, 8, 1), date(season, 8, 31)
    ml.generalsettings = psp.components.simsettings.GeneralSettings(
        tstart=tstart.isoformat(), tend=tend.isoformat(),
        extensions=["csv", "csv_tz"], nprintday=1, swerror=1, swscre=0, swmonth=0, period=1, swres=0, swodat=0,
        swyrvar=0, datefix="31 12",
        inlist_csv=["rain", "interc", "runoff", "epot", "eact", "tpot", "tact", "qbottom",
                    "dstor", "dvs", "lai", "rd", "cpwso", "cwso", "cpwdm", "cwdm"],
        inlist_csv_tz=["WC", "H"])

    met = d["met"].loc[str(tstart):str(tend)]
    content = pd.DataFrame({
        "Station": "'imgw'", "DD": met.index.day, "MM": met.index.month, "YYYY": met.index.year,
        "Rad": met.RAD.round(0).values, "Tmin": met.TMIN.values, "Tmax": met.TMAX.values,
        "Hum": met.HUM.values, "Wind": met.WIND.values, "Rain": met.RAIN.values,
        "ETref": met.ETref.values, "Wet": 0.0})
    ml.meteorology = psp.components.meteorology.Meteorology(
        meteo_location=psp.gis.Location(lat=round(d["lat"], 2), lon=round(d["lon"], 2), alt=alt),
        swetr=0, swdivide=1, swmetdetail=0, altw=10.0, angstroma=0.25, angstromb=0.5,
        metfile=psp.components.meteorology.MetFile(metfil="imgw.met", content=content))

    # --- crop: WOFOST winter wheat
    db = WOFOSTCropDB()
    variety = db.load_crop_file("wheat").get_variety(variety)
    dev = psp.components.crop.CropDevelopmentSettingsWOFOST(
        wofost_variety=variety, swcf=2,
        chtb=psp.components.crop.CHTB.create({"DVS": [0.0, 1.0, 2.0], "CH": [1.0, 90.0, 90.0]}),
        idsl=2, albedo=0.23, laiem=0.0007, ssa=0.0, kdif=0.6, rsc=70.0, rsw=0.0, kdir=0.75,
        eff=0.45, swrd=2, rdc=float(rdc), swdmi2rd=1,
        rdctb=psp.components.crop.RDCTB.create({"RRD": [0.0, 1.0], "RDENS": [1.0, 0.0]}))
    dev.update_from_wofost()
    if tsum1_add:
        dev.tsum1 = float(dev.tsum1) + tsum1_add       # later flowering (observed heading dates)
    if tsum2_add:
        dev.tsum2 = float(dev.tsum2) + tsum2_add       # keep maturity date (observed ripening)
    wheat = psp.components.crop.CropFile(
        name="wwheat",
        prep=psp.components.crop.Preparation(swprep=0, swsow=0, swgerm=0, dvsend=2.0, swharv=0),
        cropdev_settings=dev,
        oxygenstress=psp.components.crop.OxygenStress(
            swoxygen=1, swwrtnonox=0, aeratecrit=0.5, hlim1=-10.0, hlim2u=-25.0, hlim2l=-25.0),
        droughtstress=psp.components.crop.DroughtStress(
            swdrought=1, hlim3h=float(hlim3h), hlim3l=float(hlim3l), hlim4=-16000.0, adcrh=0.5, adcrl=0.1),
        interception=psp.components.crop.Interception(swinter=1, cofab=0.25),
        scheduledirrigation=psp.components.irrigation.ScheduledIrrigation(schedule=0))
    ml.crop = psp.components.crop.Crop(
        swcrop=1, rds=200.0,
        croprotation=psp.components.crop.CROPROTATION.create({
            "CROPSTART": [sowing or date(season - 1, 10, 10)],
            "CROPEND": [harvest or date(season, 8, 15)],
            "CROPFIL": ["'wwheat'"], "CROPTYPE": [2]}),
        cropfiles={"wwheat": wheat})

    # --- soil: 6 SoilGrids/Rosetta layers, 0-200 cm, free drainage at the bottom
    p = d["profile"].sort_values("top_cm").reset_index(drop=True)
    thick = (p.bot_cm - p.top_cm).tolist()           # 5,10,15,30,40,100
    hcomp = [1.0, 1.0, 2.5, 5.0, 5.0, 10.0]
    ml.soilprofile = psp.components.soilwater.SoilProfile(
        swsophy=0, swhyst=0, tau=0.2, swmacro=0,
        soilprofile=psp.components.soilwater.SOILPROFILE.create({
            "ISUBLAY": list(range(1, 7)), "ISOILLAY": list(range(1, 7)),
            "HSUBLAY": thick, "HCOMP": hcomp,
            "NCOMP": [int(round(t / h)) for t, h in zip(thick, hcomp)]}),
        soilhydrfunc=psp.components.soilwater.SOILHYDRFUNC.create({
            "ORES": p.theta_r.round(4).tolist(), "OSAT": p.theta_s.round(4).tolist(),
            "ALFA": p.alpha_1_cm.round(5).tolist(), "NPAR": p.n.round(4).tolist(),
            "KSATFIT": p.ks_cm_d.round(3).tolist(), "LEXP": p.l_mualem.round(3).tolist(),
            "ALFAW": (2 * p.alpha_1_cm).round(5).tolist(), "H_ENPR": [0.0] * 6,
            "KSATEXM": p.ks_cm_d.round(3).tolist(), "BDENS": (p.bdod * 1000).round(0).tolist()}))
    ml.soilmoisture = psp.components.soilwater.SoilMoisture(swinco=2, gwli=float(gwl) if gwl else -300.0)
    ml.surfaceflow = psp.components.soilwater.SurfaceFlow(
        swpondmx=0, pondmx=0.2, rsro=0.5, rsroexp=1.0, swrunon=0)
    ml.evaporation = psp.components.soilwater.Evaporation(
        cfevappond=1.25, swcfbs=0, rsoil=30.0, swredu=1, cofredbl=0.35, rsigni=0.5)
    ml.lateraldrainage = psp.components.drainage.Drainage(swdra=0)
    if gwl:   # prescribed (constant) groundwater level, cm below surface (negative)
        ml.bottomboundary = psp.components.boundary.BottomBoundary(
            swbbcfile=0, swbotb=1, gwlevel=psp.components.tables.GWLEVEL.create(
                {"DATE1": [tstart, tend], "GWLEVEL": [float(gwl), float(gwl)]}))
    else:     # free drainage (deep groundwater)
        ml.bottomboundary = psp.components.boundary.BottomBoundary(swbbcfile=0, swbotb=7)
    return ml


# ---------------------------------------------------------------- figure
def figure(d, res, season, png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    c = res.csv.copy()
    c.columns = [x.lower() for x in c.columns]
    c.index = pd.to_datetime(c.index)
    tz = res.csv_tz.reset_index()
    tz.columns = [x.lower() for x in tz.columns]
    s0 = pd.Timestamp(season - 1, 10, 1)
    c = c.loc[s0:]
    tz["date"] = pd.to_datetime(tz["date"]); tz["depth"] = tz["depth"].astype(float)
    tz = tz[tz.date >= s0]

    fig, ax = plt.subplots(4, 1, figsize=(11, 13), sharex=True,
                           gridspec_kw={"height_ratios": [1.1, 1.6, 1.0, 1.1]})
    fig.subplots_adjust(hspace=0.12, top=0.90, bottom=0.05, left=0.09, right=0.88)

    # 1. water balance
    a = ax[0]
    a.bar(c.index, c.rain * 10, width=1.0, color="#4C78A8", label="rain [mm/d]")
    a.set_ylabel("rain [mm/d]")
    b = a.twinx()
    b.plot(c.index, (c.tpot * 10).cumsum(), color="#54A24B", ls="--", label="potential transpiration")
    b.plot(c.index, (c.tact * 10).cumsum(), color="#54A24B", label="actual transpiration")
    b.plot(c.index, (c.qbottom.abs() * 10).cumsum(), color="#9D755D", label="drainage below 2 m")
    b.set_ylabel("cumulative [mm]")
    h1, l1 = a.get_legend_handles_labels(); h2, l2 = b.get_legend_handles_labels()
    a.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8, ncol=2, frameon=False)
    a.set_title("Water balance", loc="left", fontsize=10)

    # 2. soil water content over depth and time
    a = ax[1]
    pv = tz.pivot_table(index="depth", columns="date", values="wc")
    x = mdates.date2num(pv.columns.to_pydatetime())
    im = a.pcolormesh(x, pv.index.values, pv.values, shading="auto", cmap="YlGnBu", vmin=0.12, vmax=0.42)
    a.plot(c.index, -c.rd if "rd" in c else [], color="#E45756", lw=1.5, label="root depth")
    a.set_ylabel("depth [cm]")
    a.legend(loc="lower left", fontsize=8, frameon=False)
    cax = fig.add_axes([0.895, 0.53, 0.015, 0.2])
    fig.colorbar(im, cax=cax, label="water content θ [m³/m³]")
    a.set_title("Soil water content, 0-200 cm (Richards equation)", loc="left", fontsize=10)

    # 3. stress
    a = ax[2]
    ratio = (c.tact / c.tpot.where(c.tpot > 0.005)).clip(0, 1)  # only days with real demand (>0.05 mm)
    a.fill_between(c.index, 1, ratio.fillna(1), color="#F58518", alpha=0.5, label="transpiration deficit")
    a.plot(c.index, ratio, color="#F58518")
    a.set_ylim(0, 1.05); a.set_ylabel("Tact / Tpot")
    b = a.twinx(); b.plot(c.index, c.lai, color="#54A24B", label="LAI"); b.set_ylabel("LAI [m²/m²]")
    a.legend(loc="lower left", fontsize=8, frameon=False)
    a.set_title("Crop water stress and leaf area", loc="left", fontsize=10)

    # 4. grain yield
    a = ax[3]
    a.plot(c.index, c.cpwso / 1000, color="#B279A2", ls="--", label="potential (no water stress)")
    a.plot(c.index, c.cwso / 1000, color="#B279A2", label="water-limited (simulated)")
    a.set_ylabel("grain dry matter [t/ha]")
    a.legend(loc="upper left", fontsize=8, frameon=False)
    a.set_title("Winter wheat grain (WOFOST)", loc="left", fontsize=10)
    a.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))

    yp, ya = c.cpwso.max() / 1000, c.cwso.max() / 1000
    tp, ta = (c.tpot * 10).sum(), (c.tact * 10).sum()
    soil = d["soil"] or {}
    fig.suptitle(
        f"Parcel {d['parcel_id']} — SWAP 4 + WOFOST, season {season}\n"
        f"{d['geom'].area/1e4:.2f} ha · soil complex {soil.get('kompleks')} · type {soil.get('typ')} on "
        f"{soil.get('podloze')} · declared crop: {d['crop']} · SIMULATED: winter wheat · weather: {', '.join(d['stations'])} "
        f"(humidity & wind measured on {d['met_measured_pct']:.0f}% of days)\n"
        f"Grain yield: potential {yp:.1f} t/ha, water-limited {ya:.1f} t/ha  ·  "
        f"transpiration {ta:.0f} of {tp:.0f} mm  ·  rain {(c.rain*10).sum():.0f} mm",
        fontsize=10.5, x=0.09, ha="left")
    fig.savefig(png, dpi=130)
    return {"yield_potential_t_ha": yp, "yield_water_limited_t_ha": ya,
            "tpot_mm": tp, "tact_mm": ta}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parcel_id", nargs="?", default="260305_5.0022.271/2")
    ap.add_argument("--season", type=int, default=2025)
    ap.add_argument("--weather", choices=["measured", "estimated"], default="measured",
                    help="humidity & wind from IMGW hourly data, or FAO-56 estimates")
    ap.add_argument("--preset", choices=list(PRESETS), default="lit",
                    help="lit = best literature setup on COBORU (lit_tests H6: map texture -> HYPRES, "
                         "Taylor & Ashcroft h3 -8000/-10000 cm, 200 cm roots; RMSE 31.2 vs 23.5 site-mean "
                         "baseline, i.e. still worse than the baseline); legacy = SoilGrids+Rosetta, h3 -500/-900")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    d = gather(a.parcel_id, a.season, measured=a.weather == "measured")
    if d["crop"] not in ("winter wheat", "unknown"):
        print(f"WARNING: declared crop is '{d['crop']}', but only winter wheat (WOFOST Winter_wheat_104) "
              f"is simulated; results describe a hypothetical wheat crop on this parcel.")
    m = d["met"].loc[f"{a.season-1}-08-01":f"{a.season}-08-31"]
    d["met_measured_pct"] = 100 * ((m.SRC_HUM == "measured") & (m.SRC_WIND == "measured")).mean()
    t1 = time.time()
    p = PRESETS[a.preset]
    if p.get("soil") == "map_hypres":
        d["profile"] = map_texture_profile(d)
    ml = build_model(d, a.season, **{k: v for k, v in p.items() if k != "soil"})
    res = ml.run(str(OUT))
    t2 = time.time()
    png = OUT / f"{a.parcel_id.replace('/', '_')}_{a.season}_{a.weather}.png"
    stats = figure(d, res, a.season, png)
    print(f"data {d['t_data']:.1f} s | SWAP {t2-t1:.1f} s | figure {time.time()-t2:.1f} s")
    print({k: round(v, 2) for k, v in stats.items()}, "->", png)


if __name__ == "__main__":
    main()
