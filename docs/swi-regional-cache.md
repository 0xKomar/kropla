# Regionalny wyciąg Copernicus SWI

Raport może odczytywać dzienne obserwacje europejskiego SWI 1 km z przygotowanego pliku SQLite. Ustaw `KOWR_SWI_CACHE` na bezwzględną ścieżkę do pliku w środowisku API. Raport otwiera go tylko do odczytu. Cały dostęp do sieci odbywa się podczas osobnego przygotowania danych.

## Przygotowanie trzech obszarów pilotażu

W katalogu repozytorium uruchom:

```sh
uv run --locked --group satellite python prepare_swi.py \
  --cache data/swi/regional.sqlite3 \
  --start 2024-07-17 --end 2024-07-18 \
  --bbox 21.9860,53.1090,22.0206,53.1238 \
  --bbox 20.3812,50.2950,20.4015,50.3088 \
  --bbox 17.0632,52.3788,17.0932,52.3929
```

Obwiednie WGS84 mają kolejność zachód, południe, wschód, północ i odpowiadają oknom Czaplice, Zakrzów i Tulce. Podaj wszystkie obwiednie w jednym poleceniu, żeby współdzielić katalog, metadane i odczyty bloków dla tego samego dnia. Daty są włączne. Otwarty katalog CDSE wskazuje rewizję pliku. Znane odnośniki do oryginalnych obiektów można podać jako `--asset YYYY-MM-DD=https://…/c_gls_SWI1km_…nc`. Domyślnie pobierana jest oryginalna kopia NetCDF z publicznego lustra FMI. Dostępność lustra może różnić się od pokrycia katalogu. [Katalog SWI](https://documentation.dataspace.copernicus.eu/Data/CopernicusServices/CLMS.html), [archiwizacja FMI](https://github.com/fmidev/harvesterseasons-smartmet/blob/master/bin/get-swi-daily.sh)

Ponowne polecenie pobiera tylko brakujące komórki i dni. Zapis całego dziennego pakietu jest transakcyjny. Baza odrzuca mieszanie plików źródłowych w ramach jednej daty. Aby wymienić rewizję istniejącej daty, przygotuj nową bazę i wskaż ją w środowisku API. Każdy zapisany pakiet ma wyliczony SHA-256, wersję, URL i ETag pliku źródłowego. Suma pakietu dotyczy wybranych odczytów i ich metadanych. Polecenie zwraca niezerowy kod, jeśli nie pobrało wszystkich zamówionych dat, oraz zachowuje poprawne pakiety.

## Wybór obserwacji

- Wybierana jest komórka zawierająca centroid działki na natywnej siatce `1°/112`, wraz z identyfikatorem i obwiednią WGS84. Rozdzielczość efektywna zależy od dostępności obserwacji radarowych.
- Raport przyjmuje dni od daty analizy do siedmiu dni wstecz. Wybiera najnowszą obserwację z `SSF=1` (grunt niezamarznięty) i przynajmniej jednym ważnym indeksem. Minima QFLAG wynoszą 45 dla T=10 i 53 dla T=20. Dane źródłowe i flagi zachowuje SQLite, a analizę uzupełniają jedynie wartości spełniające warunki.
- Historia do porównania obejmuje tylko ważne odczyty z tej samej wersji i kolekcji co bieżąca obserwacja. T=10 i T=20 oznaczają pamięć filtra w dniach. Skala 0–100 opisuje względną wilgotność komórki. Związek z głębokością zależy od gleby. [Dokumentacja produktu](https://land.copernicus.eu/en/technical-library/product-user-manual-soil-water-index-version-1/%40%40download/file)
- `unconfigured` oznacza brak ustawienia ścieżki. `cache_unavailable` oznacza nieczytelny, nieobsługiwany lub brakujący plik. `outside_coverage` oznacza punkt poza przygotowanymi komórkami. `no_qualified_observation` oznacza brak wartości spełniających warunki w oknie dat. Raport nie wypełnia luk.

Pilotaż z 17 i 18 lipca 2024 używa rewizji V1.0.3 i zawiera 56 rzeczywistych obserwacji w 28 komórkach. Transfer obu dni wyniósł 7,43 MB, po 16 zakresów HTTP na dzień. Równoległe przygotowanie z dodatkową próbą 16 lipca zajęło 10,3 s. Lustro zwróciło 403 dla tej dodatkowej daty. Plik SQLite po przygotowaniu zajmował 32 768 B. [Informacja o ponownym przetworzeniu danych lipcowych](https://land.copernicus.eu/en/production-updates/reprocessed-surface-soil-moisture-1-km-product-and-soil-water-index-1-km-product-during-the-period-01-07-2024-to-24-08-2024-now-available)

Contains modified Copernicus Land Monitoring Service information (2024). [Warunki wykorzystania CLMS](https://land.copernicus.eu/en/data-policy)

## Sprawdzenie pełnego raportu

Dla 18 lipca 2024 r. i pszenicy ozimej wykonano pierwsze zapytania do nowych procesów API z przygotowanymi danymi regionalnymi. Działki losowano z zamrożonych list w trzech obszarach. Dziewięć odpowiedzi HTTP 200 miało ważny odczyt SWI z 18 lipca i dziesięć sezonów bilansu. Czasy pełnych odpowiedzi wyniosły 3,627–10,741 s, z medianą 5,737 s. Lokalny odczyt SWI zajmował do 0,001 s w logu z dokładnością do trzech miejsc dziesiętnych.

W pierwszej próbie z okolic Tulc trzy dodatkowe odpowiedzi zakończyły się HTTP 502 z powodu uszkodzonego arkusza NMT `N-33-131-C-c-2-3`. Nagłówek deklarował 2323 wiersze, a plik danych zawierał 2372. Te trzy wyniki pozostają nieudanymi próbami. Trzy poprawne odpowiedzi z sąsiedniego obszaru Poznania stanowią osobną próbę uzupełniającą. W oddzielnym pomiarze bez przygotowanych źródeł raport w Zakrzowie nadal trwał po 90 s i pomiar przerwano. Wynik poniżej 30 s dotyczy przygotowanych obszarów i ważnych danych.

## Wersjonowane wydanie HTTP

Aby udostępnić przygotowane obserwacje obok innych danych statycznych,
uruchom `python prepare_swi_static.py /path/to/swi.sqlite3 /path/to/release/swi`.
Publikuj cały katalog pod wersjonowanym adresem HTTPS. Aplikacja korzysta
z `PARCELS_SWI_STATIC_URL`, gdy nie skonfigurowano lokalnego SQLite.
Odczytuje manifest i najwyżej jeden pakiet okresu. Sprawdza rozmiar, SHA-256
i ogranicznik rozpakowania. Pakiet zachowuje wszystkie obserwacje z okna
siedmiu dni bez zmiany siatki i skali. Wartości, daty, rejestr komórek i
warunki jakości są zgodne z lokalnym SQLite. Dla dat bez obserwacji w oknie
raport podaje brak danych. Manifest wskazuje źródłową rewizję i ETag każdego
dnia.

Importer odczytuje czas z osi CF w pliku. W wersji 2.1.1 rozpakowuje wartość
klasy stanu gruntu przed odrzuceniem obserwacji zamrożonych. Gdy katalog CDSE
nie ma tego dnia lub wskazuje starszy przestrzennie przesunięty plik wersji 2,
importer próbuje skorygowanej rewizji V2.1.1 z kopii FMI. Weryfikuje datę,
siatkę i spójność obiektu. [Komunikat CLMS o rewizji 2.1.1](https://land.copernicus.eu/en/production-updates/fix-of-spatial-shift-in-soil-water-index-1-km-v2-product).
