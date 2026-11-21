# Drought risk and its causes, per parcel

Code: `dzialki/drought.py` (engine), `drought_causes.py` (gmina runner).
Outputs: `data/drought/<gmina>/` (`summary.json`, `parcels.csv`/`.geojson` with a `why` text and
`recommendations` per parcel, `years.csv`, `drought_causes.png`).

```
uv run --no-sync python drought_causes.py                       # Pniewy (wielkopolskie, light soils)
uv run --no-sync python drought_causes.py --commune 260305_3    # Skalbmierz (świętokrzyskie, loess)
```

The analysis follows the sequence in the KOWR challenge brief: **assess the water situation →
identify causes → retention measures → agrotechnics → irrigation last**.

## Method

**Assessment.** Daily FAO-56 root-zone water balance, run continuously over 2004–2025 so that
winter recharge (or its absence, e.g. 2019/20) is simulated. Inputs per parcel:

| Input | Source |
|---|---|
| Crop (Kc calendar, rooting depth, p, Ky) | ARiMR GSA 2025 declaration → 10 crop groups, FAO-56 tables 11/12/22 on Polish dates, FAO-33 Ky |
| Soil water | 1:5000 soil-map texture **by depth** (PODLOZE1–5 slots) → assumed sand/silt/clay per code → Rosetta 3; field capacity pF 2.0 (Polish convention), wilting pF 4.2 |
| Runoff | SCS curve number from hydrologic group (texture) × crop cover, slope-adjusted (Williams 1995) with slope from a 3×3 LiDAR NMT grid; CN varies with soil wetness |
| Capillary rise | water-table depth from the head model (`groundwater.wtd_head_model`, ±2.1 m); flux 4 mm/d × exp(−gap/λ), λ by texture below the roots |
| Weather | IMGW synop, 3 nearest stations, measured humidity/wind, Penman-Monteith ET0 |

Deficit = Σ(ETc − ETa) over the crop's season. "Dry years" = the top third of years by the gmina's
area-weighted mean deficit. The IUNG-PIB SMSR soil category (1 very light … 4 heavy) is derived
from the topsoil texture; an SMSR-style climatic water balance (lowest 61-day P − ET0, Apr–Sep) is
reported for each year.

**Causes.** Each parcel is compared with a *well-buffered reference parcel* under the same
weather: deep medium loam (`gl`, about 300 mm available water to 150 cm), no runoff loss, no
groundwater, winter cereal. The deficit is split exactly:

```
deficit = climate baseline (reference parcel's deficit) + soil + runoff + groundwater + crop
```

The four structural terms are **Shapley values** over 16 runs (every on/off combination of the
factors). They add up to the deficit exactly and don't depend on the order the factors are
switched. Negative values mean the factor *helps*: a soil better than the reference, or
groundwater support.

**Uncertainty.** Two more decompositions bracket the inputs:
- low-water: field capacity at pF 2.2, water table 2.1 m deeper, CN +5;
- high-water: available water ×1.15, water table 2.1 m shallower, CN −5.

A parcel's main cause is flagged *robust* when it is the same in all three runs.

**Measures (screening).** Each measure is run as a scenario on the parcel's actual state. The
gain is the reduction in dry-year deficit.

| Measure | Change | Basis |
|---|---|---|
| Soil organic matter | +10 mm available water | ITP-PIB rule: +1 % SOM ≈ +10 mm / 30 cm (hypothesis) |
| Retain runoff | no runoff loss | buffer strips, contour tillage, field ponds (upper bound) |
| Raise water table 30 cm | water table −0.3 m | ditch weirs / controlled drainage, 10–40 cm (Sojka 2019, Kęsicka 2023); only offered where the water table is ≤ 3 m |
| Shelterbelt | ET0 −5 % | Turew studies report 10–20 % near the belt; the field average is a hypothesis |
| Winter cereal instead | crop term | FAO-56 calendars |
| Irrigation | deficit left after all retention measures | last resort |

## Results (dry-year means, area-weighted over sampled declared field parcels)

