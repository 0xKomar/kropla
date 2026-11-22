# Validation against measured soil water (IUNG, Brody) and the "Improving parcel water models" experiments

Scripts: `validate_soil_moisture.py` (like-for-like harness), `validate_obs.py` (IUNG + Brody), `obs_experiments.py` (model variants), data from
`feature/poland-obs` (`data/poland_obs/`, see `docs/poland_obs.md`). Results in `data/validation/`.

## P1 model (2026-11-22): two layers, off-season evaporation, snow, continuous live report

Changes (code review §3): a two-layer bucket (top 0–30 cm + subsoil to the rooting depth) in
`dzialki.drought.simulate`. Rain fills the top layer first. Outside the season only soil evaporation
acts, from the top layer and slowing as it dries (no longer emptying 1.5 m of soil, 3.2). Runoff CN
follows the top-layer wetness (3.6). A degree-day snow store is added (3.3), and `daily_states`
returns the root-zone and top-layer states (3.4). The live report (`waterhistory`) now runs on the same
engine, continuously from about 14 months before the first season, with 20/50/80 % initial-depletion
scenarios (3.1, E2). Station rain gaps are no longer interpolated and missing ET0 falls back to
Hargreaves (3.12). Validation inputs were rebuilt with the corrected weather.

| Variant (pF ≥ 3 days in 10–60 cm, obs mean 66; benchmarks RMSE ≈ 25) | days | RMSE | anomaly r | storage r |
|---|---|---|---|---|
| single_bucket | 12 | 62 | 0.18 | 0.50 |
| current_default | 28 | 50 | 0.24 | 0.51 |
| two_layer_root_weighted | 31 | 47 | 0.30 | 0.50 |
| two_layer_root100 | 48 | 35 | 0.30 | 0.49 |

Independent check, GUS regional wheat yields (leave-one-year-out skill vs trend; Pniewy / Kruszwica;
Skalbmierz has no winter-cereal deficit, so no test is possible): single bucket 20.1 / 16.2 %, two
layers 18.8 / 14.8 %, root-weighted uptake 18.0 / 12.4 %.

Decision: the two-layer model is the default. It is clearly better against the probes, slightly worse
on yields, and physically consistent (3.2/3.6). Root-weighted uptake (partial compensation,
ω_c = 0.8) helps a little on the probes but hurts the yields, so it stays an option
(`uptake="root_weighted"`). A 100 cm root zone fits the 0–100 cm probes best (held-out choice). That is
probe depth, not evidence about wheat roots, so it is not adopted. The model still has **no skill** for
topsoil stress days (RMSE about 2× the constant benchmark), and on deep loess it gives winter cereals
almost no deficit. Treat it as a season water-balance screen, not a stress-day predictor.

Cause analysis (`drought_causes.py`): dry years come from the weather index (lowest third of the
Apr–Sep minimum KBW-61), with the model-based set reported alongside (3.9). The reference soil was
compared against deep loess (3.5): the main cause changes on 63 % (Pniewy) and 42 % (Kruszwica) of the area,
so "robust" now also requires the same cause under the loess reference. Unknown topsoil is flagged
(3.7), and the previous-year crop declaration is run as a sensitivity: 64–70 % of the area changes crop group,
the dry-year deficit changes 2–4 mm (3.8). The low/high band adds ET0 ±5 %, Kc ±5 % and the initial state (3.10).
Ditch weirs are recommended only with a BDOT10k ditch or stream within 100 m (3.11).

