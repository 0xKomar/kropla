# Doradca nawadniania „na sprzęcie rolnika” — research i projekt modułu

*Notatka badawcza, 2026-11-21. Cel: na bazie naszego modelu działki (bilans wodny FAO-56, SoilGrids + Rosetta, NMT LiDAR 1 m, BDOT10k, uprawa z GSA ARiMR) podpowiadać rolnikowi, **jak najlepiej wykorzystać sprzęt, który już ma**: gdzie rozstawić pasy/zraszacze, kiedy i ile lać, w jakiej kolejności, i czy sprzęt w ogóle wystarcza. Dotyczy pkt 3.2.3 zadania KOWR (rekomendacje nawadniania, opcjonalne) i kryterium „wartość praktyczna” (25%).*

Aneksy z pełnymi tabelami i linkami (oznaczenia **[V]** = zweryfikowane w źródle, **[U]** = niezweryfikowane, do sprawdzenia przed pokazaniem rolnikowi):
- [A — katalog sprzętu dostępnego w PL](A-katalog-sprzetu.md) (deszczownie szpulowe, tabele dysz Komet/Nelson/Perrot, kroplowanie, ceny, statystyka GUS)
- [B — harmonogramowanie: kiedy i ile](B-harmonogram.md) (parametry upraw, Open-Meteo, straty, infiltracja, prawo, dotacje)
- [C — rozmieszczenie: gdzie](C-rozmieszczenie.md) (rozstaw pasów vs wiatr, symulacja zraszania, algorytm, spadki, specyfika PL)

---

## 1. Najważniejsze wnioski

1. **To jest prawdziwa luka na polskim rynku.** IUNG (SMSR) i ITP (agrometeo, monitoring Kujaw) kończą na wskaźnikach suszy (KBW, CDI) z prognozą 10/20-dniową. Nie podają **daty i dawki dla konkretnej działki i konkretnej maszyny**. Sam ITP pisze (Kanecka 2021, JWLD), że serwisy krajowe są „zbyt ogólne dla pojedynczych obiektów” [V]. Nie znaleźliśmy żadnego polskiego kalkulatora ODR, który by to robił.
2. **Nasz model już jest zgodny z polską praktyką.** W doświadczeniach UTP Bydgoszcz „nawadnianie optymalne” oznacza utrzymanie wody łatwo dostępnej (RAW) w strefie korzeniowej [V]. To dokładnie wyzwalacz `Dr ≥ p·TAW` z `dzialki/model.py`. Wystarczy wystawić stan dzienny i dodać prognozę.
3. **W Polsce liczą się trzy typy sprzętu** (GUS, badanie struktury gospodarstw 2023, stan na 1.06.2023 [V]):

   | metoda | gospodarstwa | powierzchnia | typowy użytkownik |
   |---|---|---|---|
   | kroplowe | 19,2 tys. | 39,3 tys. ha | truskawki, sady, warzywa, małe intensywne gospodarstwa |
   | deszczowanie | 6,9 tys. | 36,8 tys. ha (średnio ~5,3 ha/gosp.) | ziemniaki, buraki, kukurydza, warzywa polowe, użytki zielone; w praktyce głównie **deszczownie szpulowe z działkiem** |
   | powierzchniowe | 24,7 tys. | 32,3 tys. ha | nieistotne dla nas |

   Łącznie ~46,4 tys. gospodarstw nawadnia ~108,5 tys. ha. Nawodnienia deszczowni osiowych (pivot) i liniowych są w Polsce **rzadkie** [U]: zostawiamy je jako opcję ukrytą, nie priorytet.
