# Farm economics: earnings and the money value of water measures

`farm_economics.py` and `dzialki/economics.py` turn the season water deficit of the calibrated drought model into yield, revenue and gross margin per hectare. They then value each option on the KOWR list (retention, agrotechnics, irrigation) as the money it gains or loses in each of the 21 seasons 2005–2025. All prices and costs are at today's levels.

```
uv run --no-sync python farm_economics.py fit                          # ~6 min, needs data/crop_calibration/inputs.pkl
uv run --no-sync python farm_economics.py parcels --gmina Skalbmierz   # ~5 min, parcels of drought_causes.py
```

## 1. Yield response fitted on GUS yields

The data are GUS voivodeship yields 2005–2025 for 9 crops, in 7 voivodeships (147 region-years per crop). The deficit x = 1 − ETa/ETc comes from the calibrated drought model, averaged over 30 arable soil-map profiles per region (`crop_yield_calibration.py`). The model is pooled, with one parameter per crop:

relative yield anomaly vs the quadratic regional trend = −Ky_emp · (x − regional mean x).

The confidence range is a block bootstrap over years. The test is leave-one-year-out. Both the trend and Ky are refitted without the test year. Revenue = yield × that year's GUS regional purchase price.

| crop | Ky_emp (10–90 %) | FAO-33 Ky | r | revenue RMSE trend → model, zł/ha (skill %) | irrigation net mm, mean / 90 % | irrigation yield gain %, GUS fit / FAO-33 |
|---|---|---|---|---|---|---|
| wheat | 0.64 (0.42–0.85) | 1.05 | −0.52 | 330 → 319 (3.3) | 75 / 141 | 8.6 / 15.5 |
| rye | 0.70 (0.50–0.89) | 1.05 | −0.57 | 187 → 179 (4.5) | 75 / 141 | 9.5 / 15.5 |
| triticale | 0.68 (0.48–0.87) | 1.05 | −0.53 | 255 → 249 (2.1) | 75 / 141 | 9.2 / 15.5 |
| barley | 0.61 (0.45–0.80) | 1.0 | −0.57 | 289 → 280 (2.9) | 105 / 175 | 14.7 / 27.4 |
| oats | 0.74 (0.56–0.95) | 1.0 | −0.63 | 224 → 212 (5.0) | 105 / 175 | 18.7 / 27.4 |
| maize (grain) | 0.83 (0.57–1.09) | 1.25 | −0.66 | 608 → 568 (6.5) | 104 / 199 | 17.6 / 30.4 |
| potatoes | 0.52 (0.34–0.71) | 1.1 | −0.48 | 1895 → 1905 (−0.5) | 218 / 319 | 21.9 / 66.3 |
| sugar beet | 0.37 (0.24–0.54) | 1.1 | −0.27 | 1018 → 976 (4.1) | 122 / 234 | 6.3 / 22.3 |
| rapeseed | 0.57 (0.25–0.85) | 1.0 | −0.42 | 570 → 567 (0.5) | 94 / 177 | 9.4 / 18.5 |

What this means:

- **Water explains part of the year-to-year yield swing, not most of it.** In yield terms, the single pooled parameter cuts the leave-one-year-out error by 5–15 % (wheat 11.5 %, oats 15 %, maize 14.5 %). In revenue the gain is 0–6.5 %, because the price is the same in both predictions and high-price years like 2022 dominate the error. Frost, disease, harvest rain and management drive the rest. The earlier per-region regression (`crop_yield_calibration.py`, 16–25 %) has a free slope in every region. The pooled single number is the honest one for a parcel tool.
- **The GUS fit is biased low.** The station weather and the sampled soils stand in for the real fields, and that error flattens the slope (errors in variables). Polish irrigation trials sit near the FAO-33 end:

  | crop | trial | measured gain | model, GUS fit / FAO-33 |
  |---|---|---|---|
  | sugar beet | Bydgoszcz (UTP), light soil, sprinkler, 2005–2020: +18.1 t/ha | **+22.8 %** | +6.3 % / +22.3 % |
  | sugar beet | Bydgoszcz, very light soil, 1986–1990 | +76 % | – |
  | potatoes | Wielkopolska farm, interventional irrigation | +30 % | +21.9 % / +66.3 % (all soils) |
  | potatoes | central Poland, very light soil, drip, 2011–2013 | +55 % | – |

  So every result uses **low = GUS fit, central = mean of GUS fit and FAO-33, high = FAO-33** (`economics.ky_range`). The farmer sees the range, not one number.
- **Irrigation water need** comes from the bucket with an automatic rule: irrigate when the depletion passes RAW, at most 25 mm net per pass and once per 5 days, and stop 30 % of RAW below field capacity to leave room for rain. On average soils the need is 75 mm for winter cereals, about 105 mm for spring crops and maize, and 122 mm for sugar beet. This is inside the Polish ranges in `knowledge-base/nawadnianie/B-harmonogram.md`: normal year 0–50 / 30–60 / 60–100 / 80–120 mm, dry year up to 180 mm. Potatoes need 218 mm on the shallow 60 cm root zone, which is above the 60–100 mm (normal) / 120–180 mm (dry) range. Treat the potato water cost as an upper bound.

