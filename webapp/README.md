# Aplikacja webowa KOWR

Jeżeli zespół udostępnia przygotowane dane, przed uruchomieniem ustaw `PARCELS_STATIC_DATA_URL` na adres wersji plików. Frontend i backend pracują na Twoim komputerze. Pierwsze uruchomienie pobiera mały pakiet stacji IMGW, a raport korzysta ze wspólnych danych tylko dla wybranej okolicy. [Konfiguracja źródeł](../docs/national-report-data.md#katalog-wielu-regionów)

Punktem startowym aplikacji jest katalog `webapp/` w repozytorium Parcels. Zakres zadania i kryteria oceny opisuje [notatka o zadaniu KOWR](../docs/kowr-task.md). Strona pozwala wybrać działkę na mapie lub wyszukać ją po identyfikatorze. Dokumentacja interaktywna FastAPI jest dostępna pod `http://127.0.0.1:8000/docs` po uruchomieniu backendu.

`GET /api/demo/report` udostępnia archiwalne wyniki modelowania terenu dla działki `260305_5.0022.271/2` w Zakrzowie, w gminie Skalbmierz. Przykład działa na danych zapisanych w repozytorium. Parametr `parcel_id` jest opcjonalny. API zwraca `404` dla pozostałych działek.

### Raport częściowy

`GET /api/demo/partial-report` zwraca ten sam archiwalny raport z dodatkowym obiektem `evidence`. Parametry i odpowiedź `404` są takie same jak w `GET /api/demo/report`. Wcześniejsza trasa zachowuje swój format.

- `evidence.terrain` ma status `available` i typ `modeled`. Dane są w `terrain`, a źródło, data i rozdzielczość w `terrain.source`. Odpływ dla działki podajemy w milimetrach, a odpływ dla punktów w metrach sześciennych. Obie wartości dotyczą scenariuszy modelu.
- `evidence.water_deficit` ma status `unavailable`. Brakuje danych o uprawie oraz danych do oceny bieżącej i wieloletniej.
- `evidence.recommendations` ma status `not_generated` z powodu braku oceny. Punkty modelu w `terrain.candidates` są miejscami do sprawdzenia w terenie.

Przy dwóch ostatnich stanach interfejs może pokazać polskie pole `reason`. Odpowiedź `200` oznacza, że przykład jest dostępny. Każde pole `status` opisuje dostępność wyniku danej sekcji.

## Raport działki na żywo

Aplikacja udostępnia następujące trasy. Wynik analizy zależy od dostępności źródeł dla działki.

- `GET /api/crops` – lista upraw z polskimi nazwami.
- `GET /api/parcels/at?lon=…&lat=…` – działka w punkcie (WGS84) z ULDK.
- `GET /api/parcels/search?q=…` – pełny identyfikator TERYT (np. `260305_5.0022.271/2`) albo nazwa obrębu i numer (np. `Zakrzów Skalbmierz 271/2`; gmina może stać przed albo po obrębie). Gdy sama nazwa obrębu i numer pasują do działek w kilku gminach (np. `Zakrzów 271/2`), API zwraca `404` z listą gmin do wyboru.
- `GET /api/report?parcel_id=…&crop=…&date=RRRR-MM-DD` – raport `ParcelReport`. Data jest opcjonalna, domyślnie dzisiejsza. Daty z przyszłości i starsze niż 10 lat dają `422`. Nieznana działka daje `404`. Po 30 s API zwraca `202` ze stanem przetwarzania i czasem do ponowienia. Ponowienie z tą samą działką, datą i uprawą kontynuuje odczyt tego samego zadania.
- `GET /api/funding/local?parcel_id=…&date=RRRR-MM-DD` – „Nabory w twojej okolicy”: ogłoszone, zapowiedziane i niedawno zakończone nabory dotacji gminy, powiatu, województwa (WFOŚiGW, wojewoda) i ARiMR na studnie, retencję, deszczówkę, spółki wodne, melioracje i zadrzewienia (`LocalFunding`). Wyszukiwanie korzysta z Exa i wymaga klucza w zmiennej `EXA_API_KEY` (lub `EXA_KEY`); bez klucza odpowiedź ma status `disabled`, a przy błędzie wyszukiwarki status `error`. Nieznana działka daje `404`, data z przyszłości `422`. Status naboru liczymy z dat podanych na stronie na dzień analizy. Daty, stawkę i limit pokazujemy tylko wtedy, gdy kod znajdzie je w tekście strony; pole `evidence` zawiera sprawdzony dosłowny fragment strony, a `verified` mówi, że pokazane daty są na stronie. Dla daty analizy z przeszłości szukamy tylko stron opublikowanych do tego dnia i pomijamy strony bez daty, żeby raport nie korzystał z danych „z przyszłości”. Wynik dla gminy trafia na 7 dni do pamięci podręcznej (`data/cache/funding-search` albo katalog ze zmiennej `KOWR_FUNDING_CACHE`). Wynik błędny lub niepełny jest pamiętany 20 minut, żeby awaria wyszukiwarki nie uruchamiała płatnych zapytań przy każdym wczytaniu raportu. Zmienna `KOWR_FUNDING_DAILY_PLANS` (domyślnie 220) ogranicza liczbę nowych wyszukiwań gmin na dobę. Trasa nie spowalnia raportu, bo interfejs wywołuje ją osobno. Ręczne sprawdzenie gminy: `uv run --locked python -m kowr_api.funding_search --commune Żnin --county żniński --voivodeship kujawsko-pomorskie`.
- `POST /api/funding/eligibility` i `GET /api/funding/eligibility/{run_id}` – „Czy się kwalifikuję?”: sprawdzenie jednego naboru z „Nabory w twojej okolicy” albo programu ze stałego katalogu dla wybranej działki. Treść żądania: `{"parcel_id", "date"?, "target": {"kind": "local_call" | "catalogue", "title", "url", "institution"?, "program"?, "topic"?}, "facts"?: {"area_ha", "crop", "natura2000", "pond_area_m2", "windbreak_length_m", "action_kind"}}`. Odpowiedź startu: `{"run_id", "status", "criteria_preview", "note"}`. Interfejs pyta co ok. 3 s o `GET …/{run_id}` (`EligibilityCheck`), dopóki `status` to `running`; potem jest `completed`, `failed` albo `disabled`. Każdy warunek ma `status` (`met`, `not_met`, `unknown`, `needs_farmer`), dosłowny cytat `evidence`, `source_url`, `verified` i ewentualne `farmer_question`. Szczegóły w sekcji poniżej. Nieznany `run_id` daje `404`.

- Aby przeanalizować kilka działek jako jeden obszar, podaj `parcel_id=combined` oraz powtarzany parametr `parcel_ids` z pełnymi identyfikatorami wszystkich wybranych działek. Przykład: `?parcel_id=combined&parcel_ids=ID1&parcel_ids=ID2&crop=maize`. Kolejność identyfikatorów nie zmienia zadania ani klucza pamięci podręcznej. Dla pojedynczej działki dotychczasowy kontrakt pozostaje bez zmian. Osobna wartość `combined` sprawia, że starszy serwer odrzuci takie żądanie zamiast niepostrzeżenie przeanalizować jedną działkę.

W interfejsie po wybraniu pierwszej działki użyj przycisku **Dodaj kolejną działkę**, a następnie wskaż ją na mapie lub wyszukaj po identyfikatorze. Można usunąć działkę z listy i wybrać maksymalnie 10 różnych działek. Granice są łączone geometrycznie przed uruchomieniem jednego modelu; wspólne fragmenty nie powiększają powierzchni dwukrotnie. Jedna wybrana uprawa dotyczy całego obszaru. Dane pogodowe i glebowe są w tej analizie wspólne, dlatego mogą nie oddawać różnic między działkami; raport podaje to ograniczenie.

Ze względu na rozmiar siatki terenu wspólne okno analizy (prostokąt otaczający granice wraz z 300 m buforu z każdej strony) może zajmować maksymalnie 4 km². Przy bardziej oddalonych lub bardzo dużych działkach API zwraca `422` z prośbą o wybranie mniejszego obszaru. Oddzielone działki mogą tworzyć geometrię wieloczęściową; dla niej nie jest wyznaczany jeden wspólny pas zadrzewień.

Raport liczy moduł analityczny Parcels (`parcel_report.py` w katalogu głównym repozytorium). Backend uruchamia go jako osobny proces interpreterem ze zmiennej `PARCELS_PYTHON`. Domyślnie jest to `<repozytorium>/.venv/bin/python`, czyli środowisko z numpy, scipy, shapely, rasterio i pyproj. Wynik trafia do pamięci podręcznej według działki, daty i uprawy.

Pierwsza analiza może pobrać duże pliki NMT i BDOT10k. Czas odpowiedzi zależy od źródeł i stanu lokalnej pamięci podręcznej. Dane trafiają do `data/raw` i `data/cache`. Przygotowany SWI może uzupełnić raport o regionalną obserwację satelitarną z datą i jakością.

Przykładowa pełna odpowiedź dla działki w Zakrzowie: `backend/kowr_api/demo_data/report_example.json`.

## Uruchomienie lokalne

Wymagane są `uv`, Node.js 24 i pnpm w wersji zapisanej w `frontend/package.json`. Z katalogu głównego repozytorium uruchom:

```sh
uv run --no-project --python 3.12 python webapp/dev.py
```

Polecenie przygotowuje osobne środowiska analizy i backendu oraz instaluje frontend z lockfile. Przed otwarciem portów ładuje biblioteki modelu. Czas pierwszego uruchomienia obejmuje instalację i importy. Raport jest obliczany dopiero po wybraniu działki, uprawy i daty. Po sprawdzeniu połączenia przez Vite pokaże adres `http://127.0.0.1:5173/`. Backend działa domyślnie na porcie 8000. Jeśli te porty są zajęte, podaj np. `--api-port 8010 --web-port 5180`. Zatrzymasz oba procesy przez Ctrl+C.

Na świeżej kopii wyszukiwarka i wybór z mapy korzystają z ULDK. Pierwszy pełny raport pobiera niezbędne dane analityczne do `data/raw` i `data/cache`; czas zależy od usług publicznych. Podczas pobierania aplikacja pokazuje czas oczekiwania i pozwala wrócić do działki. Gotowe dane regionalne są opcjonalne. Podgląd przykładu działa pod `http://127.0.0.1:5173/?mock=1&delay=0`.

Opcjonalne dane regionalne przygotuj według [instrukcji NMT, BDOT10k i IMGW](../notes/report-regional-performance.md), [instrukcji SWI](../docs/swi-regional-cache.md) oraz [instrukcji przygotowania indeksu działek](../docs/parcel-index.md).

Wspólny, opcjonalny katalog danych można wskazać przez `--data-root /srv/parcels`. Launcher rozpoznaje `egib.sqlite3`, `bdot.sqlite3`, `imgw/`, `swi.sqlite3` i `nmt/`. Zmienne środowiskowe mają pierwszeństwo. Bazy i partycje służą jako dane wejściowe. Raport powstaje na żądanie dla działki, daty i uprawy.

Interfejs i domyślne wywołanie API korzystają z dokładnego NMT w siatce 1 m, także przy analizie lokalizacji zbiorników. Klienci API mogą jawnie zamówić podgląd 5 m przez `terrain_mode=overview`. Obraz Docker zawiera skompilowane obliczenia przepływu. Lokalnie można je zbudować z katalogu głównego poleceniem `c++ -std=c++17 -O3 -fPIC -shared dzialki/terrain_flow.cpp -o dzialki/_terrain_flow.so`. Przy braku biblioteki działa implementacja Python.

## Pulpit rolnika, działania i wnioski, „Moje pola”

Gotowy raport otwiera się w układzie Kropla z trzema widokami:

- **Pulpit:** mapa działki w karcie z przełącznikami warstw, a obok krótkie podsumowanie:
  - karta Poli z etapem planu (Analiza → Wybór działań → Formalności → Wykonanie) i następnym krokiem;
  - woda w glebie i najlepszy krok w złotówkach;
  - przyczyny niedoboru w mm i dochód z hektara w kolejnych sezonach;
  - trzy pierwsze działania.
- **Działania i wnioski:**
  - plan z listą kroków, zapisywany w przeglądarce dla każdej działki;
  - opłacalność działań i porównanie upraw (**Przelicz** uruchamia raport dla innej uprawy);
  - zastawki na rowach: dokąd sięga spiętrzona woda i czyje działki obejmuje, procedura z Prawa wodnego (art. 395 pkt 11 i 15, art. 395a), gotowe powiadomienie do Wód Polskich i wzory zgód sąsiadów do pobrania;
  - wszystkie działania z dofinansowaniem, nabory w okolicy i partnerzy.
- **Mapa i raport:** dotychczasowy pełny raport z legendą, źródłami i wydrukiem.

Asystentka **Pola** jest panelem dokowanym z prawej strony na każdym widoku. Otwiera ją przycisk w nagłówku. Na pulpicie widać jej ostatnią odpowiedź i etap planu. Na telefonie widoki są pod dolnym paskiem zakładek: **Pulpit**, **Mapa**, **Działania** i **Pola**.

**Wiele działek:** przycisk **Dodaj działkę** w nagłówku raportu dokłada kolejną działkę do analizy, łącznie do 10. W **Moich polach** można zaznaczyć kilka zapisanych pól i wybrać **Przeanalizuj razem**. Takie działki liczymy jako jeden obszar z jedną uprawą.

Rolnik może zapisać działkę w **Moich polach** razem z nazwą i uprawą, która na niej rośnie. Lista jest pod ikoną liścia na pasku narzędzi i jest przechowywana tylko w przeglądarce (`localStorage`).

Liczby finansowe pochodzą z pola `economics` raportu (`dzialki/report_economics.py`, metoda w [docs/farm_economics.md](../docs/farm_economics.md#5-w-raporcie-webowym)).

Gdy dane pogodowe IMGW nie obejmują jeszcze wybranego dnia (publikowane są z opóźnieniem), raport opiera ocenę i zalecenia na 10 pełnych sezonach. Brakujący stan „na dziś” podaje w ograniczeniach.

Ceny skupu i typowe plony GUS są zamrożone w `data/economics/market.json` przez `prepare_market.py`. Skrypt domyślnie czyta tylko lokalną pamięć podręczną, bo API BDL blokuje zbyt częste zapytania.

## Wyszukiwanie naborów (Exa) – koszt, AI i alternatywa

Sekcja „Nabory w twojej okolicy” korzysta z płatnej usługi i jest opcjonalna, podobnie jak sprawdzenie „Czy się kwalifikuję?” (niżej) i asystentka Pola. Rolnik nic nie płaci i nie zakłada konta.

- **Co robi:** dla gminy działki wysyła do wyszukiwarki [Exa](https://exa.ai) do 6 zapytań (gmina: studnie i retencja, uchwały o dotacjach, spółki wodne; WFOŚiGW; wojewoda; ARiMR na gov.pl). Exa zwraca strony z ostatnich 18 miesięcy (ARiMR: 6 miesięcy).
- **Gdzie jest AI:** Exa streszcza każdą stronę modelem językowym do pól JSON (czy to nabór, instytucja, daty, stawka, limit, kto może składać wniosek, dosłowny cytat z terminem). Treść strony traktujemy jako dane. Model nie decyduje o tym, co pokazujemy: kod odrzuca inne gminy i województwa, programy dla domów, ogłoszenia bez związku z wodą i takie, o które rolnik nie może się ubiegać; status naboru liczy kod z dat. Każda pozycja ma link do źródła i dopisek, że to nie obietnica dotacji.
- **Sprawdzanie w kodzie:** razem ze streszczeniem Exa zwraca tekst strony (do 8000 znaków). Kod nie wierzy modelowi na słowo:
  - cytat musi występować w tekście strony dosłownie (bez względu na wielkość liter, polskie znaki, interpunkcję i odstępy; „…” oddziela fragmenty z różnych miejsc strony, a krótki fragment z liczbą, np. „… do 30.12”, odrzuca cały cytat);
  - każda data musi być w tekście w jakiejś postaci (`2026-04-15`, `15.04.2026`, `15 kwietnia 2026`, `od 1 do 15 kwietnia 2026`, `15 IV 2026`; zapis bez roku, np. „do 30 września”, liczy się, gdy najbliższy rok na stronie jest tym samym rokiem). Daty publikacji i zmiany strony („Data ogłoszenia: …”, „piątek, 6 lutego 2026”) oraz numery paragrafów („§ 1.3”, „pkt 3.4”) się nie liczą. Pierwszy dzień zakresu („od 1 do 15 kwietnia”) nie potwierdza daty końca;
  - każda liczba stawki i limitu musi być w tekście z tą samą jednostką („50%” wymaga „50 %” lub „50 procent”, a nie „50” z adresu; „7 000 zł”; „200 tys. euro” = „200 000 euro”).
  Niesprawdzona data jest usuwana, więc status spada do „nieznany”, a nie „otwarty” z błędnie odczytanego terminu. Niesprawdzona stawka lub limit też znika. Jako dowód pokazujemy sprawdzony cytat albo fragment tekstu strony wokół terminu.
- **Koszt (zmierzony 22.11.2026 na 30 zapytaniach):** 0,015 USD za zapytanie (wyszukiwanie 0,007 USD i streszczenia 8 stron 0,008 USD; tekst strony bez dopłaty), czyli ok. 0,09 USD za gminę bez wyniku w pamięci podręcznej. Wynik jest pamiętany 7 dni na gminę, a `KOWR_FUNDING_DAILY_PLANS` (domyślnie 220) ogranicza wydatek do ok. 20 USD na dobę. Licznik jest zapisywany w katalogu pamięci podręcznej, więc restart serwera go nie zeruje (kilka procesów dzieli go tylko przez ten plik).
- **Ograniczenia:** streszczenia różnią się między wywołaniami. Dzięki sprawdzaniu błędny termin nie trafia na zielony status, ale termin podany na stronie inaczej (np. „z końcem stycznia”) albo poza pierwszymi 8000 znakami tekstu zostaje pominięty. Dlatego pokazujemy źródło i datę sprawdzenia.
- **Alternatywa bez opłat:** bez klucza `EXA_API_KEY` sekcja znika, a zalecenia nadal mają stały katalog dofinansowania (`backend/kowr_api/funding.py`, źródła w `docs/knowledge-base/dotacje-woda.md` i oś czasu naborów w `docs/knowledge-base/nabory-dotacji.md`). Ten sam plan zapytań można wykonać ręcznie poleceniem z CLI (patrz wyżej) albo zastąpić przeszukiwaniem BIP gmin.

## Czy się kwalifikuję? (Exa Agent) – koszt, AI i alternatywa

Przycisk przy naborze lub programie dopłat uruchamia osobne sprawdzenie warunków dla działki. Raport na nie nie czeka.

- **Warunki ustala kod** z danych raportu: czy działka leży na terenie naboru (gmina, powiat, województwo; programy ze stałego katalogu są ogólnopolskie, więc ten warunek kod oznacza jako spełniony bez pytania agenta), czy rodzaj inwestycji pasuje, czy wielkość mieści się w limitach (powierzchnia działki, zbiornika, długość pasa zadrzewień), czy termin obejmuje datę analizy, kto może złożyć wniosek, a dla działki w Natura 2000 także, czy nabór to dopuszcza.
- **Gdzie jest AI:** agent [Exa Agent API](https://exa.ai) (`effort: low`) czyta stronę naboru, dokumenty z niej podlinkowane i źródła urzędowe. Dla każdego warunku podaje odpowiedź, dosłowny cytat i adres strony. Może też dodać do 3 warunków, które zna tylko rolnik (np. pozwolenie wodnoprawne). Treść stron traktujemy jako dane.
- **Co sprawdza kod:** każdy cytat porównujemy słowo w słowo z tekstem strony pobranym osobno przez Exa `/contents`, z pominięciem wielkości liter, rodzaju cudzysłowów, myślników i odstępów. Odpowiedź bez potwierdzonego cytatu zmienia się w „brak potwierdzenia w źródle” i jest liczona w `dropped`. Link musi prowadzić do strony naboru albo do strony, którą agent faktycznie zacytował; inne linki usuwamy. Termin naboru liczy kod z dat w potwierdzonym cytacie i z daty analizy. Datę bierzemy tylko wtedy, gdy ten sam dzień, miesiąc i rok są zapisane w cytacie (te same reguły co w „Naborach w twojej okolicy”); inaczej data jest odrzucana i liczona w `dropped`. Odpowiedź „nabór obejmuje twój teren” musi mieć cytat z nazwą gminy, powiatu, województwa albo „cały kraj”. Błędna odpowiedź agenta kończy sprawdzenie statusem `failed` i nie powtarza płatnych zapytań. Warunek „kto może złożyć wniosek” kończy się pytaniem do rolnika, np. czy jest właścicielem działki, bo tego nie widać w danych.
- **Data analizy:** dla daty z przeszłości agent ocenia przepisy z tego dnia i pomija późniejsze dokumenty, a termin liczymy na ten dzień. Tekst do weryfikacji cytatów pochodzi z bieżącej wersji strony, więc nie wykryjemy, że strona zmieniła się po dniu analizy.
- **Koszt i czas:** pomiar 22.11.2026: 0,025 USD za przebieg agenta (0,010 USD obliczenia i 0,015 USD wyszukiwanie) oraz ok. 0,002 USD za pobranie tekstu stron. Łącznie ok. 0,03 USD za sprawdzenie, które trwało 19–30 s. Wynik jest pamiętany 7 dni dla tej samej strony, danych działki i daty analizy (`data/cache/funding-search/eligibility` albo katalog ze zmiennej `KOWR_FUNDING_CACHE`). Dla bieżącej daty termin przeliczamy przy każdym odczycie. `KOWR_ELIGIBILITY_DAILY_RUNS` (domyślnie 100) ogranicza liczbę nowych przebiegów na dobę, czyli wydatek do ok. 3 USD; licznik przetrwa restart, tak jak w wyszukiwaniu naborów. Przebieg dłuższy niż 3 minuty kończy się komunikatem o błędzie. Po błędzie można spróbować ponownie po ok. 30 s; wyczerpany limit dzienny jest pamiętany 10 minut.
- **Ograniczenia:** agent nie zawsze znajduje wszystkie warunki, a kolejne przebiegi mogą się różnić. Dlatego każdy warunek ma cytat i link, a wynik to nie decyzja o dotacji.
- **Alternatywa bez opłat:** bez klucza `EXA_API_KEY` (lub `EXA_KEY`) sprawdzenie ma status `disabled` i nie wysyła żadnych zapytań. Stały katalog dopłat (`backend/kowr_api/funding.py`) nadal wymienia warunki programów, a rolnik może je sprawdzić w podlinkowanym źródle.

## Kto to zrobi w okolicy? (Exa) – koszt, AI, prywatność i neutralność

W rozwiniętej karcie działania (staw, zastawka, rów, pas zadrzewień) przycisk **Kto to zrobi w okolicy?** pokazuje najpierw bezpłatną pomoc publiczną, a potem do 4 firm z okolicy. `GET /api/contractors?parcel_id=…&kind=pond|weir|drainage|windbreak` jest osobnym zapytaniem, wysyłanym dopiero po otwarciu bloku; raport na nie nie czeka. Uprawa gleby i zagłębienia nie mają tego bloku.

- **Usługi:** staw – kopanie stawów, roboty ziemne, budowa zbiorników wodnych; zastawka i rów – melioracje, budowa zastawek, konserwacja rowów; pas zadrzewień – szkółka drzew i krzewów, nasadzenia, żywopłoty.
- **Bezpłatna pomoc (zawsze pierwsza):** powiatowy zespół doradczy wojewódzkiego ODR, nadzór wodny Wód Polskich i, dla rowów i zastawek, spółka wodna gminy (albo urząd gminy). Szukamy ich tylko w domenie ODR danego województwa, na `gov.pl` (Wody Polskie) i na stronach urzędowych (gmina, powiat, BIP). Adres, telefon i e-mail odczytuje kod z tekstu strony, nie model. Miejscowość biura geokodujemy usługą GUGiK UUG: wybieramy zespół z powiatu działki albo najbliższą jednostkę do 40 km (wtedy z dopiskiem, że to najbliższa jednostka). Wynik jest pamiętany 30 dni na powiat.
- **Firmy:** dwa zapytania Exa nastawione na strony firm (powiat i gmina z siedzibą powiatu), `userLocation: PL`, z wykluczeniem katalogów, portali ogłoszeniowych i serwisów pośredniczących (panoramafirm, pkt.pl, oferteo, fixly, olx, allegro, aleo, owg, zumi, cylex, gowork, Facebook i inne, lista `NOT_A_CONTRACTOR` w `backend/kowr_api/contractors.py`). Kod odrzuca też strony SEO robione pod każdą miejscowość (np. `/uslugi-koparka/kazimierza-wielka`). Firma zostaje tylko wtedy, gdy na jej własnej stronie jest dosłowny cytat z nazwą usługi (sprawdzany jak w „Naborach”) i gdy jest lokalna: siedziba do 40 km od działki (melioracje 60 km, szkółki 70 km, bo dowożą sadzonki) albo deklarowany obszar działania obejmuje powiat lub gminę działki. Wynik jest pamiętany 14 dni na powiat i usługę.
- **Gdzie jest AI:** Exa streszcza stronę firmy modelem językowym do pól JSON (czy to firma, czy oferuje usługę, nazwa, usługi, obszar, miejscowość, telefon, e-mail, NIP, cytat). Kod nie wierzy modelowi: cytat, telefon, e-mail i NIP (z sumą kontrolną) muszą być na stronie, a gdy cytat się nie zgadza, pokazujemy zdanie ze strony z nazwą usługi. Strony urzędów czyta tylko kod.
- **Prywatność:** nie pokazujemy imion i nazwisk. Kod usuwa je z nazw firm (jednoosobowe działalności często noszą nazwisko właściciela) i z cytatów; adresy e-mail osób (np. `jan.nowak@…`) pomijamy. Telefon i e-mail firmy pokazujemy tylko wtedy, gdy są na jej własnej stronie. Do Exa i GUGiK trafiają tylko nazwy gminy, powiatu, województwa i usługi, nigdy dane rolnika ani numer działki.
- **Neutralność:** kolejność wynika tylko z odległości. Nikt nie płaci za miejsce na liście. Interfejs pokazuje: „Lista do porównania, nie rekomendacja. Poproś 2–3 firmy o wycenę.”
- **Koszt (pomiar 22.11.2026):** wyszukiwanie urzędów to 2–3 zapytania bez streszczeń (ok. 0,007 USD każde), firmy to 2 zapytania po 10 stron ze streszczeniem (ok. 0,017 USD każde). Pierwsze otwarcie dla nowego powiatu kosztuje ok. 0,05 USD, kolejna usługa w tym powiecie ok. 0,035 USD, a odczyt z pamięci podręcznej nic. `KOWR_CONTRACTORS_DAILY` (domyślnie 150) ogranicza liczbę nowych wyszukiwań (urzędy albo firmy) na dobę, czyli wydatek do ok. 3–5 USD; licznik przetrwa restart. Czas: 4–11 s dla zimnego powiatu, budżet ok. 20 s.
- **Strojenie na żywo (22.11.2026, 4 obszary/usługi, 20 wyników firmowych każdy):** Skalbmierz (pow. kazimierski) – staw: PZD ODR w Kazimierzy Wielkiej i nadzór wodny w Kazimierzy Wielkiej, 2 firmy (18 i 29 km); pas zadrzewień: 1 szkółka (46 km). Żnin (pow. żniński) – staw: PZD ODR i nadzór wodny w Żninie, 1 firma (36 km); rów: także Gminna Spółka Wodna w Żninie, 0 firm (najbliższe z melioracjami ponad 60 km). Na terenach wiejskich firm z własną stroną w promieniu 40 km jest niewiele, dlatego lista może być krótka albo pusta – wtedy kierujemy do doradcy ODR.
- **CLI:** `uv run --locked python -m kowr_api.contractors --commune Skalbmierz --county kazimierski --voivodeship świętokrzyskie --kind pond --lon 20.40 --lat 50.32 --raw wyniki.json` pokazuje wynik i liczbę odrzuconych stron; `--replay wyniki.json` przelicza filtry bez płatnych zapytań.
- **Alternatywa bez opłat:** bez klucza `EXA_API_KEY` (lub `EXA_KEY`) trasa ma status `disabled`, nie wysyła zapytań i zwraca stałe linki: wojewódzki ODR (lista 16 ośrodków w kodzie) i Wody Polskie. Blok pokazuje wtedy tylko bezpłatną pomoc, bez firm.

## Asystentka Pola

Pola jest dostępna z przycisku w prawym dolnym rogu mapy; na telefonie rozmowa jest ekranem startowym, a przycisk **Mapa** otwiera mapę. Można rozmawiać bez gotowego raportu. Pola pyta o działkę: w rozmowie można podać pełny identyfikator albo nazwę obrębu i numer, ewentualnie wybrać działkę na mapie. Po wyborze uprawy przycisk **Przeanalizuj działkę** uruchamia raport i automatycznie czeka na wynik. Po analizie Pola uwzględnia go w dalszej rozmowie o wodzie i wsparciu.

Backend przekazuje do OpenAI wiadomości, numer i obręb wybranej działki, gminę, powierzchnię i uprawę oraz, gdy istnieje, wybrane podsumowanie raportu. Nie przesyła współrzędnych ani geometrii; tekst wiadomości może zawierać pełny identyfikator TERYT, jeżeli użytkownik go wpisał. Wyszukiwanie dofinansowań korzysta ze źródeł urzędowych, a cytowania są klikalne. Pola wskazuje brakujące informacje i nie rozstrzyga prawa do wsparcia.

Aby uruchomić czat, ustaw `OPENAI_API_KEY` w środowisku **przed** uruchomieniem `webapp/dev.py` lub w konfiguracji sekretów usługi. Nie dodawaj klucza do repozytorium ani kodu przeglądarki. Opcjonalny `OPENAI_MODEL` zmienia model (domyślnie `gpt-6.2-sol`; musi obsługiwać Responses API i `web_search`). Model i wyszukiwanie generują koszt OpenAI. Bez klucza pozostałe funkcje aplikacji działają, ale czat zwraca komunikat o niedostępności.

Endpoint `POST /api/pola/chat` ma ograniczenia długości rozmowy i podstawowy limit żądań w pamięci procesu. Wystawiając usługę publicznie, należy dodatkowo zapewnić uwierzytelnienie i odpowiednie limity kosztów. Tryb demonstracyjny również wymaga backendu i klucza, jeśli ma odpowiadać Pola.

## Interfejs

Aplikacja „Woda na działce” korzysta z mapy Leaflet z wyszukiwaniem działki i panelem raportu. Rolnik wskazuje działkę, wybiera uprawę i otrzymuje mapę, dostępne obserwacje oraz źródła. Jeżeli brakuje oceny wodnej, raport pokazuje powód i pozostawia zalecenia puste. Gdy analiza trwa ponad 30 s, interfejs automatycznie sprawdza jej postęp i pokazuje ukończony raport. Szczegóły liczbowe są pod „Skąd to wiemy?”. Przycisk „Drukuj / zapisz PDF” otwiera wydruk raportu.

Kod jest w `frontend/src/`: `api/` (typowany klient), `map/` (mapa i warstwy WMS), `report/` (sekcje raportu), `panel/` i `ui/` (karty, kontrolki). W trybie deweloperskim adres `http://127.0.0.1:5173/?mock=1` działa bez backendu na przykładowym raporcie dla Zakrzowa (`frontend/src/mocks/`); parametr `delay` ustawia czas symulowanej analizy w milisekundach.

## Kontrole

Z katalogu `webapp/backend/`:

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked pytest
```

Z katalogu `webapp/frontend/`:

```sh
pnpm lint
pnpm format:check
pnpm test
pnpm build
pnpm exec playwright install chromium
pnpm test:e2e
```

Playwright sam uruchamia frontend i backend, używając portów 4173 i 8001. Na Linuksie do instalacji zależności systemowych Chromium służy `pnpm exec playwright install --with-deps chromium`.

## Aktualizacja kontraktu API

Z katalogu repozytorium:

```sh
(cd webapp/backend && uv run --locked python -m kowr_api.export_openapi)
pnpm --dir webapp/frontend api:generate
```

Zapisz razem zmiany w modelach i trasach oraz wygenerowane `webapp/frontend/openapi.json` i `webapp/frontend/src/api/schema.d.ts`. CI sprawdza zgodność obu plików ze źródłem.

Układ katalogów i połączenie serwisów opisuje [architektura](docs/architecture.md). Punktem odniesienia dla interfejsu jest [wstępnie wybrany kierunek Atlas](docs/atlas-design.md).

### Wdrożenie na Render

W Render wybierz **New → Blueprint**, połącz repozytorium i wybierz gałąź z plikiem `render.yaml`. Przed zatwierdzeniem sprawdź koszt planu Standard i dysku 5 GB. Jedna usługa we Frankfurcie udostępnia frontend i API pod tym samym adresem. Render buduje obraz z obu lockfile’i Pythona i gotowymi plikami strony. Kolejne zmiany na wybranej gałęzi uruchamiają deploy. Adres `/api/health` sprawdza działanie API. Dysk przechowuje pobrane archiwa źródłowe. Przygotowane indeksy regionalne są opcjonalne i wymagają osobnego dostarczenia.

The optional `PARCELS_SOILGRIDS_RETENTION` path points to a local ISRIC SoilGrids
2.0 GeoTIFF. Run `python prepare_soilgrids.py /path/to/soilgrids-retention.tif`
with the model interpreter to create a Polish subset from the public 250 m mean
retention maps. Preparation uses only the needed windows and preserves the native
grid and original Int16 values. The report uses this regional estimate when the
agricultural soil map yields no modeled complex. Cells without retention values
fall back to the configured live sources. SoilGrids is licensed CC BY 4.0.
The provenance JSON includes source URLs and checksums for all ten input windows.
