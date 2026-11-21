# Aplikacja webowa KOWR

Punktem startowym aplikacji jest katalog `webapp/` w repozytorium Parcels. Zakres zadania i kryteria oceny opisuje [notatka o zadaniu KOWR](../docs/kowr-task.md). Strona w przeglądarce sprawdza połączenie z API przez `GET /api/health`. Dokumentacja interaktywna FastAPI jest dostępna pod `http://127.0.0.1:8000/docs` po uruchomieniu backendu.

`GET /api/demo/report` udostępnia archiwalne wyniki modelowania terenu dla działki `260305_5.0022.271/2` w Zakrzowie, w gminie Skalbmierz. Przykład działa na danych zapisanych w repozytorium. Parametr `parcel_id` jest opcjonalny. API zwraca `404` dla pozostałych działek.

### Raport częściowy

`GET /api/demo/partial-report` zwraca ten sam archiwalny raport z dodatkowym obiektem `evidence`. Parametry i odpowiedź `404` są takie same jak w `GET /api/demo/report`. Wcześniejsza trasa zachowuje swój format.

- `evidence.terrain` ma status `available` i typ `modeled`. Dane są w `terrain`, a źródło, data i rozdzielczość w `terrain.source`. Odpływ dla działki podajemy w milimetrach, a odpływ dla punktów w metrach sześciennych. Obie wartości dotyczą scenariuszy modelu.
- `evidence.water_deficit` ma status `unavailable`. Brakuje danych o uprawie oraz danych do oceny bieżącej i wieloletniej.
- `evidence.recommendations` ma status `not_generated` z powodu braku oceny. Punkty modelu w `terrain.candidates` są miejscami do sprawdzenia w terenie.

Przy dwóch ostatnich stanach interfejs może pokazać polskie pole `reason`. Odpowiedź `200` oznacza, że przykład jest dostępny. Każde pole `status` opisuje dostępność wyniku danej sekcji.

## Uruchomienie lokalne

Wymagane są Python 3.12, uv, Node.js 24 i pnpm w wersji z `frontend/package.json`.

W pierwszym terminalu, z katalogu repozytorium Parcels:

```sh
cd webapp/backend
uv sync --locked
uv run --locked uvicorn kowr_api.main:app --reload --host 127.0.0.1 --port 8000
```

W drugim terminalu, z katalogu repozytorium:

```sh
cd webapp/frontend
pnpm install --frozen-lockfile
pnpm dev
```

Otwórz adres wyświetlony przez Vite, domyślnie `http://127.0.0.1:5173`. Vite przekazuje żądania `/api` na port 8000. Aby użyć innego lokalnego backendu, ustaw `KOWR_API_URL` przed uruchomieniem Vite.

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

Układ katalogów i połączenie serwisów opisuje [architektura](docs/architecture.md). Interfejs startowy pokazuje stan API i korzysta z tokenów [wstępnie wybranego kierunku Atlas](docs/atlas-design.md). Interaktywną mapę obejmuje osobne wdrożenie.
