# Irrigation scheduling for Polish farmers: research notes

Legend: **[V]** = verified this session from a fetched page or search snippet. **[U]** = unverified: from general knowledge (FAO-56 tables, textbook values) or inferred. Several Polish PDFs (yadda.icm.edu.pl, agro.icm.edu.pl) returned HTTP 403, so Polish per-crop mm figures could not be quoted from source. They are labelled [U] and must be checked before being shown to users as "official".

## 0. Bottom line for the scheduler design

- Keep the FAO-56 bucket. Trigger an irrigation event when predicted depletion Dr at the planned irrigation date >= RAW = p*TAW, or when Dr + forecast ETc over the lead time of the equipment would exceed RAW.
- Dose (net) = min(Dr at application, max single dose of the equipment/soil). Gross = net / efficiency of the system (see section 5).
- For Poland, use a "tighter" trigger than the FAO p for sensitive crops in critical periods. Polish practice irrigates at roughly 60-70% of field water capacity [U].
- Skip/postpone using the Open-Meteo forecast (section 3). Cut off big guns at wind >= ~4-5 m/s (section 5).
- Prioritisation under limited capacity: rank parcels by (stress urgency) x (yield sensitivity Ky x economic value). See section 8.

## 1. Crop parameter table (most important)

FAO-56 columns: Table 12 (Kc), Table 22 (p, Zr), Doorenbos and Kassam FAO-33 / FAO-56 Table 24 (Ky). All FAO values are [U] (recalled from FAO-56, not re-fetched this session), but they are standard and stable. Source: https://www.fao.org/4/x0490e/x0490e0b.htm (Table 22 is in chapter 8; Table 12 in chapter 6) and https://www.fao.org/4/x0490e/x0490e0e.htm [U link paths].

Polish columns (critical periods, seasonal need, dose) are from general Polish literature knowledge [U], except where marked [V].

| Crop | Kc ini / mid / end (FAO-56) | p (no stress) | Ky (whole season) | Zr max (m) | Critical period in PL (BBCH / months) | Seasonal irrigation need, mm (normal / dry yr), PL [U] | Typical net single dose, mm [U] |
|---|---|---|---|---|---|---|---|
| Potato | 0.50 / 1.15 / 0.75 | 0.35 | 1.10 (tuber bulking most sensitive) | 0.4-0.6 | tuber initiation to bulking, VI-VIII ([V] snippet: VI-VII heightened need per Żarski 2023) | 60-100 / 120-180 | 20-30 (light soils 15-25) |
| Maize grain | 0.30 / 1.20 / 0.60 | 0.55 | 1.25 (flowering ~1.5) | 1.0-1.7 | tassel/silking to milk, VII-VIII ([V] snippet: VI-VII for maize) | 60-100 / 120-180 | 25-35 |
| Maize silage | 0.30 / 1.20 / 1.05 | 0.55 | 1.25 | 1.0-1.7 | as above | as above | 25-35 |
| Sugar beet | 0.35 / 1.20 / 0.70 | 0.55 | 1.00 | 0.7-1.2 | canopy closure + root growth, VII-VIII ([V] snippet: VII-VIII) | 80-120 / 120-180 ([V] snippet: ~100 mm applied in one trial) | 30-40 |
| Winter wheat | 0.40 / 1.15 / 0.25 | 0.55 | 1.00 | 1.5-1.8 | stem elongation to heading, V-VI | 0-50 / 60-100 | 25-30 |
| Spring barley / oats | 0.30 / 1.15 / 0.25 | 0.55 | 1.00 | 1.0-1.5 | tillering to heading, V-VI | 30-60 / 80-120 | 20-30 |
| Winter rapeseed | 0.35 / 1.15 / 0.35 | 0.60 | 0.90 (D&K, [U]) | 1.0-1.5 | flowering and pod fill, IV-VI | 0-50 / 60-100 | 25-30 |
| Onion (dry) | 0.70 / 1.05 / 0.75 | 0.30 | 1.10 | 0.3-0.6 | bulb growth, VI-VII | 80-120 / 120-180 | 15-25 |
| White cabbage | 0.70 / 1.05 / 0.95 | 0.45 | 0.95 | 0.4-0.5 | head formation, VII-VIII | 100-150 / 150-200 | 20-30 |
| Carrot | 0.70 / 1.05 / 0.95 | 0.35 | 1.00 | 0.5-1.0 | root thickening, VII-VIII | 80-120 / 120-180 | 15-25 |
| Strawberry | 0.40 / 0.85 / 0.75 | 0.20 | ~1.10 ([U], weakly sourced) | 0.2-0.3 | flowering, fruit swelling, V-VII | 80-120 / 120-180 (drip) | 8-15 (drip, frequent) |
| Apple (no ground cover) | 0.45 / 0.95 / 0.70 | 0.50 | ~1.00 | 1.0-2.0 | fruit set to fruit growth, VI-VIII | 60-100 / 100-180 | 20-30 (drip: 5-10 daily-ish) |
| Grassland (grazed/mown) | 0.40 / 0.85-1.05 / 0.85 (mown ~0.30 / 0.75 / 0.75 grazed) | 0.60 | ~1.1-1.2 ([U]) | 0.5-1.5 | after each cut, spring regrowth + VI-VII | 50-100 / 100-200 | 25-35 |
| Tomato (field) | 0.60 / 1.15 / 0.80 | 0.40 | 1.05 | 0.7-1.5 | flowering to fruit set, VI-VIII | 100-150 / 150-200 | 20-30 |

