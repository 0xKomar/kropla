# Validation against measured data (2026-11-21)

## 1. Regional GUS wheat yields vs weather indicators (2005–2025)
`yield_links.py`. Each indicator is correlated with the GUS regional wheat yield after removing a quadratic trend. Weather comes from IMGW stations inside each region; the water-deficit model uses Penman-Monteith ET0.

| Region | Water held 0–100 cm | r (water deficit) | Prediction gain from deficit (leave-one-year-out) |
|---|---|---|---|
| podlaskie | 106 mm | −0.68 | +36 % |
| lubelskie (10 yrs) | 158 mm | −0.73 | +25 % |
| lubuskie | 107 mm | −0.62 | +22 % |
| wielkopolskie | 114 mm | −0.62 | +17 % |
| kujawsko-pomorskie | 119 mm | −0.59 | +13 % |
| dolnośląskie | 142 mm | −0.50 | +12 % |
| świętokrzyskie | 138 mm | −0.23 | +0.5 % |
| mazowiecki regionalny | 113 mm | +0.17 | −4 % |

**The seasonal water deficit explains part of the year-to-year yield variation in 6 of 8 regions.**
- Hot days also correlate negatively with yield, but they largely duplicate the deficit.
- Frost-kill and harvest-rain indicators are weak.
- A model using all five indicators overfits: there are only about 21 years.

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

## 3. Parcel-level greenness (NDVI)
`ndvi_fields.py` is written but has not been run yet. It uses Sentinel-2 imagery from Microsoft Planetary Computer, about 0.5 MB/s from here; AWS us-west-2 runs at only about 50 kB/s.
