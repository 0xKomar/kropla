# Architektura aplikacji

Ścieżki niżej są względne wobec katalogu `webapp/`. Backend webowy korzysta z własnego projektu uv w `backend/`. Kod analityczny Parcels ma osobne środowisko w katalogu głównym.

- `backend/kowr_api/` zawiera aplikację FastAPI i modele HTTP Pydantic. `backend/tests/` zawiera testy API.
- Trasa `/api/report` uruchamia `../parcel_report.py` interpreterem analitycznym z katalogu głównego. Proces zwraca jeden obiekt JSON, który backend przekształca w kontrakt raportu. Klucz pamięci podręcznej obejmuje działkę, datę i uprawę.
- `frontend/src/` zawiera interfejs React i mapę Leaflet. Wywołania HTTP korzystają z klienta typowanego przez schemat OpenAPI w `frontend/src/api/`.
- `frontend/e2e/` zawiera testy przeglądarkowe z rzeczywistym backendem. Playwright uruchamia oba serwery na portach 4173 i 8001.
- W środowisku deweloperskim Vite przekazuje `/api` do FastAPI. Przy publikacji interfejs i API muszą być osiągalne przez to samo źródło, z trasami `/api/*` obsługiwanymi przez FastAPI.

Zmiany kontraktu zaczynają się w modelach i trasach FastAPI. Generator eksportuje schemat JSON i tworzy z niego typy TypeScript. Commit zawiera zmianę źródła i oba pliki wygenerowane.
