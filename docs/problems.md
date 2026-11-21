# Model and data review — problems and risks

*Review date: 2026-11-21. Scope: the modelling code, the data sources it actually uses, and the saved outputs in `data/`. The review is deliberately sceptical: it separates what is supported by the current evidence from what is assumed, circular or unvalidated.*

## Executive summary

- **The main model is a calibrated soil-suitability index, not a validated yield model.** `run.py` computes a FAO-56 water balance, multiplies a water-response factor by an assumed soil-complex factor (`KOMPLEKS_FACTOR`), and then rescales the result so its area-weighted mean equals the 2025 regional GUS wheat yield. The output cannot be interpreted as an independent yield prediction.
- **Almost all spatial variation is the assumed soil factor.** Across the 127 modelled parcels, `KOMPLEKS_FACTOR` alone explains **97.5%** of the variance in `yield_dt_ha`; the water response adds only about 2.5 percentage points. The water-response standard deviation is only **1.5%**.
- **Validation has no skill.** The gmina-scale validation gives `r ≈ −0.10` for relative ET versus detrended yield. The COBORU SWAP+WOFOST validation gives bias **−38.2 dt/ha**, RMSE **48.2 dt/ha**, and **r = 0.07**. A constant prediction at the observed mean would have RMSE **21.7 dt/ha** — less than half the model's error.
- **Crop declarations are not used in the main model.** `run.py` treats every arable parcel as winter wheat. The only crop sample in the repo (20 parcels that overlap the main sample) is **5/20 winter wheat in 2025**; `swap_parcel.py` prints the declared crop but always simulates `Winter_wheat_104`.
- **The soil-water parameterisations disagree.** SoilGrids `wv0033 − wv1500` gives **167 mm** AWC (0–100 cm); Rosetta on the same SoilGrids texture gives **144 mm**. The correlation is **0.45**, and the maximum parcel difference is **43 mm**. Different analyses use different values.
- **The model cannot evaluate the retention/melioration scenarios that motivate the project.** It has no groundwater/capillary rise, no runoff, no drains/ditches/weirs, no soil organic matter dynamics, no crop rotation, and no controlled drainage.

## 1. What the current model actually is

There are effectively three different models/analyses in the repository, and they do not share the same soil or weather assumptions.

### 1.1 `run.py` — the main per-parcel model

A single-layer FAO-56 bucket with a fixed winter-wheat Kc curve and a FAO-33 yield response:

```text
rel_yield_raw = KOMPLEKS_FACTOR × [1 − 1.05 × (1 − ETa/ETc)]
k_cal         = GUS_regional_wheat_yield / area_weighted_mean(rel_yield_raw)
yield_dt_ha   = k_cal × rel_yield_raw
```

For 2025, `k_cal` is **63.07 dt/ha**, chosen so the area-weighted mean equals the GUS regional wheat yield of **51.8 dt/ha** (`run.py:135-147`). This is a scaling constant, not a physical calibration.

The bucket (`model.py:101-115`) assumes:

- winter wheat on every arable parcel;
- fixed season 1 March–20 July and fixed Kc/Ky values (`model.py:17-21`);
- soil starts at field capacity on 1 March;
- no runoff, no capillary rise, no groundwater, no drains;
- 0–100 cm root zone;
- the soil-complex factor is an explicit assumption, not calibrated (`model.py:24`: “ASSUMPTION – tune to IUNG valuation tables / local experience”).

### 1.2 `swap_parcel.py` — one-parcel SWAP 4 + WOFOST

A more serious physical model: Richards equation, 0–200 cm profile, six SoilGrids/Rosetta layers, free drainage at 2 m, WOFOST winter wheat (`swap_parcel.py:73-171`). But:

- it always runs `Winter_wheat_104`, regardless of the declared crop (`swap_parcel.py:118-146`); the declared crop is only printed in the figure title (`swap_parcel.py:62-67`);
- drainage is switched off (`swdra=0`) and the bottom boundary is free drainage (`swbotb=7`), with groundwater at −300 cm (`swap_parcel.py:164-170`);
- it is a single-parcel demonstration, not integrated into `run.py`.

### 1.3 `yield_links.py` / `coboru_validate.py`

Two separate validation analyses. They use different AWC values, different weather-station aggregations and different trend specifications, so their “water deficit” is not the same quantity as the one in `run.py`.

## 2. What data are actually used

