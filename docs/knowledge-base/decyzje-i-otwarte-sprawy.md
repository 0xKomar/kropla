# Decyzje i otwarte sprawy

## Podjęte decyzje

| data | decyzja | dlaczego |
|---|---|---|
| 2026-11-21 | Obszar testowy: gmina Skalbmierz, działka demo 260305_5.0022.271/2 (Zakrzów) | czarnoziemy na lessie, dobre pokrycie danych; jury i tak sprawdzi całą Polskę |
| 2026-11-21 | ET0 wszędzie metodą Penman-Monteith | standard FAO-56; Hargreaves zawyża o 12–31% na danych 2018–25 |
| 2026-11-21 | Jedna parametryzacja gleby: SoilGrids + Rosetta 0–200 cm; SoilGrids `wv` jako pasmo niepewności | recenzja wykazała rozbieżne źródła TAW między analizami |
| 2026-11-21 | Wynik `run.py` nazywamy indeksem (`wheat_index_dt_ha`), nie prognozą plonu | 99,6% wariancji z założonego czynnika gleby; walidacja bez umiejętności |
| 2026-11-21 | Bilans pszenicy tylko na działkach z deklaracją pszenicy (ARiMR GSA) | wcześniej każda działka orna była traktowana jak pszenica |
| 2026-11-21 | Po rozmowie z rolnikiem priorytet to **retencja**, nawadnianie jest drugie | rolnicy pytają „gdzie zatrzymać wodę”; nawadnianie jest w zadaniu opcjonalne |
| 2026-11-21 | Aplikacja: FastAPI + React/TS, kontrakt z OpenAPI, raport „wniosek najpierw, liczby w `why`” | prostota dla rolnika (15%) i weryfikowalność (25%) |
| 2026-11-21 | GitHub po angielsku, rozmowa i interfejs po polsku; PR z `Closes #nr` | `AGENTS.md` |
| 2026-11-21 | Nawadnianie projektujemy pod sprzęt typowy w PL (deszczownie szpulowe, zraszacze stacjonarne, kroplowanie); pivoty tylko jako opcja ukryta | struktura nawadniania w PL (GUS 2023) |

## Otwarte issues (GitHub)

| # | temat |
|---|---|
| 1 | Konfiguracja aplikacji KOWR w Parcels i CI |
| 2 | Wybór interfejsu dla rolnika (mobile i desktop) |
| 4 | Podłączenie API do analizy Parcels dla nowej działki, daty i uprawy (czas, źródła, kontrakt, błędy, niezależność dat) |
| 5 | Interaktywna mapa: działka, punkty retencji, warstwy |
| 6 | Formularz rolnika i raport do druku |
| 7 | Weryfikacja źródeł historycznych i czasu do rekomendacji dla nieznanych działek |
| 8 | Wersja dla jury i pakiet zgłoszeniowy |
| 9 | Po MVP: powiązanie rekomendacji z finansowaniem i szkic wniosku |

PR #3 (bootstrap aplikacji + demo Zakrzów) czeka na scalenie.

## Ryzyka

- **Czas ≤ 30 s dla nieznanej działki:** zimny cache (pobranie BDOT10k per powiat 20–60 MB, arkusze NMT, SoilGrids z limitem ~5 zapytań/min) może przekroczyć limit. Do zmierzenia w #7.
- **Daty historyczne:** każde zapytanie musi być ucięte na dacie analizy (bez danych „z przyszłości”). Bieżący rok IMGW nie ma wiatru i wilgotności, więc działają zastępniki FAO-56.
- **Sentinel-2** dostępny od ~2017, czyli 10 lat wstecz od 2026 ledwo się mieści. Na wcześniejsze lata zostaje meteo albo Landsat.
- **Licencje:** Open-Meteo jest darmowe tylko niekomercyjnie, a danych PIG-PIB MhP nie wolno przekazywać dalej. Oba trzeba opisać w README.
- **Wiarygodność:** nie pokazywać plonu w dt/ha jako prognozy. Pokazywać niepewność i braki.

## Pomysły na rozwój (kryterium „potencjał” 20%)

Głębokość wód gruntowych per działka; scenariusze SWAP z drenowaniem kontrolowanym; grupowanie działek jednego rolnika i zlewni (staw na gruncie sąsiada lub Skarbu Państwa); stare mapy jako warstwa; powiązanie z ekoschematami i naborami ARiMR; moduł nawadniania z harmonogramem i rozkładem pasów; NDVI do korekty Kc i oceny stanu upraw.
