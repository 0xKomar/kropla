# New calibration data (no registration needed) — 2026-11-21

## 1 GUS regional yields of 9 crops → crop water-use curves (`crop_yield_calibration.py`)

- **Data:** BDL yields 2005–2025 for wheat, rye, triticale, barley, oats, grain maize, potatoes, sugar
  beet and rapeseed, in the 8 regions of `yield_links.py` (7 have ≥ 15 years).
- **Soils:** 30 random arable soil-map profiles per region.
- **Weather:** the synoptic stations inside each region.
- **Test:** median over regions of the leave-one-year-out skill vs a quadratic trend. Benchmark: season
  P − ET0, which needs no soil or crop model.

| Crop | Skill before → after calibration | r | Benchmark P − ET0 | Adopted change |
|---|---|---|---|---|
| wheat | 13 → **16 %** | −0.62 | 5 % | winter cereal: Kc 0.4 in early spring, senescence from 20 Jun, end 20 Jul (also keeps the IUNG probe fit: stress days 31 vs 25 measured, daily r 0.493) |
| rye / triticale | 7 → 8 % / 7 → 11 % | −0.54 / −0.61 | 6 / 10 % | (same curve) |
| barley | 18 → **20 %** | −0.63 | 13 % | spring cereal: Kc 0.4 in early spring, end 20 Jul |
| oats | 18 → **25 %** | −0.64 | 15 % | (same) |
| grain maize | 12 → **22 %** | −0.68 | 6 % | Kc mid 1.15, maturity 15 Sep |
| sugar beet | −1 → **6 %** | −0.48 | −2 % | Kc mid 1.1, roots 150 cm |
| rapeseed | 6 % | −0.43 | 3 % | unchanged (variant was worse) |
| potatoes | 3 % | −0.43 | **8 %** | **model loses to the benchmark**: potato curve unresolved |

Caveat: each variant was picked from 2–3 candidates on these same data, so part of the gain is in-sample.
The winter-cereal choice is supported by two independent data sets (GUS yields and IUNG probes).

## 2 IMGW rain-gauge network (`dzialki/raingauges.py`, `rain_gauges_test.py`)

- 1,222 gauges report 2005–2025; 1,043 are located by matching names to GeoNames inside the gauge
  code's 1° square.
- **Leave-one-gauge-out on 299 gauges, season rain (1 Mar – 20 Jul):**

  | Rain from | RMSE | Bias | Year-anomaly r |
  |---|---|---|---|
  | 4 nearest gauges (median 11 km) | **42 mm** | +1 mm | **0.89** |
  | 3 nearest synoptic stations (median 29 km, as used so far) | 64 mm | −27 mm | 0.80 |

- Next to each other (< 10 km), synoptic stations record 3.6 % less than gauges. The rest of the
  −27 mm comes from where the synoptic stations stand (airports, lowlands).
- Downstream it is mixed:
  - IUNG probes: no change (daily r 0.491 vs 0.476; their limit is the unknown crop and soil at each point).
  - Regional yields: better for oats, potatoes and sugar beet, worse for wheat and rapeseed.
- **Use:** `drought_causes.py --rain gauges` for local work. Pniewy: dry-year shortfall 151 → 123 mm,
  and soil becomes the largest cause. Synoptic rain stays the default until gauge totals are checked
  against climatology: in several regions they are 60–117 mm/yr above the synoptic stations.

## 3 Not available today

- **ERA5-Land (Open-Meteo archive, free):** the daily request limit is already used up on this network
  (shared with the web app?). Try again tomorrow. Plan: benchmark ET0 and root-zone soil moisture at
  the IUNG sites.
- **GUGiK services (ULDK, NMT points, UUG geocoder):** they now answer "blocked for abuse" or redirect
  to a junk response. We stopped calling them; cached data still work. Before running new gminas:
  throttle harder (min_interval ≥ 1 s), reuse geometry from cache, and ask the team whether the web
  app also hits GUGiK from this IP.
