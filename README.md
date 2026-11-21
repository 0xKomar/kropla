# Parcels — soil water, crops and income for Polish farm parcels

Per-parcel modelling of farmland in Poland from open data: cadastral parcels, the soil map,
soil hydraulic properties, declared crops and weather. The results are reconciled with official
statistics for the gmina and region, and the season is simulated physically with **SWAP 4 + WOFOST**.

Test area: gmina **Skalbmierz** (świętokrzyskie, black soils on loess).

## Data sources (all open)
| What | Source |
|---|---|
| Parcel geometry | GUGiK ULDK |
| Soil-agricultural map 1:5000 (complex, soil type) | Geoportal WMS |
| Soil texture, bulk density, 6 depths to 2 m | ISRIC SoilGrids 2.0 (WCS) |
| van Genuchten parameters | Rosetta 3 pedotransfer (`rosetta-soil`) |
| Declared crop per field | ARiMR GSA (`gsa_public` WFS, 2025–26; shapefiles 2020–24) |
| Fallback crop map | JRC EUCROPMAP 2022 |
| Weather | IMGW synop: daily (T, rain, sunshine) + hourly (wind, vapour pressure) |
| Yields, prices, gmina statistics | GUS BDL API |

## Code
- `run.py`: samples parcels in a gmina and runs a simple water-balance model per parcel (FAO-56 water balance plus FAO-33 yield response). Parcel yields are calibrated to the GUS regional yield. Outputs go to `data/out/`, including a year-by-year check against GUS yields.
- `swap_parcel.py`: physics-based season simulation for one parcel. SWAP solves the Richards equation for water movement in a 2 m profile with free drainage at the bottom; WOFOST simulates winter wheat. Writes a figure to `data/swap/`.
- `dzialki/sources.py`: API clients with an on-disk cache. `soilhydro.py`: SoilGrids → Rosetta. `crops.py`: declared crops. `swapweather.py`: IMGW → SWAP weather file. `model.py`: water-balance model.
- `parcel_terrain.py`: surface-water flow on the 1 m LiDAR terrain model around one parcel, with BDOT10k masks
  (roads, buildings, forest, water excluded; ditches and streams burnt into the terrain). Proposes ponds (with basin
  volume for 1/1.5/2 m embankments and the neighbouring parcel they sit on), weirs on ditches and a windbreak.
  Writes `data/terrain/<parcel>.png`, `.json` and an interactive Leaflet map `.html`.
  `dzialki/terrain.py`: DEM download, depression filling, D8 flow. `dzialki/bdot.py`: BDOT10k layers and masks.
  `dzialki/webmap.py`: the interactive map.
- `parcel_report.py <parcel_id> --date YYYY-MM-DD --crop <code>`: one JSON object on stdout with everything the live
  web report needs: parcel (ULDK), terrain results from `parcel_terrain.analyze()`, risk zones (erosion, waterlogging,
  drying; `dzialki/risk.py`), soil, a 10-season FAO-56 water history for the crop from the nearest IMGW synop stations
  (`dzialki/waterhistory.py`, station table and data access in `dzialki/imgw.py`), GeoJSON map layers and sources.
  Logs go to stderr. The web backend runs it as a subprocess.
- Reports: `water_retention_model_studies.md`, `german_melioration_report.md`, `notes/`.

## Setup
```bash
uv sync                      # Python 3.12; pySWAP downloads the SWAP executable on first run
uv run python swap_parcel.py 260305_5.0022.271/2 --season 2025
uv run python run.py --points 150 --year 2025
```
If PyPI downloads stall on your network, download the wheels listed in `uv.lock` in parallel,
install them with `uv pip install --no-index --find-links <dir>`, then use `uv run --no-sync`.

Note: `swap_parcel.py` patches two pySWAP 0.3.9 bugs at runtime. The vernalisation table is
named `verntb` in the validator but `vernrtb` in SWAP, which breaks winter crops.

## KOWR web application

The web application for the KOWR challenge lives in [webapp/](webapp/README.md). Its backend uses
its own uv environment. See the [KOWR task requirements and judging criteria](docs/kowr-task.md)
and the [required source documents](AGENTS.md#obowiązkowe-źródła-zadania-kowr).