Notes:
- FAO-56 p is for ETc ~5 mm/d. Adjust per FAO-56 eq. (Table 22 footnote): `p_adj = p + 0.04*(5 - ETc)`, clamp to 0.1-0.8. This matters on hot July days when ETc is 6-7 mm/d, where p falls by 0.04-0.08.
- Ky: yield loss `1 - Ya/Ym = Ky * (1 - ETa/ETc)` (FAO-33). Use it for the "cost of delaying irrigation" numbers and for prioritisation.
- Polish seasonal needs and doses are order-of-magnitude [U]. Verified qualitative facts: [V] Poland's heightened irrigation need periods are VI-VII for maize, potato, faba bean, and VII-VIII for sugar beet (Żarski et al. 2023 abstract/snippet); [V] reel-machine potato study recommends single doses "as large as practical, even 30-40 mm gross" and quotes 30-40 m3/ha/day need.
- Polish papers to pull exact numbers from (open access, may need a browser rather than automated fetch):
  - Żarski, Dudek, Kuśmierek-Tomaszewska, "Tendencje zmian potrzeb nawadniania..." 2023: https://yadda.icm.edu.pl/baztech/element/bwmeta1.element.baztech-c260e03d-a61e-44ab-a714-606d54307523/c/zarski_tendencje_1.1._2023.pdf (403 to our fetcher)
  - Kuśmierek-Tomaszewska, Żarski, Dudek 2023, prognozowanie efektów nawadniania: https://yadda.icm.edu.pl/baztech/element/bwmeta1.element.baztech-d0a5de79-ee14-439f-ad26-953fe9515e98/c/kusmierek-tomaszewska_prognozowanie_1.1._2023.pdf (403)
  - Żarski et al. 2013, prognozowanie efektów nawadniania (potato, maize, 2006-2012 trials): https://yadda.icm.edu.pl/baztech/element/bwmeta1.element.baztech-a913d7eb-e24c-4ba3-bd37-1b3bb7d7be92/c/12_Zarski_Prognozowanie_ROS_2013_3.pdf
  - Rzekanowski, Żarski, Rolbiecki, "Potrzeby nawadniania roślin w Polsce": https://agro.icm.edu.pl/agro/element/bwmeta1.element.dl-catalog-4d0ec1a7-082f-415c-9b33-c9ba85735080/c/Rzekanowski.pdf (403)
  - Łabędzki et al. 2016, agroclimatic: https://yadda.icm.edu.pl/baztech/element/bwmeta1.element.baztech-7f6ca3a7-186c-4ff2-953a-979ebd8fe775/c/labedzki_agrokimatyczne_47_2016.pdf
  - Atlas niedoborów wodnych (Ostrowski, Łabędzki eds.), mentioned at https://journals.pan.pl/Content/92995
