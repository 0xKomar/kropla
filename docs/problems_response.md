# Response to `docs/problems.md` (2026-11-21)

Status of each point. **Fixed** = changed in code and re-run. **Tested** = an experiment answers the point. **Open** = not yet addressed. Numbers come from `data/out/summary.json`, `data/yield_links/summary.json` and `data/coboru/four_tests/summary.json`.

## Executive-summary points

| # | Point | Status | What changed / what we found |
|---|---|---|---|
| 1 | Main model is a calibrated suitability index, not a yield model | **Agreed, fixed labelling** | Output renamed `yield_dt_ha` → `wheat_index_dt_ha`. `summary.json` now has a `limitations` block, and the README opens with the status. |
| 2 | Variance is almost all the assumed soil factor | **Agreed, now reported** | `corr2_assumed_soil_factor_vs_index` (squared correlation; renamed from share_of_index_variance_…) = **0.996** for the 35 declared-wheat parcels. The mechanical Spearman table (`correlations_spearman.csv`) was removed. |
| 3 | Validation has no skill | **Agreed, benchmarks added** | `run.py` validation now uses a quadratic trend, region stations, excludes the calibration year, and compares leave-one-year-out skill against a trend-only benchmark. For świętokrzyskie: r = −0.19, skill **−1.2 %** (none). For COBORU, constant and site-mean baselines are reported (`VALIDATION.md`). The model loses to both. |
| 4 | Crop declarations unused | **Fixed** | `run.py` calls `crops.crop_for_parcels`. Declared shares on arable land (2025, 148 parcels): wheat **42.5 %**, maize 19.7 %, vegetables 14 %, rapeseed 7.7 %, potato 6.7 %. The bucket runs only on the **35 declared winter-wheat parcels**. The gmina scenario uses the wheat area (3,113 ha) instead of all arable land (7,325 ha). `swap_parcel.py` now says "SIMULATED: winter wheat" and warns when the declared crop differs. |
| 5 | Soil-water parameterisations disagree | **Fixed (harmonised), uncertainty reported** | All analyses use SoilGrids + Rosetta over 0–200 cm (`run.py --root-cm 200` by default; `yield_links` changed to match). The SoilGrids `wv` estimate is kept as an uncertainty band. On the wheat parcels: Rosetta 147 mm vs wv 170 mm (0–100 cm), r = 0.36. The 2025 unmet demand is 11.5 mm with Rosetta and 0.8 mm with wv. |
| 6 | Cannot evaluate retention / melioration | **Partly addressed** | `swap_parcel.build_model` now accepts a groundwater level (`gwl`), rooting depth, TSUM1 and drought thresholds. The groundwater test (below) shows water-table depth is the single most important missing input. Drains, weirs, runoff routing and soil-organic-matter changes are still **open**. Terrain results are labelled "screening only" in the README. |

## Section 3.5 data-quality points

