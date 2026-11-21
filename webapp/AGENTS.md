# Aplikacja webowa KOWR

Przed pracą przeczytaj obowiązkowe dokumenty wskazane w [głównym AGENTS.md](../AGENTS.md).

- Frontend działa w React i TypeScript w trybie ścisłym. Backend korzysta z FastAPI, Pydantic v2 i Pythona 3.12.
- Używaj nazw technicznych po angielsku i komunikatów w interfejsie po polsku. Bieżący kierunek interfejsu to [Atlas w palecie grafit](docs/atlas-design.md). Używaj wspólnych tokenów palety, gdy wdrażasz jego elementy.
- FastAPI jest źródłem kontraktu HTTP. Po zmianie kontraktu wygeneruj `frontend/openapi.json` i `frontend/src/api/schema.d.ts` według [README](README.md).
- Uruchom kontrole i testy z [README](README.md) dla zmienionych części. Dodaj test regresji, gdy bieżące testy nie obejmują zmiany zachowania.
- Danych źródłowych, raportów, kluczy i innych lokalnych danych roboczych nie umieszczaj w repozytorium. Do demonstracji i jej testów służy dołączony przykład `backend/kowr_api/demo_data/zakrzow.json` oparty na publicznych źródłach. W pozostałych testach używaj minimalnych danych syntetycznych.