4. **Źródła wody w PL**: woda podziemna (studnie) 63,8% gospodarstw nawadniających, powierzchniowa (stawy, rowy, rzeki) 20,0%, wodociąg 15,7%, deszczówka/inne 35,5% [V, GUS 2023]. **Wydajność źródła wody** często bardziej ogranicza rolnika niż sama maszyna, więc musi być w formularzu.
5. **Prawo wodne to realne ograniczenie i wartość dla rolnika** [V, Wody Polskie, strona z 21.07.2026]:
   - bez pozwolenia tylko do **5 m³/dobę średniorocznie** („zwykłe korzystanie”); w sezonie można chwilowo więcej, jeśli średnia roczna się zgadza;
   - nawadnianie powyżej tego to „szczególne korzystanie z wód”, które wymaga **pozwolenia wodnoprawnego** (art. 389 pkt 1);
   - studnia głębsza niż 30 m wymaga pozwolenia niezależnie od ilości;
   - 5 m³/d ≈ 1825 m³/rok ≈ **18 mm na 10 ha**, czyli praktycznie każde nawadnianie towarowe wymaga pozwolenia. Narzędzie powinno policzyć roczną objętość z planu i ostrzec;
   - wniosek KIR o podniesienie limitu do 15 m³/d został odrzucony; w Sejmie (VI 2026) trwają tylko dyskusje o legalizacji studni, bez uchwalonej zmiany.
6. **Dotacje**: nabór ARiMR na nawadnianie (PROW, 2022) wymagał **≥10% potencjalnej oszczędności wody** [V]. Zasad PS WPR 2023–2027 nie udało się potwierdzić, a nabór w 2026 może być ostatnim [V]. Raport z „oszczędnością względem podlewania na oko” może pomagać we wniosku.

## 2. Co pytamy rolnika (formularz) i co zakładamy domyślnie

Rolnik **zna** (pytamy wprost, lista wyboru + pole „inne”):
- typ sprzętu: deszczownia szpulowa / zraszacze stacjonarne na rurach / linia albo taśma kroplująca;
- dla szpulowej: **„średnica/długość węża”** (np. 90/350, jest na tabliczce maszyny), marka/model z listy, **średnica dyszy działka w mm** (jest na dyszy), opcjonalnie: działko czy belka zraszająca, sektor;
- dla zraszaczy: model/zasięg, liczba sztuk, liczba rur/linii;
- dla kroplowania: wydatek emitera (l/h), rozstaw emiterów i rzędów;
- liczba maszyn;
- źródło wody: studnia / staw / rów-rzeka / wodociąg; pompa: ciągnikowa na WOM / spalinowa / elektryczna 400 V, jej moc (kW) albo wydatek (m³/h), jeśli zna;
- ile godzin na dobę może lać (domyślnie 20 h, bo dochodzą przejazdy i przestawianie);
- czy ma pozwolenie wodnoprawne i na ile m³/rok (opcjonalnie).

Rolnik **może znać w przybliżeniu**: wydatek pompy, ciśnienie na manometrze, biegi/prędkość zwijania.

**Domyślne wartości liczymy z katalogu** (aneks A), bo rolnik ich nie zna: promień zraszania przy danym ciśnieniu i dyszy, szerokość pasa, chwilowe natężenie opadu (mm/h), straty ciśnienia w wężu (Hazen-Williams, C≈150), sprawność (deszczownia szpulowa 0,65–0,70, zraszacze stacjonarne 0,75–0,80, kroplowanie 0,90 [U]).

Propozycja schematu katalogu (JSON, w `webapp/backend/.../equipment_catalog.json`):

```json
{
  "hose_reels": [
    {"id": "bauer-t61-90-350", "brand": "Bauer", "model": "Rainstar T61", "hose_dia_mm": 90, "hose_len_m": 350,
     "flow_m3h": [17, 64], "nozzle_mm": [16, 28], "inlet_bar": [3.5, 11], "strip_width_m": [55, 83],
     "speed_mh": [10, 100], "source": "Bauer Rainstar brochure", "verified": true}
  ],
  "guns": [
    {"id": "komet-twin-101-ultra-24", "trajectory_deg": 24,
     "table": [{"nozzle_mm": 18, "bar": 4.0, "flow_m3h": 24.7, "radius_m": 39.9}]}
  ],
  "sprinklers": [...], "drip": [...]
}
```

