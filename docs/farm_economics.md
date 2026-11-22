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
| wheat | 0.75 (0.51–0.97) | 1.05 | −0.54 | 332 → 321 (3.4) | 57 / 117 | 8.3 / 12.1 |
| rye | 0.83 (0.62–1.02) | 1.05 | −0.60 | 188 → 179 (5.2) | 57 / 117 | 9.2 / 12.1 |
| triticale | 0.79 (0.58–1.00) | 1.05 | −0.56 | 256 → 248 (3.2) | 57 / 117 | 8.8 / 12.1 |
| barley | 0.69 (0.54–0.87) | 1.0 | −0.60 | 290 → 273 (6.0) | 74 / 135 | 13.8 / 21.9 |
| oats | 0.85 (0.66–1.04) | 1.0 | −0.66 | 225 → 207 (8.2) | 74 / 135 | 17.6 / 21.9 |
| maize (grain) | 1.02 (0.81–1.21) | 1.25 | −0.74 | 605 → 470 (22.4) | 84 / 170 | 17.7 / 23.5 |
| potatoes | 0.61 (0.44–0.76) | 1.1 | −0.53 | 1845 → 1587 (14.0) | 178 / 253 | 24.0 / 57.8 |
| sugar beet | 0.48 (0.40–0.58) | 1.1 | −0.33 | 1009 → 901 (10.7) | 111 / 214 | 7.4 / 20.5 |
| rapeseed | 0.61 (0.26–0.91) | 1.0 | −0.42 | 567 → 572 (−0.8) | 70 / 135 | 9.3 / 17.0 |

Refitted on 2026-11-22 with the P1 water balance (two layers, snow, no rain interpolation; `docs/obs_validation.md`): revenue skill changed by −1.0 to +0.5 points against the previous fit. The fit was first rerun after the review fixes below. Removing the double-counted 2005 season and the gap-filled 2025 season raised the revenue skill for maize from 6.5 to 22 %, for potatoes from −0.5 to 13.5 % and for sugar beet from 4 to 11 %.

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
| price | min(latest GUS purchase price, real median of the last 10 years at GUS CPI) for the parcel's voivodeship; range = real 10–90 %; CPI 2025 provisional [U] | GUS BDL P1458 (vars 4859–4868), maize P2967 var 284047 |
| typical yield | mean of the last 5 GUS years of the voivodeship | GUS BDL (vars 4332…47752) |
| parcel yield | typical × (1 − Ky_GUS (x_parcel − x_voivodeship)); an option adds Ym·Ky·(x_before − x_after), with Ym = typical / (1 − Ky x_voivodeship) and Ky from the low, central or high variant | this fit |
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

## 3. Review fixes (2026-11-22, after a skeptical review of potato irrigation)

| problem found | fix |
|---|---|
| **Bug.** The spin-up year (2004) was counted into the first season (2005): `searchsorted` put 2004 days into 2005, doubling its rain and ETc. This affected every script that uses `dzialki/drought.py`. | `simulate` counts only days of the analysed years; test `test_spin_up_year_is_not_counted_in_the_first_season`. |
| **Bug.** Gap-filled weather: `swapweather` interpolated with `limit_direction="both"`, so a station record that ended in April became a constant "drought" until December. Kruszwica 2025 had 261 such days. | `SRC_MET` column, plus `drought.filled_days` / `usable_years` (also detects linear runs in older cached data). Seasons with more than 5 filled days in April–September are left out of every analysis and of the GUS fit. |
| Price taken from a 2-year peak (potatoes 2023–24) | Prudent price = min(latest GUS price, real CPI median of 10 years); range = real 10–90 %. NPV is also reported at the low and high price. |
| Costs of the extra irrigated yield missing (only 1.4 zł/dt) | 25 % of the extra yield's value (harvest, sorting, storage, more N and fungicide; Rolbiecki et al. 2019 use 30 %). Potatoes 8 zł/dt per harvested dt. |
| Tractor hours of the PTO pump missing | 25 zł per engine hour → 0.62 zł/m³. Running water cost is now 1.37 zł/m³. |
| Well, mains and rotation under-costed | Well 400 zł/m plus 6 k zł hydrogeological documentation; 20 k zł mains to reach the fields of a 3–4-year rotation. Capex ≈ 17.8 k zł/ha. |
| Irrigating up to harvest and before rain | No pass in the last 21 days of the season, nor on a day with ≥ 5 mm rain. Potato need fell from 218 to 178 mm (still above the ~110 mm mean in Bydgoszcz trials). |
| Yield levels too high (Skalbmierz potatoes 365–420 dt/ha vs GUS 272–290) | Level = typical voivodeship yield (mean of the last 5 GUS years) moved by the GUS-fitted response for the parcel's deficit relative to its own voivodeship's mean. Only the option's effect uses the low, central or high Ky. Now 330–358 dt/ha, still ~20 % above the voivodeship mean on the well-watered loess. |

## 4. Results on three areas (12 driest parcels with a priced crop each; rerun 2026-11-22 with the P1 water balance)

| area | crop on the 12 parcels | irrigation, new reel: net zł/ha/yr (central) | NPV, central [low–high response; low–high price] | break-even price vs prudent price |
|---|---|---|---|---|
| Pniewy (sands) | maize, rye, rapeseed, barley, sugar beet | −3.6 to −4.8 k | −35 to −47 k zł/ha; positive in no variant | 2.5–8× the price |
| Skalbmierz (loess) | potatoes | −1.0 to −2.6 k | −10 to −25 k [light-soil parcel −22 to +5.0 k; −15 to +4.2 k] | 99–122 zł/dt vs 78 (deep loess: 410) |
| Kruszwica (Kujawy, commune polygon sample, 2025 left out) | maize, sugar beet, potatoes | potatoes −2.2 k; others −3.6 to −4.3 k | potatoes −22 k [−34 to −6.6 k; −25 to +0.1 k] | potatoes 83 zł/dt vs 56 |

What this means:
- **Irrigating field crops pays nowhere** at prudent prices with a new reel.
- **Potatoes on light soils in dry regions are close to break-even.** They pay with a potato contract above ~80–85 zł/dt (Kujawy sands), with the steep FAO-33 response, or in high-price years. This agrees with the review's hand estimate (≈ 0 at 57 zł/dt before tractor costs) and with the Polish literature: the payoff depends on the contract (chips, fries) and on drought.
- **Previous version (before the fixes) for comparison:** Kruszwica potatoes NPV +40…64 k zł/ha, Skalbmierz +10…25 k zł/ha. Both were artefacts of the 2005/2025 weather bugs, the 2023–24 peak price and the missing costs.

Figures: `data/economics/yield_response.png`, `parcels_Pniewy.png`, `parcels_Skalbmierz.png`, `parcels_Kruszwica.png`.

## 5. Limits (report them with the numbers)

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