| Input | Used in main `run.py`? | Used elsewhere | Main caveat |
|---|---|---|---|
| ULDK parcel geometry | Yes | all | 150 random points → 148 parcels (3.8% of the gmina); no land-use filter |
| Soil map 1:5000 (`KOMPLEKS`, `TYPPODTYP`, `PODLOZE1`) | Only `KOMPLEKS` | all | 3-point majority; heterogeneous parcels collapsed to one complex; cached WMS attributes show `AKTUALNOSC=01.01.1970` |
| SoilGrids REST (`wv0033`, `wv1500`, clay, sand, SOC) | Yes, 0–100 cm AWC | `run.py` correlations | 250 m; PTF-derived; disagrees with Rosetta |
| SoilGrids WCS + Rosetta 3 | No | SWAP, COBORU, yield_links, NDVI | AWC 144 mm vs 167 mm in the main model; max difference 43 mm |
| IMGW daily + hourly (3 nearest stations, IDW) | Yes | all | Stations ~52–57 km from Skalbmierz; no elevation/rain-grid correction; PM vs Hargreaves changes deficit by ~69% |
| ARiMR GSA crop declarations | **No** | `swap_parcel` display, `ndvi_fields` | 2025 sample: only 5/20 parcels winter wheat; 2024: 10/20 |
| GUS BDL yield/price/area | Yes | yield_links, NDVI | Regional yield, not gmina; 2025 preliminary; `wheat_area_ha` is loaded but never used (`run.py:31`) |
| COBORU trial PDFs | No | validation/calibration | 61/305 site-years dropped; messy soil labels; a2 is high-input |
| LiDAR NMT 1 m | No | `parcel_terrain` | Flow/pond/windbreak screening only; not coupled to the water balance |
| Sentinel-2 NDVI | No | `ndvi_fields` | Code exists, but no results in the repo |
| Historical/melioration sources | No | reports/notes | Literature review, not machine-readable model input |

The README describes “declared crops” and “SWAP 4 + WOFOST” as if they were part of the main pipeline. They are not: `run.py` does not import `crops.py`, and `swap_parcel.py` always simulates wheat.

## 3. Material problems

### 3.1 The yield map is almost entirely the assumed soil factor

In the current 127-parcel output, a regression of `yield_dt_ha` on `kompleks_factor` alone gives **R² = 0.975**. Adding the water response raises it to 0.9997. The water response itself has a standard deviation of only **1.5%** across parcels, because the same weather is applied to the whole gmina and AWC varies only 145–193 mm. The spatial pattern is therefore the `KOMPLEKS_FACTOR` map, with a calibration constant. The reported Spearman correlation of yield with `kompleks_factor` (0.93) is mechanical, not a validation result.

This also makes the “gmina totals” circular:

- `production_t = GUS yield × arable area / 10` (`run.py:181`);
- `revenue_mln_zl = GUS yield × GUS price × arable area` (`run.py:182`).

They are not model outputs. The label `gmina_totals_if_all_arable_in_wheat` is honest, but it is a scenario, not an estimate. And the all-wheat assumption is wrong: the only crop sample in the repo, covering 20 parcels that overlap the main sample, is **5/20 winter wheat in 2025** (6 vegetables, 2 maize, 2 grassland, 2 winter barley, 2 rapeseed, 1 spring barley). At a 25% wheat share, the all-wheat production figure is roughly 4× too high.

The code even loads regional wheat area (BDL var 4331) but never uses it, so the all-wheat assumption is never checked.

### 3.2 The validation has no skill

`run.py` validation, 2005–2025, świętokrzyskie:

- `r(rel_et, detrended yield) = −0.10`;
- `r(deficit, detrended yield) = +0.09`.

That is no skill, and the sign is not stable. With a quadratic trend or excluding 2025, it remains around zero. The `run.py` validation also uses a linear trend, includes the 2025 calibration year, and uses gmina weather to explain a voivodeship yield.

COBORU validation, 244 site-years (`data/coboru/validation_summary.json`):

- bias **−38.2 dt/ha**, RMSE **48.2**, **r = 0.07**;
- within-site anomaly r **0.12**, between-site r **0.12**;
- observed a2 mean **99.7 dt/ha**, simulated water-limited **61.5**, simulated potential **104.7**;
- “water limitation” **41.3%**.

A constant prediction at the observed mean would have RMSE **21.7 dt/ha** — less than half the model's 48.2. Even after removing the bias, the error SD is **29.4 dt/ha**, still worse than a constant. The model's potential yield is close to observed a2 on average, but its water-limited yield is far too low; the 41% water limitation is not supported by the trials.

The calibration grid (`data/coboru/calibration_grid.csv`) improves the calibration-year RMSE to **36.0**, bias −20.1, r 0.13 — still worse than a constant, and the test half of the calibration had not yet been written when this review was prepared. The grid only tunes `tsum1_add`, `rdc`, `hlim3h/l`; it cannot fix potential yield, radiation-use efficiency, nitrogen or variety parameters. The `+100 °C·d` variant fixes anthesis timing (from −11 to −4.8 days) but worsens RMSE, so the calibration is trading phenology against yield.