Aneks A ma gotowe wiersze dla: Bauer Rainstar A2/A3/T/E/E200/E600 (pełna tabela), Dambat IBO 75/400 (dystrybutor PL), Komet Twin 101 Ultra (pełna tabela 2–7 bar, dysze 12–28 mm), Nelson SR100/SR150, Perrot ZN 23 W (zraszacz stacjonarny, także pod deszczownię), Netafim DripNet, Irritec SITAPE, oraz orientacyjne ceny w PLN (używana Bauer 90/340 ≈ 20 tys. zł netto, nowa T61 100-350 ≈ 150 tys. zł). **Brakuje**: Irrifrance, Ocmis, RM, Casella, Turbo-Rain, Komet Twin 140/160 i belek zraszających. Do uzupełnienia z PDF-ów producentów.

## 3. Moduł A — KIEDY i ILE (harmonogram na 7–10 dni)

Rozszerzenie `dzialki/model.py`:

1. **Stan na dziś:** uruchomić bilans dzienny od jesieni poprzedniego roku (nie „pełny profil 1 marca”) i zwrócić szereg `Dr(t)`, `TAW`, `RAW`, a nie tylko sumy sezonowe. Kc/p/Ky/Zr dla upraw z tabeli w aneksie B (ziemniak, kukurydza, burak, zboża, rzepak, cebula, kapusta, marchew, truskawka, jabłoń, użytki zielone, pomidor). Korekta FAO-56: `p_adj = p + 0.04·(5 − ETc)`, ograniczone do 0,1–0,8.
2. **Prognoza:** Open-Meteo (`et0_fao_evapotranspiration`, `precipitation_sum`, `precipitation_probability_max`, godzinowo `wind_speed_10m`, `wind_gusts_10m`, `precipitation_probability`; `wind_speed_unit=ms`, `timezone=Europe/Warsaw`, do 16 dni) [V]. Dni 1–3 traktujemy jako podstawę decyzji, dni 4–7 jako orientacyjne. Licencja: dane CC BY 4.0, darmowe API **tylko niekomercyjnie** (~10 tys. zapytań/dobę) [V]. Na hackathon wystarczy; we wdrożeniu potrzebny płatny klucz albo własna instancja (to trzeba opisać w README, wymaganie 5.4).
3. **Wyzwalacz:** podlać, gdy prognozowane `Dr ≥ RAW` w horyzoncie równym czasowi obiegu maszyny po wszystkich działkach. W okresie krytycznym uprawy (ziemniak VI–VIII, kukurydza wiechowanie–mleczna, burak VII–VIII [V dla okresów]) wyzwalacz zaostrzamy (p − 0,1).
4. **Odłożenie z powodu deszczu** (reguły projektowe [U]): efektywny opad prognozowany `Pe = Σ P_d · prob_d/100` (dni z < 3–5 mm liczymy jako 0). Odkładamy, jeśli `Dr − Pe < 0,8·RAW`. Nigdy nie odkładamy, gdy `Dr + ETc·L` przekroczyłoby TAW przy prawdopodobieństwie opadu < 70%. Nie podlewamy w dniu z prognozą > 10 mm przy prawdopodobieństwie ≥ 60%.
5. **Dawka:** netto = `min(Dr, limit_gleby, limit_maszyny)`, brutto = netto / sprawność. Deszczownia szpulowa w praktyce PL podaje duże dawki 30–40 mm brutto [V], ale **limit infiltracji** (tabela NRCS w aneksie B: less/glina pylasta 13–25 mm/h na płaskim, 8–13 mm/h przy spadku 8–12% [U]) i pojemność wodna gleby z Rosetty mogą wymusić **dwa przejazdy po 15–20 mm** na glebach ciężkich i na stokach. Dla lessu w Skalbmierzu to istotne.
6. **Okno godzinowe:** z prognozy godzinowej wybieramy blok z wiatrem < 3 m/s. Przy 3 m/s ostrzegamy, przy 4–5 m/s (lub w porywach) nie lejemy działkiem [U]. Najlepiej 22:00–08:00. Dla ziemniaków i warzyw (zaraza ziemniaka) preferujemy wczesny ranek (02:00–09:00), żeby liście nie były mokre całą noc [U]. Unikamy 11:00–17:00. Straty na parowanie i znoszenie rosną z wiatrem i VPD (Playán 2005) i korygują dawkę brutto. Współczynniki trzeba wziąć z publikacji, w aneksie są tylko wartości zastępcze.
7. **Satelita (opcja):** Kc korygowany NDVI z Sentinel-2: `Kc_adj = Kc_tab · Kcb_NDVI / Kcb_oczekiwane`, ograniczone 0,7–1,2. Formuły NDVI→Kcb są [U] i wymagają kalibracji. Nie stosujemy ich dla sadów i truskawek.

