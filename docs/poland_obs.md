# Polish field observations: soil moisture and yield

Goal: observations from Polish fields where soil water was measured and yield is known, to test
the water balance (`dzialki/drought.py`, `swap_parcel.py`) against data that do not come from
our own pedotransfer chain. Search done 2026-11-21 (Exa + RepOD/Zenodo/ISMN/IUNG portals).

**Bottom line.** No open Polish dataset pairs a root-zone soil-moisture series with a yield
measured on the same field. What exists openly: IUNG's national soil-moisture network (charts
only, digitised here), one cropland station with 10 cm moisture and water-table depth (Brody),
and COBORU trial yields (already in `data/coboru`). Field-level pairs are request-only.

## Collected in this repo

| Dataset | What | Coverage | Licence | Script → output |
|---|---|---|---|---|
| **IUNG-PIB ADMS soil-moisture monitoring** | Daily volumetric moisture class (7 classes, 5–10 % wide) and pF class, 10–100 cm every 5 cm; Delta-T PR2 profile probes (sensors at 10/20/30/40/60/100 cm, chart interpolates) | 21 stations, 2–4 points each, 2020–2026, 20 Mar–30 Sep | Public web charts; reuse terms not stated, raw data on request | `iung_soil_moisture.py` → `data/poland_obs/iung_adms/` |
| **IUNG station locations** | Village/town centroids from the station names | 14 of 21 placed; 7 ambiguous names left blank with candidates | OSM Nominatim (ODbL) | `data/poland_obs/iung_stations.csv` |
| **Brody PL-Brd (UP Poznań)** | 30 min: SWC at 10 cm (3× CS616), **water-table depth (3 piezometers)**, Ts, G, radiation, NDVI/PRI, rain, wind, RH | 1 cropland site (52.434 N, 16.299 E), 25 Mar 2011–Dec 2013 | CC0 | `repod_fetch.py` → `data/raw/poland_obs/repod/LOJGHI/` |
| **CARINA field data (RepOD)** | Camelina/carinata yields, soil texture, SOC, pH; no moisture | 5 sites in western Poland, 2022–2025 | RepOD (terms on page) | `repod_fetch.py` → `data/raw/poland_obs/repod/{THSTWE,8AUOTQ}/` |
| **IUNG ↔ COBORU pairs** | Per station-year: stress days (pF ≥ 4 in 10–60 cm, Apr–Jul), 10–100 cm storage, nearest COBORU winter-wheat yield (a1/a2) ≤ 60 km same year | see `iung_coboru_pairs.csv` | derived | `poland_obs_pairs.py` |

Already in the repo before this work: COBORU winter-wheat trial yields with phenology, 340
site-years 2016–2025, geocoded (`data/coboru/`); GUS BDL regional yields (`yield_links.py`);
PIG-PIB groundwater heads (`data/groundwater/`).

### How the IUNG digitisation works and its limits

- Each chart is a filled contour plot with a fixed axis template (x: 20 Mar–30 Sep at 4.5 px/day;
  y: 10–100 cm at 3.05 px/cm) and a 7-colour legend shared by both indicators. Every chart is
  checked against the expected dashed grid; charts that do not match are skipped and listed in
  `charts_index.csv` (`axis_ok = False`).
- Values are **classes, not numbers**. `daily.csv.gz` stores the class bounds (`lo`, `hi`).
  `storage.csv` gives 10–100 cm storage as a band: class lower bounds, upper bounds, midpoint.
  Open classes (> 40 %, < 5 %) are closed at 50 % and 0 % for the band only.
- Between the PR2 sensor depths the chart is IUNG's interpolation.
- Probe moisture is not calibrated per soil by us; IUNG's pF is the better quantity for SWAP
  (pF = log10 |h| in cm), because it does not depend on texture-specific θ.
- Reuse terms of the charts are not stated. For anything beyond internal validation, request the
  raw series (below).

## Request-only (who to ask)

| Source | What they hold | Why it matters | Contact |
|---|---|---|---|
| **IUNG-PIB ADMS raw series + yields** | Raw VWC/pF per station since 2008, exact coordinates, soil profiles; the network's stated purpose is linking "days below wilting point" to **yield on different soils** | Same stations as the charts, but numeric, longer, with yields | Form `https://susza.iung.pulawy.pl/static/Formularz_zapytania.doc` → susza@iung.pulawy.pl |
| **JECAM Wielkopolska (IGiK)** | 42 farm fields 2018–2023 (15 winter wheat): TRIME-PICO moisture 0–16 cm 2–3×/month, per-field wheat yield, LAI | Only multi-field, multi-year field-level moisture + yield set in Poland | IGiK Remote Sensing Centre (Dąbrowska-Zielińska, Panek-Chwastyk); [paper](https://www.mdpi.com/2073-4395/14/4/854), [site](https://jecam.org/studysite/poland-wielkopolska/) |
| **IA PAN Lublin, loess catena (Rejman)** | 4 ha loess field, 108 points: profile moisture to 1 m, wheat (2014) and maize (2015) yield per point, erosion class | Loess like Skalbmierz; within-field yield vs water | Institute of Agrophysics PAS; [EGU2016-11431](https://meetingorganizer.copernicus.org/EGU2016/EGU2016-11431.pdf) |
| **Brody yields (UP Poznań)** | Yields of the fields around PL-Brd (alfalfa, potato, winter wheat, rye, spring barley), used in a LandscapeDNDC study | Turns the open Brody series into a moisture + WTD + yield site | R. Juszczak, radoslaw.juszczak@up.poznan.pl; [paper](https://bibliotekanauki.pl/articles/1819081) |
| **UP Lublin, Czesławice** | Loess, 27 plots 2020–2022, spring wheat, 3 farming systems with irrigation; sensors at 0–15 and 15–20 cm; plot yields | Treatment contrast on loess | [Sustainability 17/6473](https://doi.org/10.3390/su17146473) |
| **PBŚ Bydgoszcz, Mochełek** | Decades of irrigation trials (cereals, maize) with yields, irrigated vs rainfed | Yield response to water on light soils | Żarski, Kuśmierek-Tomaszewska |
| **ITP-PIB AgHMM, Czarny Rów** | Moisture 10–60 cm, water table, ditch levels, hay yield 2017–2019 | Retention/subirrigation, but grassland on peat | [JWLD 2021](https://doi.org/10.24425/jwld.2021.139037) |
| **IUNG long-term trials Osiny / Grabów (LCAgri)** | TDR and capacitive probes on long-term experiments with yields | Process checks | [LCAgri](https://www.lcagri.iung.pl/pl/monitoring/48-monitoring-wielolet-doswiadcz) |

## Checked and not useful

- ISMN Polish networks: SWEX_POLAND (IA PAN, 6 stations, 2000–2013, PR2 to 1 m, mostly
  wetlands) and BIEBRZA_S-1 (wetlands, 2015–2018); no yields, ISMN login required.
- RepOD search for soil moisture / yield: nothing else agricultural with both.
- IEEE DataPort "Rural IoT soil data" (Gdańsk, 2023): low-cost sensors, no yields.
- Kaggle/GitHub "IoT soil moisture yield" sets: synthetic or not Polish.
- COBORU 2018 drought study (19 sites): yields and soil, no moisture sensors.
