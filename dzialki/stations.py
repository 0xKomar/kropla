"""IMGW synoptic stations (lowland/upland; mountain summits excluded).

Coordinates are approximate (±0.03°), adequate for inverse-distance weighting.
"""
from __future__ import annotations

import math

STATIONS = {
    100: ("Kołobrzeg", 54.18, 15.58), 105: ("Koszalin", 54.20, 16.15), 115: ("Ustka", 54.59, 16.85),
    120: ("Łeba", 54.75, 17.53), 125: ("Lębork", 54.55, 17.75), 135: ("Hel", 54.60, 18.81),
    155: ("Gdańsk", 54.38, 18.47), 160: ("Elbląg", 54.22, 19.43), 185: ("Kętrzyn", 54.07, 21.37),
    195: ("Suwałki", 54.13, 22.95), 200: ("Świnoujście", 53.92, 14.24), 205: ("Szczecin", 53.40, 14.62),
    210: ("Resko", 53.77, 15.42), 215: ("Szczecinek", 53.72, 16.68), 230: ("Piła", 53.13, 16.75),
    235: ("Chojnice", 53.72, 17.55), 250: ("Toruń", 53.04, 18.60), 270: ("Mława", 53.10, 20.36),
    272: ("Olsztyn", 53.77, 20.42), 280: ("Mikołajki", 53.79, 21.58), 285: ("Ostrołęka", 53.09, 21.56),
    295: ("Białystok", 53.11, 23.16), 300: ("Gorzów", 52.74, 15.28), 310: ("Słubice", 52.35, 14.62),
    330: ("Poznań", 52.42, 16.83), 345: ("Koło", 52.20, 18.66), 360: ("Płock", 52.59, 19.73),
    375: ("Warszawa", 52.16, 20.96), 385: ("Siedlce", 52.18, 22.25), 399: ("Terespol", 52.07, 23.62),
    400: ("Zielona Góra", 51.93, 15.53), 415: ("Legnica", 51.19, 16.21), 418: ("Leszno", 51.84, 16.53),
    424: ("Wrocław", 51.10, 16.90), 435: ("Kalisz", 51.78, 18.08), 455: ("Wieluń", 51.21, 18.56),
    465: ("Łódź", 51.72, 19.40), 469: ("Sulejów", 51.35, 19.87), 488: ("Kozienice", 51.56, 21.55),
    495: ("Lublin", 51.22, 22.39), 497: ("Włodawa", 51.55, 23.53), 500: ("Jelenia Góra", 50.90, 15.79),
    520: ("Kłodzko", 50.44, 16.61), 530: ("Opole", 50.63, 17.97), 540: ("Racibórz", 50.06, 18.19),
    550: ("Częstochowa", 50.81, 19.09), 560: ("Katowice", 50.24, 19.03), 566: ("Kraków-Balice", 50.08, 19.80),
    570: ("Kielce-Suków", 50.81, 20.69), 575: ("Tarnów", 50.03, 20.98), 580: ("Rzeszów-Jasionka", 50.11, 22.04),
    585: ("Sandomierz", 50.70, 21.72), 595: ("Zamość", 50.70, 23.20), 600: ("Bielsko-Biała", 49.81, 19.00),
    660: ("Nowy Sącz", 49.63, 20.69), 670: ("Krosno", 49.71, 21.77), 690: ("Lesko", 49.47, 22.34),
    695: ("Przemyśl", 49.81, 22.77),
}


def km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def nearest(lat, lon, n=3):
    """[(code, idw_weight)] for the n nearest stations."""
    near = sorted(STATIONS.items(), key=lambda s: km(lat, lon, s[1][1], s[1][2]))[:n]
    return [(c, 1 / max(km(lat, lon, la, lo), 1) ** 2) for c, (_, la, lo) in near]
