# Architektura i kod

## Repozytorium i gałęzie (stan 2026-11-21, ~17:00)

Repo: `NeonFeline/Parcels` (prywatne). Gałąź domyślna `main`.

| gałąź / PR | co zawiera |
|---|---|
| `main` | modele i analizy: `run.py`, `swap_parcel.py`, `parcel_terrain.py`, walidacja (`yield_links.py`, `coboru_*.py`, `four_tests.py`, `ndvi_fields.py`), `dzialki/`, raporty `VALIDATION.md`, `docs/problems*.md` |
| `feat/kowr-webapp-bootstrap` (**PR #3**, otwarty) | aplikacja webowa `webapp/` (FastAPI + React/TS), `AGENTS.md`, `docs/kowr-task.md`, demo Zakrzów, CI |
| `feat/terrain-report` (lokalnie, w toku) | raport działki na żywo: `parcel_report.py`, `dzialki/risk.py`, `dzialki/waterhistory.py`, `dzialki/imgw.py`, `dzialki/bdot.py`, `dzialki/webmap.py`, kontrakt `webapp/backend/kowr_api/report_models.py`, trasy `parcels.py`, panele frontendu |

## Przepływ danych dla jednej działki

```
identyfikator działki / punkt na mapie
  └─ ULDK GUGiK ─────────────► geometria (EPSG:2180), gmina, obręb
       ├─ mapa glebowo-rolnicza WMS ─► kompleks, typ gleby
       ├─ SoilGrids 2.0 WCS ─► tekstura, gęstość, SOC (6 głębokości do 2 m)
       │     └─ Rosetta 3 ─► van Genuchten (θr, θs, α, n, Ks) → TAW
       ├─ ARiMR GSA WFS/SHP ─► zadeklarowana uprawa (fallback: EUCROPMAP 2022)
       ├─ IMGW synop (3 najbliższe stacje, IDW) ─► T, opad, usłonecznienie, wiatr, prężność pary
       │     └─ Penman-Monteith ET0 ─► bilans FAO-56 (10 sezonów) ─► niedobór, dni stresu
       ├─ NMT LiDAR 1 m ─► wypełnianie zagłębień, D8, akumulacja, spadek, TWI
       │     └─ + BDOT10k (drogi, rowy, wody, budynki, las) ─► strefy ryzyka, stawy, zastawki, pasy wiatrochronne
       └─ GUS BDL ─► plony regionalne do kontekstu i walidacji
  └─► JSON z surowymi liczbami (parcel_report.py) ─► backend formatuje raport dla rolnika ─► frontend (mapa + raport + druk)
```

Sieciowe części (`parcel_report.py`) idą w wątkach równolegle z modelem terenu. Raport z ciepłym cache trwa ~5–10 s (limit jury: 30 s).

## Moduły `dzialki/`

| moduł | rola |
|---|---|
| `sources.py` | klienci API z cache na dysku (`cached_get`), throttling (BDL 100 zapytań/15 min, SoilGrids ~5/min); ULDK, mapa glebowa, BDL |
| `soilhydro.py` | SoilGrids → Rosetta, parametry van Genuchtena per warstwa 0–200 cm |
| `crops.py` | uprawa per działka z GSA ARiMR (WFS 2025–26, SHP 2020–24), EUCROPMAP jako zapas |
| `model.py` | ET0 (Hargreaves, Penman-Monteith), krzywa Kc, kubełek FAO-56, odpowiedź plonu FAO-33 |
| `swapweather.py` | pogoda IMGW → plik SWAP (reguły FAO-56 dla braków) |
| `terrain.py` | NMT: arkusze, priority-flood (Barnes 2014), D8, spadek, cieniowanie, odpływ SCS |
| `stations.py`, `imgw.py` | tabela stacji synoptycznych i pobieranie dobowych/godzinowych danych IMGW |
| `coboru.py` | parser raportów PDO COBORU (walidacja) |
| `bdot.py` | warstwy BDOT10k per powiat, strefy wykluczeń, cieki do „wypalenia” w NMT |
| `risk.py` | strefy erozji, podmakania i przesychania z akumulacji i spadku (TWI) |
| `waterhistory.py` | 10 sezonów bilansu wodnej uprawy w jednym miejscu (raport na żywo) |
| `webmap.py` | samodzielna mapa Leaflet (GeoJSON w HTML, podkład OSM + ortofoto Geoportalu) |

## Skrypty w katalogu głównym

| skrypt | do czego |
|---|---|
| `run.py` | przesiew działek w gminie (bilans tylko na zadeklarowanej pszenicy ozimej), walidacja z GUS |
| `swap_parcel.py` | SWAP 4 + WOFOST dla jednej działki (tylko pszenica ozima; poprawki dwóch błędów pySWAP 0.3.9) |
| `parcel_terrain.py` | spływ powierzchniowy, kandydaci na stawy (objętość dla wałów 1/1,5/2 m), zastawki na rowach, pas wiatrochronny; PNG + JSON + HTML |
| `parcel_report.py` | jeden JSON z surowymi liczbami raportu (kody wyjścia: 3 brak działki, 4 brak terenu, 2 złe argumenty) |
| `yield_links.py`, `coboru_validate.py`, `coboru_calibrate.py`, `four_tests.py`, `ndvi_fields.py` | walidacja i diagnostyka (patrz [Modele i walidacja](modele-i-walidacja.md)) |

## Aplikacja webowa (`webapp/`, PR #3)

- **Backend:** FastAPI, Pydantic v2, Python 3.12, osobny projekt uv w `webapp/backend/`. `GET /api/health`, `GET /api/demo/report` (zapisany przykład Zakrzów). Dokumentacja pod `/docs`.
- **Frontend:** React + TypeScript (strict), Vite, pnpm, klient typowany ze schematu OpenAPI (`frontend/openapi.json`, `src/api/schema.d.ts`, generowane — CI sprawdza zgodność).
- **Testy:** ruff, mypy, pytest; eslint, vitest, Playwright e2e (porty 4173/8001).
- **Kontrakt raportu** (`report_models.py`, w toku): każdy blok zaczyna się od prostego wniosku (`title`, `text`), a liczby uzasadniające są w `why` (`Explanation`), pokazywane na żądanie. Wartości w `Fact.value` są już sformatowane po polsku (przecinek dziesiętny, jednostka). Bloki: `ParcelSummary`, `Finding`, `Action`, `Risk`, `SeasonWater`, `SoilInfo`, `WaterHistory`, `MapLayer`, `Source`, `Partner`.
- Przy publikacji frontend i `/api/*` pod jednym originem.
