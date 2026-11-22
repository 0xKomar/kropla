# Przygotowany indeks granic działek

Opcjonalny plik SQLite skraca odpowiedź `/api/parcels/search` dla pełnego identyfikatora i `/api/parcels/at` dla punktu na mapie. SQLite przechowuje geometrię w WGS84, indeks identyfikatorów i indeks przestrzenny R*Tree. Po znalezieniu kandydatów według prostokąta kod sprawdza punkt względem każdego poligonu wraz z otworami. Punkt graniczny, nakładające się działki, brak obiektu i brak pliku trafiają do istniejącego zapytania ULDK. Wyszukiwanie tekstowe obrębu nadal korzysta z ULDK.

## Przygotowanie dla zespołu

Podaj prostokąty w EPSG:2180, z zachodu na wschód i z południa na północ, z prefiksem TERYT oraz nazwami powiatu i województwa. Dane obejmują geometrię i publiczne identyfikatory. [Oficjalna zbiorcza usługa WFS EGiB](https://mapy.geoportal.gov.pl/wss/service/PZGIK/EGIB/WFS/UslugaZbiorcza)

```json
[
  {
    "west": 699800, "south": 586900, "east": 702050, "north": 588440,
    "county_prefix": "2007", "county": "łomżyński", "voivodeship": "podlaskie"
  }
]
```

W katalogu `webapp/backend` uruchom polecenie po podstawieniu ścieżek do wspólnego katalogu danych.

```sh
uv sync --locked
uv run --locked python -m kowr_api.prepare_parcels \
  --wfs-regions /sciezka/regiony.json \
  --output /sciezka/dane/parcel-index.sqlite3 \
  --save-snapshot /sciezka/dane/wfs-source.jsonl

KOWR_PARCEL_INDEX=/sciezka/dane/parcel-index.sqlite3 \
  uv run --locked uvicorn kowr_api.main:app --host 127.0.0.1 --port 8000
```

Możesz przygotować wybrane działki z pliku zawierającego dokładne identyfikatory, po jednym w wierszu. Użyj `--ids /sciezka/identyfikatory.txt` w miejsce `--wfs-regions`. Ponowne zbudowanie z zapisanego WFS przebiega bez połączenia z dostawcą przez `--snapshot /sciezka/dane/wfs-source.jsonl --snapshot-source wfs`. Dla zapisu ULDK wartość to `--snapshot-source uldk`. [Dokumentacja ULDK](https://uldk.gugik.gov.pl/opis.html)

Kompilacja zapisuje indeks, datę przygotowania, źródło i SHA-256, sprawdza integralność SQLite i atomowo podmienia gotowy plik. Proces aplikacji otwiera plik wyłącznie do odczytu. Zapewnij mu prawo odczytu w docelowej konfiguracji. Trzymaj SQLite i pliki wejściowe poza repozytorium. Zachowaj poprzednią poprawną kopię przed odświeżeniem. Wynik obejmuje obiekty opublikowane przez dostawcę dla wskazanego zakresu. Powiat może mieć niepełne pokrycie, a ULDK uzupełnia źródło innymi danymi. [Różnice między WFS i ULDK](https://www.geoportal.gov.pl/pl/dane/ewidencja-gruntow-i-budynkow-egib/)

## Pomiar

Cztery rzeczywiste obszary testowe w powiatach 2007, 2603, 3021 i 3064 dały 1144 rekordy. Pobranie i zbudowanie pliku 0,80 MB trwało 16,16 s. W świeżym API od startu do odpowiedzi health upłynęło 168 ms. W pętli po 15 żądań każdego typu dla trzech potwierdzonych lokalnych trafień mediany po HTTP wyniosły 0,60–0,74 ms dla dokładnego ID oraz 0,63–1,00 ms dla punktu. Pierwsze trafienia zajęły 0,61–1,50 ms. Pomiary wykonano na localhost. Pierwotnie wybrany identyfikator z Zakrzowa pochodził z ULDK i nie wystąpił w przygotowanym WFS. Porównanie czasów lokalnych dotyczy potwierdzonych trafień, a brak w indeksie nadal wymaga zapytania ULDK. W niezależnym porównaniu bez indeksu trzy z sześciu prawdziwych odpowiedzi ULDK dotarły w 0,41–3,46 s. Trzy osiągnęły limit klienta 17 s. To pojedyncza seria, a zachowanie sieci może się zmieniać.

## Oficjalny zrzut krajowy EGiB

Przygotuj bazę raz na dysku współdzielonym z pracownikami API. Plik obejmuje dane dostarczone do publikacji przez powiatowe WFS. Manifest zapisuje liczbę wszystkich przeczytanych wierszy, odrzucone geometrie lub identyfikatory, rozbieżne wpisy oraz sumę SHA-256 źródła. Brak trafienia lub niejednoznaczne granice przechodzą do istniejących usług publicznych.

```sh
curl --fail --location \
  --output 0_dzialki.parquet.part \
  'https://opendata.geoportal.gov.pl/InneDane/latest_exports/eziudp_wfs/PARQUET/0_dzialki.parquet' &&
mv 0_dzialki.parquet.part 0_dzialki.parquet
uv run --locked --group national-prep python prepare_egib.py 0_dzialki.parquet \
  --output /srv/parcels/egib.sqlite3
uv run --no-project --python 3.12 python webapp/dev.py --data-root /srv/parcels
```

Po pobraniu można podać datę Last-Modified dostawcy przez `--source-modified`. Zapis publikuj jako wersję zapasową przed podmianą produkcyjną. Model zachowuje geometrię bieżącego zrzutu także dla analiz historycznych. Importer przelicza EPSG:2180 na EPSG:4326 i indeksuje poligony. Zrzuty, indeksy i regionalne partycje umieszczaj na wolumenie poza repozytorium.

## Odczyt EGiB na komputerze zespołu ze statycznego adresu

Po przygotowaniu krajowego indeksu można używać geometrii bez kopiowania wielogigabajtowego SQLite na każdy komputer. Eksporter zachowuje rekordy z indeksem ID na podstawie kodu TERYT i obrębu. Kafle geometrii mają 0,01° w EPSG:4326. Wyszukiwanie punktu pobiera jeden kafel, a wyszukiwanie ID pobiera niewielki indeks wskazujący kafel z właściwą geometrią. Wydanie przechowuje rozmiary i sumy SHA-256 manifestów oraz pakietów i adres źródłowego zbioru GUGiK.

```sh
cd webapp/backend
uv run --locked python -m kowr_api.prepare_egib_packs \
  --index /srv/parcels/egib.sqlite3 --edition egib-20261121-v1 \
  --output /srv/static/edition-v1/egib --bbox 21.0 51.9 21.1 52.0
```

Powtórz `--bbox` dla kilku obszarów. Do eksportu wszystkich komórek źródła użyj `--all` oraz odpowiedniego limitu `--max-bytes`. Każdy eksport wymaga wolnego miejsca na wynik i pomocniczy indeks. Domyślnie eksport chroni 35 GiB wolnego miejsca. Serwer statyczny udostępnia katalog i pliki `.json.gz` bez przekierowań i ponownej kompresji.

```sh
export PARCELS_STATIC_DATA_URL=https://geodata.example.org/parcels/edition-v1
```

Aplikacja odczytuje katalog `egib/` pod tym adresem. Ustaw `PARCELS_EGIB_PACKS`, aby wskazać bezpośrednią ścieżkę lokalną lub wersjonowany adres HTTPS. Przy ustawionym `KOWR_PARCEL_INDEX` aplikacja używa istniejącej ścieżki indeksu SQLite. Brak pokrycia, sprzeczne ID, punkt graniczny i uszkodzony plik zachowują odczyt awaryjny ULDK lub WFS. Pokrycie wynika z opublikowanego zrzutu powiatowych WFS.

Źródło: Główny Urząd Geodezji i Kartografii (GUGiK), [dane powiatowe EGiB](https://www.gov.pl/web/gugik/nowa-usluga-dane-powiatowe-dostepna-w-serwisie-wwwgeoportalgovpl) i [warunki ponownego wykorzystania GUGiK](https://www.gov.pl/web/gugik/ponowne-wykorzystanie-informacji-sektora-publicznego).
