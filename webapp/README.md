# Aplikacja webowa KOWR

Jeżeli zespół udostępnia przygotowane dane, przed uruchomieniem ustaw `PARCELS_STATIC_DATA_URL` na adres wersji plików. Frontend i backend pracują na Twoim komputerze. Pierwsze uruchomienie pobiera mały pakiet stacji IMGW, a raport korzysta ze wspólnych danych tylko dla wybranej okolicy. [Konfiguracja źródeł](../docs/national-report-data.md#katalog-wielu-regionów)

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
- `GET /api/report?parcel_id=…&crop=…&date=RRRR-MM-DD` – raport `ParcelReport`. Data jest opcjonalna, domyślnie dzisiejsza. Daty z przyszłości i starsze niż 10 lat dają `422`. Nieznana działka daje `404`. Po 30 s API zwraca `202` ze stanem przetwarzania i czasem do ponowienia. Ponowienie z tą samą działką, datą i uprawą kontynuuje odczyt tego samego zadania.
- `GET /api/funding/local?parcel_id=…&date=RRRR-MM-DD` – „Nabory w twojej okolicy”: ogłoszone, zapowiedziane i niedawno zakończone nabory dotacji gminy, powiatu, województwa (WFOŚiGW, wojewoda) i ARiMR na studnie, retencję, deszczówkę, spółki wodne, melioracje i zadrzewienia (`LocalFunding`). Wyszukiwanie korzysta z Exa i wymaga klucza w zmiennej `EXA_API_KEY` (lub `EXA_KEY`); bez klucza odpowiedź ma status `disabled`, a przy błędzie wyszukiwarki status `error`. Nieznana działka daje `404`, data z przyszłości `422`. Status naboru liczymy z dat podanych na stronie na dzień analizy. Dla daty analizy z przeszłości szukamy tylko stron opublikowanych do tego dnia i pomijamy strony bez daty, żeby raport nie korzystał z danych „z przyszłości”. Wynik dla gminy trafia na 7 dni do pamięci podręcznej (`data/cache/funding-search` albo katalog ze zmiennej `KOWR_FUNDING_CACHE`). Wynik błędny lub niepełny jest pamiętany 20 minut, żeby awaria wyszukiwarki nie uruchamiała płatnych zapytań przy każdym wczytaniu raportu. Zmienna `KOWR_FUNDING_DAILY_PLANS` (domyślnie 300) ogranicza liczbę nowych wyszukiwań gmin na dobę. Trasa nie spowalnia raportu, bo interfejs wywołuje ją osobno. Ręczne sprawdzenie gminy: `uv run --locked python -m kowr_api.funding_search --commune Żnin --county żniński --voivodeship kujawsko-pomorskie`.

- Aby przeanalizować kilka działek jako jeden obszar, podaj `parcel_id=combined` oraz powtarzany parametr `parcel_ids` z pełnymi identyfikatorami wszystkich wybranych działek. Przykład: `?parcel_id=combined&parcel_ids=ID1&parcel_ids=ID2&crop=maize`. Kolejność identyfikatorów nie zmienia zadania ani klucza pamięci podręcznej. Dla pojedynczej działki dotychczasowy kontrakt pozostaje bez zmian. Osobna wartość `combined` sprawia, że starszy serwer odrzuci takie żądanie zamiast niepostrzeżenie przeanalizować jedną działkę.

W interfejsie po wybraniu pierwszej działki użyj przycisku **Dodaj kolejną działkę**, a następnie wskaż ją na mapie lub wyszukaj po identyfikatorze. Można usunąć działkę z listy i wybrać maksymalnie 10 różnych działek. Granice są łączone geometrycznie przed uruchomieniem jednego modelu; wspólne fragmenty nie powiększają powierzchni dwukrotnie. Jedna wybrana uprawa dotyczy całego obszaru. Dane pogodowe i glebowe są w tej analizie wspólne, dlatego mogą nie oddawać różnic między działkami; raport podaje to ograniczenie.

Ze względu na rozmiar siatki terenu wspólne okno analizy (prostokąt otaczający granice wraz z 300 m buforu z każdej strony) może zajmować maksymalnie 4 km². Przy bardziej oddalonych lub bardzo dużych działkach API zwraca `422` z prośbą o wybranie mniejszego obszaru. Oddzielone działki mogą tworzyć geometrię wieloczęściową; dla niej nie jest wyznaczany jeden wspólny pas zadrzewień.

Raport liczy moduł analityczny Parcels (`parcel_report.py` w katalogu głównym repozytorium). Backend uruchamia go jako osobny proces interpreterem ze zmiennej `PARCELS_PYTHON`. Domyślnie jest to `<repozytorium>/.venv/bin/python`, czyli środowisko z numpy, scipy, shapely, rasterio i pyproj. Wynik trafia do pamięci podręcznej według działki, daty i uprawy.

Pierwsza analiza może pobrać duże pliki NMT i BDOT10k. Czas odpowiedzi zależy od źródeł i stanu lokalnej pamięci podręcznej. Dane trafiają do `data/raw` i `data/cache`. Przygotowany SWI może uzupełnić raport o regionalną obserwację satelitarną z datą i jakością.

Przykładowa pełna odpowiedź dla działki w Zakrzowie: `backend/kowr_api/demo_data/report_example.json`.

## Uruchomienie lokalne

Wymagane są `uv`, Node.js 24 i pnpm w wersji zapisanej w `frontend/package.json`. Z katalogu głównego repozytorium uruchom:

```sh
uv run --no-project --python 3.12 python webapp/dev.py
```

Polecenie przygotowuje osobne środowiska analizy i backendu oraz instaluje frontend z lockfile. Przed otwarciem portów ładuje biblioteki modelu. Czas pierwszego uruchomienia obejmuje instalację i importy. Raport jest obliczany dopiero po wybraniu działki, uprawy i daty. Po sprawdzeniu połączenia przez Vite pokaże adres `http://127.0.0.1:5173/`. Backend działa domyślnie na porcie 8000. Jeśli te porty są zajęte, podaj np. `--api-port 8010 --web-port 5180`. Zatrzymasz oba procesy przez Ctrl+C.

Na świeżej kopii wyszukiwarka i wybór z mapy korzystają z ULDK. Pierwszy pełny raport pobiera niezbędne dane analityczne do `data/raw` i `data/cache`; czas zależy od usług publicznych. Podczas pobierania aplikacja pokazuje czas oczekiwania i pozwala wrócić do działki. Gotowe dane regionalne są opcjonalne. Podgląd przykładu działa pod `http://127.0.0.1:5173/?mock=1&delay=0`.

Opcjonalne dane regionalne przygotuj według [instrukcji NMT, BDOT10k i IMGW](../notes/report-regional-performance.md), [instrukcji SWI](../docs/swi-regional-cache.md) oraz [instrukcji przygotowania indeksu działek](../docs/parcel-index.md).

Wspólny, opcjonalny katalog danych można wskazać przez `--data-root /srv/parcels`. Launcher rozpoznaje `egib.sqlite3`, `bdot.sqlite3`, `imgw/`, `swi.sqlite3` i `nmt/`. Zmienne środowiskowe mają pierwszeństwo. Bazy i partycje służą jako dane wejściowe. Raport powstaje na żądanie dla działki, daty i uprawy.

Interfejs i domyślne wywołanie API korzystają z dokładnego NMT w siatce 1 m, także przy analizie lokalizacji zbiorników. Klienci API mogą jawnie zamówić podgląd 5 m przez `terrain_mode=overview`. Obraz Docker zawiera skompilowane obliczenia przepływu. Lokalnie można je zbudować z katalogu głównego poleceniem `c++ -std=c++17 -O3 -fPIC -shared dzialki/terrain_flow.cpp -o dzialki/_terrain_flow.so`. Przy braku biblioteki działa implementacja Python.

## Pulpit rolnika, działania i wnioski, „Moje pola”

Gotowy raport otwiera się w układzie Kropla z trzema widokami:

- **Pulpit:** mapa działki w karcie z przełącznikami warstw, a obok krótkie podsumowanie:
  - karta Poli z etapem planu (Analiza → Wybór działań → Formalności → Wykonanie) i następnym krokiem;
  - woda w glebie i najlepszy krok w złotówkach;
  - przyczyny niedoboru w mm i dochód z hektara w kolejnych sezonach;
  - trzy pierwsze działania.
- **Działania i wnioski:**
  - plan z listą kroków, zapisywany w przeglądarce dla każdej działki;
  - opłacalność działań i porównanie upraw (**Przelicz** uruchamia raport dla innej uprawy);
  - zastawki na rowach: dokąd sięga spiętrzona woda i czyje działki obejmuje, procedura z Prawa wodnego (art. 395 pkt 11 i 15, art. 395a), gotowe powiadomienie do Wód Polskich i wzory zgód sąsiadów do pobrania;
  - wszystkie działania z dofinansowaniem, nabory w okolicy i partnerzy.
- **Mapa i raport:** dotychczasowy pełny raport z legendą, źródłami i wydrukiem.

Asystentka **Pola** jest panelem dokowanym z prawej strony na każdym widoku. Otwiera ją przycisk w nagłówku. Na pulpicie widać jej ostatnią odpowiedź i etap planu. Na telefonie widoki są pod dolnym paskiem zakładek: **Pulpit**, **Mapa**, **Działania** i **Pola**.

**Wiele działek:** przycisk **Dodaj działkę** w nagłówku raportu dokłada kolejną działkę do analizy, łącznie do 10. W **Moich polach** można zaznaczyć kilka zapisanych pól i wybrać **Przeanalizuj razem**. Takie działki liczymy jako jeden obszar z jedną uprawą.

Rolnik może zapisać działkę w **Moich polach** razem z nazwą i uprawą, która na niej rośnie. Lista jest pod ikoną liścia na pasku narzędzi i jest przechowywana tylko w przeglądarce (`localStorage`).

Liczby finansowe pochodzą z pola `economics` raportu (`dzialki/report_economics.py`, metoda w [docs/farm_economics.md](../docs/farm_economics.md#5-w-raporcie-webowym)).

Gdy dane pogodowe IMGW nie obejmują jeszcze wybranego dnia (publikowane są z opóźnieniem), raport opiera ocenę i zalecenia na 10 pełnych sezonach. Brakujący stan „na dziś” podaje w ograniczeniach.

Ceny skupu i typowe plony GUS są zamrożone w `data/economics/market.json` przez `prepare_market.py`. Skrypt domyślnie czyta tylko lokalną pamięć podręczną, bo API BDL blokuje zbyt częste zapytania.

## Wyszukiwanie naborów (Exa) – koszt, AI i alternatywa

Sekcja „Nabory w twojej okolicy” to jedyny płatny element aplikacji i jest opcjonalna. Rolnik nic nie płaci i nie zakłada konta.

- **Co robi:** dla gminy działki wysyła do wyszukiwarki [Exa](https://exa.ai) do 6 zapytań (gmina: studnie i retencja, uchwały o dotacjach, spółki wodne; WFOŚiGW; wojewoda; ARiMR na gov.pl). Exa zwraca strony z ostatnich 18 miesięcy (ARiMR: 6 miesięcy).
- **Gdzie jest AI:** Exa streszcza każdą stronę modelem językowym do pól JSON (czy to nabór, instytucja, daty, stawka, limit, kto może składać wniosek). Treść strony traktujemy jako dane. Model nie decyduje o tym, co pokazujemy: kod odrzuca inne gminy i województwa, programy dla domów, ogłoszenia bez związku z wodą i takie, o które rolnik nie może się ubiegać; status naboru liczy kod z dat. Każda pozycja ma link do źródła i dopisek, że to nie obietnica dotacji.
- **Koszt:** ok. 0,011 USD za zapytanie, czyli ok. 0,07 USD za gminę bez wyniku w pamięci podręcznej. Wynik jest pamiętany 7 dni na gminę, a `KOWR_FUNDING_DAILY_PLANS` (domyślnie 300) ogranicza wydatek do ok. 20 USD na dobę.
- **Ograniczenia:** streszczenia różnią się między wywołaniami, a termin na stronie może zostać odczytany błędnie. Dlatego pokazujemy źródło i datę sprawdzenia.
- **Alternatywa bez opłat:** bez klucza `EXA_API_KEY` sekcja znika, a zalecenia nadal mają stały katalog dofinansowania (`backend/kowr_api/funding.py`, źródła w `docs/knowledge-base/dotacje-woda.md` i oś czasu naborów w `docs/knowledge-base/nabory-dotacji.md`). Ten sam plan zapytań można wykonać ręcznie poleceniem z CLI (patrz wyżej) albo zastąpić przeszukiwaniem BIP gmin.

## Asystentka Pola

Pola jest dostępna z przycisku w prawym dolnym rogu mapy; na telefonie rozmowa jest ekranem startowym, a przycisk **Mapa** otwiera mapę. Można rozmawiać bez gotowego raportu. Pola pyta o działkę: w rozmowie można podać pełny identyfikator albo nazwę obrębu i numer, ewentualnie wybrać działkę na mapie. Po wyborze uprawy przycisk **Przeanalizuj działkę** uruchamia raport i automatycznie czeka na wynik. Po analizie Pola uwzględnia go w dalszej rozmowie o wodzie i wsparciu.

Backend przekazuje do OpenAI wiadomości, numer i obręb wybranej działki, gminę, powierzchnię i uprawę oraz, gdy istnieje, wybrane podsumowanie raportu. Nie przesyła współrzędnych ani geometrii; tekst wiadomości może zawierać pełny identyfikator TERYT, jeżeli użytkownik go wpisał. Wyszukiwanie dofinansowań korzysta ze źródeł urzędowych, a cytowania są klikalne. Pola wskazuje brakujące informacje i nie rozstrzyga prawa do wsparcia.

Aby uruchomić czat, ustaw `OPENAI_API_KEY` w środowisku **przed** uruchomieniem `webapp/dev.py` lub w konfiguracji sekretów usługi. Nie dodawaj klucza do repozytorium ani kodu przeglądarki. Opcjonalny `OPENAI_MODEL` zmienia model (domyślnie `gpt-6.2-sol`; musi obsługiwać Responses API i `web_search`). Model i wyszukiwanie generują koszt OpenAI. Bez klucza pozostałe funkcje aplikacji działają, ale czat zwraca komunikat o niedostępności.

Endpoint `POST /api/pola/chat` ma ograniczenia długości rozmowy i podstawowy limit żądań w pamięci procesu. Wystawiając usługę publicznie, należy dodatkowo zapewnić uwierzytelnienie i odpowiednie limity kosztów. Tryb demonstracyjny również wymaga backendu i klucza, jeśli ma odpowiadać Pola.

## Interfejs

Aplikacja „Woda na działce” korzysta z mapy Leaflet z wyszukiwaniem działki i panelem raportu. Rolnik wskazuje działkę, wybiera uprawę i otrzymuje mapę, dostępne obserwacje oraz źródła. Jeżeli brakuje oceny wodnej, raport pokazuje powód i pozostawia zalecenia puste. Gdy analiza trwa ponad 30 s, interfejs automatycznie sprawdza jej postęp i pokazuje ukończony raport. Szczegóły liczbowe są pod „Skąd to wiemy?”. Przycisk „Drukuj / zapisz PDF” otwiera wydruk raportu.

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

### Wdrożenie na Render

W Render wybierz **New → Blueprint**, połącz repozytorium i wybierz gałąź z plikiem `render.yaml`. Przed zatwierdzeniem sprawdź koszt planu Standard i dysku 5 GB. Jedna usługa we Frankfurcie udostępnia frontend i API pod tym samym adresem. Render buduje obraz z obu lockfile’i Pythona i gotowymi plikami strony. Kolejne zmiany na wybranej gałęzi uruchamiają deploy. Adres `/api/health` sprawdza działanie API. Dysk przechowuje pobrane archiwa źródłowe. Przygotowane indeksy regionalne są opcjonalne i wymagają osobnego dostarczenia.

The optional `PARCELS_SOILGRIDS_RETENTION` path points to a local ISRIC SoilGrids
2.0 GeoTIFF. Run `python prepare_soilgrids.py /path/to/soilgrids-retention.tif`
with the model interpreter to create a Polish subset from the public 250 m mean
retention maps. Preparation uses only the needed windows and preserves the native
grid and original Int16 values. The report uses this regional estimate when the
agricultural soil map yields no modeled complex. Cells without retention values
fall back to the configured live sources. SoilGrids is licensed CC BY 4.0.
The provenance JSON includes source URLs and checksums for all ten input windows.
