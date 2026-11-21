# Źródła danych

Wszystkie źródła są otwarte i bezpłatne. Kolumna „kategoria” odpowiada pięciu kategoriom wymaganym w zadaniu KOWR. Licencje trzeba przepisać do README zgłoszenia.

## Używane w kodzie

| kategoria | co | źródło / dostęp | zakres, rozdzielczość | uwagi |
|---|---|---|---|---|
| przestrzenne | geometria działki, identyfikator TERYT, działki sąsiednie | GUGiK **ULDK** (API bez klucza) | cała Polska | punkt → działka i identyfikator → działka |
| przestrzenne | **NMT LiDAR 1 m** | GUGiK, arkusze open data (indeks WFS, siatki ASCII) | cała Polska, różne roczniki arkuszy | rok arkusza podajemy w źródłach raportu |
| przestrzenne, hydrologiczne | **BDOT10k**: drogi, kolej, rowy, cieki, wody, budynki, zabudowa, lasy | opendata.geoportal.gov.pl, SHP per powiat (20–60 MB, cache `data/raw/bdot`) | 1:10 000 | rowy i cieki „wypalamy” w NMT; strefy wykluczeń dla stawów |
| glebowe | **mapa glebowo-rolnicza 1:5000** (kompleks, typ gleby) | Geoportal WMS (GUGiK/IUNG) | archiwalna, zdjęcie z lat 70., bez daty w usłudze | najbliższe działce źródło klasy gleby |
| glebowe | tekstura, gęstość, frakcja szkieletu, SOC (6 głębokości do 2 m) | **ISRIC SoilGrids 2.0** WCS, CC BY 4.0 | 250 m | uczciwie: 250 m to nie pole (patrz walidacja) |
| glebowe | parametry van Genuchtena (θr, θs, α, n, Ks) | **Rosetta 3** (`rosetta-soil`), pedotransfer na SoilGrids | jak wyżej | ta sama receptura co EU-SoilHydroGrids |
| użytkowanie | zadeklarowana uprawa | **ARiMR GSA**: WFS `gsa_public` 2025–26, SHP per województwo 2020–24 | pole deklaracji | limit 50 000 obiektów na zapytanie; zapas: JRC **EUCROPMAP 2022** |
| meteorologiczne | dobowe: Tmax, Tmin, opad, usłonecznienie, śnieg; godzinowe: wiatr, prężność pary | **IMGW-PIB** danepubliczne (synop), 3 najbliższe stacje, IDW | od 2005, cała Polska | status „9” usłonecznienia = 0 h (naprawiony błąd); bieżący rok publikowany miesięcznie bez wiatru i wilgotności |
| statystyczne | plony, ceny, dane gminne | **GUS BDL** API | gmina, województwo, region | kody braku danych (attrId 4, 14, 15, 50, 91) usuwamy; limit 100 zapytań/15 min |
| walidacja | plony doświadczeń odmianowych | **COBORU PDO** (PDF, `pdftotext`) | 340 lokalizacjo-lat, 2016–2025 | tylko do walidacji |
| satelitarne | Sentinel-2 L2A (NDVI, maska SCL) | Microsoft Planetary Computer (anonimowy SAS) | 10 m, od ~2017 | `ndvi_fields.py` napisany, jeszcze nieuruchomiony; AWS us-west-2 był bardzo wolny (~50 kB/s) |

## Planowane / rozważane

| kategoria | co | źródło | status |
|---|---|---|---|
| meteorologiczne | prognoza 7–16 dni: ET0 FAO, opad i jego prawdopodobieństwo, wiatr | **Open-Meteo** | do nawadniania; dane CC BY 4.0, **darmowe API tylko niekomercyjnie** (~10 tys./dobę) |
| hydrologiczne | głębokość wód podziemnych, pierwszy poziom wodonośny | PIG-PIB **MhP 1:50 000** (GUPW), monitoring PSH | najważniejszy brakujący proces wg testów; **brak publicznego WMS, licencja zabrania przekazywania danych** |
| hydrologiczne | ewidencja urządzeń melioracji | Wody Polskie, Zarządy Zlewni | wgląd bezpłatny na wniosek (art. 196 Prawa wodnego), nie przez API |
| glebowe | EU-SoilHydroGrids 250 m | ESDAC/JRC | wymaga rejestracji |
| satelitarne | wilgotność gleby SWI 1 km | Copernicus Land | do walidacji wilgotności |
| tło suszowe | KBW i susza wg kategorii gleb | IUNG SMSR | poziom gminy, do kontekstu |
| tło suszowe | wskaźniki CDI | EDO (WMS) | kontekst |
| historyczne | Messtischblatt 1:25k, KDR 1:100k, WIG | mapywig.org, igrek.amzp.pl, SLUB Kartenforum (georeferencja) | dawne stawy, mokradła, rowy |

## Cache i limity

Wszystkie wywołania sieciowe idą przez `dzialki/sources.cached_get` (cache na dysku w `data/cache`, throttling per usługa). Dane surowe (`data/raw`) i wyniki nie trafiają do repo. Raport musi rozróżniać dane pobrane na żywo od wcześniej pobranych i podawać daty (wymóg README KOWR, pkt 4.2.5). `parcel_report.sources_used` zbiera to dla każdego raportu.
