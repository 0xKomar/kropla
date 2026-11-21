# Aplikacja webowa KOWR

Punktem startowym aplikacji jest katalog `webapp/` w repozytorium Parcels. Zakres zadania i kryteria oceny opisuje [notatka o zadaniu KOWR](../docs/kowr-task.md). Strona w przeglądarce sprawdza połączenie z API przez `GET /api/health`. Dokumentacja interaktywna FastAPI jest dostępna pod `http://127.0.0.1:8000/docs` po uruchomieniu backendu.

`GET /api/demo/report` udostępnia archiwalne wyniki modelowania terenu dla działki `260305_5.0022.271/2` w Zakrzowie, w gminie Skalbmierz. Przykład działa na danych zapisanych w repozytorium. Parametr `parcel_id` jest opcjonalny. API zwraca `404` dla pozostałych działek.

## Raport działki na żywo

Backend udostępnia raport dla dowolnej działki w Polsce:

- `GET /api/crops` – lista upraw z polskimi nazwami.
- `GET /api/parcels/at?lon=…&lat=…` – działka w punkcie (WGS84) z ULDK.
- `GET /api/parcels/search?q=…` – pełny identyfikator TERYT (np. `260305_5.0022.271/2`) albo nazwa obrębu i numer (np. `Zakrzów Skalbmierz 271/2`; gmina może stać przed albo po obrębie). Gdy sama nazwa obrębu i numer pasują do działek w kilku gminach (np. `Zakrzów 271/2`), API zwraca `404` z listą gmin do wyboru.
- `GET /api/report?parcel_id=…&crop=…&date=RRRR-MM-DD` – raport `ParcelReport`. Data jest opcjonalna, domyślnie dzisiejsza. Daty z przyszłości i starsze niż 10 lat dają `422`. Nieznana działka daje `404`, a niedostępne źródło danych `502`.

Raport liczy moduł analityczny Parcels (`parcel_report.py` w katalogu głównym repozytorium). Backend uruchamia go jako osobny proces interpreterem ze zmiennej `PARCELS_PYTHON`. Domyślnie jest to `<repozytorium>/.venv/bin/python`, czyli środowisko z numpy, scipy, shapely, rasterio i pyproj. Wynik trafia do pamięci podręcznej według działki, daty i uprawy.

Przy ciepłej pamięci podręcznej danych raport powstaje w 5–15 s. Pierwsza analiza w nowym powiecie pobiera BDOT10k (20–60 MB) i arkusze NMT (ok. 35 MB każdy). Zależnie od łącza trwa to kilka minut. Gdy proces przekroczy 120 s, API zwraca `504`, a pobieranie trwa w tle. Kolejne zapytanie o tę samą działkę odbiera gotowy wynik. Dane trafiają do `data/raw` i `data/cache`.

Przykładowa pełna odpowiedź dla działki w Zakrzowie: `backend/kowr_api/demo_data/report_example.json`.

## Uruchomienie lokalne

Wymagane są Python 3.12, uv, Node.js 24 i pnpm w wersji z `frontend/package.json`.

W pierwszym terminalu, z katalogu repozytorium Parcels:

```sh
cd webapp/backend
uv sync --locked
uv run --locked uvicorn kowr_api.main:app --reload --host 127.0.0.1 --port 8000
```

Raport na żywo wymaga środowiska analitycznego w katalogu głównym (`uv sync` według [README repozytorium](../README.md)). Inny interpreter wskaż zmienną, np. `PARCELS_PYTHON=/ścieżka/do/python uv run --locked uvicorn …`.

W drugim terminalu, z katalogu repozytorium:

```sh
cd webapp/frontend
pnpm install --frozen-lockfile
pnpm dev
```

Otwórz adres wyświetlony przez Vite, domyślnie `http://127.0.0.1:5173`. Vite przekazuje żądania `/api` na port 8000. Aby użyć innego lokalnego backendu, ustaw `KOWR_API_URL` przed uruchomieniem Vite.

## Interfejs

Aplikacja „Woda na działce” to pełnoekranowa mapa (Leaflet) z polem wyszukiwania działki i pływającym panelem raportu (na telefonie panel jest wysuwanym arkuszem). Rolnik klika działkę lub wpisuje jej numer, wybiera uprawę i dostaje raport z `GET /api/report`: najważniejsze wnioski, ponumerowane działania z pinezkami na mapie, sąsiadów i instytucje do rozmowy, miejsca narażone, 10 sezonów wody dla uprawy oraz źródła. Liczby są ukryte pod „Skąd to wiemy?”. Przycisk „Drukuj / zapisz PDF” drukuje raport jako dokument A4 ze szkicem mapy.

Kod jest w `frontend/src/`: `api/` (typowany klient), `map/` (mapa i warstwy WMS), `report/` (sekcje raportu), `panel/` i `ui/` (karty, kontrolki). W trybie deweloperskim adres `http://127.0.0.1:5173/?mock=1` działa bez backendu na przykładowym raporcie dla Zakrzowa (`frontend/src/mocks/`); parametr `delay` ustawia czas symulowanej analizy w milisekundach.

## Kontrole

Z katalogu `webapp/backend/`:

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked pytest
```

Z katalogu `webapp/frontend/`:

```sh
pnpm lint
pnpm format:check
pnpm test
pnpm build
pnpm exec playwright install chromium
pnpm test:e2e
```

Playwright sam uruchamia frontend i backend, używając portów 4173 i 8001. Na Linuksie do instalacji zależności systemowych Chromium służy `pnpm exec playwright install --with-deps chromium`.

## Aktualizacja kontraktu API

Z katalogu repozytorium:

```sh
(cd webapp/backend && uv run --locked python -m kowr_api.export_openapi)
pnpm --dir webapp/frontend api:generate
```

Zapisz razem zmiany w modelach i trasach oraz wygenerowane `webapp/frontend/openapi.json` i `webapp/frontend/src/api/schema.d.ts`. CI sprawdza zgodność obu plików ze źródłem.

Układ katalogów i połączenie serwisów opisuje [architektura](docs/architecture.md). Interfejs startowy pokazuje stan API. Wybór docelowego projektu interfejsu jest otwarty.
