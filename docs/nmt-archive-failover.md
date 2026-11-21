# Zastępczy rocznik archiwalnego modelu terenu

Raport i przygotowanie regionu nadal wybierają preferowany oficjalny arkusz NMT. Po
wykryciu uszkodzenia struktury natywnego pliku ASCII próbują najwyżej dwóch
wcześniejszych roczników tego samego arkusza. Kandydat musi mieć identyczny zasięg
w skorowidzu, tę samą rozdzielczość, układ PL-1992, wysokości PL-EVRF2007-NH
i zgodne położenie siatki. Raport wymaga pokrycia całego okna obliczeń. Niedostępność
sieci lub odpowiedź HTML nie uruchamia tego trybu. Kod nie naprawia nagłówka przez
odcinanie wierszy ani przez dopisywanie brakujących wysokości.

Źródła raportu wskazują rzeczywiście użyty rocznik i adres pliku. Jeżeli starszy
arkusz pozyskano inną metodą, raport podaje metodę i deklarowany średni błąd
wysokości. W ograniczeniach podano też rok uszkodzonego pliku. Rejestr przygotowania
regionu zachowuje oba adresy i szczegółową przyczynę.

Zweryfikowany przypadek Tulc obejmuje arkusz N-33-131-C-c-2-3. Plik lidarowy
z 2024 r. deklaruje 2323 wiersze, a zawiera 2372. Zgodny przestrzennie plik z 2023 r.
pochodzi ze zdjęć lotniczych. Ma siatkę 1 m i deklarowany średni błąd wysokości
0,50 m, wobec 0,05 m podanego dla odrzuconego pliku z 2024 r. Dlatego wcześniejszy
arkusz daje podstawę do modelowanej oceny, ale wyniki mogą różnić się od przyszłej
analizy po naprawie nowszego pliku.

- [Odrzucony plik lidarowy z 2024 r.](https://opendata.geoportal.gov.pl/NumDaneWys/NMT/80272/80272_1539321_N-33-131-C-c-2-3.asc)
- [Użyty plik fotogrametryczny z 2023 r.](https://opendata.geoportal.gov.pl/NumDaneWys/NMT/78954/78954_1462732_N-33-131-C-c-2-3.asc)