The comparison is also partly unfair: COBORU a2 is an intensive-input treatment, and the model has no nitrogen. But the model's own potential yield is close to a2, so the main failure is the water limitation, not only the lack of nitrogen.

### 3.3 The model cannot answer the retention/melioration question

The reports (`water_retention_model_studies.md`, `german_melioration_report.md`) are about controlled drainage, weirs, ponds, rewetting and soil organic matter. The current model has none of those levers:

- `run.py` has no runoff, no groundwater, no capillary rise, no drains, no SOM dynamics, no crop rotation.
- `swap_parcel.py` explicitly has `swdra=0` (no drainage), free drainage at 2 m, and no controlled drainage or weirs.
- `parcel_terrain.py` screens pond and windbreak candidates, but does not feed any hydrologic effect back into the water balance or yield. For the test parcel, all three pond candidates are outside the parcel (`"in_parcel": false`).
- The SCS curve number 78 and the 20/35/50 mm storm assumptions are hard-coded, not derived from the soil map, slope or land use.

The model can describe a baseline water deficit, but it cannot simulate the interventions the project is about.

### 3.4 The soil-water data are inconsistent

The main model uses SoilGrids `wv0033 − wv1500` for 0–100 cm: mean **167 mm**. The SWAP/COBORU/yield-links analyses use Rosetta parameters on SoilGrids texture: mean **144 mm** on the same 127 parcels. The correlation is only **0.45**, and the maximum difference is **43 mm**. The main model, SWAP and `yield_links` therefore use different soil water capacities for the same land.

This is not a small detail: for 2005 in świętokrzyskie, `run.py` reports a deficit of **25.8 mm**, while `yield_links` reports **110.0 mm**. Part of that is different weather stations, but the AWC inconsistency is a major contributor. The two “deficits” are not the same quantity.

Both AWC values are themselves pedotransfer outputs, with no uncertainty propagation. The 1:5000 soil map is a 1970s survey; the 250 m SoilGrids cells are much coarser than the 2 ha parcels. The “per-parcel” soil signal is mostly the soil-map complex, not measured soil.

### 3.5 Weather and official statistics have data-quality issues

- The three IMGW stations are 52–57 km away; IDW of daily rain cannot resolve summer convective storms, and there is no elevation correction. One weather series is applied to the whole gmina.
- Penman-Monteith gives a 2025 deficit of **58.7 mm**; Hargreaves gives **99.3 mm** (+69%). The validation correlation flips from −0.10 to +0.13. Neither is validated; the choice is not justified.
- BDL `yield_links` includes “mazowiecki regionalny” with **13 years of 0.0 yields** (2005–2017, `attrId=4`) treated as real. Its reported correlations/LOO for that region are invalid. `sources.bdl_values` ignores `attrId` and does not filter zeros.
- The regional analyses use different periods: 21 years for most regions, 18 for wielkopolskie, 10 for lubelskie, and 21 for mazowiecki including the zeros. They are not comparable.
- COBORU: 61/305 site-years are dropped, including six whole sites with eight years each. 85/244 remaining rows have no soil complex; the soil labels are a mix of `2`, `pszenny dobry`, `Pszenny bardzo`, etc.; 8 cases have a2 < a1; some yields are extreme. The parser is positional PDF extraction with an ad-hoc `GARBLED` list, so the trial data are noisier than the summary suggests.

## 4. What is actually solid

The data acquisition is thoughtful: ULDK, the 1:5000 soil map, SoilGrids, IMGW, GUS BDL and ARiMR GSA are appropriate open sources; the caching and EPSG:2180 handling are sensible. The SWAP/WOFOST setup is a serious attempt, the terrain algorithms are standard, the crop classification is useful, and the COBORU validation is the right idea. The FAO-56 Penman-Monteith implementation is reasonable, and the bucket is a legitimate first-order screening tool.

The code is readable and modular. The problem is not the choice of sources; it is the inferential chain and the lack of honest validation.

## 5. Recommended next steps, in priority order

### P0 — stop overclaiming

- Rename `yield_dt_ha` to a relative yield/suitability index, or clearly label it “calibrated to the 2025 regional GUS mean”.
- Add a `limitations` section to `summary.json` and the README with the actual validation metrics: gmina r ≈ −0.10, COBORU bias −38.2 dt/ha, RMSE 48.2, r 0.07.
- Keep `gmina_totals_if_all_arable_in_wheat` as an explicit scenario, not a gmina estimate.

### P0 — use the crop data

