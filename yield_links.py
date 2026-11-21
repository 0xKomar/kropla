"""Which weather factors explain year-to-year wheat yields? (GUS regional yields 2005-2025)

    uv run --no-sync python yield_links.py

Per region: IMGW stations inside it (measured T, rain, sunshine, snow, humidity, wind),
plant-available soil water from SoilGrids+Rosetta (median over the region box), and
per harvest year:
  deficit_mm      Penman-Monteith crop water deficit, 1 Mar - 20 Jul (bucket model)
  winterkill_d    days Dec-Mar with Tmin <= -15 C and snow < 5 cm (frost damage)
  spring_frost_d  days 20 Apr - 31 May with Tmin <= -2 C
  heat_d          days 1 Jun - 10 Jul with Tmax >= 30 C (grain filling)
  harvest_rain_mm rain 10 Jul - 10 Aug (sprouting, lodging, harvest losses)
Test: yield = trend + indicators; leave-one-year-out cross-validation vs trend only.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from dzialki import model, soilhydro, sources, swapweather
from dzialki.stations import STATIONS

OUT = Path("data/yield_links")
YEARS = range(2005, 2026)
# region BDL id -> stations inside the region (lowland agricultural stations)
REGIONS = {
    "świętokrzyskie": ("052610000000", [570, 585]),
    "wielkopolskie": ("023010000000", [330, 418, 435, 345, 230]),
    "lubuskie": ("020810000000", [300, 310, 400]),
    "lubelskie": ("060610000000", [495, 497, 595]),
    "mazowiecki regionalny": ("071420000000", [270, 360, 385, 488]),
    "dolnośląskie": ("030210000000", [424, 415]),
    "kujawsko-pomorskie": ("040410000000", [250]),
    "podlaskie": ("062010000000", [295]),
}
IND = ["deficit_mm", "winterkill_d", "spring_frost_d", "heat_d", "harvest_rain_mm"]


def region_awc(stations) -> float:
    """Median plant-available water 0-200 cm (mm) over a box around the stations."""
    lats = [STATIONS[s][1] for s in stations]; lons = [STATIONS[s][2] for s in stations]
    g_lat = np.linspace(min(lats) - 0.25, max(lats) + 0.25, 7)
    g_lon = np.linspace(min(lons) - 0.35, max(lons) + 0.35, 7)
    LO, LA = np.meshgrid(g_lon, g_lat)
    t = soilhydro.profiles_for_points(LO.ravel(), LA.ravel(), pad=0.01)
    awc = t.groupby("pt").awc_mm.sum(min_count=6)        # 0-200 cm root zone, as run.py / SWAP calibration
    return float(awc.median())


def indicators(stations, lat, year, awc) -> dict:
    st_w = [(s, 1.0) for s in stations]                       # equal weights inside region
    m = swapweather.weather_for_swap(st_w, [year - 1, year], lat, measured=True)
    snows = []
    for s_ in stations:
        for y in (year - 1, year):
            try:
                snows.append(swapweather.imgw_daily_full(s_, y).snow_cm)
            except Exception:
                pass                                          # station file missing that year
    snow = pd.concat(snows).groupby(level=0).mean().reindex(m.index)
    w = pd.DataFrame({"tmax": m.TMAX, "tmin": m.TMIN, "precip": m.RAIN, "rs_mj": m.RAD / 1000,
                      "ea_kpa": m.HUM, "wind": m.WIND, "snow": snow.fillna(0)})
    win = w.loc[f"{year-1}-12-01":f"{year}-03-31"]
    wb = model.water_balance(model.season_weather(w, year, lat, "pm"), awc)
    return {
        "deficit_mm": wb["deficit_mm"],
        "winterkill_d": int(((win.tmin <= -15) & (win.snow < 5)).sum()),
        "spring_frost_d": int((w.loc[f"{year}-04-20":f"{year}-05-31"].tmin <= -2).sum()),
        "heat_d": int((w.loc[f"{year}-06-01":f"{year}-07-10"].tmax >= 30).sum()),
        "harvest_rain_mm": float(w.loc[f"{year}-07-10":f"{year}-08-10"].precip.sum()),
        "rain_mar_jun_mm": float(w.loc[f"{year}-03-01":f"{year}-06-30"].precip.sum()),
        "et0_pm_mm": float(model.season_weather(w, year, lat, "pm").et0.sum()),
    }


def loo_rmse(X, y):
    """Leave-one-year-out RMSE of ordinary least squares with intercept."""
    n = len(y); err = []
    A = np.c_[np.ones(n), X]
    for i in range(n):
        k = np.arange(n) != i
        beta, *_ = np.linalg.lstsq(A[k], y[k], rcond=None)
        err.append(y[i] - A[i] @ beta)
    return float(np.sqrt(np.mean(np.square(err))))


def analyse(df: pd.DataFrame) -> dict:
    y = df.yield_dt.to_numpy(float)
    t = (df.year - df.year.mean()).to_numpy(float)
    trend = np.c_[t, t ** 2]                                   # allows the post-2020 rise
    resid = y - np.c_[np.ones(len(y)), trend] @ np.linalg.lstsq(np.c_[np.ones(len(y)), trend], y, rcond=None)[0]
    Z = (df[IND] - df[IND].mean()) / df[IND].std(ddof=0).replace(0, 1)
    out = {"n_years": len(y),
           "r_with_detrended_yield": {c: round(float(np.corrcoef(Z[c], resid)[0, 1]), 2)
                                      if Z[c].std() > 0 else None for c in IND}}
    base = loo_rmse(trend, y)
    out["loo_rmse_trend_only"] = round(base, 2)
    for c in IND:
        out[f"loo_skill_trend+{c}_%"] = round(100 * (1 - loo_rmse(np.c_[trend, Z[c]], y) / base), 1)
    out["loo_skill_trend+all_%"] = round(100 * (1 - loo_rmse(np.c_[trend, Z[IND]], y) / base), 1)
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    allrows, summary = [], {}
    for name, (unit, stations) in REGIONS.items():
        lat = float(np.mean([STATIONS[s][1] for s in stations]))
        awc = region_awc(stations)
        yields = sources.bdl_values(unit, 4332)
        rows = []
        for yr in YEARS:
            if yr not in yields:
                continue
            try:
                rows.append({"region": name, "year": yr, "yield_dt": yields[yr], "awc_mm": round(awc),
                             **indicators(stations, lat, yr, awc)})
            except Exception as e:
                print(f"  ! {name} {yr}: {e}")
        df = pd.DataFrame(rows)
        allrows.append(df)
        summary[name] = {"awc_mm": round(awc), "stations": [STATIONS[s][0] for s in stations],
                         **analyse(df)}
        s = summary[name]
        print(f"{name:22s} n={len(df):2d} AWC {awc:4.0f} mm | r(detrended yield): " +
              " ".join(f"{k.split('_')[0]}={v:+.2f}" for k, v in s["r_with_detrended_yield"].items() if v is not None)
              + f" | LOO skill all {s['loo_skill_trend+all_%']:+.0f}%")
    pd.concat(allrows).round(2).to_csv(OUT / "indicators_by_region_year.csv", index=False)
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    figure(pd.concat(allrows), summary)


def figure(df, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    regs = list(summary)
    M = np.array([[summary[r]["r_with_detrended_yield"][c] or 0 for c in IND] for r in regs])
    fig, ax = plt.subplots(1, 2, figsize=(15, 6.5), gridspec_kw={"width_ratios": [1.2, 1]})
    im = ax[0].imshow(M, cmap="RdBu", vmin=-0.7, vmax=0.7)
    ax[0].set_xticks(range(len(IND)), ["water deficit\n(Penman-M.)", "winterkill\ndays", "spring frost\ndays",
                                       "heat days\n≥30 °C", "harvest\nrain"], fontsize=9)
    ax[0].set_yticks(range(len(regs)), [f"{r}\n(AWC {summary[r]['awc_mm']} mm)" for r in regs], fontsize=9)
    for i in range(len(regs)):
        for j in range(len(IND)):
            ax[0].text(j, i, f"{M[i, j]:+.2f}", ha="center", va="center", fontsize=9,
                       color="white" if abs(M[i, j]) > 0.45 else "black")
    fig.colorbar(im, ax=ax[0], fraction=0.04, label="correlation with detrended wheat yield")
    ax[0].set_title("Weather factor vs detrended GUS wheat yield, 2005-2025", loc="left", fontsize=11)
    # deficit vs yield anomaly scatter, all regions
    for r in regs:
        d = df[df.region == r]
        t = d.year - d.year.mean()
        fit = np.polyval(np.polyfit(t, d.yield_dt, 2), t)
        ax[1].scatter(d.deficit_mm, 100 * (d.yield_dt / fit - 1), s=22, label=r, alpha=0.8)
    ax[1].axhline(0, color="k", lw=0.6)
    ax[1].set_xlabel("crop water deficit, Penman-Monteith bucket [mm]")
    ax[1].set_ylabel("yield anomaly vs trend [%]")
    ax[1].legend(fontsize=7, ncol=2)
    ax[1].set_title("Water deficit vs yield anomaly (all regions)", loc="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "yield_links.png", dpi=120)


if __name__ == "__main__":
    main()
