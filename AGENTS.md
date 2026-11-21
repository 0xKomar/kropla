# Parcels

## Obowiązkowe źródła zadania KOWR

Przed rozpoczęciem każdego zadania dotyczącego rozwiązania KOWR przeczytaj aktualne materiały organizatora w tym folderze:

`/Users/ptq-22/Desktop/drive-download-20261121T100716Z-1-001/[Krajowy Ośrodek Wsparcia Rolnictwa] Zatrzymaj Wodę, Chroń Plony`

- **KOWR - Pełna treść zadania konkursowego.pdf** określa wymagania prototypu, zgłoszenia i sposób walidacji. Przeczytaj sekcje związane z wykonywaną zmianą.
- **KOWR - Regulamin zadania konkursowego.pdf** określa zasady udziału, zgłoszenia i oceny. Kryteria i wagi są w § 3 oraz w rozdziale 7 pełnej treści zadania.
- **KOWR - Podstawy naukowe.pdf** zawiera materiał pomocniczy do analizy i uzasadniania rekomendacji.

Na innym komputerze pobierz oficjalny pakiet z karty zadania KOWR na platformie HackNation i wskaż jego rozpakowany katalog przez zmienną `KOWR_TASK_DIR`. Gdy materiały są niedostępne, zgłoś brak przed podjęciem decyzji zależnych od specyfikacji. W [notatce o zadaniu](docs/kowr-task.md) są skrót kryteriów i odsyłacze do sekcji. Przykłady raportów, dostawców danych i makiet służą do porównań. Wiążące wymagania wynikają z dokumentów organizatora.

## Praca w repozytorium

- Kod modeli i narzędzia analityczne znajdują się w katalogu głównym oraz `dzialki/`. Ich uruchomienie opisuje [README](README.md).
- Aplikację webową KOWR rozwijaj w [`webapp/`](webapp/README.md). Jej backend ma osobny projekt uv i osobny lockfile.
- Nie umieszczaj w repozytorium kluczy ani lokalnych kopii pakietu konkursowego.

## Publikowanie zmian KOWR

Tytuły i opisy zgłoszeń i pull requestów na GitHubie pisz po angielsku. W rozmowie z użytkownikiem oraz w interfejsie dla rolnika używaj polskiego.

Po ukończeniu zadania, którego publikację użytkownik zatwierdził, uruchom adekwatne testy, wypchnij gałąź zadania do istniejącego `origin` i otwórz PR do `main`. W opisie PR podaj `Closes #<numer>` dla właściwego issue oraz wyniki testów i dowody działania. Scalanie PR należy do zespołu.