- Polish trial design note [V]: in Bydgoszcz/UTP trials "optimal irrigation" means keeping readily available water in the root zone, i.e. effectively the same as a FAO-56 p-based trigger. So the p-based bucket is consistent with Polish research practice.
- Polish soil-moisture trigger rule of thumb [U]: start irrigation when soil water falls to ~60-70% of field water capacity (PPW) for sensitive crops (potato, vegetables, strawberry), ~50-60% for cereals/maize outside critical periods. Verify against the papers above.

## 2. Decision-support systems

### Polish (priority)

| System | Owner | What it does | Inputs / outputs | Status |
|---|---|---|---|---|
| Monitoring suszy rolniczej (SMSR) | IUNG-PIB Puławy | Agricultural drought by climatic water balance KBW = P - ET0, 6 ten-day periods, per crop and soil category; maps every 10 days | Station weather -> drought maps by crop/soil; no dose or date | [V] snippet; site not fetched |
| Monitoring suszy na Kujawach / agrometeo | ITP-PIB (Falenty) / ITP Bydgoszcz-Kujawy | KBW, standardised KBWs, CDI = ETa/ETp (Crop Drought Index); 10- and 20-day forecasts | 7 automatic agrometeo stations -> index maps/tables; forecast verification 94% (10 d), 86% (20 d) | [V] snippet (Łabędzki papers); current URL of "System monitoringu i prognozowania niedoboru i nadmiaru wody w rolnictwie" not verified; old address www.agrometeo.itep.edu.pl |
| IMGW-PIB drought / agro maps | IMGW | Meteorological/hydrological drought, precip, ET0 | Our ET0 source | [U] |
| ODR "kalkulatory nawadniania" | regional ODRs | Not found; I found no widely used Polish scheduler that outputs date and dose per parcel | n/a | Search returned nothing [V negative result] |