| | **Pniewy** (wielkopolskie) | **Skalbmierz** (świętokrzyskie) |
|---|---|---|
| Parcels modelled | 78 | 124 |
| Soils (SMSR category) | 46 % very light, 24 % light, 29 % medium | 98 % medium (loess) |
| Water-table depth (head model) | 6–13 m | 0–10 m, median 5 m |
| **Dry-year deficit** | **170 mm** (152–201) | **25 mm** (18–37) |
| climate baseline | 119 mm (58 mm in an average year) | 3 mm |
| soil | +46 mm | −8 mm (loess beats the reference) |
| runoff | +0.5 mm | +1.2 mm (20 mm runs off, but the deep loess bucket doesn't miss it) |
| groundwater | 0 | −5 mm (helps in valleys) |
| crop | +4 mm | +33 mm (vegetables and maize need water in Jul–Aug) |
| Main cause (area) | weather 88 %, soil 11 % | weather 50 %, crop 49 % |
| Main cause robust | 84 % of area | 99 % of area |
| Largest fixable cause | soil 55 %, crop 9 %, none significant 36 % | crop 49 %, none significant 50 % |
| SOM / runoff / water table / shelterbelt gain | 6.6 / 0.6 / 0 / 25 mm | 1.7 / 1.1 / 0.5 / 4.9 mm |
| Left for irrigation after retention | 137 mm ≈ 1,370 m³/ha in dry years | 17 mm |
| r(deficit, SMSR-style KBW) | −0.79 | −0.73 |
| r(winter-wheat deficit, detrended GUS regional yield) | **−0.62**, LOO skill +13 % vs trend | 0.01, −9 % |

What this says:

1. **Where drought matters is decided by soil and climate together.** On the light sands of
   Pniewy the deficit in dry years is about seven times that on Skalbmierz loess. In
   Wielkopolska the same deficit metric explains year-to-year regional wheat yields (r −0.62);
   in świętokrzyskie it explains nothing, because wheat there is rarely water-limited.
2. **The weather part dominates on light soils, and retention on the parcel cannot remove it.**
   Even a well-buffered loam would lack about 120 mm in Pniewy's dry years. Parcel-scale
   retention (SOM, runoff retention) recovers only about 7 mm. The water table is 6–13 m deep,
   so ditch weirs do not help these upland parcels. That is honest guidance: on these sands,
   priorities are (a) soil water storage where the soil term is large, (b) crop and calendar
   choice, (c) landscape measures that change the local water balance (shelterbelts, wetlands;
   unvalidated here), and then irrigation from retained water.
3. **On loess the fixable cause is crop choice, not the soil.** Summer crops (vegetables,
   maize) carry nearly all of the deficit.
4. **Runoff is a small cause of plant water deficit in both gminas.** Flat Pniewy produces
   little runoff. Skalbmierz loses about 20 mm per season, but the deep loess bucket doesn't
   miss it. Runoff still matters for erosion and for filling ponds downslope; that belongs to
   `parcel_terrain.py`, not to the deficit.

## How each cause term can be checked

Based on `reports/Farm model validation datasets.md`. The key point there is that a check is
only worth something if it is independent of the model's own inputs.

| Term | Independent check | Dataset | Status |
|---|---|---|---|
| Deficit metric, year to year | detrended regional yields | GUS BDL 4332 | **done**: r −0.62 (wielkopolskie) |
| SMSR alignment | 61-day climatic water balance | IUNG SMSR KBW | done; consistency only, **not independent** |
| Weather baseline | forcing and ET0 benchmark | IMGW homogeneous series, AgERA5, E-OBS, LSA SAF METREF | open, days |
| Soil term, spatial pattern | do parcels with a large soil term brown earlier / lose more canopy in dry years (2018, 2019, 2022) than in normal years, within the same crop? | Sentinel-2 L2A (`ndvi_fields.py`, Planetary Computer) or HR-VPP | open; **the best next test** |
| Soil term, magnitude | measured retention for the texture codes | EU-HYDI (281 Polish profiles), LUCAS 2018, IUNG pF profiles | ESDAC / IUNG request |
| Soil moisture timing | seasonal depletion anomalies | Copernicus SWI 1 km (v1/v2 splice in July 2025) | open, days; model-derived |
| Groundwater term | water-table depth (done: 2.1 m median error), seasonality | PIG-PIB MWP, EUGM (Zenodo) | depth done; seasonality open |
| Runoff term | none at parcel scale | BDOT10k ditches + NMT describe, don't measure | untested |
| Crop term | crop mask, rotation | GSA 2020–2025, HRL Crop Types 2017– | 2025 only; rotation is the next step |
| Measures | water-table rise and outflow under weirs | Sojka, Kęsicka, AgHMM/INOMEL (request only) | untested; scenarios labelled as hypotheses |

## Limitations

- Single bucket per parcel, no lateral flow; no runoff arrives from upslope (run-on).
- The 2025 crop is assumed for all 21 years.
- The soil map dates from the 1960s–70s, and its texture codes are mapped to assumed fractions.
  Field checks found texture purity of 5–79 %.
- The water-table model has a 2.1 m median error.
- Point heights come from an intermittent GUGiK service. Answers are now validated and retried,
  but 17 of 124 Skalbmierz parcels still have no height; they get slope 0 and no groundwater term.
- **Cause shares are model attributions.** No open dataset measures them per parcel. Measure
  effects are screening hypotheses, not calibrated predictions.
