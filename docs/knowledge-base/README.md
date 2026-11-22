# Baza wiedzy projektu Parcels (HackNation 2026, zadanie KOWR)

*Stan na 2026-11-21. Punkt startowy dla każdego w zespole (i dla agentów): co budujemy, z czego, jak to działa, co już wiemy i czego jeszcze nie.*

**Projekt w jednym akapicie.** Parcels liczy dla dowolnej działki ewidencyjnej w Polsce sytuację wodną z otwartych danych: geometria z ULDK, gleba z mapy glebowo-rolniczej i SoilGrids+Rosetta, uprawa z deklaracji ARiMR, pogoda z IMGW, teren z LiDAR NMT 1 m i obiekty z BDOT10k. Na tej podstawie wskazuje, gdzie i jak zatrzymać wodę i (opcjonalnie) jak nawadniać. Rozwiązanie zgłaszamy w zadaniu KOWR „Zatrzymaj wodę, chroń plony” jako aplikację webową dla rolnika. Obszar testowy to gmina **Skalbmierz** (świętokrzyskie, czarnoziemy na lessie), działka demo **260305_5.0022.271/2** w Zakrzowie.

## Strony

| strona | zawartość |
|---|---|
| [Zadanie KOWR](zadanie-kowr.md) | wymagania, obowiązkowy przebieg, kryteria i wagi, zgłoszenie, sposób oceny przez jury |
| [Architektura i kod](architektura.md) | repozytorium, gałęzie, moduły `dzialki/`, skrypty, aplikacja webowa, kontrakt raportu |
| [Dane](dane.md) | wszystkie źródła danych: API, zakres, licencja, cache, ograniczenia |
| [Modele i walidacja](modele-i-walidacja.md) | bilans FAO-56, SWAP+WOFOST, teren i strefy ryzyka; co działa, a co nie (uczciwie) |
| [Research](research.md) | przegląd wszystkich raportów badawczych z najważniejszymi wnioskami |
| [Nawadnianie na sprzęcie rolnika](nawadnianie/README.md) | projekt modułu: kiedy, ile i gdzie lać, katalog sprzętu w PL, wydolność, prawo wodne |
| [Dotacje i przepisy: woda, rowy, zadrzewienia](dotacje-woda.md) | I.10.4, I.10.16, zadrzewienia, spółki wodne, ekoschematy; kto utrzymuje rowy, progi zgłoszeń stawów i studni; skala (ilu rolników) |
| [Nabory dotacji: poprzednie i obecne](nabory-dotacji.md) | oś czasu naborów (I.10.4, zadrzewienia, I.10.16, spółki wodne, ekoschematy, PROW E, Moja Woda/Mikroretencja, urzędy marszałkowskie, gminy); co otwarte teraz; jak odświeżać przez Exa |
| [Skąd brać dane: woda, rowy, studnie, dotacje](zrodla-danych-woda.md) | endpointy WMS/WFS/API (GDOŚ, ISOK, PIG CBDH, GIOŚ, IUNG, Copernicus SWF), dane na wniosek, wykaz beneficjentów WPR, repozytoria GitHub |
| [Decyzje i otwarte sprawy](decyzje-i-otwarte-sprawy.md) | podjęte decyzje z uzasadnieniem, otwarte issues, ryzyka |
| [Słownik](slownik.md) | skróty i pojęcia: TAW, RAW, KBW, TWI, NMT, GSA, ULDK, PPW... |

## Od czego zacząć

1. Przeczytaj [Zadanie KOWR](zadanie-kowr.md). Oficjalne PDF-y organizatora (pełna treść, regulamin, podstawy naukowe) są wiążące; nie trzymamy ich w repo (patrz `AGENTS.md`).
2. Przeczytaj status modeli w [Modele i walidacja](modele-i-walidacja.md), zanim cokolwiek obiecasz jury.
3. Uruchomienie: [README w katalogu głównym](../../README.md) (modele) i `webapp/README.md` (aplikacja, PR #3).

## Zasady pracy (skrót)

- Rozmowa w zespole i interfejs dla rolnika po polsku; tytuły i opisy issues/PR na GitHubie po angielsku.
- Gałąź na zadanie → PR do `main` z `Closes #<nr>`, wynikami testów i dowodami działania. Scalanie robi zespół.
- Bez kluczy, lokalnych kopii pakietu konkursowego i dużych danych w repo.
- Każda liczba pokazywana rolnikowi ma źródło, datę i opis niepewności („brak danych komunikowany wprost”).

## Jak aktualizować bazę wiedzy

Jedna strona to jeden temat. Nowy raport badawczy dodaj do katalogu, który mu pasuje, i dopisz go do [Research](research.md) z 2–4 najważniejszymi wnioskami. Decyzję dopisz do [Decyzje i otwarte sprawy](decyzje-i-otwarte-sprawy.md) z datą i powodem. Liczby z internetu oznaczaj **[V]** (zweryfikowane w źródle) lub **[U]** (niezweryfikowane).
