# Research: przegląd raportów

Wszystkie raporty powstały 2026-11-21. Najpierw wnioski, potem link do pełnej treści.

## Gdzie rolnikowi brakuje narzędzia? (luki na rynku)
[`research/raport_luki_rolnicy.pdf`](research/raport_luki_rolnicy.pdf) (źródło LaTeX obok)

- Polskie narzędzia „suszowe” są **zbyt grube** (gmina, siatka 5–25 km: SMSR IUNG, Agrometeo IMGW), **administracyjne** (szacowanie strat po fakcie, aplikacja suszowa ze złą opinią rolników) albo **komercyjne i nastawione na nawożenie** dużych gospodarstw (SatAgro, OneSoil, xarvio). Doradztwo nawodnieniowe opiera się głównie na czujnikach (Aquastatus), a zadanie zabrania wymagania sprzętu.
- Nikt nie odpowiada małemu rolnikowi (średnio 11,75 ha) na trzy pytania o jego działkę: **czy moja ziemia jest strukturalnie sucha, gdzie mogę zatrzymać wodę, czy i ile mogę legalnie podlać**.
- KOWR z IUNG buduje **S2MUR** (satelitarny monitoring upraw, koniec 2026), więc mamy go uzupełniać, a nie kopiować.
- Najmocniejsze luki: **L3** mapa „gdzie zatrzymać wodę” z NMT; **L4** kalkulator nawadniania z limitem prawnym 5 m³/d; **L6** ranking upraw wg ryzyka niedoboru na działce; **L9** powiązanie rekomendacji z ekoschematami (pieniądze).
- **Po rozmowie z rolnikiem** środek ciężkości przesunął się z nawadniania na **retencję**: lokalizacja, pojemność i typ zbiornika, stare mapy (dawne stawy, torfowiska, starorzecza, dreny) i patrzenie **poza granicę działki** (zlewnia, sąsiedzi, grunty Skarbu Państwa: KOWR, Lasy Państwowe, Wody Polskie).

## Fizyczne modelowanie retencji (badania, narzędzia, plan)
[`water_retention_model_studies.md`](../../water_retention_model_studies.md)

- Najlepsze pojedyncze narzędzie to **SWAP** (pySWAP): gleba, woda gruntowa, dreny, zastawki i WOFOST w jednym (de Wit 2024: drenowanie kontrolowane z nawadnianiem podziemnym daje +38–206 mm ET w suchych latach).
- Wielkopolska, DRAINMOD: zamknięcie odpływów drenarskich 1–15 marca podnosi zwierciadło o 10–41 cm i zmniejsza odpływ o ~80%. Zastawki regulowane zwiększają wykorzystanie retencji rowów z 25% do 42–65% (Bajkowski 2024).
- **+1% materii organicznej ≈ +10 mm** wody w warstwie 0–30 cm (ITP-PIB 2022). Ok. 44% gruntów rolnych jest zdrenowanych.
- Na lessie Skalbmierza podsiąk jest pomijalny, a drenów mało: dźwignie to erozja i spływ, materia organiczna, stawy w dolinach.

## Niemieckie melioracje i źródła historyczne
[`german_melioration_report.md`](../../german_melioration_report.md), [`notes/melioration_sources.md`](../../notes/melioration_sources.md)

- Melioracje sprzed 1945 r. (Pomorze, Śląsk, Prusy Wschodnie, Lubuskie, Wielkopolska) budowano głównie w latach 1850–1918 i 1926–1930 (spółki *Wassergenossenschaften*). Plany są w Archiwach Państwowych, w Wodach Polskich (archiwa WZMiUW, wgląd bezpłatny, art. 196 Prawa wodnego) i w GStA PK Berlin.
- Stare mapy (Messtischblatt 1:25k, KDR, Urmesstischblatt) pokazują sieć wodną przed melioracją: mokradła, rowy, stawy młyńskie.
- Te systemy miały **szybko odprowadzać** wodę. Przywracanie retencji to dziś głównie **kontrola odpływu** (zastawki), ponowne nawodnienie torfowisk i zagłębień oraz materia organiczna, a nie odtwarzanie dawnego układu.

## Nawadnianie na sprzęcie rolnika
[`nawadnianie/README.md`](nawadnianie/README.md) + aneksy [A — sprzęt](nawadnianie/A-katalog-sprzetu.md), [B — harmonogram](nawadnianie/B-harmonogram.md), [C — rozmieszczenie](nawadnianie/C-rozmieszczenie.md)

- W Polsce nie ma narzędzia, które podaje **datę i dawkę dla działki i konkretnej maszyny**. IUNG i ITP kończą na wskaźnikach suszy. Nasz kubełek FAO-56 jest zgodny z polską praktyką „utrzymania wody łatwo dostępnej”.
- GUS 2023: 46,4 tys. gospodarstw nawadnia 108,5 tys. ha. Kroplowo 39,3 tys. ha, deszczowaniem 36,8 tys. ha (głównie deszczownie szpulowe), pivoty są rzadkie. Źródła wody: studnie 64%, wody powierzchniowe 20%.
- Prawo wodne: bez pozwolenia tylko do 5 m³/d średniorocznie (≈ 18 mm na 10 ha rocznie), więc narzędzie powinno liczyć roczną objętość i ostrzegać.
- Projekt modułu: harmonogram 7–10 dni (Open-Meteo, okno bez wiatru, limit infiltracji), rozkład pasów deszczowni na mapie (rozstaw 60–80% średnicy zależnie od wiatru, symulacja CU i strat poza działką), wydolność sprzętu i źródła wody, kolejność działek według Ky.

## Oceny i krytyka modelu
[`VALIDATION.md`](../../VALIDATION.md), [`docs/problems.md`](../problems.md), [`docs/problems_response.md`](../problems_response.md) — streszczenie w [Modele i walidacja](modele-i-walidacja.md).
