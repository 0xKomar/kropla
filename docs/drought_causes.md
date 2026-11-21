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

> **Update (winter-cereal Kc recalibrated on IUNG soil-moisture probes, see `docs/obs_validation.md`):**
> Pniewy dry-year deficit 157 mm (141–190); climate 43, soil +46, runoff +0.6, groundwater 0, crop +68 mm;
> main cause weather 35 % / crop 34 % / soil 31 %; regional yield check r −0.66, LOO +16 %.
> Skalbmierz 27 mm, crop 68 %. The table below is the earlier calibration.

> **Update 2 (crop curves calibrated on GUS yields of 9 crops, `docs/calibration_sources.md`):** Pniewy dry-year
> shortfall 151 mm (134–184); weather 61, soil 49, crop 42 mm; regional yield check r −0.67, LOO +18 %. With rain from the
> dense gauge network (`--rain gauges`): 123 mm, soil the largest cause. Skalbmierz 25 mm, crop 67 %.

## Results (dry-year means over sampled declared field parcels)

Weights: random points sample the gmina by area, so each point counts once. Parcels are weighted by
the number of points that hit them, not by their area, which would double-count large parcels
(code review #5). Of 160 points in Pniewy, 82 fall on modelled parcels. 47 hit forest, built-up
land, water or undeclared ground; 21 hit parcels with no single main crop (≥ 50 %); 10 hit parcels
with no soil-map profile. The shares below describe the modelled agricultural area, not the whole
gmina.

| | **Pniewy** (wielkopolskie) | **Skalbmierz** (świętokrzyskie) |
|---|---|---|
| Parcels modelled (points) | 78 (82 of 160) | 124 (126 of 160) |
| Soils (SMSR category) | 46 % very light, 24 % light, 28 % medium | 97 % medium (loess) |
| Water-table depth (head model) | 6–13 m | 0–10 m, median 5 m |
| **Dry-year deficit** | **183 mm** (166–217) | **27 mm** (18–42) |
| climate baseline | 106 mm (58 mm in an average year) | 3 mm |
| soil | +51 mm | −8 mm (loess beats the reference) |
| runoff | +1.5 mm | +1.1 mm (about 20 mm runs off, but the deep loess bucket doesn't miss it) |
| groundwater | 0 | −7 mm (helps in valleys) |
| crop | +25 mm (maize, sugar beet, grass) | +38 mm (vegetables and maize need water in Jul–Aug) |
| Main cause | weather 70 %, soil 17 %, crop 13 % | crop 59 %, weather 40 % |
| Main cause robust | 76 % | 98 % |
| Largest fixable cause | soil 54 %, crop 21 %, none significant 26 % | crop 59 %, none significant 41 % |
| SOM / runoff / water table / shelterbelt gain | 6.9 / 0.8 / 0 / 25 mm | 1.8 / 1.1 / 0.6 / 5.3 mm |
| Left for irrigation after retention | 150 mm ≈ 1,500 m³/ha in dry years | 19 mm |
| r(deficit, SMSR-style KBW) | −0.80 | −0.74 |
| r(winter-wheat deficit, detrended GUS regional yield) | **−0.62**, LOO skill +13 % vs trend | 0.01, −9 % |

Changes after the code review (`reports/Code review and data use.md`, #2–#5): the reference
parcel now uses its own soil for the runoff group and capillary lift; very loose sand is not
below the FAO-56 minimum of 0.05; parcels are weighted by points. The headline picture did not
change.

What this says:

1. **Where drought matters is decided by soil and climate together.** On the light sands of
   Pniewy the deficit in dry years is about seven times that on Skalbmierz loess. In
   Wielkopolska the same deficit metric explains year-to-year regional wheat yields (r −0.62);
   in świętokrzyskie it explains nothing, because wheat there is rarely water-limited.
2. **The weather part dominates on light soils, and retention on the parcel cannot remove it.**
   Even a well-buffered loam would lack about 105 mm in Pniewy's dry years. Parcel-scale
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
| Dry years are real droughts | observed groundwater drought index (SGI, Jul–Sep) of wells within 80 km | **EUGM** (Gomez et al. 2026) | **done**: r −0.57 Pniewy, −0.48 Skalbmierz; Pniewy model-dry years SGI −0.67 vs +0.10 |
| Weather baseline | rebuild each station from its 3 neighbours | IMGW synop, 11 stations × 21 years (`validate_inputs.py weather`) | **done**: deficit RMSE 41–61 mm, year-anomaly r 0.69–0.81, dry years agree 73–78 %; ET0 is the weak part (RMSE 38 mm > year-to-year SD 34 mm) |
| Weather, further | gridded / reanalysis benchmark | IMGW homogeneous series, AgERA5, E-OBS, LSA SAF METREF | open (CDS account), days |
| Crop calendar | heading / wax-ripeness dates | COBORU 2016–2025 | **done**: canopy May 15 vs heading May 29, end Jul 20 vs wax ripeness Jul 11 — consistent; year-to-year spread of ±8 days moves the dry-year deficit by ±13–15 mm |
| Soil term, spatial pattern | do parcels with a large soil term brown earlier / lose more canopy in dry years (2018, 2019, 2022) than in normal years, within the same crop? | Sentinel-2 L2A (`ndvi_fields.py`, Planetary Computer) or HR-VPP | open; **the best next test** |
| Soil term, magnitude | measured retention for the texture codes | EU-HYDI (281 Polish profiles), LUCAS 2018, IUNG pF profiles | ESDAC / IUNG request |
| Soil moisture timing | seasonal depletion anomalies | Copernicus SWI 1 km (v1/v2 splice in July 2025) | open, days; model-derived |
| Groundwater term | water-table depth; seasonal and dry-year swings | PIG-PIB MWP; EUGM 159 unconfined wells | **done**: depth error 2.1 m; seasonal swing median 0.27 m, dry-year drop 0.08 m — a static water table is adequate, the depth error dominates |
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