**Wynik dla rolnika (przykład):** „Działka 2/3, ziemniak. Woda łatwo dostępna skończy się w czwartek. Deszcz w środę jest mało pewny (40%, 4 mm). **Podlej w nocy ze środy na czwartek, 22:00–07:00, dawka 25 mm** (tj. 250 m³/ha). Wiatr w tym oknie 1–2 m/s. Na stoku od strony drogi podziel dawkę na dwa przejazdy.”

## 4. Moduł B — GDZIE (rozmieszczenie na działce)

### 4.1 Deszczownia szpulowa (główny przypadek w PL)

Zasady projektowe [V, gdzie nie zaznaczono inaczej]:
- **rozstaw pasów** to 70–80% średnicy zraszania D (70–75% „optimum”, dopuszczalnie 60–85%). Przy wietrze ~4,5 m/s wystarcza 60% D. Proponowana tabela robocza (interpolacja [U]): bezwietrznie 0,80·D; 1,5–3 m/s 0,75; 3–4,5 m/s 0,65–0,70; 4,5–6,5 m/s 0,60; powyżej tego nie lejemy;
- liczy się też **kierunek wiatru względem pasa**, nie tylko prędkość (MDPI AgriEngineering 2025) [V]: pas prostopadle do dominującego wiatru;
- **pierwszy pas** w odległości ~0,4·R od granicy działki; sektor działka 200–270° (suchy klin nad wężem i ścieżką wózka);
- **dawka**: `d [mm] = 1000·Q / (v·S)` (Q w m³/h, v w m/h, S w m). Prędkość zwijania wyliczamy z dawki: `v = 1000·Q / (S·d_brutto)`;
- **średnie natężenie** pod sektorem: `i = 1000·Q / ((β/360)·π·R²)` mm/h; szczyt jest 1,5–3× wyższy [U] i trzeba go porównać z infiltracją;
- **ciśnienie** na działku spada przy ciągnięciu pod górę o 0,098 bar na każdy metr wysokości. Z NMT 1 m liczymy profil wysokości wzdłuż pasa i ostrzegamy o spadku zasięgu.

Algorytm (aneks C, rozdz. 8), wykonalny w < 30 s:
1. Kandydaci kierunku pasa: dłuższa oś minimalnego prostokąta działki, krawędzie wielokąta, prostopadle do wiatru, wzdłuż warstwic (przy spadku > 2%: pas w poprzek stoku, mniejszy spływ i stałe ciśnienie).
2. Dla każdego kierunku 8–10 przesunięć. Rozstaw wyrównujemy do szerokości działki: `n = ceil(szer/S_max)`, `S' = szer/n`.
3. Pasy przycinamy do działki minus przeszkody z BDOT10k (drogi, rowy, budynki, linie, drzewa) minus odsunięcie, dzielimy do długości węża i odrzucamy odcinki < ~100 m.
4. **Symulacja opadu** na siatce 2–5 m (numpy): promieniowy profil działka `k(r)` z maską sektora, całkowany wzdłuż pasa jako profil poprzeczny `P(y)/v`. Wiatr przybliżamy rozciągnięciem i przesunięciem elipsy. Wzorzec referencyjny to SIRIAS (Montero/Tarjuelo 2001).
5. Ocena: pokrycie (udział działki z dawką ≥ 0,8 docelowej), CU Christiansena (cel ≥ 75–80%), DU dolnej ćwiartki (≥ 60–65%) [U], **woda poza działką** (drogi, sąsiad), flagi spływu, liczba przestawień.
6. **Hydranty/miejsca ustawienia maszyny**: przy drodze dojazdowej i źródle wody; jeden hydrant obsługuje pasy w obie strony.
7. **Zmienna dawka wzdłuż pasa** (zaawansowane): `v(s)` z mapy docelowej dawki (TAW z Rosetty, TWI/zagłębienia z NMT, spadek). Strefy piaszczyste dostają mniej i częściej, zagłębienia mniej. Dotyczy maszyn z komputerem (np. Bauer E z Rainstar Control); dla pozostałych podajemy bieg/prędkość na cały pas.

