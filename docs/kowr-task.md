# Zadanie KOWR na HackNation 2026

Przed rozpoczęciem prac skorzystaj z trzech oficjalnych PDF-ów wskazanych w [AGENTS.md](../AGENTS.md). Ten skrót wskazuje miejsca do sprawdzenia w pełnej treści zadania i regulaminie.

## Wymagany przebieg

Sekcje 3.2–3.3 opisują prostą aplikację przeglądarkową dla rolnika. Użytkownik wskazuje działkę według identyfikatora lub na mapie i wybiera aktualną uprawę. Narzędzie oblicza ocenę sytuacji wodnej oraz historycznej podatności na niedobory z danych z ostatnich 10 lat. Łączy dane meteorologiczne, satelitarne, glebowe, hydrologiczne i przestrzenne. Raport podaje stan i jego przyczyny, oparte na danych zalecenia retencyjne i agrotechniczne, źródła, daty oraz ograniczenia. Zalecenia nawadniania są opcjonalne. Raport można zapisać lub wydrukować.

Sekcja 6 opisuje sprawdzanie działania dla dowolnych działek w Polsce oraz dat bieżących i historycznych w okresie ostatnich 10 lat. Organizator preferuje czas do 30 sekund na działkę (rozdział 7 pkt 5 pełnej treści zadania). Sekcje 4 i 5 ustalają wymagania zgłoszenia, dokumentacji, źródeł i licencji. Sekcja 5.2 wymienia przykładowych dostawców danych. Zespół sam pozyskuje dane. Wyniki i zalecenia mają wynikać z obliczeń aplikacji.

## Zgłoszenie

Według rozdziału 4 do zgłoszenia należą m.in. działający prototyp z linkiem lub instrukcją uruchomienia, raporty wygenerowane przez prototyp, dokumentacja, prezentacja PDF do 10 slajdów i film do 3 minut. Repozytorium ma pozostać prywatne co najmniej do końca wydarzenia. Dostęp jury określają instrukcje na platformie konkursowej.

## Kryteria oceny

Wagi według pełnej treści zadania, rozdział 7, oraz regulaminu, § 3 ust. 4:

- **25% – Wartość praktyczna dla użytkownika.** Konkretne decyzje możliwe do zastosowania w gospodarstwie.
- **25% – Wykorzystanie danych i wiarygodność rekomendacji.** Adekwatne źródła, poprawna metoda, uzasadnienie i jawne ograniczenia.
- **20% – Innowacyjność i potencjał rozwojowy.** Wartość dodana, możliwość dalszego wdrożenia, integracji i skalowania.
- **15% – Prostota obsługi.** Czytelność dla rolnika bez przygotowania technicznego.
- **15% – Działający prototyp i jakość techniczna.** Działanie dla podanej działki i daty, stabilność, architektura, czas odpowiedzi i dokumentacja.

## Zakres obecnego przykładu

[`webapp/`](../webapp/README.md) udostępnia archiwalny przykład modelowania terenu dla działki w Zakrzowie. Raport oznacza wyniki jako modelowane i wskazuje brak oceny niedoboru wody. Służy do weryfikacji ścieżki HTTP i kontraktu danych. Pełny przebieg analizy i [wstępnie wybrany interfejs Atlas](../webapp/docs/atlas-design.md) są do dalszego wdrożenia.
