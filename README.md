# Parcels — soil water, crops and income for Polish farm parcels

Per-parcel screening of farmland in Poland from open data: cadastral parcels, the soil map, soil hydraulic properties, declared crops and weather. A physics-based simulation (**SWAP 4 + WOFOST**) is available for single parcels and trial sites. Test area: gmina **Skalbmierz** (świętokrzyskie, black soils on loess).

> **Status, read first.** The models are screening and research tools. They are **not validated yield predictors**. See `VALIDATION.md` and `docs/problems.md`.
> - `run.py` produces a *wheat suitability index in yield units*. It is an assumed soil-complex factor × a water response, rescaled to the GUS regional mean yield. 99.6 % of its spatial variance comes from the assumed soil factor.
> - SWAP + WOFOST does worse on COBORU variety trials than simply predicting each site's past mean. RMSE on the 2021–25 test: 39.9 dt/ha against a 24.3 dt/ha baseline.
> - The seasonal water deficit (Penman-Monteith) does explain detrended **regional** GUS wheat yields in regions with lighter soils (r −0.5 to −0.7). It does not explain them on deep loess.

**Project knowledge base (Polish):** [`docs/knowledge-base/`](docs/knowledge-base/README.md) — task, architecture, data, models, research, decisions.

## Data sources (all open)
| What | Source |
|---|---|
| Parcel geometry | GUGiK ULDK |
| Soil-agricultural map 1:5000 (complex, soil type), 1970s survey | Geoportal WMS |
| Soil texture, bulk density, 6 depths to 2 m | ISRIC SoilGrids 2.0 (WCS) |
| van Genuchten parameters | Rosetta 3 pedotransfer (`rosetta-soil`) |
| Declared crop per field | ARiMR GSA (`gsa_public` WFS 2025–26; shapefiles 2020–24) |
| Fallback crop map | JRC EUCROPMAP 2022 |
| Weather | IMGW synop: daily (temperature, rain, sunshine, snow) + hourly (wind, vapour pressure) |
| Yields, prices, gmina statistics | GUS BDL API (values flagged "not available" are dropped) |
| Variety-trial yields (validation labels) | COBORU PDO reports (`pdftotext` needed) |
| 1 m terrain (LiDAR) | GUGiK NMT open-data sheets |

## Code
- `run.py`: screening per parcel in a gmina.
  - Uses ARiMR declared crops; the wheat bucket runs only on parcels declared as winter wheat.
  - Soil water from SoilGrids + Rosetta over 0–200 cm, the same source as SWAP. The SoilGrids `wv` estimate is reported alongside as an uncertainty band.
  - Water balance: FAO-56 with Penman-Monteith ET0.
  - Validates against regional GUS yields: quadratic trend, calibration year excluded, leave-one-year-out skill against a trend-only benchmark.
  - `summary.json` carries a `limitations` block.
- `drought_causes.py` + `dzialki/drought.py`: **drought risk and its causes per parcel** (KOWR sequence: assess → causes → retention → agrotechnics → irrigation).
  - Daily FAO-56 balance for 2004–2025 with runoff (SCS-CN, LiDAR slope) and capillary rise (head-model water table), for the declared crop and the soil-map texture by depth.
  - The deficit is split exactly (Shapley) into climate baseline + soil + runoff + groundwater + crop, with an uncertainty band and a check of whether the main cause is robust.
  - Each parcel gets screening estimates for measures, a `why` text and an ordered recommendation list. Pniewy vs Skalbmierz results and the validation plan are in `docs/drought_causes.md`.
- `swap_parcel.py`: SWAP + WOFOST season simulation for one parcel. It simulates **winter wheat only** and warns when the declared crop differs. Options: water table (`gwl`), rooting depth, TSUM1, drought thresholds.
- `parcel_terrain.py`: LiDAR flow accumulation, pond and windbreak *screening*. The results are not fed back into the water balance.
- `parcel_report.py <parcel_id> --date YYYY-MM-DD --crop <code>` runs the live web report analysis and emits one JSON object. Its terrain screening combines NMT and BDOT10k data. See the [web app guide](webapp/README.md) for the API, data limits and local setup.
- `yield_links.py`: weather indicators vs regional GUS yields in 8 regions.
- `farm_economics.py` + `dzialki/economics.py`: yield response to water deficit fitted on GUS yields of 9 crops, revenue and gross margin per parcel at GUS prices and ODR costs, and the money value (NPV, payback, worst/best season) of irrigation, retention measures and a crop change ([docs](docs/farm_economics.md)).
- `farm_options.py`: every option on every parcel of a gmina in water and money: crop choice by soil complex, earlier sowing, catch crops, no-till mulch, subsoiling, runoff retention, pond as water source ([docs](docs/farm_options.md)).
- `irrigation_plan.py` + `dzialki/irrigation_layout.py`: hose-reel lane layout for a parcel (spacing vs wind, direction, setback, hydrants, reel speed, runoff and capacity checks), compared with the rule of thumb ([docs](docs/irrigation_placement.md)).
- `coboru_validate.py`, `coboru_calibrate.py`, `four_tests.py`: trial-level validation, calibration (2016–20 train / 2021–25 test) and cause diagnosis.
- `dzialki/`:
  - `sources.py`: cached API clients
  - `soilhydro.py`: SoilGrids → Rosetta
  - `crops.py`: declared crops
  - `swapweather.py`: IMGW → SWAP weather
  - `model.py`: bucket and Penman-Monteith
  - `drought.py`: deficit engine, soil-map textures, crop calendars, Shapley cause split
  - `coboru.py`: report parser
  - `terrain.py`: flow routing
  - `stations.py`: station table
- Reports:
  - `VALIDATION.md`
  - `docs/problems.md` (independent review) and `docs/problems_response.md` (status of each point)
  - `water_retention_model_studies.md`, `german_melioration_report.md`, `notes/`

## Setup
```bash
uv sync                      # Python 3.12, pySWAP pinned to 0.3.9; SWAP executable downloads on first run
sudo dnf install poppler-utils   # provides pdftotext (COBORU parsing)
uv run python run.py --points 150 --year 2025
uv run python swap_parcel.py 260305_5.0022.271/2 --season 2025
uv run python coboru_validate.py && uv run python coboru_calibrate.py && uv run python four_tests.py
```
If PyPI downloads stall on your network, download the wheels listed in `uv.lock` in parallel, install them with `uv pip install --no-index --find-links <dir>`, then use `uv run --no-sync`.

`swap_parcel.py` patches two pySWAP 0.3.9 bugs at runtime, because winter crops need vernalisation:
- the validator asks for `verntb` while the field is named `vernrtb`;
- the crop file is written with `VERNTB` while SWAP 4.2 reads `VERNRTB`.

## KOWR web application

The web application for the KOWR challenge lives in [webapp/](webapp/README.md). Its backend uses
its own uv environment. From the repository root, run
`uv run --no-project --python 3.12 python webapp/dev.py` to install the locked dependencies
and start the app. See the [KOWR task requirements and judging criteria](docs/kowr-task.md)
and the [required source documents](AGENTS.md#obowiązkowe-źródła-zadania-kowr).
