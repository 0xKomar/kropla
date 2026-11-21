# Przygotowane dane do raportów dla Polski

Aplikacja uruchamia się także bez wspólnego wolumenu. Wtedy wyszukanie działki i analizy zależą od chwilowej dostępności źródeł publicznych. Odświeżanie danych prowadź poza procesami raportowymi. Umieść gotowe, sprawdzone pliki pod wersjonowanym katalogiem, a następnie podmień ścieżkę używaną przez procesy aplikacji.

## Wspólny wolumen

```sh
uv run --no-project --python 3.12 python webapp/dev.py --data-root /srv/parcels
```

- **EGiB**. [Oficjalny krajowy GeoParquet i importer](parcel-index.md). Zapisz bazę jako `egib.sqlite3`. Brak pokrycia, rozbieżne identyfikatory i punkty na granicy pozostają do rozstrzygnięcia przez ULDK lub EGiB WFS.
- **BDOT10k**. W katalogu przygotowania zachowaj dziewięć [oficjalnych plików klas GeoParquet](https://www.geoportal.gov.pl/aktualnosci/nowy-sposob-udostepniania-danych-bdot10k-w-geoportalu/): BUBD_A, PTZB_A, PTLZ_A, PTWP_A, SKDR_L, SKTR_L, SWRM_L, SWRS_L i SWKN_L. Uruchom `uv run --locked --group national-prep python prepare_bdot.py --source-dir /srv/bdot-parquet --output /srv/parcels/bdot.sqlite3`. Indeks zwraca wszystkie obiekty przecinające okno także przy granicach powiatów. Brak całej klasy blokuje publikację. Bez indeksu aplikacja może pobrać i odczytać powiatowe archiwum.
- **IMGW-PIB**. Przygotuj dobowe i godzinowe partycje przez `uv run --locked python prepare_imgw.py --all-stations --daily 2013:2025 --hourly 2021:2025 --daily-current --output /srv/parcels/imgw`. Zakres lat dostosuj do okresu analizy. Sprawdź błędy w manifeście i ostatnią dostępną datę z bieżącego roku. Brak opublikowanego miesiąca nie oznacza zerowego opadu.
- **SWI**. [Przygotowanie kontekstu regionalnego i zakres licencji](swi-regional-cache.md). Umieść bazę jako `swi.sqlite3`. Raport korzysta z dat i pikseli faktycznie obecnych w bazie oraz zachowuje własne kryteria jakości.
- **NMT**. Można podpiąć udokumentowany [regionalny indeks zgodnych arkuszy](../notes/nmt-regional-performance.md) jako katalog `nmt/`. Natywny raport korzysta z oryginalnych arkuszy w PL-1992 i PL-EVRF2007-NH. Obszar z danymi wyłącznie w innym układzie lub luką w siatce dostaje informację o braku pełnego pokrycia. Opcjonalny raport poglądowy przelicza kafle Mapterhorn na siatkę 5 m albo używa eksportu WCS GUGiK, jeśli kafle są niedostępne. Zachowuje ocenę sezonową i ogólne zalecenia glebowe tam, gdzie dane na to pozwalają. Lokalizacje budowy i szczegółowy spływ wymagają pełnego raportu.

## Krajowe pakiety przestrzenne BDOT10k

Pakiety 5 × 5 km pozwalają odczytać BDOT10k z wersjonowanego katalogu lokalnego lub statycznego HTTPS. Przygotuj je z krajowego `bdot.sqlite3` i [geometrii granicy państwa GUGiK](https://ogcapi.geoportal.gov.pl/res/ims/maps/PRG/apiFeatures/collections/GranicaPanstwa/items?f=json&limit=5). Zapisz odpowiedź GeoJSON jako `polska-prg.geojson`.

```sh
uv run --locked python prepare_bdot_country_packs.py \
  --index /srv/parcels/bdot.sqlite3 --border /srv/parcels/polska-prg.geojson \
  --edition bdot-pl-20261121-v1 --output /srv/files/bdot-pl-20261121-v1
export PARCELS_BDOT_PACKS=/srv/files/bdot-pl-20261121-v1
```

Aby wznowić przygotowanie, ponów polecenie z tym samym indeksem, granicą, wydaniem i ścieżką. Domyślnie proces chroni 65 GiB wolnego miejsca i ogranicza wydanie do 10 GiB. Manifest publikowany po sprawdzeniu partycji zapisuje zasięg PRG z buforem 5 km, pochodzenie oraz sumy SHA-256. Klucz duplikatu w obrębie wydania pochodzi z rekordu indeksu i klasy BDOT. Pakiety zachowują oryginalną geometrię WKB oraz pola używane w raporcie.

Po ukończeniu wydania można skonfigurować `PARCELS_BDOT_PACKS=https://geodata.example.org/bdot/bdot-pl-20261121-v1`. Serwer udostępnia `manifest.json` i katalog `partitions/` bez przekierowań i ponownej kompresji `.json.gz`. Zmiana danych wymaga nowej ścieżki wydania. Aplikacja najpierw używa `PARCELS_BDOT_INDEX`, jeśli jest ustawiony, w tym przez `--data-root`. Pakiety bez obiektów zwracają pusty wynik. Brak deklarowanego pokrycia lub błąd w integralności pakietu przerywa odczyt.

## Współdzielony magazyn pobieranych danych

Utwórz katalog `live-archives/` pod `--data-root` albo ustaw `PARCELS_ARCHIVE_CACHE` na osobnej ścieżce. Użyj zapisywalnego lokalnego wolumenu współdzielonego przez procesy analizy, z obsługą blokad SQLite i atomowej zmiany nazw plików. Aplikacja zachowuje w nim oryginalne arkusze i przeliczone rastry NMT oraz archiwa powiatowe BDOT10k. Magazyn obejmuje pliki źródłowe i ich reprezentacje do odczytu. Procesy współdzielą pobieranie tego samego pliku i korzystają z dostępnej kopii po zakończeniu zapisu. NMT nadal sprawdza publiczny skorowidz, chyba że obsłuży go zgodny regionalny indeks.

Przed udostępnieniem aplikacji przygotuj cały priorytetowy obszar. Dla każdego prostokąta przekaż współrzędne EPSG:2180 w kolejności zachód, południe, wschód, północ. Poniższe polecenia używają przykładowego obszaru i powiatu Zakrzowa. W razie potrzeby powtórz oba etapy dla kolejnych obszarów i powiatów.

```sh
export PARCELS_ARCHIVE_CACHE=/srv/parcels/live-archives
mkdir -p "$PARCELS_ARCHIVE_CACHE"
uv run --locked python -m dzialki.nmt_region 598350 270700 599760 272200 \
  --output-dir "$PARCELS_ARCHIVE_CACHE/nmt" --archives-only
uv run --locked python -c 'from dzialki.bdot import prepare; print(prepare("2603"))'
```

Przy planowanej aktualizacji powiatowych danych BDOT10k utwórz nowy katalog magazynu i przełącz na niego procesy po przygotowaniu. Powiatowe archiwa zapisane w magazynie są używane do chwili wymiany. Dla powtarzalnego wdrożenia zachowaj oznaczenie wersji i źródło wolumenu. Zimne pobranie arkusza NMT nadal zależy od przepustowości GUGiK.

Po uruchomieniu sprawdź `/api/health`, wyszukaj nową działkę i zapisz czas od wyboru działki do końcowego HTTP 200. HTTP 202 oznacza przetwarzanie. Dla każdej próby zapisz status obliczeń wody, lata z danymi, status SWI, tryb terenu i pochodzenie wejść. Czas przygotowania wolumenu i czas raportu są osobnymi pomiarami. Końcowy HTTP 200 z `/api/report` zwraca nagłówek `Server-Timing` z czasami etapów w milisekundach. Etapy mogą działać równolegle.

## Natywne okna NMT z przygotowanych COG

NMT 1 m można odczytywać jako zakresy bajtów z wcześniej przygotowanych, statycznych COG. Eksport wykorzystuje katalog `index.json` utworzony przez `dzialki.nmt_region` i zachowuje komórki Float32, pozycję siatki EPSG:2180, maskę braków oraz pochodzenie oryginalnego arkusza. Obecna wersja przyjmuje regiony przygotowane z arkuszy 1 m PL-EVRF2007-NH. Każdy eksport zapisuj pod odrębną, niezmienną ścieżką.

```sh
uv run --locked python -m dzialki.nmt_cog /srv/parcels/nmt /srv/parcels/nmt-cog
export KOWR_NMT_COG_MANIFEST=/srv/parcels/nmt-cog/index.json
export KOWR_NMT_COG_BASE_URL=https://geodata.example.org/nmt/region-v1
```

Przechowuj manifest lokalnie przy procesach analizy. Adres bazowy wskazuje katalog z plikami TIFF z tego samego eksportu. Serwer statyczny powinien obsługiwać HEAD oraz GET z zakresem bajtów i kodem HTTP 206. Przy `--data-root` aplikacja odczyta lokalny manifest z `nmt-cog/index.json`. Konfiguracja adresu bazowego włącza ten tryb.

Dla okna poza regionem, brakującego arkusza, błędu serwera lub niepełnej siatki aplikacja używa standardowej ścieżki NMT. W raporcie nadal wskazuje oryginalne źródło GUGiK, rok i rozdzielczość. Dane BDOT10k i pogodowe przygotowuje się osobno. Czas dostawy raportu zależy także od ich dostępności oraz opóźnienia serwera plików.

### Katalog wielu regionów

Każdy pełny region wyeksportuj do podkatalogu w wersjonowanym wydaniu. Zachowaj zapas miejsca przez `--min-free-gib`, jeśli eksport działa na współdzielonym wolumenie. `--integer-centimetres` używa 16-bitowej reprezentacji tylko wtedy, gdy odtwarza każdą wartość Float32 i maskę źródłową. Dla innych wartości zachowuje Float32. Po przerwaniu eksportu gotowe pliki są ponownie sprawdzane względem pełnego źródła i wykorzystywane przy wznowieniu.

```sh
uv run --locked python -m dzialki.nmt_cog /srv/native/west /srv/release/v1/nmt/west \
  --min-free-gib 20 --integer-centimetres
uv run --locked python -m dzialki.nmt_cog /srv/native/east /srv/release/v1/nmt/east \
  --min-free-gib 20 --integer-centimetres
uv run --locked python -m dzialki.nmt_cog_catalog /srv/release/v1/nmt
export PARCELS_STATIC_DATA_URL=https://geodata.example.org/parcels/v1
uv run --no-project --python 3.12 python webapp/dev.py
```

Polecenie katalogu sprawdza rozmiary i SHA-256 wszystkich COG przed publikacją katalogu. Udostępnij katalog jako osobne wydanie statyczne po weryfikacji plików. Z jednego adresu wersji launcher korzysta z `nmt/catalog.json`, `bdot/manifest.json`, opcjonalnych `egib/` i `swi/`, pakietu `imgw/` oraz `soilgrids/retention.tif`. Jawnie skonfigurowane pliki lokalne zachowują pierwszeństwo. Aplikacja pobiera mały katalog NMT oraz jedynie manifesty regionów potrzebne do pokrycia całego okna analizy. Lokalny katalog to opcjonalny wariant operatora. Każdy pobrany manifest ma kontrolowaną długość i sumę SHA-256. W przypadku luki, niezgodnych arkuszy na styku albo braku połączenia dalej działa źródłowa ścieżka NMT. `--data-root` wykrywa także `nmt-cog/catalog.json`. Wersje regionów w katalogu powinny pochodzić z tego samego przygotowania, w tym z takiego samego kodowania COG dla powtarzających się arkuszy.

### Pogoda IMGW i punktowe okno SoilGrids

Przygotuj następujące składniki w tym samym wydaniu, żeby czysty checkout potrzebował tylko adresu.

```sh
uv run --no-project --python 3.12 python -m webapp.imgw_release /srv/parcels/imgw /srv/release/v1/imgw
uv run --locked python prepare_soilgrids.py /srv/release/v1/soilgrids/retention.tif \
  --from-prepared /srv/parcels/soilgrids-retention.tif
```

Launcher weryfikuje długość i SHA-256 pakietu IMGW, po czym instaluje go atomowo do lokalnej pamięci danych. Kolejne uruchomienie tej wersji korzysta z gotowych partycji. SoilGrids jest używany wtedy, gdy polska mapa glebowa wymaga uzupełnienia. Serwer obsługuje HEAD i zakresy HTTP 206. Odczyt pobiera niewielkie okno z rastra 250 m, którego wartości sprawdzono względem źródła.

## Licencje

Dane EGiB w zakresie ID i geometrii, BDOT10k i NMT pochodzą z państwowego zasobu geodezyjnego. Zapisuj pełną nazwę dostawcy, źródło, daty i informację o przetworzeniu zgodnie z warunkami GUGiK. Zachowaj analogiczne informacje dla [IMGW-PIB](https://danepubliczne.imgw.pl/apiinfo) i odrębne warunki używanego produktu Copernicus. [Warunki ponownego wykorzystania GUGiK](https://www.gov.pl/web/gugik/ponowne-wykorzystanie-informacji-sektora-publicznego)

### Przygotowanie według stałej siatki

Wydanie może rosnąć według komórek o boku 1 km w EPSG:2180, niezależnie
od wyboru działki. Każda komórka zawiera dodatkowy pas 300 m z każdej
strony. Plan nie pobiera danych.

```sh
python -m dzialki.nmt_region 245100 416050 245150 417050 \
  --plan-grid --output-dir /path/to/new-edition/nmt
python -m dzialki.nmt_region 245100 416050 245150 417050 \
  --fixed-grid --max-grid-cells 4 --scratch-dir /path/to/scratch \
  --output-dir /path/to/new-edition/nmt
python -m dzialki.nmt_cog_catalog /path/to/new-edition/nmt
```

Współrzędne są prostokątem wyboru komórek w kolejności zachód, południe,
wschód, północ. Akwizycja działa po jednej komórce, z limitem 12
kandydatów na arkusze i zapasem wolnego miejsca 1 GiB. Każda komórka
musi przejść pełną kontrolę pokrycia bufora danymi PL-1992, EVRF2007,
1 m przed zapisem katalogu. Dopiero kompletna komórka z zapisanymi
sumami kontrolnymi zmienia nazwę na docelową. Wznowienie pomija
zweryfikowane komórki, a wartość `next_offset` można przekazać jako
`--grid-offset`, by przejść do kolejnej grupy. Nieudane komórki można
ponowić z ich pozycją w planie. Wyraźnie wskazany przez operatora
`--reuse-archives` zachowuje wcześniej pobrane źródła i oszczędza
transfer sąsiednich arkuszy. Pliki tymczasowe komórki są usuwane po
każdej próbie. Lokalny katalog `.objects` współdzieli gotowe,
zweryfikowane COG jako dowiązania twarde. W wydaniu HTTP wymagane są
tylko katalogi z komórkami i opublikowany katalog.

Katalog publikacji jest niezmienny. Przygotuj całą planowaną grupę
komórek przed jego publikacją. Limit metadanych 2 MiB oznacza, że pełny
plan Polski wymaga podziału na katalogi regionalne. Plan siatki,
publikacja wybranych katalogów i weryfikacja kompletności są odrębne
od pobrania danych dla całego kraju.
