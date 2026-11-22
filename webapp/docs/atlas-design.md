# Atlas „Woda na polu” w palecie grafit

Wstępnie wybrany kierunek interfejsu to **Atlas**, wariant `mapa-portal.html?paleta=grafit` z prototypu Claude. Poniższe zrzuty pokazują działający prototyp odniesienia z danymi działki 271/2 w Zakrzowie. Aplikacja React wykorzystuje ten układ i wspólne tokeny na pełnoekranowej mapie Leaflet oraz w panelach działki i raportu. [Zgłoszenie #5](https://github.com/NeonFeline/Parcels/issues/5) opisuje zakres mapy.

## Komputer i telefon

[Komputer, 1440 × 900](images/atlas-grafit-desktop.jpg)

![Atlas na komputerze z trzema punktami, panelem narzędzi i mapą przeglądową](images/atlas-grafit-desktop.jpg)

[Telefon, 390 × 844](images/atlas-grafit-mobile.jpg)

![Atlas na telefonie z wyszukiwarką i scenariuszem opadu nad kadrem działki](images/atlas-grafit-mobile.jpg)

- **Komputer.** Pełnoekranowa mapa `100dvh`. Wyszukiwarka, podkład i scenariusz opadu są u góry. Po lewej mieszczą się narzędzia i mapa przeglądowa, po prawej zmiana skali i powrót do działki. Dolny pasek pokazuje skalę, układ EPSG:2180, współrzędne pod kursorem, wysokość i źródła.
- **Telefon.** Mapa nadal zajmuje ekran. Wyszukiwarka i opad zajmują dwa rzędy u góry, podkład i skala są przy dolnych krawędziach. Lista punktów, źródła, warstwy i dymek identyfikacji dokują na dole z przewijaniem treści. Szare tło i przerywana granica pokazują obszar poza zasięgiem obrazu. Wdrożenie ma uwzględniać bezpieczne obszary ekranu oraz pola dotyku co najmniej 44 × 44 px. W referencji przycisk szukania i wybór opadu mają mniejszą wysokość. Przy 320 px część z nich jest też węższa.
- **Obsługa.** Wyszukiwarka znajduje działkę po krótkim lub pełnym identyfikatorze oraz punkty P1–P3. Przełącznik podkładu wybiera ortofotomapę lub cieniowanie NMT. Granicę, punkty, spływ i zagłębienia można pokazać lub ukryć osobno. Kliknięcie lub Enter w trybie identyfikacji pokazuje współrzędne, odczyt wysokości i przynależność do warstw. Lista punktów pozwala skorzystać z tych samych danych bez wybierania znacznika na mapie. Przewiduj obsługę klawiaturą i widoczny fokus. Esc zamyka szczegóły i przywraca dostęp do mapy.

## Znaczenie warstw i wyników

- Granica działki ma czerwony obrys z jasnym halo. Turkus oznacza komórki spływu modelu D8 o obszarze dopływu od 1000 m². Żółty wyróżnia modelowane zagłębienia głębsze niż 0,10 m. Używaj także opisów i różnych znaków w legendzie. Maska spływu wskazuje położenie komórek. Kierunek przepływu wymaga osobnych danych.
- Pasek statusu i narzędzie identyfikacji pokazują wysokość `H` odczytaną z rastra. Współrzędna `X` oznacza północ, a `Y` wschód. Dla tego przykładu źródłem wysokości jest NMT GUGiK z 9 maja 2023 r., 1 m. Data wykonania zdjęcia na ortofotomapie GUGiK jest nieustalona.
- P1–P3 to modelowane miejsca do sprawdzenia w terenie, wszystkie poza działką. Opady 20, 35 i 50 mm są scenariuszami SCS-CN przy CN 78. Odpływ w mm opisuje warstwę wody dla działki. Odpływ w m³ opisuje objętość dla obszaru zasilającego punkt. Pojemność ewentualnego zbiornika wymaga odrębnej oceny.
- Brak pomiarów do oceny bieżącego niedoboru, uprawy lub historii pokazuj jako „Brak danych”. Zachowaj polskie, proste opisy, atrybucję i adnotację „Prototyp konkursowy · HackNation 2026”. Używaj własnej identyfikacji.

## Paleta w aplikacji

[Tokeny kolorów](../frontend/src/palette.css) są wspólnym źródłem dla aplikacji. `grafit` jest domyślny. Jedno ustawienie `data-palette` na elemencie `html` zmienia paletę w całej aplikacji. W aplikacji można porównać `/?paleta=grafit` z `/?paleta=jasna`. Używaj tokenów według ich roli, także dla stanów fokusu, zaznaczenia oraz poszczególnych warstw.


## Mapa z raportem na żywo

W aplikacji startujemy od widoku Polski. Po wyszukaniu lub kliknięciu działki otwiera się panel z uprawą i datą. Panel raportu można schować, zachowując działkę i warstwy na mapie. Nagłówek, narzędzia, legenda, warstwy, raport i szkic w wydruku korzystają z tych samych ról kolorów.

Pasek mapy pokazuje obliczoną skalę, współrzędne kursora w WGS84 oraz rzeczywiste źródło podkładu. Przykładowe odczyty wysokości i wybór trzech scenariuszy w prototypie zależą od jego rastrów. Aplikacja pokazuje wartości scenariuszy i modelowane obserwacje tylko wtedy, gdy zwraca je raport dla wybranej działki.

Po 30 sekundach serwer może zwrócić status przetwarzania. Widoczna pozostaje granica działki i czas oczekiwania. Interfejs automatycznie pobiera ukończony raport. Rolnik może przerwać oczekiwanie i wrócić do działki. Gdy brakuje oceny wody, widoczne są przyczyna i obserwacje do sprawdzenia w terenie. Zalecenia wymagają wystarczającej oceny.