**Polska specyfika** [U]: działki pasowe (20–60 m × 300–1000 m) przy D = 80–100 m tracą 30–100% wody poza działką. Wtedy jeden pas wzdłuż osi, sektor ~180°, mniejsza dysza albo belka zraszająca, i **jawnie podajemy procent strat**. Gdy rolnik ma kilka sąsiednich działek, liczymy je razem.

**Przykład liczbowy** (Komet Twin 101, dysza 18 mm, 4 bar: Q = 24,7 m³/h, R = 39,9 m [V]): D ≈ 80 m, przy wietrze ~2 m/s S = 0,75·80 = 60 m. Dawka 25 mm brutto: v = 1000·24,7/(60·25) ≈ 16 m/h, więc pas 350 m to ~21 h i 2,1 ha. Przy dyszy 22 mm/5 bar (41 m³/h, R = 47 m) ten sam pas zajmie ~11 h.

### 4.2 Zraszacze stacjonarne (rury aluminiowe/PE)

- Rozstaw w kwadrat 50–55% D albo w trójkąt 60–65% D przy braku wiatru, mniej przy wietrze. Missouri: 70/60/50% dla 0/4,5/> 4,5 m/s [V]. Dla Perrot ZN 23 W, 18 mm, 4 bar producent podaje 42×42 m [V].
- Na brzegach zraszacze sektorowe (180°/90°) w połowie rozstawu od granicy.
- Rozmieszczenie: siatka obracana (kąt × przesunięcie) + zachłanne dopełnianie brzegów albo ILP pokrycia zbioru (OR-Tools), ograniczone **liczbą zraszaczy rolnika**. Gdy zraszaczy jest mniej niż trzeba, dzielimy działkę na **zmiany (sety)** i podajemy czas każdej: `t = d_brutto / i`, gdzie `i = 1000·q/(S_l·S_m)`.
- Hydraulika: zmienność ciśnienia wzdłuż linii ≤ 20% [U].

### 4.3 Kroplowanie

Linie wzdłuż rzędów. Długość linii zależy od spadku (taśma 16 mm: 100–300 m na płaskim [U]). Bloki/sekcje zaworowe dzielimy według stref glebowych z mapy (różne dawki i częstotliwości). Czas: `t = d_brutto · rozstaw_rzędów · rozstaw_emiterów / q_emitera`.

## 5. Moduł C — Czy sprzęt wystarczy i co podlać najpierw

- **Wydolność maszyny:** `A_max [ha] = Q·h·Ea / (10·ETc)`. Przykład [V/U]: Q = 40 m³/h, h = 20 h/d, Ea = 0,7, ETc = 5 mm/d (lipiec) daje ~11 ha. 20 ha wymagałoby 36 h/d, więc maszyna jest za mała.
- **Wydolność źródła wody:** to samo z wydatku studni/pompy i z limitu pozwolenia (m³/rok, m³/d). Moc pompy `P [kW] = Q·H / (367·η)` (40 m³/h, 70 m, η = 0,6 daje ~13 kW, co wystarcza dla ciągnika na WOM).
- **Czas obiegu ≤ odstęp między podlewaniami** (`d_netto / ETc`). Jeśli obieg jest dłuższy, mówimy wprost: „sprzęt pokryje X z Y ha, resztę uprawiaj bez nawadniania albo dokup...”.
- **Kolejność przy niedoborze** (plan na kilka dni, zawsze najpierw termin najbliższy): wynik `pilność × Ky × wartość plonu / m³`. Pilność to dni do RAW, Ky z FAO-33 (spadek plonu `1 − Ya/Ym = Ky(1 − ETa/ETc)`), wartość z plonu GUS i ceny. Uprawy w okresie krytycznym (ziemniak przy zawiązywaniu bulw, kukurydza przy wiechowaniu, truskawka przy owocowaniu) idą przed zbożami i trawami. Czas przejazdu między działkami liczymy z odległości drogowej. Podstawa: Kansas State/Nebraska (deficyt przy ograniczonej wydajności), JORS 1989 (LP dla deszczowni szpulowych w UK), TU Delft (sterowanie wielu pól z limitem dziennym).

