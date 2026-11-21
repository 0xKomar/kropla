# Aplikacja webowa KOWR

Punktem startowym aplikacji jest katalog `webapp/` w repozytorium Parcels. Zakres zadania i kryteria oceny opisuje [notatka o zadaniu KOWR](../docs/kowr-task.md). Strona pozwala wybrać działkę na mapie lub wyszukać ją po identyfikatorze. Dokumentacja interaktywna FastAPI jest dostępna pod `http://127.0.0.1:8000/docs` po uruchomieniu backendu.

`GET /api/demo/report` udostępnia archiwalne wyniki modelowania terenu dla działki `260305_5.0022.271/2` w Zakrzowie, w gminie Skalbmierz. Przykład działa na danych zapisanych w repozytorium. Parametr `parcel_id` jest opcjonalny. API zwraca `404` dla pozostałych działek.

### Raport częściowy

`GET /api/demo/partial-report` zwraca ten sam archiwalny raport z dodatkowym obiektem `evidence`. Parametry i odpowiedź `404` są takie same jak w `GET /api/demo/report`. Wcześniejsza trasa zachowuje swój format.

- `evidence.terrain` ma status `available` i typ `modeled`. Dane są w `terrain`, a źródło, data i rozdzielczość w `terrain.source`. Odpływ dla działki podajemy w milimetrach, a odpływ dla punktów w metrach sześciennych. Obie wartości dotyczą scenariuszy modelu.
- `evidence.water_deficit` ma status `unavailable`. Brakuje danych o uprawie oraz danych do oceny bieżącej i wieloletniej.
- `evidence.recommendations` ma status `not_generated` z powodu braku oceny. Punkty modelu w `terrain.candidates` są miejscami do sprawdzenia w terenie.

Przy dwóch ostatnich stanach interfejs może pokazać polskie pole `reason`. Odpowiedź `200` oznacza, że przykład jest dostępny. Każde pole `status` opisuje dostępność wyniku danej sekcji.

## Raport działki na żywo

Aplikacja udostępnia następujące trasy. Wynik analizy zależy od dostępności źródeł dla działki.

- `GET /api/crops` – lista upraw z polskimi nazwami.
- `GET /api/parcels/at?lon=…&lat=…` – działka w punkcie (WGS84) z ULDK.
- `GET /api/parcels/search?q=…` – pełny identyfikator TERYT (np. `260305_5.0022.271/2`) albo nazwa obrębu i numer (np. `Zakrzów Skalbmierz 271/2`; gmina może stać przed albo po obrębie). Gdy sama nazwa obrębu i numer pasują do działek w kilku gminach (np. `Zakrzów 271/2`), API zwraca `404` z listą gmin do wyboru.
- `GET /api/report?parcel_id=…&crop=…&date=RRRR-MM-DD` – raport `ParcelReport`. Data jest opcjonalna, domyślnie dzisiejsza. Daty z przyszłości i starsze niż 10 lat dają `422`. Nieznana działka daje `404`. Po 30 s API zwraca `202` ze stanem przetwarzania, informacją o ponowieniu oraz częściowym raportem, jeśli dane są już dostępne. Ponowienie z tą samą działką, datą i uprawą kontynuuje odczyt tego samego zadania.

Raport liczy moduł analityczny Parcels (`parcel_report.py` w katalogu głównym repozytorium). Backend uruchamia go jako osobny proces interpreterem ze zmiennej `PARCELS_PYTHON`. Domyślnie jest to `<repozytorium>/.venv/bin/python`, czyli środowisko z numpy, scipy, shapely, rasterio i pyproj. Wynik trafia do pamięci podręcznej według działki, daty i uprawy.

Pierwsza analiza może pobrać duże pliki NMT i BDOT10k. Czas odpowiedzi zależy od źródeł i stanu lokalnej pamięci podręcznej. Dane trafiają do `data/raw` i `data/cache`. [Czytnik WCS](../notes/terrain-window-reader.md) pozostaje osobnym narzędziem pomiarowym. Przygotowany Copernicus SWI jest osobnym kontekstem regionalnym w pełnym raporcie i na wydruku. Model bilansu wody i zalecenia korzystają z dotychczasowych źródeł lokalnych.

Przykładowa pełna odpowiedź dla działki w Zakrzowie: `backend/kowr_api/demo_data/report_example.json`.

## Uruchomienie lokalne

Wymagane są Python 3.12, uv, Node.js 24 i pnpm w wersji z `frontend/package.json`.

W pierwszym terminalu, z katalogu repozytorium Parcels:

```sh
cd webapp/backend
uv sync --locked
uv run --locked uvicorn kowr_api.main:app --reload --host 127.0.0.1 --port 8000
```

Raport na żywo wymaga środowiska analitycznego w katalogu głównym (`uv sync --locked` według [README repozytorium](../README.md)). Inny interpreter wskaż zmienną, np. `PARCELS_PYTHON=/ścieżka/do/python uv run --locked uvicorn …`.
Przygotowanie regionalnych danych NMT, BDOT10k i IMGW przed pierwszym zapytaniem opisuje [instrukcja wraz z pomiarami](../notes/report-regional-performance.md). Dołącz bazę SWI jako `KOWR_SWI_CACHE=/pełna/ścieżka/do/regional.sqlite3`, zgodnie z [instrukcją przygotowania SWI](../docs/swi-regional-cache.md).

W drugim terminalu, z katalogu repozytorium:

```sh
cd webapp/frontend
pnpm install --frozen-lockfile
pnpm dev
```

Otwórz adres wyświetlony przez Vite, domyślnie `http://127.0.0.1:5173`. Vite przekazuje żądania `/api` na port 8000. Aby użyć innego lokalnego backendu, ustaw `KOWR_API_URL` przed uruchomieniem Vite.

## Interfejs

Aplikacja „Woda na działce” korzysta z mapy Leaflet z wyszukiwaniem działki i panelem raportu. Rolnik wskazuje działkę, wybiera uprawę i otrzymuje mapę, dostępne obserwacje oraz źródła. Jeżeli brakuje oceny wodnej, raport pokazuje powód i pozostawia zalecenia puste. Po 30 s interfejs pokazuje dostępne dane częściowe i pozwala dalej czekać na raport. Szczegóły liczbowe są pod „Skąd to wiemy?”. Przycisk „Drukuj / zapisz PDF” otwiera wydruk raportu.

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

Układ katalogów i połączenie serwisów opisuje [architektura](docs/architecture.md). Punktem odniesienia dla interfejsu jest [wstępnie wybrany kierunek Atlas](docs/atlas-design.md).
