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
- **NMT**. Można podpiąć udokumentowany [regionalny indeks zgodnych arkuszy](../notes/nmt-regional-performance.md) jako katalog `nmt/`. Natywny raport korzysta z oryginalnych arkuszy. Opcjonalny raport 5 m używa WCS GUGiK i ogranicza opis do rozdzielczości źródła.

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

## Licencje

Dane EGiB w zakresie ID i geometrii, BDOT10k i NMT pochodzą z państwowego zasobu geodezyjnego. Zapisuj pełną nazwę dostawcy, źródło, daty i informację o przetworzeniu zgodnie z warunkami GUGiK. Zachowaj analogiczne informacje dla [IMGW-PIB](https://danepubliczne.imgw.pl/apiinfo) i odrębne warunki używanego produktu Copernicus. [Warunki ponownego wykorzystania GUGiK](https://www.gov.pl/web/gugik/ponowne-wykorzystanie-informacji-sektora-publicznego)
