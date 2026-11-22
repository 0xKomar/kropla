# Skąd brać dane: retencja, rowy, studnie, zadrzewienia, dotacje

*Notatka badawcza, 2026-11-21. Uzupełnia [Dane](dane.md) (źródła już używane w kodzie: ULDK, NMT, BDOT10k, mapa glebowa, SoilGrids, GSA, IMGW, GUS BDL) i [`notes/melioration_sources.md`](../../notes/melioration_sources.md) (mapy historyczne, archiwa). Tu są nowe źródła do tematów z [Dotacje i przepisy](dotacje-woda.md). Wyszukiwanie przez Exa. **Endpointy oznaczone ✅ odpowiedziały 200 na GetCapabilities albo GET w dniu 2026-11-21.***

## 1. Usługi do wpięcia w kod (WMS, WFS, API)

| temat | co | endpoint | format | uwagi |
|---|---|---|---|---|
| Natura 2000 i formy ochrony przyrody | OSO, SOO, parki, rezerwaty, OChK, użytki ekologiczne | ✅ `https://sdi.gdos.gov.pl/wfs` · ✅ `https://sdi.gdos.gov.pl/wms` | WFS/WMS | warstwy `GDOS:ObszarySpecjalnejOchrony` (ptasie) i `GDOS:SpecjalneObszaryOchrony` (siedliskowe). Wykluczają SRL na TUZ i pilotaż zastawek I.10.16 C. [GDOŚ: dostęp do danych](https://www.gov.pl/web/gdos/dostep-do-danych-geoprzestrzennych), [geoserwis](https://geoserwis.gdos.gov.pl) |
| sieć rzeczna, zlewnie (MPHP10k) | cieki, zlewnie elementarne, wody stojące | ✅ `https://wody.isok.gov.pl/wss/INSPIRE/INSPIRE_HY_10k_2019_WFS` · ✅ WMS `…_WMS` · ✅ ATOM `https://wody.isok.gov.pl/atom_web/atom/HY_10k` | WFS (INSPIRE HY), ATOM (paczki) | typy `hy-p:Watercourse`, `hy-p:DrainageBasin`, `hy-p:StandingWater`. **Rowów melioracyjnych szczegółowych tu nie ma.** Te są w BDOT10k (SWRM) i w ewidencji Wód Polskich. [ISOK INSPIRE](https://isok.gov.pl/inspire.html) |
| zagrożenie suszą (PPSS) | mapy zagrożenia suszą (rolniczą, hydrologiczną, hydrogeologiczną) | ✅ `https://wody.isok.gov.pl/gpservices/KZGW/ISOK_PPSS_WMS/MapServer/WMSServer` | WMS (ArcGIS) | warstwy mają numery 0–8, opis jest w [Hydroportalu PPSS](https://wody.isok.gov.pl/imap_kzgw/?gpmap=gpPPSS). Nadaje się na tło „w jakiej strefie suszy leży działka” |
| studnie i otwory (CBDH, Bank HYDRO) | ok. 130 tys. otworów i ujęć: głębokość, rok, zwierciadło, stratygrafia | ✅ WFS `https://cbdgmapa.pgi.gov.pl/arcgis/services/hydrogeologia/cbdh_otwory/MapServer/WFSServer` (typ `Obiekty_hydrogeologiczne_CBDH`) · ✅ WMS `…/WMSServer` | WFS 2.0 / WMS | **głębokość do wody w studniach w sąsiedztwie działki**, czyli zastępstwo dla brakującej MhP. [metadane CBDH](https://metadane.pgi.gov.pl/geonetwork/pig-pib/api/records/094bffd6-0c5b-4efe-8a3d-6226bc0d03c8). Pełne dane otworu są na wniosek: [PSH: jak zamówić dane](http://www.psh.gov.pl/bazy_danych_mapy_i_aplikacje/jak_zamowic_dane/) |
| monitoring wód podziemnych (PSH) | punkty sieci obserwacyjnej, stany zwierciadła | ✅ WMS `https://cbdgmapa.pgi.gov.pl/arcgis/services/hydrogeologia/mwp/MapServer/WMSServer` · geoportal [epsh.pgi.gov.pl](https://epsh.pgi.gov.pl/start/) ✅ | WMS | także kompozycje GZWP, JCWPd, Pobory, Podtopienia |
| monitoring wód podziemnych (GIOŚ API) | programy monitoringu, punkty, wyniki | ✅ `https://dane.gios.gov.pl/api/wody-podziemne/v1/programy-monitoringu?rokOd=…&rokDo=…` | REST JSON | wymaga `rokOd` i `rokDo`. [dokumentacja OpenAPI](https://dane.gios.gov.pl/api-doc?spec=%2Fapispec%2Fopenapi-wody-podziemne.yaml) |
| susza rolnicza (IUNG SMSR) | KBW per gmina, okresy 60-dniowe, progi per uprawa i gleba | ✅ [susza.iung.pulawy.pl/kbw/2026,06/](https://susza.iung.pulawy.pl/kbw/2026,06/) (tabele HTML per okres), [progi KBW](https://susza.iung.pulawy.pl/progi/) | HTML (scraping) | to są **oficjalne** dane do pomocy suszowej i ubezpieczeń, więc warto je pokazać obok naszego bilansu |
| zadrzewienia, żywopłoty | Copernicus HRL Small Woody Features 2015/2018/2021 | ✅ [land.copernicus.eu: SWF 2021](https://land.copernicus.eu/en/products/high-resolution-layer-small-landscape-features/small-woody-features-2021) | wektor + raster 5 m / 100 m | wymaga konta CLMS. Pozwala policzyć, **czy pole ma już osłonę wiatrową**. W kraju dystrybuuje [IGiK](http://www.igik.edu.pl/pl/cgs-udostepnienianie-copernicus-hrl-i-krajowych-komponentow-lokalnych) |
| zadrzewienia (krajowe) | BDOT10k: roślinność krzewiasta, zadrzewienia, rzędy drzew | (mamy już pobieranie BDOT) | SHP/GML | klasy w [wykazie klas BDOT10k](https://www.wodgik.katowice.pl/www/pobierz/wykaz_BDOT10k.pdf) i w [Vademecum BDOT10k 2024](https://wodgik.lubuskie.pl/uploads/VADEMECUM_UZYTKOWNIKA_BDOT10k_2024.pdf) |

## 2. Dane na wniosek albo tylko do przeglądania

| temat | gdzie | dostęp |
|---|---|---|
| **ewidencja urządzeń melioracji** (rowy, drenowania, zastawki, grunty zmeliorowane) | Wody Polskie, właściwy Zarząd Zlewni | wgląd bezpłatny (art. 196 PW). Wektory po inwentaryzacji 15 ZZ (GeoPackage/SHP) są na wniosek. Opis formatu: [inwentaryzacja ZZ](https://www.gov.pl/web/wody-polskie/inwentaryzacja-urzadzen-melioracji-wodnych-oraz-gruntow-zmeliorowanych-na-terenie-wybranych-zarzadow-zlewni-panstwowego-gospodarstwa-wodnego-wody-polskie). Zasady udostępniania SIGW: [gov.pl](https://www.gov.pl/web/wody-polskie/udostepnianie-danych-z-systemu-informacyjnego-gospodarowania-wodami). Prezentacja o danych WP (QGIS 2025): [PDF](https://www.qgis.pl/spotkania/2025/prezentacje/1_04_Mateusz_Nowakowski_Dane_w_zasobach_Wod_Polskich.pdf) |
| ewidencja melioracji, Dolny Śląsk (wyjątek: jest online) | ✅ [geoportal.dolnyslask.pl](https://geoportal.dolnyslask.pl/cat/usr/umwd-wodgik-wroclaw/mapa/baza-danych-ewidencji-wod-i-urzadzen-wodnych-dolny-slask) | przeglądarka. Dane sprzed 2018 r. (DZMiUW) |
| pozwolenia i zgłoszenia wodnoprawne | ✅ [WIR, Wody Polskie: zezwolenia](https://wir.wody.gov.pl/app/zezwolenia/index.html), obwieszczenia w [BIP Wód Polskich](https://wodypolskie.bip.gov.pl/artykuly/wyszukaj/) | przeglądarka mapowa. Kataster wodny przez [ePUAP](https://int.epuap.gov.pl/wps/portal/strefa-klienta/katalog-spraw/gospodarka-wodna/kataster-wodny-udostepnianie-informacji-z-katastru-wodnego/udostepnienie-informacji-z-katastru-wodnego) |
| spółki wodne: listy i dotacje | wojewodowie: np. ✅ [Wielkopolska 2017–2026](https://poznan.uw.gov.pl/spolki-wodne), [obwieszczenie Dolny Śląsk 2026 (beneficjenci dotacji)](https://edzienniki.duw.pl/eli/POL_WOJ_DS/2026/2264/ogl/pol/pdf); starostwa (BIP, np. [powiat poznański](https://www.bip.powiat.poznan.pl/441,spolki-wodne)) | PDF/HTML per województwo. **Nie ma krajowego rejestru.** Trzeba scrapować albo wysłać wniosek o informację publiczną |

## 3. Dotacje: kto ile dostał

| co | źródło | format |
|---|---|---|
| **wykaz beneficjentów WPR** (imię lub nazwa, gmina, kwota per interwencja, od 2014) | [beneficjenciwpr.minrol.gov.pl](http://beneficjenciwpr.minrol.gov.pl/) · [opis MRiRW](https://www.gov.pl/web/rolnictwo/wykaz-beneficjentow-wspolnej-polityki-rolnej) ✅ | wyszukiwarka. Pozwala zliczyć beneficjentów I.10.4 i zadrzewień per gmina. **Zawiera dane osobowe**, więc w produkcie pokazujemy tylko agregaty |
| zestawienia ARiMR: wnioski, umowy, płatności per województwo i interwencja | ✅ [ARiMR: dane liczbowe](https://www.gov.pl/web/arimr/wdrazane-programy-i-dzialania---dane-liczbowe), [PS WPR rozwój obszarów wiejskich, stan 31.08.2026](https://www.gov.pl/attachment/f6726ce6-3122-4ef6-8d59-ce31e894db25), [PROW M04.1 per województwo](https://www.gov.pl/attachment/94b827ae-5862-4376-beef-38c7a2fdfb88) | PDF/XLSX, cyklicznie |
| sprawozdania roczne PS WPR (wskaźniki R.9, R.16, O.20) | [MRiRW: sprawozdania](https://www.gov.pl/web/rolnictwo/sprawozdania-roczne-z-realizacji-celow) | PDF |
| EU: beneficjenci WPR (wszystkie kraje) | [KE: CAP beneficiaries](https://agriculture.ec.europa.eu/common-agricultural-policy/financing-cap/beneficiaries_pl) | linki do krajowych wyszukiwarek |
| nawadnianie w gospodarstwach (GUS) | GUS, badanie struktury gospodarstw 2023 (46,4 tys. gospodarstw, 108,5 tys. ha) i PSR 2020 | BDL lub publikacje. Gminy: tylko PSR |

## 4. GitHub: gotowe klienty i wtyczki (wszystkie ✅)

**Dane GUGiK (ULDK, NMT, BDOT10k, EGiB)**
- [envirosolutionspl/pobieracz_danych_gugik](https://github.com/envirosolutionspl/pobieracz_danych_gugik): wtyczka QGIS, ale `constants.py` to **gotowy katalog URL-i** WMS/WFS GUGiK. Obsługuje NMT/NMPT, LAS, ortofoto i BDOT10k (GML/SHP/GPKG/**GeoParquet**)
- [GlownyUrzadGeodezjiIKartografii/pobierz_dane_GUGiK](https://github.com/GlownyUrzadGeodezjiIKartografii/pobierz_dane_GUGiK): oficjalna wtyczka GUGiK, ma `wfs_client.py` do zbiorczego WFS EGiB (działki, budynki)
- [envirosolutionspl/uldk_gugik](https://github.com/envirosolutionspl/uldk_gugik), [gis-support/wyszukiwarka-gugik-uldk](https://github.com/gis-support/wyszukiwarka-gugik-uldk): ULDK
- [maciejgalant/QuickNMT](https://github.com/maciejgalant/QuickNMT) (mozaika i przycinanie NMT), [maciejgalant/QuickBDOT](https://github.com/maciejgalant/QuickBDOT) (wybór klas BDOT, eksport GPKG)
- [Daldek/Kartograf](https://github.com/Daldek/Kartograf): CLI i biblioteka Python: GUGiK + Copernicus + ISRIC w jednym narzędziu (blisko naszego stosu)
- [kadyb/rgugik](https://github.com/kadyb/rgugik): pakiet R, ale dobra dokumentacja endpointów GUGiK
- [openstreetmap-polska/gugik2osm](https://github.com/openstreetmap-polska/gugik2osm): parser BDOT10k (`processing/parsers/bdot10k.py`)

**Woda i pogoda**
- [LScislowski/Wody_Polskie_Baza_WMS](https://github.com/LScislowski/Wody_Polskie_Baza_WMS): **32 usługi WMS/WFS Wód Polskich** z URL-ami (MPHP, PPSS, ryzyko powodziowe). Można stąd wziąć listę endpointów. Oficjalna strona wtyczki: [plugins.qgis.org](https://plugins.qgis.org/plugins/wody_polskie_wms/)
- [Daldek/IMGWTools](https://github.com/Daldek/IMGWTools): IMGW dane publiczne (bieżące, archiwalne CSV/ZIP, PMAXTP)
- [bieniu/imgw-pib](https://github.com/bieniu/imgw-pib): asynchroniczny klient API IMGW (meteo i hydro)
- [marcinkawka/wodowskazy](https://github.com/marcinkawka/wodowskazy): ETL ponad 70 lat archiwum wodowskazów IMGW do DuckDB
- [bczernecki/climate](https://github.com/bczernecki/climate): pakiet R `climate` (`meteo_imgw`, `hydro_imgw`)

**Ochrona przyrody**
- [jankiewiczg/PyQGIS-Obszary-Chronione](https://github.com/jankiewiczg/PyQGIS-Obszary-Chronione): pobiera z WFS GDOŚ do SHP (wtyczka [Obszary Chronione](https://plugins.qgis.org/plugins/obszary_chronione/))

**Statystyka i katalogi**
- [AN0DA/pyBDL](https://github.com/AN0DA/pyBDL): klient GUS BDL do DataFrame
- [agluszek/polskie_dane](https://github.com/agluszek/polskie_dane), [envirosolutionspl/integrator_uslug_danych_przestrzennych](https://github.com/envirosolutionspl/integrator_uslug_danych_przestrzennych): przeszukiwanie EZiUDP (krajowy rejestr wszystkich usług WMS/WFS, także gminnych i wojewódzkich, np. ewidencji melioracji, jeśli ktoś ją wystawił)
- [sk1me/poland-gis-datasets](https://github.com/sk1me/poland-gis-datasets): lista polskich zbiorów GIS

**Uprawy, IACS**
- [Martincccc/EuroCropsV2](https://github.com/Martincccc/EuroCropsV2): zharmonizowane deklaracje upraw UE (GeoParquet, HCAT). Sprawdzić, czy jest Polska
- [clejae/europe_land_iacs_prep](https://github.com/clejae/europe_land_iacs_prep): harmonizacja GSA/IACS w Europie
- [Arenaria-alt/GML2ARiMR](https://github.com/Arenaria-alt/GML2ARiMR): eksport geometrii do GML eWniosekPlus 2026. Przyda się, jeśli rolnik ma zgłaszać zadrzewienie lub SRL

## 5. Co wpiąć najpierw (propozycja)

1. **GDOŚ WFS (Natura 2000):** jedno zapytanie bbox per działka. Odblokowuje warunki kwalifikowalności (SRL na TUZ, I.10.16 C).
2. **CBDH WFS:** otwory w promieniu 1–2 km z głębokością zwierciadła. Daje empiryczny poziom wody gruntowej zamiast samego modelu (luka „groundwater” z testów).
3. **PPSS WMS + IUNG KBW:** oficjalne tło suszowe w raporcie.
4. **Copernicus SWF / BDOT zadrzewienia:** wskaźnik „pole bez osłony wiatrowej” i długość granic pola do obsadzenia, zestawione ze stawką 10 892 / 13 664 zł/ha.
5. **Wniosek do ZZ Kielce** (Skalbmierz) o wektor ewidencji melioracji: na zgłoszenie się nie wyrobimy, ale warto napisać o tym w pitchu.

## Niezweryfikowane i luki

- Warstwy PPSS mają numery bez opisów w GetCapabilities. Znaczenie trzeba odczytać w Hydroportalu.
- Wyszukiwarka beneficjenciwpr: nie sprawdzono, czy pozwala filtrować po interwencji (I.10.4) i czy daje eksport CSV.
- Licencja CBDH: dane do wglądu przez WFS są publiczne. Warunki ponownego wykorzystania trzeba sprawdzić w metadanych PIG-PIB.
- Nie znaleziono krajowego, maszynowo dostępnego rejestru spółek wodnych ani zgłoszeń wodnoprawnych (tylko przeglądarka WIR i BIP).