- Run `crops.crop_for_parcels` on the main 148 parcels and report crop shares.
- Run the wheat model only on wheat parcels; add Kc/Ky/season parameters for the main crops, or use WOFOST/AquaCrop for maize, rapeseed, barley and vegetables. At minimum, do not call the all-wheat output a gmina production estimate.

### P0 — harmonise the soil water

- Choose one AWC definition (SoilGrids `wv` or Rosetta) and use it consistently in `run.py`, `swap_parcel`, `yield_links` and `coboru_validate`.
- Use 0–200 cm for wheat; the calibration grid already suggests `rdc=200` is better.
- Report the SoilGrids-vs-Rosetta difference as an uncertainty band.

### P1 — fix the validation

- Add a constant-mean benchmark; the current model is worse than it.
- Use a proper train/test or LOO split; exclude the calibration year; use one trend specification.
- For COBORU, compare to a1 and a2 separately, add nitrogen/management or compare potential yields, use the trial soil complex/class, and report the dropped site-years.
- Fix BDL zeros/`attrId` and re-run `yield_links`; report mazowiecki with n=8, not 21.

### P1 — add the retention processes

- Groundwater/capillary rise, runoff/infiltration limits, drains/ditches/weirs, SOM dynamics and crop rotation.
- Use SWAP's drainage and controlled-drainage options; calibrate against soil moisture (Copernicus SWI, Sentinel-1) and NDVI, not only yields.
- Couple `parcel_terrain` pond/windbreak outputs to the water balance, or clearly label them as screening only.

### P2 — data and reproducibility

- More stations or gridded weather (ERA5-Land/IMGW grid), elevation correction, and a PM-vs-Hargreaves sensitivity analysis.
- Area-weighted soil-complex fractions per parcel instead of a 3-point majority; filter non-agricultural land; document the 1970s soil-map vintage.
- Add a tracked CLI for COBORU parsing/validation/calibration; add `pdftotext` to the setup; save the calibration summary/test; pin pySWAP and document the runtime patches. `data/out/soil_hydraulics_layers.csv` currently has no tracked generator.

## 6. Bottom line

The data sources are credible and the code is a good scaffold, but **the current model is not a validated per-parcel yield or water-balance model**. `run.py` produces a calibrated soil-suitability index; `swap_parcel.py` is a single-parcel wheat simulation; the validation shows no skill; the crop declarations are unused; and the soil-water parameterisations disagree. The most valuable next step is not more data — it is to integrate the crop and soil-water components, add the missing retention processes, and report the validation honestly.

## Appendix — evidence and reproduction

Key files used to check the claims above:

- Main model output: `data/out/summary.json`, `data/out/parcels.csv`, `data/out/validation_years.csv`.
- COBORU validation: `data/coboru/validation_summary.json`, `data/coboru/validation_site_years.csv`.
- COBORU calibration grid: `data/coboru/calibration_grid.csv`.
- Regional yield links: `data/yield_links/summary.json`, `data/yield_links/indicators_by_region_year.csv`.
- Crop sample: `data/crops/parcels_crops.csv`, `data/crops/parcels_crops_2024.csv`.
- Soil hydraulics: `data/out/soil_hydraulics_layers.csv`.
- Terrain screening: `data/terrain/260305_5.0022.271_2.json`.
- Code references: `run.py:135-147`, `run.py:181-182`, `model.py:17-26`, `model.py:101-115`, `swap_parcel.py:62-67`, `swap_parcel.py:118-146`, `swap_parcel.py:164-170`, `coboru_validate.py:89-171`, `coboru_calibrate.py:24-26`, `yield_links.py:29-98`, `sources.py:117-140`, `sources.py:166-170`, `soilhydro.py:74-95`.

Useful checks:

```bash
# main model summary and validation
cat data/out/summary.json
cat data/out/validation_years.csv

# COBORU validation and calibration
cat data/coboru/validation_summary.json
cat data/coboru/calibration_grid.csv

# crop mix on the 20 overlapping parcels
.venv/bin/python - <<'PY'
import pandas as pd
main = pd.read_csv('data/out/parcels.csv')
crop = pd.read_csv('data/crops/parcels_crops.csv')
print(crop.crop_code.value_counts())
print(main.merge(crop[['parcel_id', 'crop_code']], on='parcel_id').crop_code.value_counts())
PY

# BDL zero-yield check for mazowiecki regionalny
.venv/bin/python - <<'PY'
import requests
r = requests.get('https://bdl.stat.gov.pl/api/v1/data/by-unit/071420000000',
                 params={'var-id': 4332, 'format': 'json'}, timeout=30).json()
vals = r['results'][0]['values']
print([v for v in vals if v['val'] == 0])
PY
```
