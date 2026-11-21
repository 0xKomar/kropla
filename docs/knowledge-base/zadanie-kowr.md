# Zadanie KOWR „Zatrzymaj wodę, chroń plony”

*HackNation 2026, Bydgoszcz, 21–22 listopada 2026. Streszczenie pełnej treści zadania. W razie wątpliwości wiąże oryginalny PDF organizatora.*

## Wyzwanie

Połączyć ogólnodostępne dane przestrzenne, satelitarne, meteorologiczne, glebowe i hydrologiczne w proste narzędzie, które dla **wskazanej działki ewidencyjnej** da spersonalizowane rekomendacje: retencja wody, ryzyko suszy, optymalizacja nawadniania. Funkcje mają odwoływać się do aktualnej wiedzy naukowej (załącznik „Podstawy naukowe”).

Użytkownik: rolnik z jedną lub wieloma działkami, **bez wiedzy GIS, teledetekcji, hydrologii ani analizy danych**.

## Obowiązkowy przebieg prototypu (sekcja 3.3)

1. Rolnik uruchamia narzędzie w przeglądarce (Windows; Chrome, Firefox, Edge, Safari, Opera; bez instalacji; mobile to atut).
2. Wskazuje działkę: identyfikator lub punkt na mapie.
3. Wybiera aktualną uprawę.
4. Narzędzie **pobiera dane źródłowe** i liczy bieżącą sytuację wodną oraz historyczną podatność na niedobory z **ostatnich 10 lat**. Wyświetlanie wcześniej przygotowanych rekomendacji **nie spełnia wymagań**.
5. Raport: stan niedoboru i jego przyczyny, rekomendacje uzasadnione danymi (retencyjne, agrotechniczne, nawadniania — opcjonalnie), data i źródła danych, ograniczenia (aktualność, dokładność, niepewność, czynniki pominięte). Brak danych komunikowany wprost, bez pozornej precyzji.
6. Raport można zapisać (w systemie lub PDF) albo wydrukować.

Kolejność etapów ma znaczenie: **najpierw ocena wilgotności** (z uwzględnieniem uprawy w interpretacji danych satelitarnych), **potem rekomendacje** retencyjne i agrotechniczne (teren, cieki, zbiorniki, uprawa), **na końcu (opcjonalnie) nawadnianie** (zasadność, termin, zakres).

Wymagane kategorie danych: meteorologiczne, satelitarne, glebowe, hydrologiczne, przestrzenne (lokalizacja działek, użytkowanie i ukształtowanie terenu).

## Wymagania techniczne (sekcja 5)

- Dowolne technologie; AI dozwolone, ale trzeba opisać zakres i sposób użycia.
- Dane muszą być bezpłatne i legalne, z opisanym pochodzeniem i licencją. Przykładowe źródła: Copernicus / Earth Search (Sentinel-2), IMGW-PIB, Open-Meteo, IUNG (monitoring suszy, mapa podatności gleb), SoilGrids, Geoportal (NMT/NMPT WCS, ULDK, EGiB), PIG-PIB / Wody Polskie / ISOK Hydroportal, EDO (WMS).
- Rolnik nie może potrzebować płatnej licencji, specjalnego sprzętu, GIS, programowania ani instalacji. Płatne usługi trzeba wskazać z kosztami i alternatywami.
- **Działa dla dowolnej działki w Polsce.** README opisuje skalowanie: limity źródeł, cache, aktualizację danych, koszty infrastruktury.
- Podstawowe cyberbezpieczeństwo, bez zbędnych danych osobowych.

## Ocena (sekcja 6–7)

- **Etap 1:** jury uruchamia prototyp dla tych samych działek z całej Polski (numer działki + **data analizy: dziś albo dowolna data z ostatnich 10 lat**) i porównuje wynik z danymi referencyjnymi. Ważne: nie używać danych „z przyszłości” względem daty analizy.
- **Etap 2 (finał, 3–5 zespołów):** pitch i pokaz na żywo dla 1–3 działek wskazanych przez jury.

| kryterium | waga | o co chodzi |
|---|---|---|
| Wartość praktyczna | 25% | konkretne decyzje w gospodarstwie: retencja, racjonalne nawadnianie, ograniczanie strat wilgoci, specyfika lokalna |
| Dane i wiarygodność | 25% | jakość i łączenie źródeł, zgodność z nauką, dopasowanie do działki, uzasadnienie, jawna niepewność |
| Innowacyjność i potencjał | 20% | nowatorstwo, wartość dodana wobec istniejących rozwiązań, integracja, skalowanie |
| Prostota obsługi | 15% | zrozumiałość bez przygotowania technicznego |
| Prototyp i jakość techniczna | 15% | działa dla działki i daty, stabilność, architektura, kod, **≤ 30 s na działkę**, bezpieczeństwo, dokumentacja, licencje |

## Zgłoszenie (sekcja 4)

Nazwa zespołu i tytuł; zwięzły opis (problem, funkcje, dane, korzyści); link do **prywatnego** repo (prywatne co najmniej do końca wydarzenia, dostęp dla jury wg instrukcji na platformie); README; **prezentacja PDF do 10 slajdów**; działający prototyp (link lub instrukcja w README — obowiązkowe); **film do 3 minut**; wygenerowane raporty.

README musi mieć: uruchomienie, funkcje, architekturę, źródła i zakresy danych, **które dane są pobierane na żywo, a które wcześniej (z datami)**, biblioteki/modele/usługi/AI, licencje, znane ograniczenia, sposób weryfikacji wyników.

## Mentorzy

dr inż. Tymoteusz Bolewski (susza, bilans wodny, retencja), Borys Czerniejewski (analiza biznesowa, usługi cyfrowe), dr hab. Dariusz Gozdowski (agrotechnika, dane satelitarne), Tomasz Rychlicki (GIS, dane publiczne, API, mapy), mentorzy instytucjonalni: Katarzyna Capecka, Marcin Walczyk. Konsultacje ogłaszane na Discordzie.
