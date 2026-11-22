"""Freeze GUS prices and trend yields for the live parcel report (`data/economics/market.json`).

    uv run --no-sync python prepare_market.py            # from answers already in data/cache
    uv run --no-sync python prepare_market.py --online   # ask the BDL API for the missing ones

The web report must answer in seconds and must not depend on the BDL API being up, so the numbers
it needs are taken once per release:

- price (zł/dt): the PRUDENT price of `dzialki.economics.price_now` = min(latest GUS price, real
  (CPI) median of the last 10 years), with the real 10-90 % range (always containing it), per voivodeship;
- typical yield (dt/ha): the voivodeship's quadratic GUS trend at the last year
  (`dzialki.economics.trend_yield`).

A voivodeship without data falls back to the national value; without a national answer that is
the median of the voivodeships found (listed in `from_voivodeships`). The BDL API blocks clients
that ask too often, so the default never calls it.
"""
from __future__ import annotations

import argparse
import json
import statistics
from datetime import date
from pathlib import Path

from dzialki import economics as ec
from dzialki import sources

OUT = Path("data/economics/market.json")
VOIVODESHIPS = ["02", "04", "06", "08", "10", "12", "14", "16", "18", "20", "22", "24", "26", "28", "30", "32"]
NATIONAL = "000000000000"
def entry(crop: str, unit: str | None, year: int) -> dict | None:
    try:
        price = ec.price_now(crop, unit)
        trend = ec.trend_yield(crop, unit, year)
    except Exception:  # a unit without data must not stop the release
        return None
    if trend is None:
        return None
    return {"price_zl_dt": price["zl_dt"], "price_low_zl_dt": price["low"], "price_high_zl_dt": price["high"],
            "price_years": price["years"], "typical_yield_dt_ha": round(trend, 1)}


def median_of(regional: dict) -> dict:
    rows = list(regional.values())
    out = {k: round(float(statistics.median(r[k] for r in rows)), 2)
           for k in ("price_zl_dt", "price_low_zl_dt", "price_high_zl_dt", "typical_yield_dt_ha")}
    out["price_years"] = max(r["price_years"] for r in rows)
    out["from_voivodeships"] = sorted(regional)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--online", action="store_true", help="ask the BDL API for answers not in the cache")
    args = ap.parse_args()
    if not args.online:
        def offline(*_a, **_kw):
            raise ConnectionError("cache only")
        sources.SESSION.get = offline  # type: ignore[method-assign]

    year = date.today().year - 1
    out: dict = {"as_of": str(date.today()), "trend_year": year,
                 "source": "GUS BDL: P1458 ceny skupu (kukurydza P2967), plony z trendu kwadratowego od 2005",
                 "crops": {}}
    for crop in ec.CROPS:
        regional = {w: e for w in VOIVODESHIPS if (e := entry(crop, ec.voivodeship_unit(w), year))}
        national = entry(crop, NATIONAL, year) or (median_of(regional) if regional else None)
        if national is None:
            # no hard-coded fallback: a crop without GUS data is left out of the money view
            print(f"  ! {crop}: no GUS price / yield (run with --online)", flush=True)
        out["crops"][crop] = {"national": national, "by_voivodeship": regional}
        print(f"{crop}: national {national}, voivodeships {sorted(regional)}", flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
