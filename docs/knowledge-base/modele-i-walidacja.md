# Modele i walidacja

> **Najważniejsze:** modele to narzędzia przesiewowe i badawcze, **nie zwalidowane predyktory plonu**. Pełne liczby: [`VALIDATION.md`](../../VALIDATION.md), niezależna recenzja [`docs/problems.md`](../problems.md) i odpowiedź [`docs/problems_response.md`](../problems_response.md).

## 1. Bilans wodny FAO-56 (`dzialki/model.py`, `dzialki/waterhistory.py`)

- ET0 metodą **Penman-Monteith** (FAO-56 eq. 6). Promieniowanie z usłonecznienia (Angström a = 0,25, b = 0,50), wiatr i prężność pary z danych godzinowych IMGW. Hargreaves zostaje tylko do testów wrażliwości: na danych 2018–25 zawyża ET0 o 12–31%.
- ETc = Kc(t)·ET0, kubełek strefy korzeniowej z TAW z SoilGrids+Rosetta (0–200 cm). Wynik: ETa, niedobór ETc − ETa, dni stresu (Ks < 1), względny plon `1 − Ya/Ym = Ky(1 − ETa/ETc)`.
- `waterhistory.py` liczy 10 sezonów dla wybranej uprawy w jednym miejscu (to wymaganie „10 lat” w zadaniu).
- Ograniczenia: brak wód gruntowych i podsiąku, spływu, drenów, rowów. W `run.py` start z pełnym profilem 1 marca.

**Co działa:** sezonowy niedobór wody wyjaśnia część zmienności **regionalnych** plonów pszenicy GUS po usunięciu trendu w 6 z 7 regionów z 21 latami danych (r od −0,51 do −0,69, zysk prognozy w leave-one-year-out od +13% do +34%; podlaskie najlepiej). **Nie działa** na głębokim lessie (świętokrzyskie r = −0,24, +1,5%) ani na poziomie działek w Skalbmierzu (r = −0,19, brak umiejętności).

**`run.py`** to *indeks przydatności pod pszenicę w jednostkach plonu*: założony współczynnik kompleksu glebowego × odpowiedź na wodę, przeskalowany do średniej regionalnej GUS. **99,6%** wariancji przestrzennej pochodzi z założonego współczynnika gleby. Wynik nazywa się teraz `wheat_index_dt_ha`. Bilans liczymy tylko dla działek z deklaracją pszenicy ozimej (35 z 148 w 2025).

## 2. SWAP 4 + WOFOST (`swap_parcel.py`, `coboru_*.py`, `four_tests.py`)

Równanie Richardsa w profilu 2 m, sześć warstw van Genuchtena, WOFOST `Winter_wheat_104`. Na wejściu można podać głębokość wody gruntowej (`gwl`), głębokość ukorzenienia, TSUM1 i progi stresu suszy.

**Walidacja na doświadczeniach COBORU (test 2021–25, n = 170):** po kalibracji RMSE wynosi 39,9 dt/ha, a predyktor „średnia stacji z lat 2016–20” ma 24,3. **Model fizyczny przegrywa z naiwną średnią.** Dobrze odtwarza termin kwitnienia (±5 dni przy TSUM1 +100) i poziom plonu potencjalnego (~105 vs 99 dt/ha). Stres wodny jest za silny (26–42% strat), a różnice między stacjami nie są uchwycone (r ≈ 0,1).

**Cztery testy przyczyn:**
1. **Gleba:** klasa z raportu bije SoilGrids (RMSE 38,6 → 35,1; r między stacjami 0,10 → 0,26). Potrzebna gleba na poziomie działki: mapa 1:5000 i klasa z EGiB.
2. **Woda gruntowa** to **największy brakujący proces**. Zwierciadło na 1,5 m zmniejsza obciążenie o połowę (−25 → −11 dt/ha), straty wodne spadają z 27% do 13%, a 30 z 47 stacji się poprawia. Jedna stała głębokość zaciera jednak różnice między stacjami. Potrzebna głębokość specyficzna dla miejsca (PIG-PIB MhP, studnie PSH).
3. Odległość do stacji meteo **nie** ma znaczenia.
4. Choroby, wyleganie i wymarzanie: za mało danych, wynik nierozstrzygnięty. Efekt stacji wyjaśnia 44% wariancji plonu, lat 18%.

## 3. Teren i retencja (`parcel_terrain.py`, `dzialki/terrain.py`, `dzialki/risk.py`)

- NMT 1 m → priority-flood (Barnes 2014) → D8 → akumulacja, spadek, TWI = ln(a_s / tan β), zamknięte zagłębienia. Z BDOT10k maska wykluczeń (drogi, budynki z buforem, las, wody, zabudowa), a rowy i cieki wypalone w NMT.
- **Propozycje:** stawy (objętość czaszy dla wałów 1 / 1,5 / 2 m oraz działka sąsiada, na której wypadają), zastawki na rowach, pas wiatrochronny (z róży wiatrów IMGW IV–VII), punkty dopływu.
- **Strefy ryzyka** (`risk.py`): **erozja** (akumulacja ≥ 3000 m² przy spadku ≥ 3° oraz stoki ≥ 6°, klasa IUNG, od której erozja jest co najmniej umiarkowana), **podmakanie** (zagłębienia > 5 cm oraz płaskie < 2° w najwilgotniejszych 10% TWI), **przesychanie** (najsuchsze 15% TWI i wyniesienie > 0,15 m ponad otoczenie 25 m). Percentyle liczone w oknie działka + 300 m, czyli względem lokalnego krajobrazu.
- Wyniki są **przesiewowe**. Nie wracają jeszcze do bilansu wodnego, a odpływ SCS jest liczony osobno.

## 4. Co z tego wynika dla raportu dla rolnika

- Rekomendacje retencyjne opieramy na terenie, glebie i historii niedoborów: to części, które się bronią. Plonu w dt/ha **nie pokazujemy jako prognozy**.
- Niepewność podajemy wprost: SoilGrids kontra Rosetta (147 vs 170 mm w 0–100 cm, r = 0,36), brak wód gruntowych, mapa glebowa z lat 70., dystans do stacji meteo.
- Na lessie (Skalbmierz) woda gruntowa jest głęboka, a drenów mało, więc dźwignie to erozja i spływ (miedze, zastawki, oczka), materia organiczna i stawy w dolinach. Na nizinach zdrenowanych (dawne tereny niemieckie) dochodzi drenowanie kontrolowane.

## 5. Otwarte (z `problems_response.md`)

Głębokość wód gruntowych per miejsce i klasa gleby per działka; dreny i zastawki w SWAP (`swdra`); spływ sprzężony z `parcel_terrain`; scenariusze materii organicznej; uprawy inne niż pszenica w SWAP; walidacja samej wilgotności (ISMN, Copernicus SWI) i test NDVI; ważone udziały kompleksów glebowych zamiast większości z 3 punktów.