## 6. Jak to wpiąć w istniejący kod

| potrzebne | gdzie mamy | co dorobić |
|---|---|---|
| dzienny stan wody w glebie | `dzialki/model.py:water_balance` (zwraca tylko sumy) | zwracać szereg `Dr(t)`, start jesienią, parametry upraw z tabeli B zamiast tylko pszenicy |
| uprawa | `dzialki/crops.py` (GSA ARiMR, EUCROPMAP) | mapowanie na tabelę Kc/p/Ky/Zr |
| TAW, Ks, tekstura | `dzialki/soilhydro.py` (SoilGrids+Rosetta) | limit infiltracji, mapa docelowej dawki |
| spadki, zagłębienia, wysokości wzdłuż pasa | `dzialki/terrain.py`, `parcel_terrain.py` (NMT 1 m, D8) | profil dz wzdłuż pasa, TWI, kierunek warstwic |
| przeszkody | `dzialki/bdot.py` | bufor wokół dróg/budynków dla odsunięcia pasów |
| mapa | `dzialki/webmap.py` (Leaflet) | warstwy: pasy, hydranty, mapa dawki, strefy strat |
| pogoda | IMGW (historia) | + Open-Meteo forecast (nowy klient w `sources.py`, z cache) |
| API | `webapp/backend/kowr_api` | `POST /api/irrigation/plan` {parcel_id, crop, equipment, water_source, hours} |

## 7. Zakres na hackathon (propozycja MVP)

1. Formularz sprzętu z listą (deszczownia szpulowa: wąż + dysza → Q, R z tabeli Komet; zraszacze; kroplowanie) + źródło wody i godziny.
2. Harmonogram na 7 dni: data, okno godzinowe (wiatr), dawka netto/brutto w mm i m³, prędkość zwijania/czas zmiany, uzasadnienie („Dr = 48 mm z RAW = 55 mm, ETc 4,6 mm/d, deszcz 30%”).
3. Wydolność: ile ha obsłuży sprzęt i czy starczy wody; ostrzeżenie o pozwoleniu wodnoprawnym z rocznej objętości.
4. Pasy na mapie (skan kąta i przesunięcia + prosta symulacja, CU i straty poza działką). Zmienną dawkę i optymalizację wielu działek zostawiamy jako „kierunek rozwoju” (kryterium 20% innowacyjność/potencjał).

## 8. Ograniczenia i rzeczy do zweryfikowania

- Polskie dawki i potrzeby sezonowe per uprawa (aneks B) są **szacunkowe [U]**: PDF-y Żarskiego, Kuśmierek-Tomaszewskiej, Rzekanowskiego i Łabędzkiego (yadda/agro.icm) zwracały 403 automatom. Trzeba je otworzyć w przeglądarce. Linki są w aneksie B.
- Brak Tabeli 12.7 (rozstaw vs wiatr) w oryginale, więc tabela wiatrowa jest interpolowana. Brak dokładnej tabeli NRCS infiltracji. Brak współczynników strat Playán/Tarjuelo.
- Średnice zraszania Nelson SR100 z broszury 2007 wyglądają na zawyżone: stosujemy zakresy ze strony produktu z korektą 0,8–0,9.
- Katalog nie obejmuje jeszcze Irrifrance, Ocmis, RM, Casella, Turbo-Rain ani belek zraszających.
- Nie mamy danych o wydajności studni (mapa hydrogeologiczna PIG-PIB MhP 1:50 000 ma warstwę zasobności GUPW, ale **nie ma publicznego WMS, a licencja zabrania udostępniania danych dalej** [V]), więc pytamy rolnika o wydatek pompy.
- Wiatr z Open-Meteo jest na 10 m, a działko pracuje na ~1,5–3 m. Przeliczamy profilem logarytmicznym, a ostrzeżenia podajemy z zapasem.
- Wszystkie wyniki to rekomendacje modelowe. Raport musi podawać niepewność i to, że nie znamy faktycznej wilgotności (brak czujników).

