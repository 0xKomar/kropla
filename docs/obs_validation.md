# Validation against measured soil water (IUNG, Brody) and the "Improving parcel water models" experiments

Scripts: `validate_obs.py` (IUNG + Brody), `obs_experiments.py` (model variants), data from
`feature/poland-obs` (`data/poland_obs/`, see `docs/poland_obs.md`). Results in `data/validation/`.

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
