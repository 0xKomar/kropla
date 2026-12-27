# Kropla

**HackNation 2026 · KOWR**

Select a farm parcel to see where rainwater flows and where it might collect. Explore the terrain map, compare retention options and ask Pola about available subsidies.

![Kropla / Parcels web dashboard — LiDAR water flow and retention map, subsidy overview, and docked Pola assistant for parcel 271/2 in Zakrzów](docs/screenshot-dashboard-pola.png)

---

## How it works

**The problem.** Polish farmers lose yield to seasonal droughts in roughly 6 out of 10 seasons, yet the public data needed to diagnose where water runs off, where small retention ponds or windbreaks make physical and financial sense, and which ARiMR/regional subsidies apply is scattered across incompatible geoportals, hydrological records, and legal PDFs.

**The solution.** **Parcels (Kropla)** lets a farmer click a cadastral parcel on the map (or select up to 10 adjacent parcels as one combined farm area), pick a crop, and get an actionable field diagnosis in seconds:
1. **Where water flows and pools:** 1 m LiDAR flow accumulation (`GUGiK NMT`) fused with `BDOT10k` hydrography to identify runoff paths, pond siting candidates, weir backwater zones, and windbreak placements.
2. **Why drought hits this field:** Daily FAO-56 Penman-Monteith water balance (2004–2025) with Shapley attribution splitting deficit into climate, soil, runoff, groundwater, and crop choice, plus regional Copernicus SWI satellite context.
3. **What pays off and what funding fits:** Farm economics (NPV, payback, break-even yield), Natura 2000 & legal checks, subsidy matching + local funding call search, A4 printable report export, and **Pola** — a docked AI assistant grounded in the selected parcel's analysis.

> **Scientific honesty note:** The agronomic models are screening and research tools, not validated single-field yield predictors. Full validation against COBORU variety trials and GUS regional statistics is documented in [`VALIDATION.md`](VALIDATION.md) and [`docs/problems.md`](docs/problems.md).

---

## Features

Parcels combines a Python geospatial/hydrological modeling core with a full-stack web application (**React 19 + TypeScript + Leaflet** frontend and **FastAPI** backend):

- **Interactive Polish parcel workspace (`webapp/`):** Search by TERYT parcel ID or click directly on the Leaflet map (GUGiK ULDK + KIEG boundaries + OSM/orthophoto layers), combine up to 10 parcels geometrically into one analysis window, and inspect terrain overlays (`P1..P3` pond candidates, `Z1..Z2` retention zones, `W` windbreak strip, runoff streams).
- **Docked Pola assistant (`kowr_api/pola.py`, `PolaChat.tsx`):** Context-aware conversational advisor that answers farmer questions about the active parcel's runoff, retention steps, and matching subsidies, with suggested quick prompts and guided onboarding.
- **Funding, eligibility & A4 PDF report:** Matches actions to Polish agricultural/water subsidy programs, estimates financial support, checks local calls and nearby advisors/contractors, and renders a print-ready A4 farm water report.
- **Open-data hydrological & economic engine (`dzialki/`, `parcel_report.py`, `parcel_terrain.py`, `drought_causes.py`, `farm_economics.py`, `irrigation_plan.py`, `swap_parcel.py`):** Integrates GUGiK ULDK/NMT/BDOT10k, ISRIC SoilGrids 2.0 + Rosetta 3, ARiMR GSA declared crops, IMGW synoptic weather, GUS BDL yields/prices, COBORU trials, and optional SWAP 4 + WOFOST physics simulation.
- **Verified build & test suite:** Backend pytest suite passes (**316/316 passed**), and the TypeScript + Vite production frontend builds cleanly (`tsc --noEmit && vite build`).

### Open Data Sources

| Layer | Public Source |
|---|---|
| Cadastral parcel geometry | GUGiK ULDK / KIEG |
| 1 m LiDAR elevation & hydrography | GUGiK NMT + BDOT10k |
| Soil map & hydraulic parameters | Geoportal 1:5000 WMS + ISRIC SoilGrids 2.0 + Rosetta 3 |
| Declared crops | ARiMR GSA (`gsa_public` WFS) + JRC EUCROPMAP fallback |
| Weather & satellite moisture | IMGW synoptic stations + Copernicus SWI |
| Yields, prices & trial validation | GUS BDL API + COBORU PDO reports |

### Repository Layout

```text
webapp/
  backend/kowr_api/       FastAPI server: parcel lookup, analysis runner, Pola assistant, funding & PDF endpoints
  frontend/src/           React 19 + Leaflet UI: MapView, ParcelCard, ReportPanel, PolaChat, dashboard
dzialki/                  Core Python library (FAO-56 water balance, Shapley drought split, flow routing, economics, sources)
parcel_report.py          End-to-end live parcel report generator (single or combined multi-parcel geometry)
parcel_terrain.py         1 m / 5 m LiDAR flow accumulation, pond & windbreak siting (+ optional C++ terrain_flow.cpp)
drought_causes.py         Multi-year drought attribution and ordered retention recommendations
farm_economics.py         Crop yield response, gross margin, NPV and payback calculations
irrigation_plan.py        Hose-reel irrigation lane layout and capacity checks
swap_parcel.py            SWAP 4 + WOFOST physics simulation for winter wheat
docs/                     KOWR task brief, Polish knowledge base, validation notes, design decisions
data/                     Public validation & regional summary datasets (COBORU, GUS, IUNG, Skalbmierz/Pniewy/Kruszwica)
```

---

## Run Locally

### Prerequisites

- **Python 3.12** + [**uv**](https://docs.astral.sh/uv/)
- **Node.js 24** + **pnpm** (version pinned in `webapp/frontend/package.json`)

### 1. Start the Full Web Application (Recommended)

From the repository root, run the unified launcher (sets up the analysis and backend `uv` environments, installs frontend packages, and starts both servers):

```bash
uv run --no-project --python 3.12 python webapp/dev.py
```

- Web app: `http://127.0.0.1:5173/`
- Instant demo mode (built-in Zakrzów parcel `260305_5.0022.271/2`, zero wait): `http://127.0.0.1:5173/?mock=1&delay=0`
- Backend OpenAPI docs: `http://127.0.0.1:8000/docs`
- Custom ports (if `:8000` or `:5173` are occupied): `uv run --no-project --python 3.12 python webapp/dev.py --api-port 8010 --web-port 5180`

Optional environment variables:
- `OPENAI_API_KEY` — enables live LLM responses in Pola (without it, the app and demo flow remain fully browsable).
- `EXA_API_KEY` — enables live Exa search for local funding calls and nearby advisors/contractors.

### 2. Run Tests & Builds

```bash
# Web backend checks & tests
cd webapp/backend
uv sync --locked
uv run --locked pytest -q

# Web frontend build & unit tests
cd ../frontend
pnpm install --frozen-lockfile
pnpm test
pnpm build

# Core Python hydrology/agronomy CLI (from repo root)
uv sync
uv run python run.py --points 150 --year 2025
```

For Polish technical documentation, task requirements, and regional cache setup, see [`webapp/README.md`](webapp/README.md), [`docs/knowledge-base/README.md`](docs/knowledge-base/README.md), and [`VALIDATION.md`](VALIDATION.md).
