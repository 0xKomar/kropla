# Validation on an unseen parcel: 101903_2.0002.187 (gmina wiejska Zduńska Wola, łódzkie)

Date: 2026-11-22. Model: P1 water balance (two layers, snow, continuous run; `docs/obs_validation.md`).
Łódzkie is outside the seven calibration voivodeships (`yield_links.REGIONS`). It is about 100 km from
the nearest IUNG probe station used in validation, and no parcel of this gmina was used in development.
Artifacts: `data/validation/unseen_parcel_101903_2.0002.187/`, `data/drought/Zdunska_Wola_gmina/`,
`data/economics/*_Zdunska_Wola_gmina.*`.

Parcel: complex 5 (rye, good), soil-map profile `pgl` 0–100 cm over `gl`, i.e. light loamy sand over
loam. TAW 257 mm for winter cereal (208–296). The ARiMR declaration is missing, and the JRC crop map shows rye.

## 1. Live farmer report (`parcel_report.py`)

| analysis date / crop | wall time | result |
|---|---|---|
| 2026-07-15 winter cereal (current season) | 24.6 s (cold IMGW cache for 2026) | available; stress now, soil water 29 % (25–33) |
| 2018-07-15 winter cereal (historical drought) | 6.5 s | available; stress now, soil water 22 %, 30-day P−ET0 −90 mm vs −52 normal |
| 2025-07-31 winter cereal | 6.6 s | available |
| 2025-08-31 maize / potato | 6.6 s each | available |

All runs finish under the 30 s target. The driest seasons for winter cereal are 2019 (69 mm), 2023
(63 mm) and 2018 (53 mm); these are the known Polish drought years. Potatoes on this light soil are short
of water in most years (2019: 311 mm).

Fixed during this check: the soil band and the initial-condition range did not always contain the
central value in the oldest season. A larger capacity with the same initial depletion share starts with
more missing water. The ranges are now min–max over the runs; regression test in `tests/test_waterhistory.py`.

## 2. Independent reference: GUS łódzkie yields (never used in calibration)

Correlation of the parcel's season deficit share with the detrended voivodeship yield anomaly
(`gus_lodzkie_check.json`). The benchmark is the season climatic water balance P − ET0 from the same weather.

| crop | years | r(model deficit, yield anomaly) | r(P−ET0, yield anomaly) | yield anomaly in the 3 driest model years |
|---|---|---|---|---|
| wheat | 2009–2025 | −0.57 | 0.42 | −12.2 % |
| rye | 2009–2025 | −0.59 | 0.38 | −11.8 % |
| triticale | 2009–2025 | −0.56 | 0.43 | −10.6 % |
| grain maize | 2016–2024 | −0.90 | 0.73 | −15.2 % |
| potatoes | 2016–2024 | −0.68 | 0.66 | −11.8 % |

Across the gmina (83 sampled parcels, `drought_causes.py`): r(gmina winter-cereal deficit, łódzkie wheat
yield) = −0.62, and the leave-one-year-out skill over the trend is 17 %. That is similar to the calibration
regions (Pniewy 18.8 %).
Caveats: one parcel or one gmina is compared with a whole-voivodeship yield, and maize/potato have only 9 years.
The SMSR (IUNG) gmina drought tables could not be fetched automatically, because they are rendered by JavaScript.

## 3. Consistency of the two engines

Same soil, winter cereal, 2009–2025: live report (`waterhistory`, IMGW `weighted_daily`) vs cause engine
(`drought.actual_deficit`, `weather_series`): r = 0.998, mean |difference| 0.7 mm. The largest gap is
5.6 mm (2025), where the two weather builders fill gaps in the current-year files differently.

## 4. Gmina pipeline (cause analysis and economics)

- Dry-year deficit 193 mm (87–274). Main cause: crop 44 %, soil 31 %, climate 25 %; 75 % of the area is
  robust. Water-table local error 3.3 m; BDOT10k ditches found (45 parcels within 100 m).
- 37 % of the sampled area is grassland. A switch from grassland to winter cereal would "save" 88 mm, but
  ploughing permanent grassland is restricted (CAP GAEC 1). The recommendation is therefore now
  suppressed on grassland. The arable-only figure is 12.8 mm (`drought_causes.recommend`, test added).
- Irrigation does not pay on any of the 12 driest priced parcels: −4.1 to −4.7 k zł/ha/yr, and the
  break-even price is 4–10× the prudent price. The same conclusion holds in the three development gminas.
- Farm options: catch crops pay on 100 % of the area (+39 zł/ha/yr median). A pond is a water source
  on 2 % of the area at most (water value 0.51 zł/m³ vs 3.13 zł/m³ for stored water).

## 5. Open points found here

- The report headline can recommend a pond on a neighbour's parcel. Action titles repeat ("Mały
  zbiornik…" ×3) when there are several candidate sites. Both behaviours are older than this change.
- On grassland and on deep loess the winter-cereal deficit is small or zero. The probe validation says
  the model under-dries the topsoil, so these values are a lower bound.