## 9. Kluczowe źródła

- Zasady rozstawu pasów: [NC State — hard hose traveler](https://content.ces.ncsu.edu/hard-hose-and-cable-tow-traveler-irrigation-systems), [LibreTexts — Travelers, Field layout](https://workforce.libretexts.org/Bookshelves/Water_Systems_Technology/Irrigation_Systems_Management_(AET_021)/12%3A_Moved-Lateral_Gun_and_Traveler_Sprinkler_Systems/12.05%3A_Travelers/12.5.02%3A_Field_Layout), [Ghinassi & Pezzola 2014](https://flore.unifi.it/retrieve/e398c37c-09cd-179a-e053-3705fe0a4cff/Ghinassi%20and%20Pezzola-ASABE%20Montreal%202014.pdf), [Missouri EQ327](https://extension.missouri.edu/publications/eq327)
- Symulacja: SIRIAS, Montero et al. 2001, [Irrig. Sci. I](https://link.springer.com/article/10.1007/s002710000031), [II](https://link.springer.com/article/10.1007/s002710000032)
- Sprzęt: [Bauer Rainstar — broszura](https://portal.bauer-at.com/upload/file/BAU_022_09_BRO_Rainstar_EN_preview[0].pdf), [Komet Twin 101 Ultra](https://a.storyblok.com/f/290953902895530/cf15e5eb67/brochure-komet-twin-101-ultra-a4-rif-620.pdf), [Nelson 150](https://nelsonirrigation.com/products/big-gun/150-series/), [Perrot ZN (Kramp)](https://documents.kramp.com/Charakterystyka_ZN345W.pdf), [Dambat IBO 75/400](https://dambat.pl/cdn/shop/files/Deszczownia_IBO_75_400__148x210_96cdcd9f-9523-49a3-8b77-ffae3a730f57.pdf)
- Statystyka: [GUS 2023 przez Agropolska](https://www.agropolska.pl/aktualnosci/polska/nawadnianie-upraw-jakie-metody-stosuja-polskie-gospodarstwa/)
- Prawo: [Wody Polskie — zwykłe korzystanie a pozwolenie](https://www.gov.pl/web/wody-polskie-warszawa/pobor-wod-w-ramach-zwyklego-korzystania-a-wymog-posiadania-pozwolenia-wodnoprawnego), [ARiMR — nabór nawadnianie](https://www.gov.pl/web/arimr/modernizacja-gospodarstw-rolnych-w-ramach-poddzialania-wsparcie-inwestycji-w-gospodarstwach-rolnych2)
- Polskie DSS: [Kanecka et al. 2021, JWLD (ITP)](https://www.journals.pan.pl//Content/122178/PDF/2021-04-JWLD-30-Kanecka.pdf)
- Harmonogram: [Open-Meteo docs](https://open-meteo.com/en/docs), [licencja](https://open-meteo.com/en/licence), [pyfao56](https://doaj.org/article/1f51c411299c4b489923953612ed9bed), [K-State deficit irrigation](https://www.k-state.edu/irrigate/oow/p14/LammDI14.pdf), [TU Delft multi-field](https://www.dcsc.tudelft.nl/~bdeschutter/pub/rep/20_004.pdf)
- FAO-56: [rozdz. 8, Tabela 22](https://www.fao.org/4/x0490e/x0490e0e.htm)