Not done: PTF ensemble / HYPRES (3.13); showing the measure gains of the cause analysis in the web app (P1 #11).

## Like-for-like validation of the P0 single-bucket model (`validate_soil_moisture.py`, 2026-11-22) — supersedes the stress-day rows below

The rows below compared different quantities: model available water over the whole 0–150 cm root
zone against measured 10–100 cm storage, and model Ks < 1 (55 % depletion) against measured pF ≥ 4.
They also treated 234 point-years from 14 stations as independent. The harness now compares:
model water in **10–100 cm** with the measured 10–100 cm storage, model **pF** in 10–60 cm (from the
same θ through each layer's van Genuchten curve, uniform relative depletion) with the measured pF
class, and the **station-year** as the unit (mean of the points), with station-block bootstrap
intervals, leave-one-station-out benchmarks and a held-out choice of the crop curve.

| Test (68 station-years, 12 stations with a complete pF season) | Model (current default) | Best benchmark | Verdict |
|---|---|---|---|
| Days with pF ≥ 3 in 10–60 cm, Apr–Jul (obs mean 66) | 13 days; RMSE 62 (90 % CI 54–69); r -0.02; anomaly r 0.10 | site mean of other years: RMSE 25; constant: 26 | **No skill**: worse than a constant |
| Days with pF ≥ 4 in 10–60 cm (obs mean 23) | 0 days | — | The single bucket **never** dries 10–60 cm to pF 4: uniform depletion of a 150 cm profile cannot represent a dry topsoil over a wet subsoil |
| Old comparison (Ks < 1 vs pF ≥ 4) | 32 vs 23 days | — | Matched in number only, by tuning Kc; not a validation |
| Held-out crop-curve choice (criterion pF ≥ 3 RMSE) | root100 chosen in 12 of 12 folds; held-out RMSE 48 vs in-sample default 62 | — | A 100 cm root zone is chosen; still far from the benchmarks |
| Daily 10–100 cm storage, median r over stations | 0.51 (90 % CI 0.46–0.63) | KBW-61 0.57; LOYO climatology 0.14 | Not better than KBW |
| … departures from each series' seasonal cycle | 0.48; beats KBW at 79 % of stations | KBW-61 0.43 | Small added skill for anomalies |
| Storage in mm (pooled) | bias -54, ubRMSE 74 | site SD 27 | Probes are uncalibrated classes; amplitude too large in the model |

Consequence: the bucket is usable for **season water deficits and anomalies**, not for topsoil
stress days. The farmer report says so. The next structural step is a two-layer (topsoil/subsoil)
reservoir with root growth (P1, `reports/Improving parcel water models.md` E7).

## Groundwater: local uncertainty (`dzialki.groundwater.wtd_uncertainty`)

The national median error (2.1 m) is no longer used as a per-parcel band. The local error is the
distance-weighted RMS of the neighbouring wells' exact leave-one-out errors, shrunk to the national
spread where wells are few. On the 812 wells (each scored from its neighbours only), ±1 local error
holds **67 %** of the errors (target 68 %); the constant ±2.1 m band holds 50 %. Shallow wells
(< 2 m, n = 114) are modelled **2.2 m too deep** (median). Brody gets a local error of 5.8 m and the
flag `large_local_error` (actual error 9 m). `drought_causes.py` shifts the water table by each
parcel's local error in its low/high runs and reports the flags in `summary.json`.

## IUNG-PIB soil-moisture network (14 located stations, 48 probe points, 2020–2025)

Caveats: station positions are village centroids (the majority soil profile around them covers
22–64 % of nearby arable points), the crop on each probe point is unknown (winter cereal assumed),
and the IUNG values are digitised moisture classes.

| Test | Result | Benchmark | Verdict |
|---|---|---|---|
| Daily 10–100 cm storage dynamics (median r over points, Apr–Sep) | model **0.50** (90 % CI 0.44–0.53) | 61-day P−ET0 (SMSR KBW) **0.52**; 30-day rain 0.20 | The bucket tracks measured soil water as well as the climatic water balance, and far better than rain alone. It beats KBW at half of the points. **No added skill from soil and crop yet.** |
| Stress days Apr–Jul (model Ks < 1 vs measured pF ≥ 4 in 10–60 cm) | old curve 47 days vs **25** measured; new curve **26** | — | The old winter-cereal curve over-stressed about 2×; fixed (see below) |
| Stress days, year to year within a point | r 0.14–0.19 | KBW −0.09 | Weak for every predictor. Probe points explain **60 %** of the measured variance, years 3 %: point-level crop/soil dominates, and we don't know it |
| Soil term: between-station ranking of stress | station soil r 0.00 vs reference loam −0.20 | KBW 0.17 | **Not testable** with village-centroid soils and unknown crops |

## Brody PL-Brd (UP Poznań, ~10 km from Pniewy, 2011–2013)

| | Measured | Model |
|---|---|---|
| Water-table depth | **1.72 m** (3 piezometers 1.56–1.89; range 0.9–4.3 m) | head model **10.7 m**, Fan map 7.5 m |
| Seasonal swing | 0.78 m | static |
| 10 cm moisture, daily r | — | model 0.53 (with the measured water table 0.50); KBW 0.46; rain 0.23 |

**Finding:** the monitoring wells around Brody and Pniewy (Porażyn, Kalwy, Kaźmierz) record
the main aquifer at 11–20 m. The head model reproduces that aquifer (median error 2.1 m on
held-out wells). Brody's piezometers show a **shallow water table at 1.7 m**, perched above the
till. The crop-relevant water table on moraine plateaus is therefore not the one the wells
measure, so "groundwater = 0" in Pniewy may be wrong locally. Next step: flag shallow water from
the soil map (gleyed soil types, complexes 8/9 and wet grassland) and treat it as a scenario.

## Experiments from `reports/Improving parcel water models.md` (winter cereal, IUNG probes)

| Variant | Daily r | Beats KBW | Stress days (obs 24.7) |
|---|---|---|---|
| previous curve (Kc 0.7/1.15/0.4, mid to 25 Jun, end 20 Jul) | 0.485 | 40 % | 47.3 |
| E3 tail: senescence 15 Jun, end 12 Jul, Kc mid 1.10, end 0.3 | 0.497 | 50 % | 37.3 |
| E3 Kc ini 0.4 | 0.478 | 40 % | 36.5 |
| E7 root growth 50 → 150 cm (two reservoirs) | 0.480 | 42 % | 48.6 |
| E3 + E7 | 0.482 | 48 % | 38.9 |
| roots 100 cm | 0.474 | 40 % | 59.2 |
| **E3 tail + Kc ini 0.4 (now the default)** | **0.497** | **52 %** | **26.3** |

- The differences in daily r lie inside the bootstrap interval. The clear signal is the
  stress-day bias, which the Kc tail + dormant-spring Kc removes. Both choices come from
  independent sources (FAO-56 Table 12; COBORU wax ripeness 11 Jul), but they were selected on
  these data.
- Root growth (E7) is implemented (`scenario={"root_growth": True}`) but brings no gain here.
  It stays off.
- E1 (one capacity definition): the soil-map loess (`pł`) gives **277 mm in 0–100 cm**, inside the
  report's 200–300 mm target (measured Polish loess 248 mm). The low 147 mm was `run.py`'s
  SoilGrids+Rosetta.
- E2 (continuous simulation): the drought model already runs continuously from 2004.
- E5: the per-parcel text now reports the deficit as a share of crop water demand (a stress
  index). The FAO-33 yield loss is labelled as a scenario upper bound (observed regional
  drought losses are 6–8 %).

## Effect on the drought results

| | Pniewy before → after | Skalbmierz before → after |
|---|---|---|
| Dry-year deficit | 183 → **157 mm** | 27 → 27 mm |
| Climate baseline | 106 → **43 mm** | 3 → 0 mm |
| Crop term | 25 → **68 mm** | 38 → 39 mm |
| Main cause (area) | weather 70 % → weather 35 %, crop 34 %, soil 31 % | crop 59 % → 68 % |
| r(wheat deficit, detrended GUS regional yield) | −0.62 → **−0.66**; LOO skill +13 → **+16 %** | winter-cereal deficit now 0 every year (no signal to test) |

The independent regional-yield check improved, which supports the change. **The cause shares
depend on the reference crop's parameters:** a Kc change moved Pniewy's weather share from 70 %
to 35 %. Report shares with that caveat. The Kc of maize, beet and the other crops has not been
checked against observations.
