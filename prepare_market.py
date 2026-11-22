"""Freeze GUS prices and trend yields for the live parcel report (`data/economics/market.json`).

    uv run --no-sync python prepare_market.py          # ~6 min, GUS BDL API without a key

The web report must answer in seconds and must not depend on the BDL API being up, so the
numbers it needs are taken once per release:

- price (zł/dt): median of the last 3 GUS years of average purchase prices, and the 10-90 % range
  of 2015 onwards (`dzialki.economics.price_now`), per voivodeship with the national value as
  fallback;
- typical yield (dt/ha): the voivodeship's quadratic GUS trend at the last year
  (`dzialki.economics.trend_yield`).
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from dzialki import economics as ec

OUT = Path("data/economics/market.json")
VOIVODESHIPS = ["02", "04", "06", "08", "10", "12", "14", "16", "18", "20", "22", "24", "26", "28", "30", "32"]
NATIONAL = "000000000000"


def entry(crop: str, unit: str | None, year: int) -> dict | None:
    try:
        price = ec.price_now(crop, unit)
        trend = ec.trend_yield(crop, unit, year)
    except Exception as exc:  # one failing unit must not stop the release
        print(f"  {crop} {unit}: {exc}")
        return None
    if trend is None:
        return None
    return {"price_zl_dt": price["zl_dt"], "price_low_zl_dt": price["low"], "price_high_zl_dt": price["high"],
            "price_years": price["years"], "typical_yield_dt_ha": round(trend, 1)}


def main() -> None:
    year = date.today().year - 1
    out: dict = {"as_of": str(date.today()), "trend_year": year,
                 "source": "GUS BDL: P1458 ceny skupu (kukurydza P2967), plony z trendu kwadratowego od 2005",
                 "crops": {}}
    for crop in ec.CROPS:
        national = entry(crop, NATIONAL, year)
        regional = {}
        for w in VOIVODESHIPS:
            e = entry(crop, ec.voivodeship_unit(w), year)
            if e:
                regional[w] = e
        out["crops"][crop] = {"national": national, "by_voivodeship": regional}
        print(f"{crop}: national {national}, {len(regional)} voivodeships", flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