## 2. From yield to money

| item | value | source |
|---|---|---|
| price | median GUS purchase price 2023–2025 for the parcel's voivodeship; range = 10–90 % of 2015–2025 | GUS BDL P1458 (vars 4859–4868), maize P2967 var 284047 |
| typical yield | quadratic GUS trend of the voivodeship, 2025 | GUS BDL (vars 4332…47752) |
| potential yield Ym | typical / (1 − Ky · regional mean x); parcel yield = Ym (1 − Ky x_parcel), so dry soils yield less | this fit |
| direct costs | WODR Poznań 2025 budgets: wheat 4417, oats 3031, maize 7035 (incl. drying 25 zł/dt), potatoes 15391, sugar beet 8164, rapeseed 5967 zł/ha; rye, triticale and barley from PODR Lubań 2025 (intensive) plus WODR machinery | [WODR kalkulacje X 2025](https://www.wodr.poznan.pl/images/2025/doradztwo/ekonomika/pazdziernik/pszenica_ozima.pdf), [PODR 2025](https://podr.pl/wp-content/uploads/2025/06/Pszenzyto-ozime.pdf) |
| area payments | 665 zł/ha (JPO + redistributive, as in the WODR budgets); the same with and without every option | WODR 2025 |
| margin | yield × (price − per-dt costs) − direct costs + payments = *nadwyżka bezpośrednia z dopłatami* (before fixed costs, land and own labour) | ODR convention |

### Options and their costs

| option | water effect (drought model) | cost basis |
|---|---|---|
| hose-reel irrigation (new set) | the RAW rule above | reel 150 k zł (new 90–110 mm class 130–200 k zł gross, [agroline](https://agroline.pl)), pump 25 k zł [U], mains 10 k zł [U], 40 m well × 300 zł/m (100–400 zł/m, [kb.pl](https://kb.pl/aktualnosci/dom/koszt-i-metody-wiercenia-studni-_z/)), water permit 5 k zł (1.5–5 k zł, complex cases 10–20 k zł, [kb.pl](https://kb.pl/budownictwo/geodezja/cena-operatu-wodnoprawnego-sprawdz-aktualne-ceny-operatu/)); one machine keeps up with 12.4 ha (Q h Ea / 10 ETc, 40 m³/h, 20 h, 0.70, 4.5 mm/day), so capex ≈ 16.2 k zł/ha; reel life 15 years, well 30 years; maintenance 2 % per year; 6 % real discount rate |
| hose-reel irrigation (used reel) | same | reel 25 k zł (used 90/350 class 20–35 k zł), life 8 years, maintenance 4 %: capex ≈ 6.2 k zł/ha |
| running cost of irrigation | – | energy from pump physics: 90 m head / (367 × 0.55) = 0.45 kWh/m³ → tractor PTO diesel 0.25 l/kWh × 6.2 zł = 0.69 zł/m³ (electric 0.45 zł/m³); groundwater fee for irrigation 0.05 zł/m³ ([Dz.U. 2023 poz. 2471](https://eli.gov.pl/eli/DU/2023/2471/ogl/pol/pdf), [interpelacja](https://api.sejm.gov.pl/sejm/term10/interpellations/attachment/ATTDRKK7Z/i14782-o1.pdf)); 0.7 h/ha of labour per pass at 35 zł/h; gross water = net / 0.70 |
| catch crops / organic matter (+10 mm storage) | `taw_add_mm` | about 450 zł/ha per year, offset by the *międzyplony* eco-scheme (5 pts × ~92.8 zł ≈ 464 zł/ha, [MRiRW estimate](https://www.gov.pl/attachment/5b8e988c-33e8-4d41-bda7-82157d073500)); the effect builds over years |
| keeping runoff on the field | `no_runoff` | 100 zł/ha per year for contour tillage and grass strips [U] |
| ditch weir, +30 cm water table | `wtd_shift_m` (drained parcels only) | 23 000 zł per weir ([Dz.U. 2022 poz. 1316](https://eli.gov.pl/eli/DU/2022/1316/ogl/pol/pdf) unit cost) per ~20 ha, life 20 years |
| shelterbelt (−5 % ET0) | `et0_scale` | planting is covered by ARiMR *zadrzewienia* (10 892 zł/ha of belt plus a 2 494 zł/ha/yr care premium, [ARiMR 2025](https://www.gov.pl/web/arimr/wsparcie-na-zadrzewienie-kampania-2025-roku)); the cost is the lost margin of the land under the trees, ~1/15 of the sheltered field, plus 60 zł/ha |
| winter wheat instead of the crop | wheat calendar, price and costs | difference of the two margins |

Every number above is a field in `economics.Assumptions` and `farm_economics.MEASURE_COSTS`. A farmer's own yield, price or quote replaces the default.

**Outputs per option:** the mean yearly gain before capital; the net gain after maintenance and the capital annuity; in how many of the 21 seasons it pays; the worst and best season; NPV over 15 years with the 10 % and 90 % season; payback; the break-even crop price; and m³ of water per hectare.

## 3. Results on two gminas (12 driest parcels with a priced crop each)

**Pniewy (Wielkopolska, sands):**
- **Irrigation never pays.** On none of the 12 parcels does it pay in a single one of the 21 seasons. NPV is −15 to −30 k zł/ha with a new reel and −7 to −22 k zł/ha with a used one.
- Water and energy alone (2.4–3.1 thousand m³/ha a year at 0.74 zł/m³) cost more than the extra cereal, maize or beet is worth. Break-even prices are 1.5–3.5× today's (maize 154–180 zł/dt vs 72; rye 271–294 vs ~65).
- **The best step is changing the crop.** Grain maize on these sands loses about 3.5–3.9 k zł/ha a year even with payments. Winter wheat instead gains +3.8–4.0 k zł/ha a year. Part of this is an artefact: the maize budget assumes good soil, and farmers on sand spend less.
- Catch crops add +50–130 zł/ha a year at almost no cost. Keeping runoff on the field costs more than it saves on flat sand.

**Skalbmierz (Świętokrzyskie, loess, potatoes):**
- **Irrigating potatoes pays on 10 of the 12 parcels.** The central net gain is +1.1–2.6 k zł/ha a year, and it pays in 13–17 of the 21 seasons. NPV is +10.5 to +25 k zł/ha with a new reel and +19 to +33 k zł/ha with a used one.
- The range matters. With the low response it is about −7 k to −0.3 k zł/ha, and with the FAO-33 response +34 to +58 k zł/ha. The decision is robust only on the light-soil parcel (pgl), where even the low end breaks even.
- On the two deep loess parcels (płi, ~800 m³/ha a year), irrigation loses −1.6 k zł/ha a year. Potatoes → wheat would cost about 20 k zł/ha a year, so there the advice is to keep the crop and skip irrigation.

Figures: `data/economics/yield_response.png`, `parcels_Pniewy.png`, `parcels_Skalbmierz.png`.

## 4. Limits (report them with the numbers)

- **One response per crop for all of Poland.** Cultivar, sowing date, nitrogen and disease are not modelled. The yield range (low/central/high) is wider than the bootstrap error, on purpose.
- **Costs are from the Wielkopolska and Dolnośląskie ODR budgets for average-to-good soils.** On poor soils, real direct costs are lower and margins less negative.
- **Irrigation is idealised.** Water is assumed to be available whenever the RAW rule asks for it. The well's yield, the water-law permit (above 5 m³/day on average) and a machine shared between fields are checked separately in `irrigation_plan.py`. Grants (ARiMR, KPO) are 0 by default (`grant_share`).
- **Retention effects are screening scenarios from `drought_causes.py`**, not field-validated. Their costs carry [U] where no Polish source was found.
- **Prices are today's**, but the risk is not. The 2015–2025 price range is in `economics.price_now`. NPV uses one price for all years, so price swings show up only through the break-even price.

## 5. W raporcie webowym

`dzialki/report_economics.py` liczy to samo dla jednej działki w czasie raportu, bez połączeń sieciowych (ok. 3 ms):

- **Deficyt x w sezonie** pochodzi z bilansu `waterhistory.history` dla działki, czyli z 10 sezonów pogody IMGW i gleby działki. Ten sam bilans liczy też scenariusze:
  - pozostałe uprawy;
  - gleba wzorcowa (170 mm na 1 m);
  - +10 mm zapasu wody (międzyplon i obornik);
  - −5% ET0 (pas drzew);
  - reguła deszczowni RAW.
  Wszystko liczymy na tych samych pełnych sezonach wybranej uprawy.
- **Ceny i typowe plony** pochodzą z `data/economics/market.json` (`prepare_market.py`, dane GUS z województwa, w razie braku dane krajowe). Dla ziemniaków, buraków i rzepaku, których odpowiedzi BDL nie ma w pamięci podręcznej, użyto wartości z §3 (świętokrzyskie / wielkopolskie). Ich przedział cen ±20% jest oznaczony jako szacunek.
- **Deszczownia** jest liczona jako jedna maszyna na ok. 12 ha gospodarstwa, więc mała działka nie dźwiga całego zestawu.
- **Przyczyny** to podział Shapleya niedoboru w najsuchszej 1/3 sezonów względem gleby wzorcowej i pszenicy ozimej: pogoda + gleba + uprawa = niedobór.
- **Porównanie upraw** to różnica nadwyżek bezpośrednich. Nie uwzględnia sprzętu, przechowalni, rynku zbytu ani płodozmianu. Raport mówi o tym w „Skąd to wiemy?”.
- **Zastawek nie wyceniamy w raporcie.** Ich efekt zależy od poziomu wód gruntowych, którego bilans działki nie liczy.