Implication: **the Polish services stop at drought indices. A parcel-level date + dose scheduler is a real gap** (ITP's 2021 AgHMM paper itself notes national services are "too general for individual melioration objects" [V], https://www.journals.pan.pl//Content/122178/PDF/2021-04-JWLD-30-Kanecka.pdf).

### International benchmarks (brief)

| Tool | Inputs | Output | Forecast use |
|---|---|---|---|
| IRRINET / IRRIFRAME (CER, Italy) [U] | field, soil, crop, sowing date, irrigation system | "irrigate now or not" + volume per field, SMS/app | uses weather forecast rain to delay |
| Irrigation Scheduler (NZ), Irricalc [U] | soil, crop, system, soil-moisture probes optional | daily "days to refill" and dose | rainfall forecast shown |
| FAO CROPWAT 8.0 [U] | decadal climate, crop, soil | schedule options: irrigate at critical depletion / fixed interval / fixed depth; refill to FC | none |
| AquaCrop [U] | daily climate, crop, soil, management | yield response, optionally auto irrigation | none |
| pyfao56 [U] | weather, crop params, autoirr (MAD / fraction depletion trigger, dose, window) | daily FAO-56 dual Kc + auto irrigation events | none (hindcast) |
| IrriSAT (Australia) [U] | satellite NDVI-based crop coefficient + weather | weekly ET, irrigation requirement per paddock | forecast ET |
| Fieldclimate / Wiski | probes + stations | soil-moisture curves, thresholds | station forecast |

Common pattern: inputs = crop + sowing/emergence date + soil + system type/efficiency + weather; output = next date and net/gross dose; forecasts used for rain postponement and 3-7 day look-ahead.

## 3. Forecast data (Open-Meteo)

Verified from https://open-meteo.com/en/docs [V]:
- `et0_fao_evapotranspiration`: hourly (mm preceding-hour sum) and daily (mm/day sum).
- `precipitation_probability` (hourly, % chance of >0.1 mm in the preceding hour, from ensemble); daily `precipitation_probability_max`, `_mean`, `_min`.
- `wind_speed_10m` (hourly; units km/h default, request `wind_speed_unit=ms`); daily `wind_speed_10m_max`. `wind_gusts_10m`, `wind_gusts_10m_max`.
- `soil_moisture_0_to_1cm` and deeper layers (m3/m3) hourly. Model soil moisture is coarse: do not use it as a substitute for the parcel bucket.
- `forecast_days` 0-16, default 7. Update frequency: ECMWF every 6 h, ICON every 3 h. Page notes several models (ICON Global/EU/D2 among them) have scheduled discontinuation dates in 2026, so pin `models` carefully or use best_match and re-check [V, from the docs page].
- Licence [V, https://open-meteo.com/en/licence]: data CC BY 4.0 (attribution link to Open-Meteo required); **free API is for non-commercial use only, up to ~10,000 calls/day**; commercial requires a paid plan (https://open-meteo.com/en/pricing). A hackathon prototype is fine; production SaaS to farmers needs a paid key or self-hosting (code AGPLv3).
- Precipitation reliability decays: use days 1-3 as actionable, 4-7 as advisory, 8-16 for ET0 trend only [U, general NWP skill].
- Example call (compose, not run): `https://api.open-meteo.com/v1/forecast?latitude=..&longitude=..&daily=et0_fao_evapotranspiration,precipitation_sum,precipitation_probability_max,wind_speed_10m_max&hourly=wind_speed_10m,precipitation_probability&wind_speed_unit=ms&timezone=Europe/Warsaw&forecast_days=10` [U syntax detail].

Skip-if-rain rules (proposed, derived from standard practice [U]; no single literature rule verified):
1. Look-ahead window L = lead time of the equipment (e.g. 24-48 h to reach the parcel) .
2. Forecast effective rain Pe = sum over L of precipitation_sum (daily mm) weighted by precipitation_probability_max/100, minus interception/runoff (use Pe = 0 for days with < 3-5 mm).
3. If Dr_now < RAW: wait (no stress). If Dr_now >= RAW but `Dr_now - Pe_L < RAW*0.8` (rain would bring depletion under threshold): postpone to the end of L and re-evaluate.
4. Never postpone if Dr + ETc over L would exceed TAW (stress would be already past the point of no return) AND probability < 70%.
5. Do not irrigate on a day with forecast > ~10 mm at P >= 60%.
6. In critical period (table in section 1), use p_adj lowered by 0.1 and require P >= 70% for postponement.

## 4. Satellite Kc from Sentinel-2 NDVI

All [U] (formulae from literature recall; verify before citing):
- Linear NDVI-Kcb forms: `Kcb = 1.36*NDVI - 0.06` (form given in the task; same family as Calera et al. 2017 review of EO-based Kc), `Kcb = 1.44*NDVI - 0.10` (Bausch and Neale 1987, maize), `Kcb = 1.64*(NDVI - 0.14)` (Campos/Calera-style Sentinel-2 versions) , IrriSAT uses `Kc = 1.37*NDVI` type forms (Trout, Johns, Hornbuckle). The numerical coefficients differ by crop and sensor; calibrate per crop group.
- Alternative: fractional cover `fc = ((NDVI - NDVImin)/(NDVImax - NDVImin))^k` (k~1-2), then `Kcb = Kcmin + fc*(Kcb_full - Kcmin)`, using the FAO-56 Kcb_full of the crop. This preserves crop physiology and only rescales for actual canopy development.
- Practical plan: nightly or 5-day Sentinel-2 L2A pull (10 m, ~5 d revisit, cloud gaps in PL), compute NDVI median over the parcel polygon (exclude 10 m border pixels), interpolate over cloudy gaps, then ratio-correct the table Kc: `Kc_adj = Kc_table * (Kcb_NDVI / Kcb_expected_for_today)`, bounded 0.7-1.2 (design choice, not from literature). Show as "satellite-adjusted" to the farmer.
- Orchards/strawberries: NDVI saturates or is dominated by ground cover, so do not apply the linear model [U].

## 5. Water losses and timing

| System | Typical application efficiency (Ea) | Notes |
|---|---|---|
| Drip / trickle | 85-95% (use 90%) | frequent small doses, strawberries, vegetables, orchards |
| Micro-sprinkler | 75-90% | orchards |
| Stationary/solid-set sprinklers | 70-85% (use 75-80%) | |
| Centre pivot / linear | 80-90% | rare in PL |
| Hose reel + big gun (deszczownia szpulowa) | 60-75% (use 65-70%) | the most common PL system for potatoes, sugar beet, maize, grassland |
| Surface/furrow | 50-70% | not relevant |
All [U] (ASAE/FAO standard ranges). Polish source describes evaporation/drift losses and wetted-soil evaporation as the main sprinkler drawbacks [V], https://wiescirolnicze.pl/technika/czy-warto-wyposazyc-sie-w-deszczownie-jaka-wybrac/deszczownie and Instytut Ogrodnictwa document.

Loss model (evaporation + drift, ED, % of discharge) [U]: Playán et al. 2005 (Agric. Water Manage. 76: 139-159) fitted regressions of ED as an increasing function of wind speed, air temperature and decreasing function of humidity (vapour-pressure deficit); for solid-set/pivot ED is roughly 5-10% in calm, mild conditions and 15-30%+ in hot, dry, windy (> 4-5 m/s) conditions. Big guns (large droplets but long throw) typically lose 10-30%. Simple usable form for a scheduler:

```
ED% = a + b*u(m/s) + c*VPD(kPa)        # a~3, b~2.5, c~1.5 as a rough placeholder [U]; calibrate or cite Playan 2005 coefficients
Ea = Ea_base * (1 - max(0, ED% - 5)/100)
gross_dose = net_dose / Ea
```
Trimmer (1987) and Tarjuelo et al. 1999/2000 (Spain) give similar wind/temperature regressions [U]. Pull coefficients from the papers before showing numbers.

Operational rules [U]:
- Big gun cut-off: no irrigation when mean wind > 4-5 m/s (some manufacturers say >3 m/s for uniformity: Christiansen CU falls sharply with wind); warn at 3 m/s; use wind_speed_10m hourly, and gusts.
- Best window: ~22:00-08:00 (low VPD, low wind, low ET). Evening/night wetness raises fungal disease risk for potatoes (late blight) and vegetables, so prefer early morning (02:00-09:00) for those; avoid midday 11:00-17:00.
- Big gun/reel logistic: a reel run takes ~6-12 h per position; scheduler should plan blocks and report the wind hours inside the planned window (hourly forecast).

## 6. Infiltration vs application rate

Max application rate without runoff (NRCS NEH Part 652 / Irrigation Guide, bare/cultivated soil) [U], mm/h:

| Soil texture | Max rate 0-5% slope | 5-8% | 8-12% | >12% |
|---|---|---|---|---|
| Sand / loamy sand | 50 | 38 | 25 | 13 |
| Sandy loam | 25-38 | 25 | 19 | 13 |
| Loam / silt loam (loess) | 13-25 | 13-19 | 10-13 | 8 |
| Clay loam | 6-13 | 6-10 | 5-8 | 4 |
| Clay | 3-6 | 3-5 | 2.5-4 | 2.5 |

Big guns apply ~10-35 mm/h peak at the wetted point depending on nozzle/arc/reel speed, hence runoff on loess/clay and slopes. Scheduler rule: `dose_per_pass <= infiltration limit * pass_duration`; if the reel's mm/pass exceeds the soil's storage and rate, split into two passes or reduce dose (e.g. clay/loess: 15-25 mm per pass; sandy: 30-40 mm). Pull the exact NRCS table (https://www.nrcs.usda.gov, National Engineering Handbook 15 chapter 11 "Sprinkler irrigation") before shipping [U, not fetched].

## 7. Polish law and subsidies

Verified:
- Water intake from own well for own household/farm ("zwykłe korzystanie") needs no water permit only if **<= 5 m3/day averaged over the year**; above it a pozwolenie wodnoprawne (art. 389 pt 1) is needed. Wells deeper than 30 m need a permit regardless of volume. Page dated 21.07.2026, no 2025/2026 changes mentioned [V]: https://www.gov.pl/web/wody-polskie-warszawa/pobor-wod-w-ramach-zwyklego-korzystania-a-wymog-posiadania-pozwolenia-wodnoprawnego
- Wody Polskie guidance classifies **irrigation of land/crops with water above 5 m3/day annual average as "szczególne korzystanie z wód"** requiring a permit, also for the irrigation installations [V per search summary]. Practical meaning: 5 m3/day = 1825 m3/yr = only ~18 mm/ha over 10 ha, ie. effectively any commercial irrigation (100 mm on 10 ha = 10,000 m3) needs a permit.
- Reported: KIR asked to raise the limit to 15 m3/day and the Ministry of Infrastructure declined; June 2026 Sejm statements about legalising existing wells, especially >30 m. **Not an enacted change** [V that discussion exists; U on outcome]. Sources: https://api.sejm.gov.pl/sejm/term10/proceedings/60/2026-06-17/transcripts/176 ; https://blog.ongeo.pl/studnia-na-dzialce-limit-poboru-wody-5m3-kary-2026 (blog, low reliability). Fines "5 000-1 000 000 zł" cited by a guide: [U].
- ARiMR irrigation support (2022 call under PROW 2014-2020 sub-measure 4.1): requires potential water saving of **at least 10%** per Reg. 1305/2013 art. 46; eligible: water intake works, new irrigation machinery and infrastructure; one application per farm per call; ranking by points [V]: https://www.gov.pl/web/arimr/modernizacja-gospodarstw-rolnych-w-ramach-poddzialania-wsparcie-inwestycji-w-gospodarstwach-rolnych2. The page did not mention water meters.
- PS WPR 2023-2027: ARiMR's 2026 call schedule footnote says a 2026 call may be the last under PS WPR because the budget is likely exhausted [V, gov.pl attachment from search]. I could **not** verify the current irrigation intervention number, water-meter requirement, or caps; likely CAP SP rules require metering and a net water-saving; treat as [U]. Check the current regulamin naboru on gov.pl/arimr.
- KPO (Krajowy Plan Odbudowy) irrigation/retention measures: not researched, [U].

Product implication: a log of meter readings / volumes per parcel and a "water-saving vs baseline" figure can support grant applications; also flag to the farmer when planned seasonal volume implies a permit.

## 8. Prioritisation when equipment capacity is limited (bonus, design suggestion [U])

Daily capacity C (mm*ha/day) of equipment = (net dose * area per run) / Ea per day. Candidate parcels i with required net dose `Dr_i`, area `A_i`, days to threshold `d_i = (RAW_i - Dr_i)/ETc_i`. Priority score:

```
urgency_i  = 1 / max(d_i, 0.5)                          # days until stress
loss_i     = Ky_i * (ETc_i/ETc_ref) * (1 if in critical period else 0.5)  # yield sensitivity
value_i    = expected_yield_i * price_i * A_i            # PLN at risk
score_i    = urgency_i * loss_i * value_i / (gross_volume_i)   # PLN saved per m3
```
Greedy fill by score until capacity is used. Rules: parcels already past RAW first (stress costs 'Ky*(1-ETa/ETc)'), then those that will cross within the equipment's rotation time (cycle length = sum of all runs; if cycle > min d_i, system is undersized: tell the user). Critical-period crops (potato bulking, maize silking, onion/cabbage head formation) outrank cereals and grassland.

## 9. Open items to verify before the demo

1. Polish per-crop doses/needs table (section 1, Polish columns): fetch the listed PDFs in a browser or via Google Scholar.
2. Playán 2005 and Tarjuelo ED coefficients; NRCS infiltration table.
3. Sentinel-2 NDVI-Kcb coefficients (Calera 2017, Campos 2010).
4. ARiMR current irrigation intervention rules and water meter requirement; KPO irrigation.
5. Whether Open-Meteo commercial plan is required for the deployed product.
