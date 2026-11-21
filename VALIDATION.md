# Validation against measured data (2026-11-21)

## 1. Regional GUS wheat yields vs weather indicators (2005–2025)
`yield_links.py`. Each indicator is correlated with the GUS regional wheat yield after removing a quadratic trend. Weather comes from IMGW stations inside each region; the deficit uses Penman-Monteith ET0 and a 0–200 cm root zone. Re-run after two fixes: BDL "not available" zeros are now dropped, and missing stations are now skipped.

| Region | Water held 0–200 cm | Years | r (water deficit) | Prediction gain from deficit (leave-one-year-out) |
|---|---|---|---|---|
| podlaskie | 198 mm | 21 | −0.69 | +34 % |
| wielkopolskie | 225 mm | 21 | −0.61 | +18 % |
| kujawsko-pomorskie | 233 mm | 21 | −0.60 | +13 % |
| lubuskie | 209 mm | 21 | −0.58 | +19 % |
| dolnośląskie | 270 mm | 21 | −0.54 | +16 % |
| lubelskie | 295 mm | 21 | −0.51 | +14 % |
| świętokrzyskie | 259 mm | 21 | −0.24 | +1.5 % |
| mazowiecki regionalny | 215 mm | **8** | −0.92 | (n too small) |

**The seasonal water deficit explains part of the year-to-year yield variation in 6 of 7 regions with 21 years. It does not do so on deep loess (świętokrzyskie).**
- Mazowiecki's earlier positive correlation was an artefact of 13 "not available" years that BDL reports as 0.
- Hot days duplicate the deficit. Frost-kill and harvest-rain indicators are weak.
- The model with all five indicators overfits.
- `run.py` (Skalbmierz, 35 declared-wheat parcels, region stations, 2025 excluded): r = −0.19, skill −1.2 %, i.e. none.

## 2. COBORU variety trials vs SWAP + WOFOST (field level)
`coboru_validate.py`, `coboru_calibrate.py`.

**Labels:** COBORU post-registration variety trials (PDO) for winter wheat. We use the mean yield of all varieties at each site and year, at two input levels: a1 (standard) and a2 (intensive). The reports also give sowing, harvest and heading dates.
- 340 site-years were parsed from 110 reports (12 voivodeships, 2016–2025).
- 305 site-years at 50 sites could be located; 244–305 were simulated.

**Model inputs per site-year:**
- Soil: SoilGrids + Rosetta, median of valid cells within 1.5 km of the village.
- Weather: measured IMGW data, inverse-distance weighted from the 3 nearest stations.
- Sowing date: the actual date from the trial report.
- Crop: WOFOST variety Winter_wheat_104.
- Lower boundary: free drainage at 2 m.

**Calibration:** a grid over three parameters, fitted on 2016–2020 and tested on 2021–2025.
- TSUM1 (temperature sum to flowering): +0 / +100 °C·d
- Maximum rooting depth: 120 / 160 / 200 cm
- Drought-stress thresholds (hlim3h / hlim3l): −500 / −900 cm or −1000 / −2000 cm

**Results on the test years 2021–2025** (n = 170, measured a2 mean 104.8 dt/ha, sd 22.1):

| Predictor | RMSE (dt/ha) | Bias | r |
|---|---|---|---|
| Each site's own 2016–20 mean | **24.3** | | |
| Mean of all 2016–20 trials | 25.7 | | |
| SWAP + WOFOST, uncalibrated | 53.3 | −44 | 0.09 |
| SWAP + WOFOST, calibrated (rooting depth 200 cm, drought thresholds −1000 / −2000 cm) | 39.9 | −28 | 0.11 |
| …the same, plus the 2016–20 bias added back | 29.5 | | |

**Verdict:** as currently configured, the physics model has no skill for trial yields. It does worse than simply predicting each site's past average.

What does work:
- **Development timing.** With TSUM1 +100 °C·d, simulated flowering is within about 5 days of observed heading + 7 days. Without it, flowering comes 11 days early.
- **Potential yield level.** Simulated potential averages about 105 dt/ha against a measured a2 mean of 99.

What does not work:
- **Water stress is too strong.** Simulated losses are 26–42 %, while the trials show nothing like that.
- **Site-to-site and year-to-year differences are not captured** (r ≈ 0.1).

Likely causes, to test next:
1. **Soil.** 250 m SoilGrids around the village is not the trial field. The reports state each field's soil class (I–IVb) and agricultural complex; the model ignores them.
2. **No groundwater.** Several sites have a shallow water table, e.g. Żuławy (Dębina, Lisewo, Radostowo).
3. **Weather is 20–60 km away.** Summer storms are local.
4. **Trial yields depend mostly on things the model lacks:** disease, lodging, frost and management at the a2 input level. Water is rarely the main limit on good trial sites, which matches the weak deficit signal on deep loess in section 1.

## 2b. Why the trial-level model fails: four tests (`four_tests.py`)
263 common site-years; calibrated crop (rooting 200 cm, drought thresholds −1000/−2000 cm). Full write-up: `docs/problems_response.md`.

| Variant | RMSE | Bias | r | r between sites | Water loss |
|---|---|---|---|---|---|
| SoilGrids soil, free drainage | 38.6 | −25.2 | 0.14 | 0.10 | 27 % |
| Reported soil class, free drainage | 35.1 | −22.2 | 0.21 | 0.26 | 24 % |
| SoilGrids soil, water table 1.5 m | **30.0** | **−10.6** | 0.14 | 0.01 | 13 % |

- **Groundwater is the largest missing process:** a water table halves the bias and improves 30 of 47 sites.
- **Soil class beats SoilGrids** at ranking sites.
- **Distance to the weather station does not matter.**
- **Disease and lodging scores are too sparse to decide.**
- **Site effects dominate the measured yields:** 44 % of the variance, against 18 % for years.
- **Next:** site-specific water-table depth and field-level soil.

## 3. Parcel-level greenness (NDVI)
`ndvi_fields.py` is written but has not been run yet. It uses Sentinel-2 imagery from Microsoft Planetary Computer, about 0.5 MB/s from here; AWS us-west-2 runs at only about 50 kB/s.