| Point | Status |
|---|---|
| BDL zeros (`attrId=4`) treated as real yields | **Fixed.** `sources.bdl_values` drops attrId 4, 14, 15, 50 and 91 (BDL's codes for "not available"). Mazowiecki regionalny now has n = 8. Its earlier positive correlation was an artefact of the zeros. |
| Regional series of unequal length | **Fixed.** Lubelskie had lost years because one station (Zamość) was missing; missing stations are now skipped. All regions except mazowiecki have 21 years. |
| PM vs Hargreaves not justified | **Answered.** On 2018–25 data Hargreaves runs 12–31 % above PM, with an error that depends on wind and humidity (`VALIDATION.md`). PM is the FAO-56 standard and is used everywhere. Hargreaves remains available as `--et0 hargreaves` for sensitivity checks. |
| Stations about 50 km away | **Tested (test 3), not the main limit.** COBORU skill is no better for trials within 20 km of a station (within-site r 0.15) than for those over 40 km away (0.33). |
| COBORU dropped / messy rows | **Partly fixed.** The weather fixes recover more site-years: 305 simulated, 263 common to all variants. Soil class labels are normalised (`norm_class`). The garbled-name list is still a manual step. |
| `wheat_area_ha` loaded but unused | **Superseded** by declared crops from ARiMR. |
| IMGW sunshine gaps | **Fixed (found during review).** IMGW status "9" means 0 h of sunshine. Before the fix, about 69 overcast days per year were interpolated, which overstated radiation. |

## Section 5 recommendations: four diagnostic tests (`four_tests.py`)

All variants use the calibrated crop (rooting 200 cm, drought thresholds −1000/−2000 cm) and the same 263 site-years.

| Variant | RMSE vs a2 | Bias | r | r between sites | r within site | Simulated water loss |
|---|---|---|---|---|---|---|
| A SoilGrids soil, free drainage | 38.6 | −25.2 | 0.14 | 0.10 | 0.21 | 27 % |
| B **reported soil class**, free drainage | 35.1 | −22.2 | **0.21** | **0.26** | 0.21 | 24 % |
| C SoilGrids soil, **water table 1.5 m** | **30.0** | **−10.6** | 0.14 | 0.01 | 0.22 | 13 % |
| D soil class + water table 1.5 m | 30.0 | −10.6 | 0.14 | 0.02 | 0.22 | 13 % |
| *baseline: each site's own mean* | *24.3 (2021–25)* | | | | | |

1. **Soil: confirmed, a moderate effect.**
   - Measured yields follow the reported soil class (r = −0.32; better class, higher yield). SoilGrids water capacity hardly tracks the class at all (r = −0.12).
   - Using the class improves RMSE (38.6 → 35.1) and the ranking of sites (between-site r 0.10 → 0.26).
   - **Next:** a parcel-level soil source (the 1:5000 soil map and the land-register soil class) rather than 250 m SoilGrids.
2. **Groundwater: confirmed, the largest effect.**
   - A 1.5 m water table halves the bias (−25 → −11 dt/ha), cuts the simulated water loss from 27 % to a plausible 13 %, and improves 30 of 47 sites.
   - The biggest gains are at lowland Wielkopolska sites (Wójtostwo, Smolice, Nagradowice, Choryń) and at Lisewo.
   - One uniform depth, however, erases the differences between sites (between-site r 0.01).
   - **Next:** a site-specific water-table depth from the PIG-PIB hydrogeological map (first aquifer) or from IMGW/PSH monitoring wells.
3. **Weather distance: not confirmed.** Skill does not get better closer to a station (table above), so distance is not the limiting factor.
4. **Non-water factors: inconclusive, with little data.**
   - Disease, lodging and winter-damage scores exist for only 35–64 site-years. None of them, and not the simulated water stress either, predicts the within-site yield anomaly (leave-one-out R² < 0).
   - Breaking the a2 yield variance down: site means explain **44 %**, year means 18 %, and site×year and residual 38 %.
   - The site component is the largest, and it is what soil and groundwater control. This supports concentrating on tests 1–2.
   - The a2 − a1 input-level gap averages only 9.2 dt/ha, so management intensity cannot explain the −25 dt/ha bias.

## Still open
- Site-specific groundwater depth (PIG-PIB MHP / monitoring wells) and parcel-level soil class. These are the next steps the tests point to.
- Drains and controlled-drainage weirs in SWAP (`swdra`), runoff routing coupled to `parcel_terrain`, soil-organic-matter scenarios.
- Crops other than winter wheat in SWAP/WOFOST (maize, rapeseed, barley, potato). The bucket model is wheat-only.
- Validation of soil moisture itself (ISMN needs registration; Copernicus SWI) and the field NDVI test (`ndvi_fields.py` written, not run).
- Area-weighted soil-complex fractions per parcel instead of a 3-point majority.

## Update: groundwater depth from open data (`dzialki/groundwater.py`, `groundwater_test.py`)
Sources found:
- **PIG-PIB monitoring wells (MWP).** Public ArcGIS REST service `hydrogeologia/mwp`, no registration. 3,502 wells, 2,815 with a water level (static level, plus the latest measured depth and date for 1,253). Too sparse for field-level use: only 3 wells near Skalbmierz, none with a recent reading.
- **PIG-PIB borehole database (CBDH).** The public layer has no water level. The first-aquifer map (MHP PPW-WH, depth to the water table, 1:50k) is **not published as an open service**; it must be requested from PIG-PIB.
- **Fan et al. (2013/2017) global equilibrium water-table depth, about 1 km.** Open, served by the authors' THREDDS server via OPeNDAP. The Poland window downloads in about 2 minutes.

Check of the Fan map against 1,013 shallow unconfined PIG-PIB wells:
- Spearman r = **0.34**; medians 4.6 m (wells) vs 4.2 m (map).
- Same depth class 32 %, within one class 73 %.
- Where the map says under 3 m, wells measure 3.3 m; where it says over 10 m, wells measure 7.8 m.
- Conclusion: the regional pattern is right, but per site it is off by about 4 m.

Site-specific water table from the Fan map in the COBORU simulations (244 site-years):
- RMSE **46.3** dt/ha, against 35 with the soil class and free drainage, and about 30 with a uniform 1.5 m water table.
- Sites that improved with a uniform 1.5 m table do **not** coincide with shallow water tables on the map (r = 0.10).

**Conclusion.** A 1 km modelled depth cannot place trial plots, whose positions we only know to the village, in valleys or on uplands. The gain from the uniform 1.5 m table may partly be "extra water" compensating for water stress that is too strong elsewhere in the model (Rosetta retention, WOFOST root uptake), rather than real groundwater.

Next options:
- Request the MHP PPW map from PIG-PIB.
- Derive a local shallow-groundwater indicator from the 1 m LiDAR terrain (height above the nearest drainage line) together with hydromorphic soil types on the 1:5000 soil map.
- Use exact trial plot coordinates, from COBORU on request.

## Update 2: elevation-corrected groundwater (`gw_heads.py`, `groundwater.wtd_head_model`)
**Method.** Model the water-table *elevation* (head) instead of its depth, then subtract it from the precise ground elevation:
- head = 0.77·z + 0.23·(Fan head) − 4.0, plus inverse-distance interpolation of the residuals at the 8 nearest wells;
- z comes from the GUGiK 1 m LiDAR terrain model (point-height service, PL-EVRF2007).

**Geodesy check.**
- Well ground levels sit a median 0.11 m below the LiDAR terrain model. This is consistent with older levels being in Kronsztadt-86 (about 0.16 m lower than EVRF2007).
- 13.5 % of wells are more than 5 m off the terrain at their stated position. They are mislocated and were dropped, leaving 812 wells.

**Leave-one-well-out on 812 wells:**

| | Spearman | Median abs. error | RMSE | Within one depth class |
|---|---|---|---|---|
| Fan map as is | 0.38 | 3.87 m | 9.29 m | 75 % |
| Head model | **0.51** | **2.11 m** | **5.29 m** | **89 %** |

- Local-relief covariates (relief relative to rings at 250 m and 750 m) added nothing.
- For flagging shallow water (< 2 m), the head model used at a < 3 m threshold catches 45 % of shallow wells and 37 % of its flags are correct. The Fan map catches 60 % but only 21 % of its flags are correct. The base rate of shallow wells is 14 %.

**COBORU trials, 210 common site-years:**

| Water table | RMSE | Site ranking r |
|---|---|---|
| None (free drainage) | 33.5 | 0.19 |
| Head model | 33.0 | 0.20 |
| Uniform at 1.5 m | 29.1 | **−0.17** |
| Fan map | 40.7 | 0.03 |

- With the head model, the median water table at trial villages is 7.4 m deep, well below the roots.

**Revised conclusion.** Groundwater is *not* the main reason for the excess simulated water stress. The earlier gain from a uniform 1.5 m water table was extra water compensating for too much water stress, and it destroyed the site ranking.

**Next suspects**, all on the crop / soil-water side:
1. Crop transpiration demand. Eddy-covariance measurements in Poland (Siedlecki et al. 2022) show actual Kc ≈ 0.7–0.8 of the Penman-Monteith reference in July–September.
2. Rosetta water retention for loess and loam soils.
3. Root-density distribution and uptake (RDCTB, drought thresholds).

## Update 3: literature parameters, plug-tested (`lit_tests.py`, `lit_tests2.py`)
No fitting. Sources:
- **Soil:** HYPRES class pedotransfer functions (Wösten et al. 1999, Geoderma 90; JRC ESDAC table of van Genuchten parameters per FAO texture class, topsoil and subsoil).
- **Drought stress:** Taylor & Ashcroft (1972), via SWAP 4 manual Appendix 8. Small grains: vegetative −400/−500 cm, ripening −8000/−12000 cm. The h3l value is capped at SWAP's limit of −10000.
- **Crop demand:** left unchanged. Measured winter-wheat Kc is about 1.1–1.15 mid-season (Kjaersgaard et al. 2008, eddy covariance), and the model's seasonal potential transpiration is already about 0.8 × ET0.

| Variant (263 site-years) | RMSE all | Bias | Water loss | RMSE 2021–25 | Bias-corrected 2021–25 |
|---|---|---|---|---|---|
| Rosetta soil from class texture, h3 −1000/−2000 (previous best) | 35.1 | −22.2 | 24 % | 37.1 | 27.4 |
| HYPRES, SoilGrids texture, h3 −500/−900 | 35.6 | −20.0 | 22 % | 36.5 | 28.8 |
| HYPRES, SoilGrids texture, h3 −8000/−10000 | 35.1 | −17.5 | 20 % | 35.5 | 29.7 |
| Rosetta, SoilGrids texture, h3 −8000/−10000 | 37.3 | −21.7 | 24 % | 38.9 | 30.5 |
| **HYPRES, soil-class texture, h3 −8000/−10000** | **31.2** | **−12.2** | **14 %** | **30.5** | 27.2 |
| + TSUM1 +100 (flowering matches observed, −4 d) | 33.6 | −18.8 | 20 % | 35.1 | |
| + TSUM1 +100 and TSUM2 −100 (flowering and maturity both match) | 34.9 | −22.0 | 19 % | 36.8 | |
| *Site-mean baseline* | | | | *23.5* | |

**Findings**
- Literature soil and stress parameters halve the bias and bring water loss down to a plausible 14 %.
- Most of the gain comes from the soil. HYPRES with the texture implied by the reported soil class works; SoilGrids texture does not. SoilGrids gives about 32 % sand on the loess plateau, which pushes these soils into the "medium" class instead of "medium fine".
- Correct phenology lowers simulated yields. WOFOST `Winter_wheat_104` (central Germany, about 2000), with realistic timing, has a grain-filling capacity below modern Polish varieties.
- Ranking skill stays weak: r ≈ 0.2, both between sites and within a site. The model is still worse than the site-mean baseline (≈ 27 bias-corrected vs 23.5).

**Remaining limits**
1. The variety parameters (AMAX, partitioning, TSUM) need a fit against COBORU's observed potential yield and phenology. This is a calibration, not a literature plug-in.
2. Trial positions are known only at village level.
3. No nitrogen limitation or disease in the model.

**Recommended default for SWAP runs now:** HYPRES soil with texture from the soil class (or a measured texture), h3 −8000/−10000 cm (small grains, ripening), rooting depth 200 cm.
