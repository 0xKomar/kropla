"""Validate SWAP + WOFOST winter wheat against COBORU variety-trial yields (2016-2025).

    uv run --no-sync python coboru_validate.py              # run all site-years, then report
    uv run --no-sync python coboru_validate.py --report     # report only (cached runs)

Labels: COBORU PDO trial means (all varieties) per site-year at a1 (standard) and
a2 (intensive) input level, sowing/harvest/heading dates.
Model per site-year: SoilGrids+Rosetta soil (0-200 cm) at the trial village, measured
IMGW weather (3 nearest stations; daily T/rain/sunshine + hourly humidity/wind),
actual sowing date, WOFOST Winter_wheat_104, free drainage.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path("data/coboru")
# manual location fixes: parsed site name -> (UUG query, voivodeship)
OVERRIDE = {
    "DANKO HR ZHR O/ Laski": ("Laski", "mazowieckie", "grójecki"),
    "IHAR Radzików": ("Radzików", "mazowieckie", None), "/ Radzików": ("Radzików", "mazowieckie", None),
    "ZDOO Kawęczyn/ Radzików": ("Radzików", "mazowieckie", None),
    "ZDOO Kawęczyn / Radzików": ("Radzików", "mazowieckie", None),
    "ZDOO Kawęczyn / pole Radzików": ("Radzików", "mazowieckie", None),
    "MODR O/Poświętne": ("Poświętne", "mazowieckie", "płoński"),
    "MODR Warszawa o/Poświętne": ("Poświętne", "mazowieckie", "płoński"),
    "PODR Boguchwała": ("Boguchwała", "podkarpackie", None),
    "SDOO Cicibór": ("Cicibór Duży", "lubelskie", None),
    "SHR Palikije": ("Palikije Pierwsze", "lubelskie", None),
    "SBD Swojczyce": ("Wrocław", "dolnośląskie", None),
    "UP Wrocław RZD Swojczyce": ("Wrocław", "dolnośląskie", None),
    "UP Wrocław SBD Swojczyce": ("Wrocław", "dolnośląskie", None),
    "ZDOO Śrem Wójtostwo": ("Wójtostwo", "wielkopolskie", "śremski"),
    "Śrem Wójtostwo": ("Wójtostwo", "wielkopolskie", "śremski"),
    "Jelcz- Laskowice": ("Jelcz-Laskowice", "dolnośląskie", None),
}
GARBLED = {"Dębina Karzniczka", "HR Strzelce DANKO ZHR Choryń", "Kobierzyce Kondratowice",
           "Kobierzyce Kondratowice Pawłowice", "Miejscowość Kobierzyce Kondratowice",
           "PHR Tulce SHR Nagradowice", "Tomaszów Krościna Bolesławie Zybiszów Mała cki",
           "ZDOO Wrócikowo Rychliki pow. Olsztyn", "pow. Elbląg", "Chrząstowo Głębokie",
           "Jelcz-Laskowice Krościna Mała", "SDOO Seroczyn Kawęczyn"}


def labelled_sites() -> pd.DataFrame:
    from dzialki import coboru
    df = pd.read_csv("data/raw/coboru/sites_parsed.csv", parse_dates=["sowing", "harvest", "heading_a1", "wax_a1"])
    df["code"] = df.report.str.split("_").str[0].astype(str)
    df = df[df.site.notna() & ~df.site.isin(GARBLED)].copy()
    locs = {}
    for (site, code), g in df.groupby(["site", "code"]):
        if site in OVERRIDE:
            q, voiv, county = OVERRIDE[site]
            loc = coboru.geocode(q, county, voiv)
        else:
            pw = g.powiat.dropna()
            loc = coboru.geocode(site, pw.iloc[0] if len(pw) else None, coboru.VOIV[code])
        locs[(site, code)] = loc
    df["lat"] = [locs[(s, c)]["lat"] if locs[(s, c)] else np.nan for s, c in zip(df.site, df.code)]
    df["lon"] = [locs[(s, c)]["lon"] if locs[(s, c)] else np.nan for s, c in zip(df.site, df.code)]
    df["loc"] = [locs[(s, c)]["match"] if locs[(s, c)] else None for s, c in zip(df.site, df.code)]
    return df[df.lat.notna() & df.sowing.notna()].reset_index(drop=True)


def village_soil(soilhydro, lat, lon, r_km=1.5):
    """Median soil profile of valid SoilGrids cells within ~r_km of the village
    (village centres are masked as built-up; trial fields lie around them)."""
    dl = r_km / 111; dn = r_km / (111 * np.cos(np.radians(lat)))
    offs = [(i, j) for i in (-1, -0.5, 0, 0.5, 1) for j in (-1, -0.5, 0, 0.5, 1)]
    lons = [lon + j * dn for i, j in offs]; lats = [lat + i * dl for i, j in offs]
    t = soilhydro.profiles_for_points(lons, lats, pad=0.01)
    ok = t.groupby("pt").theta_s.apply(lambda x: x.notna().all())
    t = t[t.pt.isin(ok[ok].index)]
    if t.empty:
        return None
    num = [c for c in t.columns if c not in ("pt", "depth", "top_cm", "bot_cm")]
    prof = t.groupby(["depth", "top_cm", "bot_cm"], sort=False)[num].median().reset_index()
    prof["n_cells"] = int(ok.sum())
    return prof.sort_values("top_cm").reset_index(drop=True)


# Typical texture per Polish soil-quality class of arable land (sand, silt, clay %, bulk density).
# ASSUMPTION used to test whether the reported field class beats 250 m SoilGrids:
# I-II deep loess / chernozem-like, IIIa-b loams, IVa-b light loams / loamy sands, V-VI sands.
CLASS_TEXTURE = {"I": (10, 65, 25, 1.35), "II": (15, 63, 22, 1.40), "IIIA": (30, 50, 20, 1.45),
                 "IIIB": (45, 38, 17, 1.50), "IVA": (60, 28, 12, 1.55), "IVB": (70, 22, 8, 1.58),
                 "V": (82, 12, 6, 1.60), "VI": (90, 6, 4, 1.62)}


def norm_class(k) -> str | None:
    if not isinstance(k, str):
        return None
    k = k.upper().replace(" ", "").replace("Ⅲ", "III")
    k = {"III": "IIIA", "IV": "IVA"}.get(k, k)
    return k if k in CLASS_TEXTURE else None


def class_soil(soilhydro, klasa):
    """6-layer van Genuchten profile from the reported soil class (subsoil +0.1 g/cm3 denser)."""
    k = norm_class(klasa)
    if k is None:
        return None
    sa, si, cl, bd = CLASS_TEXTURE[k]
    rows = [{"pt": 0, "depth": d, "top_cm": t, "bot_cm": b, "sand": sa, "silt": si, "clay": cl,
             "bdod": bd + (0.1 if t >= 30 else 0.0), "cfvo": 0.0, "soc": 15.0 if t < 30 else 4.0}
            for d, t, b in soilhydro.DEPTHS]
    return soilhydro.van_genuchten(pd.DataFrame(rows))


def simulate(row: dict, variant: dict | None = None) -> dict:
    """One site-year (runs in a worker process). variant = crop/soil-water parameters."""
    variant = variant or {}
    vname = "_".join(f"{k}{v}" for k, v in sorted(variant.items())) or "base"
    import contextlib, io, warnings
    warnings.filterwarnings("ignore")
    from dzialki import soilhydro, swapweather
    from dzialki.stations import nearest
    import swap_parcel as sp
    yr = int(row["year"])
    key = OUT / "runs" / vname / f"{row['loc'].split(' (')[0]}_{yr}.json".replace("/", "_")
    if key.exists():
        return json.loads(key.read_text())
    lat, lon = row["lat"], row["lon"]
    import pickle
    inp = OUT / "inputs" / f"{row['loc'].split(' (')[0]}_{yr}.pkl".replace("/", "_")
    if inp.exists():                                   # soil + weather identical for all variants
        prof, met = pickle.loads(inp.read_bytes())
    else:
        prof = village_soil(soilhydro, lat, lon)
        met = (swapweather.weather_for_swap(nearest(lat, lon, 3), [yr - 1, yr], lat, measured=True)
               if prof is not None else None)
        inp.parent.mkdir(parents=True, exist_ok=True)
        inp.write_bytes(pickle.dumps((prof, met)))
    model_kw = {k: v for k, v in variant.items() if k != "soil"}
    if variant.get("gwl") in ("fan", "head"):          # site-specific water table
        from dzialki import groundwater
        if variant["gwl"] == "fan":
            wtd = float(groundwater.wtd_at([lon], [lat])[0])
        else:                                          # head model: LiDAR z + Fan + nearby wells
            from pyproj import Transformer
            e_, n_ = Transformer.from_crs(4326, 2180, always_xy=True).transform(lon, lat)
            wtd = float(groundwater.wtd_head_model([e_], [n_])[0])
        model_kw["gwl"] = (-max(wtd * 100, 80.0) if wtd <= 2.0 else -200.0 if wtd <= 4.0 else None)
        row = {**row, "fan_wtd_m": wtd}
    if variant.get("soil") == "class":
        prof = class_soil(soilhydro, row.get("klasa"))
    if prof is None:
        res = {**row, "error": "no soil data"}
    else:
        import unicodedata
        ascii_id = unicodedata.normalize("NFKD", row["loc"]).encode("ascii", "ignore").decode()[:40]
        d = {"parcel_id": ascii_id, "lat": lat, "lon": lon, "profile": prof, "met": met}
        sow = pd.Timestamp(row["sowing"]).date()
        hv = pd.Timestamp(row["harvest"]).date() if pd.notna(row["harvest"]) else date(yr, 8, 20)
        hv = max(hv, date(yr, 7, 25))
        ml = sp.build_model(d, yr, sowing=sow, harvest=hv, **model_kw)
        tmp = OUT / "tmp"; tmp.mkdir(parents=True, exist_ok=True)
        with contextlib.redirect_stdout(io.StringIO()):
            r = ml.run(tempfile.mkdtemp(dir=tmp), silence_warnings=True)
        c = r.csv.copy(); c.columns = [x.lower() for x in c.columns]; c.index = pd.to_datetime(c.index)
        season = c.loc[str(sow):str(hv)]
        anth = season.index[season.dvs >= 1.0]
        mat = season.index[season.dvs >= 2.0]
        res = {**row,
               "sim_grain_wl_kg_dm": float(season.cwso.max()), "sim_grain_pot_kg_dm": float(season.cpwso.max()),
               "sim_tact_mm": float(season.tact.sum() * 10), "sim_tpot_mm": float(season.tpot.sum() * 10),
               "sim_anthesis": str(anth[0].date()) if len(anth) else None,
               "sim_maturity": str(mat[0].date()) if len(mat) else None,
               "awc_0_100_mm": float(prof[prof.bot_cm <= 100].awc_mm.sum())}
    res["variant"] = vname
    res = {k: (str(v) if isinstance(v, (pd.Timestamp, date)) else v) for k, v in res.items()}
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_text(json.dumps(res, default=str))
    return res


def report(df: pd.DataFrame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = df[df.get("error").isna()] if "error" in df else df
    d = d.copy()
    # simulated grain dry matter (kg/ha) -> dt/ha at 14 % moisture, the basis of reported yields
    d["sim_wl_dt"] = d.sim_grain_wl_kg_dm / 0.86 / 100
    d["sim_pot_dt"] = d.sim_grain_pot_kg_dm / 0.86 / 100
    for c in ("heading_a1", "sim_anthesis"):
        d[c] = pd.to_datetime(d[c])
    d["anthesis_err_d"] = (d.sim_anthesis - (d.heading_a1 + pd.Timedelta(days=7))).dt.days  # anthesis ≈ heading + 7 d

    def stats(obs, sim):
        ok = obs.notna() & sim.notna()
        o, s = obs[ok], sim[ok]
        return {"n": int(ok.sum()), "bias": round(float((s - o).mean()), 1),
                "rmse": round(float(np.sqrt(((s - o) ** 2).mean())), 1), "r": round(float(o.corr(s)), 2)}

    # anomalies within site: does the model capture good vs bad years at the same site?
    for c in ("yield_a2", "yield_a1", "sim_wl_dt"):
        d[c + "_anom"] = d[c] - d.groupby("loc")[c].transform("mean")
    multi = d.groupby("loc").year.transform("size") >= 4
    out = {
        "site_years": int(len(d)), "sites": int(d["loc"].nunique()),
        "yield_a2_vs_sim_water_limited": stats(d.yield_a2, d.sim_wl_dt),
        "yield_a1_vs_sim_water_limited": stats(d.yield_a1, d.sim_wl_dt),
        "within_site_anomaly_r_a2": stats(d[multi].yield_a2_anom, d[multi].sim_wl_dt_anom)["r"],
        "between_site_r_a2": round(float(d.groupby("loc").yield_a2.mean().corr(d.groupby("loc").sim_wl_dt.mean())), 2),
        "water_limitation_share_%": round(float(100 * (1 - d.sim_wl_dt.sum() / d.sim_pot_dt.sum())), 1),
        "anthesis_minus_(heading+7d)_days": {"n": int(d.anthesis_err_d.notna().sum()),
                                             "mean": round(float(d.anthesis_err_d.mean()), 1),
                                             "mae": round(float(d.anthesis_err_d.abs().mean()), 1)},
    }
    (OUT / "validation_summary.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    d.to_csv(OUT / "validation_site_years.csv", index=False)
    print(json.dumps(out, indent=1, ensure_ascii=False))

    fig, ax = plt.subplots(1, 3, figsize=(17, 5.3))
    lim = [0, 160]
    sc = ax[0].scatter(d.yield_a2, d.sim_wl_dt, c=d.year, cmap="viridis", s=18)
    ax[0].plot(lim, lim, "k--", lw=0.8); ax[0].set_xlim(lim); ax[0].set_ylim(lim)
    ax[0].set_xlabel("COBORU measured yield a2 [dt/ha]"); ax[0].set_ylabel("SWAP+WOFOST water-limited [dt/ha, 14% H2O]")
    s = out["yield_a2_vs_sim_water_limited"]
    ax[0].set_title(f"All site-years (n={s['n']}): r={s['r']}, bias={s['bias']}, RMSE={s['rmse']}", loc="left", fontsize=10)
    fig.colorbar(sc, ax=ax[0], label="harvest year")
    m = d[multi]
    ax[1].scatter(m.yield_a2_anom, m.sim_wl_dt_anom, s=16, color="#E45756")
    ax[1].axhline(0, color="k", lw=0.5); ax[1].axvline(0, color="k", lw=0.5)
    ax[1].set_xlabel("measured a2 anomaly vs site mean [dt/ha]"); ax[1].set_ylabel("simulated anomaly vs site mean [dt/ha]")
    ax[1].set_title(f"Good vs bad years at the same site: r={out['within_site_anomaly_r_a2']}", loc="left", fontsize=10)
    ax[2].hist(d.anthesis_err_d.dropna(), bins=range(-30, 31, 3), color="#54A24B")
    ax[2].axvline(0, color="k", lw=0.8)
    ax[2].set_xlabel("simulated anthesis − (observed heading + 7 d) [days]")
    a = out["anthesis_minus_(heading+7d)_days"]
    ax[2].set_title(f"Crop development (n={a['n']}): mean {a['mean']} d, MAE {a['mae']} d", loc="left", fontsize=10)
    fig.suptitle("Validation of SWAP 4 + WOFOST (Winter_wheat_104, uncalibrated) on COBORU PDO winter-wheat trials 2016-2025",
                 x=0.01, ha="left", fontsize=12)
    fig.tight_layout(); fig.savefig(OUT / "validation.png", dpi=120)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    sites = labelled_sites()
    sites.to_csv(OUT / "labelled_site_years.csv", index=False)
    print(f"{len(sites)} labelled site-years at {sites['loc'].nunique()} located sites")
    rows = [r._asdict() if hasattr(r, "_asdict") else r for r in sites.to_dict("records")]
    results = []
    if a.report:
        for r in rows:
            k = OUT / "runs" / f"{r['loc'].split(' (')[0]}_{int(r['year'])}.json".replace("/", "_")
            if k.exists():
                results.append(json.loads(k.read_text()))
    else:
        with ProcessPoolExecutor(a.workers) as ex:
            futs = {ex.submit(simulate, r): r for r in rows}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    results.append(f.result())
                except Exception as e:
                    r = futs[f]; print(f"  ! {r['loc']} {r['year']}: {str(e)[:150]}")
                if i % 20 == 0:
                    print(f"  {i}/{len(rows)} done", flush=True)
    report(pd.DataFrame(results))


if __name__ == "__main__":
    main()
