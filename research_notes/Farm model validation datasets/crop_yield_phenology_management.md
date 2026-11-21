# Crop yield, phenology and management datasets for a per-parcel model — Poland / Skalbmierz

Scope: open or requestable data that can calibrate, test or independently validate a per-parcel winter-wheat water/yield model for gmina Skalbmierz (powiat kazimierski, świętokrzyskie), against FAO-56 bucket and SWAP/WOFOST. Emphasis on 2015–2025, with 2026 status flagged. URLs were checked on 2026-11-21 unless a failure is noted. The closest COBORU PDO trial sites to Skalbmierz are **ZSCKR Chroberz** (Pińczów; village centroid c. 50.417 N, 20.549 E, c. 16–18 km from Skalbmierz), **SDOO Słupia** (Jędrzejów; c. 50.604 N, 19.973 E, c. 43 km) and **ŚODR Modliszewice** (Końskie; c. 51.206 N, 20.365 E, c. 99 km); these coordinates are geocoded village points, not trial-field coordinates (project geocoding, not COBORU).

## 1. What COBORU variety-trial data exist beyond the 2016–2025 winter-wheat PDFs?

### Takeaway

COBORU remains a **PDF-only publication system with no trial-level API and no published trial-field coordinates**, but the same reports contain a lot the current winter-wheat parser drops: **per-site/per-treatment grain moisture at harvest, plant height, 1000-grain weight, lodging, disease scores, sowing/heading/wax/harvest dates and a1/a2 yields**. Other crops are published in separate annual PDF series (winter and spring cereals, oilseeds, maize, potato, legumes, soya, organic trials), and 2014–2015 PDFs still resolve at the old `PlikiWynikow` paths even though the public search only exposes 2022–2026. Pre-2016 winter-wheat trial data definitely exist: a 2024 peer-reviewed study used COBORU phenology and yield from 2007–2016 at four stations.

### Cited Findings

**COBORU series and what they contain**

| Series / URL | Crops | Years | Variables | Access / join |
|---|---|---|---|---|
| [WPDO 235 — Zboża ozime 2025](https://coboru.gov.pl/Publikacje_COBORU/Wyniki_PDO/WPDO_235_Zboza_ozime_2025.pdf) | winter wheat, winter barley, triticale, rye, spelt | harvest 2025 and 2024 | yield a1/a2; sowing, heading, wax, harvest; grain moisture; height; lodging; disease; 1000-grain weight; trial-condition table (soil complex, pH, forecrop, N/P/K ranges) | free PDF; attribution requested; site-year, not parcel |
| [WPDO 228 — Zboża jare 2025](https://coboru.gov.pl/Publikacje_COBORU/Wyniki_PDO/WPDO_228_Zboza_jare_2025.pdf) | spring wheat, barley, oats, triticale, rye | 2025/2024 | same structure, spring phases | free PDF; site-year |
| [WPDO 234 — Oleiste 2025](https://coboru.gov.pl/Publikacje_COBORU/Wyniki_PDO/WPDO_234_Oleiste_2025.pdf) | winter/spring oilseed rape, sunflower | 2025/2024 | seed yield, moisture, trial conditions; COBORU oilseed reports state a 9% moisture basis | free PDF; site-year |
| [WPDO 225 — Kukurydza 2025](https://coboru.gov.pl/Publikacje_COBORU/Wyniki_PDO/WPDO_225_kukurydza_2025.pdf) | maize | 2025/2024 | grain/dry-matter yield, moisture, trial conditions | free PDF; site-year |
| [WPDO 224 — Ziemniak 2025](https://coboru.gov.pl/Publikacje_COBORU/Wyniki_PDO/WPDO_224_Ziemniak_2025.pdf) | potato | 2025/2024 | tuber yield, quality, trial conditions | free PDF; site-year |
| [WPDO 230 — Bobowate 2025](https://coboru.gov.pl/Publikacje_COBORU/Wyniki_PDO/WPDO_230_Bobowate_2025.pdf) | field beans, peas, lupins, vetch | 2025/2024 | seed yield, quality, trial conditions | free PDF; site-year |
| [WPDO 233 — Soja 2025](https://coboru.gov.pl/Publikacje_COBORU/Wyniki_PDO/WPDO_233_soja_2025.pdf) | soya | 2025/2024 | seed yield, quality, trial conditions | free PDF; site-year |
| [WEDO — organic variety trials](https://coboru.gov.pl/pl/eko/eko_publ) | cereals, maize, potato, legumes, soya, buckwheat | annual, 2023–2025 | organic trials, no synthetic pesticides/fertilisers; yield and varietal traits | free PDF; site-year |
| [WWPO — Zboża ozime 2026 preliminary](https://coboru.gov.pl/Publikacje_COBORU/Wstepne_wyniki_PDO/WWPO_PO_zboza_ozime_2026.pdf) | winter cereals | 2026 (provisional) | yield only, preliminary; not fully verified | free PDF; do not treat as final |
| [WPDO — Zboża ozime 2025, świętokrzyskie regional report](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf) | winter wheat in świętokrzyskie | 2025 | full site × a1/a2 table: yield, moisture, dates, height, lodging, disease, 1000-grain weight | free PDF; site-year; the most local COBORU table |
| [WPDO 2014, świętokrzyskie example](https://coboru.gov.pl/PlikiWynikow/43_2014_WPDO_2_PSZO.pdf) and [2015 example](https://coboru.gov.pl/PlikiWynikow/43_2015_WPDO_4_PSZO.pdf) | winter wheat | 2014, 2015 | same family of tables | free PDF; URL resolves (HTTP 200) but series numbering is irregular |

- The 2025 świętokrzyskie table gives **three sites × two input levels**. For 2025: Słupia a1/a2 = 121.9/131.9 dt/ha, grain moisture 7.4/7.5%; Modliszewice 101.0/110.9 dt/ha, moisture 10.1/9.9%; Chroberz 117.9/131.6 dt/ha, moisture 9.0/8.8% — [COBORU świętokrzyskie 2025](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf).
- The same table has row 14 **“Wilgotność ziarna podczas zbioru (%)”** and row 15 **“Plon ziarna (dt/ha)”**, plus rows 7–13 for plant height, lodging at milk stage, lodging before harvest, brown rust, leaf septoria, tan spot, 1000-grain weight — [COBORU świętokrzyskie 2025](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf). These are exactly the variables missing from the project’s current `sites_parsed.csv`.
- a1 is the **average input level** and a2 the **high input level**; COBORU describes a2 as increased nitrogen fertilisation plus fungicide and growth-regulator protection — [COBORU WWPO zboża ozime 2026](https://coboru.gov.pl/Publikacje_COBORU/Wstepne_wyniki_PDO/WWPO_PO_zboza_ozime_2026.pdf). The national report’s Table 2 gives aggregate trial conditions (mean soil value in IUNG 100-point scale, % of trials by soil complex, pH classes, forecrop, N/P/K mean/min/max, sowing density) but **not per-site N rates** — [COBORU WPDO 235](https://coboru.gov.pl/Publikacje_COBORU/Wyniki_PDO/WPDO_235_Zboza_ozime_2025.pdf).
- Sowing, heading, wax-ripeness and harvest dates are given per site. For 2025: Chroberz sown 2024-10-18, heading 2025-05-26, harvested 2025-08-18; Modliszewice sown 2024-10-17, heading 2025-06-01, harvested 2025-08-20; Słupia sown 2024-10-10, heading 2025-05-28, harvested 2025-08-13 — [COBORU świętokrzyskie 2025](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf).
- **Pre-2016 evidence:** Skowera et al. (2024) used COBORU winter-wheat yield and development-stage data from **four Experimental Stations for Variety Testing, 2007–2016**, in the Upper Vistula/Upper Oder basins; mean yield was **8.2 t/ha at A1 (medium-intensive)** and **9.3 t/ha at A2 (intensive)**, and yield was negatively correlated with precipitation amount and number of rainy days — [Skowera et al. 2024, JWLD](https://wydawnictwo.pan.pl/index.php/jwld/article/view/4907). This confirms pre-2016 COBORU phenology/yield data exist beyond the current PDF corpus, but they are not in the public search.
- **No public API or structured trial database:** the publication page is an ASP.NET postback search with PDF links, and its year filter offers only 2022–2026 — [COBORU publications](https://coboru.gov.pl/pl/publikacje). The reports themselves say “Rozpowszechnianie danych … z podaniem COBORU jako źródło informacji” (attribution), not an open CC licence — [COBORU WPDO 235](https://coboru.gov.pl/Publikacje_COBORU/Wyniki_PDO/WPDO_235_Zboza_ozime_2025.pdf).
- **No trial-field coordinates:** the reports identify sites by SDOO/ZDOO/ŚODR/ZSCKR name and county, with a location map, but no lat/lon table — [COBORU świętokrzyskie 2025](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf). The project’s geocoded village points (Chroberz, Słupia, Modliszewice) are therefore approximations, not field centroids.
- **Local site-years already present in the project parse:** Chroberz, Modliszewice and Słupia appear in 2020, 2022, 2023 and 2025; the parsed table has no 2021 or 2024 rows for these three sites (project `data/raw/coboru/sites_parsed.csv`). Treat this as a data-coverage observation, not a COBORU statement.

### Inferences

- The highest-value immediate gain is **not a new source** but a better parse of the existing PDFs: add grain moisture, height, 1000-grain weight, lodging and disease rows, and retain a1/a2 separately. Grain moisture matters because the report gives actual harvest moisture (7–10% in 2025), while the model is likely producing 14%-moisture yield; the report text does not state a 14% standardisation in the extracted table.
- Use **a1 as the “farmer-like” trial treatment** and a2 as a potential-yield/high-input treatment. Do not pool a1 and a2 into a single “trial mean” if the question is farmer yield.
- The świętokrzyskie trial yields (101–132 dt/ha in 2025) are roughly **1.8–2.3× the national winter-wheat average of 56.5 dt/ha** — [GUS 2025 final estimate](https://publikacje.new.stat.gov.pl/file/196943/download?token=xVyfu3Ly). This is prima facie evidence that COBORU sites are high-management, high-fertility sites, not a random sample of Skalbmierz fields.
- Chroberz is the best local **phenology** check (sowing/heading/harvest dates, variety mean), but it is a trial station on its own soil, not a Skalbmierz parcel. Use it as a local holdout only with that caveat.
- Other crops are useful mainly for **rotation/crop-mask context and for testing whether the model’s phenology module generalises**, not for winter-wheat yield calibration.

### Gaps

- No public COBORU API, no machine-readable trial-level database, no trial-field coordinates, and no site-specific N/P/K rates (only trial-series ranges).
- Pre-2016 coverage is real but patchy: 2014/2015 PDFs resolve at guessed paths; 2007–2016 data were used in a paper but are not systematically exposed. A request to COBORU (`redakcja@coboru.gov.pl`) is likely needed for a complete 2007–2015 series.
- The current parse does not include grain moisture, height, 1000-grain weight, lodging or disease; those are present in the PDFs and should be added.
- It is unclear whether COBORU yields are already standardised to 14% moisture. The 2025 table gives harvest moisture of 7.4–10.1% and yields of 101–132 dt/ha; the extracted text has no “14%” note. Verify the WGO methodology before comparing to model output.
- No farmer variety-adoption data: COBORU trials test a set of registered varieties, not the varieties actually sown in Skalbmierz.

## 2. What farm/field-level yield and management data are available?

### Takeaway

There is **no open, multi-year, field-level yield and management dataset for Poland**. The best open yield data are **GUS BDL at NUTS2 only** and **GUS’s experimental satellite yield maps at gmina level for 2022–2026**. **Polish FADN** has farm-level crop production, areas and inputs, but public outputs are aggregated and microdata are available only on request, without addresses. **IUNG-PIB long-term trials** and the **GLTEN/BonaRes metadata catalogue** provide process-level management/yield data, not spatial coverage. Regional chambers and agri-food companies hold local trial/commercial data but not as open machine-readable datasets.

### Cited Findings

| Dataset / URL | What it gives | Space / time | Access / join |
|---|---|---|---|
| [GUS BDL API, variable 4332](https://bdl.stat.gov.pl/api/v1/data/by-variable/4332?format=json&unit-level=2&year=2025) | wheat grain yield, dt/ha, “plony z 1 ha”, total and individual farms; this is total wheat, while GUS production tables also publish winter wheat separately | NUTS2 voivodeships; 1999–2025; API returns 16 voivodeship records for 2025 | CC BY 4.0; JSON/XML; join by TERYT/NUTS2; **not gmina** |
| [GUS SATMIROL / Geostatistical Portal](https://geo.stat.gov.pl/app/cat/mapy?keyword=rolnictwo) | experimental satellite estimate of 37 crop areas; yield forecast and condition for winter wheat, winter rape and maize | gmina/LAU; annual maps 2022–2026 (2026 preliminary and final versions) | public map; no documented bulk API; experimental statistics; join by gmina/TERYT |
| [GUS “Rolnictwo w 2024”](https://stat.gov.pl/files/gfx/portalinformacyjny/pl/defaultaktualnosci/5507/3/22/1/rolnictwo_w_2024_r.pdf) | official national/voivodeship area, yield, production; 2024 report | Poland and voivodeships; annual | free PDF/XLSX; official statistics; no field variance |
| [GUS 2025 final estimate](https://publikacje.new.stat.gov.pl/file/196943/download?token=xVyfu3Ly) / [GUS 2026 preliminary](https://publikacje.new.stat.gov.pl/file/229041/download?token=qVAgW742) | winter-wheat and other crop yields, 2010–2025/2026 tables | Poland; annual, 2025 final and 2026 preliminary | free PDF; 2026 is provisional |
| [Polish FADN standard results](https://fadn.pl/publikacje/wyniki-standardowe-2/wyniki-standardowe-srednie-wazone) | farm economics, crop production, costs, subsidies, income; 145 standard variables | FADN regions/types; 2004–2024, 2025 FSDN transition | public aggregates; microdata on individual request; no addresses; join by FADN region/type/year |
| [FADN 2024 standard results PDF](http://fadn.pl/wp-content/uploads/2026/03/SR_2024_www.pdf) | 2024 results; data-access statement | 2024 accounting year, published 2026 | free PDF; microdata rules described |
| [Eurostat `apro_cpsh1`](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/apro_cpsh1?format=JSON&lang=EN&geo=PL&time=2023) | crop production in EU standard humidity; national | Poland/EU; annual, updated 2026-11-20 | open API; join by country/year/crop |
| [Eurostat `apro_cpnhr`](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/apro_cpnhr?format=JSON&lang=EN&geo=PL&time=2023) | crop production in national humidity by NUTS2 region | NUTS2; annual, updated 2026-11-20 | open API; join by NUTS2/year/crop |
| [IUNG-PIB long-term experiment at Osiny](https://glten.org/experiments/242) | organic vs conventional systems since 1994; 8 fields c. 1 ha; winter wheat, spring wheat, potato, rapeseed, clover-grass; soil and management metadata | single site (51.473379, 22.048372), 1994– | metadata public; data-access statement “don’t know”; contact IUNG |
| [GLTEN / BonaRes LTE catalogue](https://tools.bonares.de/ltfe) | metadata for 616 European long-term experiments in 30 countries, incl. Poland; site, design, treatments, crops, soil, contacts | Europe; experiments typically ≥20 years | metadata CC BY 2.0 (BonaRes); yield data not included; contact site owners |
| [IUNG-PIB SMSR drought monitoring](https://susza.iung.pulawy.pl/) | climatic water balance (KBW) and agricultural drought risk by crop and gmina; soil-moisture monitoring network | gmina; 6-decade periods, 21 Mar–30 Sep, annual; 612 stations in 2026, incl. 392 IMGW and 184 IUNG | public maps/tables; [dane.gov.pl dataset](https://dane.gov.pl/pl/dataset/3094,monitoring-suszy); no yield |
| [ŚODR Modliszewice](https://www.sodr.pl/) / ZSCKR Chroberz | local PDO trial sites and extension demonstrations | świętokrzyskie; annual | results appear in COBORU regional PDFs; not a separate machine-readable dataset |

- **GUS BDL yields are NUTS2, not gmina.** The BDL variable “pszenica — plony z 1 ha” is published at region/voivodeship (NUTS2) level, not gmina; a 2025 query returns 16 voivodeship records, with values from 51.0 to 59.1 dt/ha — [BDL variable 4332](https://bdl.stat.gov.pl/api/v1/data/by-variable/4332?format=json&unit-level=2&year=2025). BDL does have gmina-level land-use/structural data, but not these yield variables.
- **GUS SATMIROL is the only open gmina-level yield product found.** The Geostatistical Portal describes annual experimental satellite estimates for **37 crop species** and yield forecast/condition for winter wheat, winter rape and maize, with 2022–2026 map editions — [GUS Geostatistical Portal catalogue](https://geo.stat.gov.pl/app/cat/mapy?keyword=rolnictwo). The UN Handbook chapter by GUS authors states that yields are presented for **voivodeships, counties and communes**, for **10 crops**, twice a year (July/August and October) — [UN Handbook, ch. 21](https://fao-eostat.github.io/UN-Handbook/cy_poland.html).
- **The official GUS crop estimate is built from gmina-level expert assessments but published at national/voivodeship level.** The 2026 preliminary estimate says it is based on “ekspertyz rzeczoznawców GUS (od szczebla gminnego)” from August field inspections — [GUS 2026 preliminary](https://publikacje.new.stat.gov.pl/file/229041/download?token=qVAgW742). The gmina detail is not in the standard yield table; only the experimental satellite map exposes a gmina product.
- **SATMIROL is experimental, not a ground survey.** It is described as “statystyki eksperymentalne” and the maps are satellite estimates; the project ran 2019–2021 and the operational maps continue under GUS — [SATMIROL project page](https://stat.gov.pl/statystyki-eksperymentalne/gospostrateg/satmirol-satelitarna-identyfikacja-i-monitorowanie-upraw-na-potrzeby-statystyki-rolnictwa/).
- **FADN is farm-level accounting, not field-level.** IERiGŻ-PIB states that it provides accounting data only, personal/address data are not disclosed, and standard aggregates are public while non-standard aggregates are available on individual request — [FADN 2024 standard results, section 4.3.2](http://fadn.pl/wp-content/uploads/2026/03/SR_2024_www.pdf). The FADN field of observation is commercial farms above €4,000 SO; 2024 results are representative of that population, not all Polish farms.
- **FADN is transitioning to FSDN from reporting year 2025**, while the FADN framework remains until accounting year 2024 — [RI/CC 1750, Feb 2025](https://fadn.pl/wp-content/uploads/2025/02/RICC-1750-Standard-Results-v-February-2025.pdf). This may add sustainability/management variables after 2025, but not field IDs.
- **IUNG long-term trials are process data.** Osiny has been running since 1994 with 8 fields of c. 1 ha, organic 5-year rotation and conventional 3-year rotation, including winter wheat; the GLTEN record gives coordinates, soil, treatments and crops, but the data-access statement is “Don’t know” — [GLTEN Osiny](https://glten.org/experiments/242). The BonaRes/EJP SOIL catalogue contains 616 LTEs from 30 countries with metadata under CC BY 2.0 — [Donmez et al. 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC9117531/).
- **IERiGŻ-PIB is the FADN operator, not a separate field dataset.** Its main data product is Polish FADN; its open-access journal *Zagadnienia Ekonomiki Rolnej* publishes GUS/IMGW-based yield analyses (e.g. a 2013–2020 study of weather and cereal yields in 14 voivodeships), useful for expected climate sensitivity but not parcel data — [Paluszkiewicz et al. 2024](https://reference-global.com/download/article/10.30858/zer/187587.pdf).
- **Regional chambers are not a data warehouse.** ŚODR Modliszewice and ZSCKR Chroberz are COBORU PDO trial hosts (they appear in the świętokrzyskie report), but their local results are published through COBORU PDFs or extension news, not as a queryable dataset — [COBORU świętokrzyskie 2025](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf). Extension grey literature can contain long-run trial-vs-production comparisons (e.g. Podlasie 1960–2009), but it is PDF-only and not Skalbmierz-specific — [CDR 2018](https://www.cdr.gov.pl/images/ZDR/2018/ZDR-2018-2-PLONOWANIE-ZBOZ-W-LATACH-1960-2009-W-DOSWIADCZENIACH-ORAZ-WARUNKACH-PRODUKCYJNYCH-W-WOJEWODZTWIE-PODLASKIM.pdf).
- **Commercial/producer data are restricted.** No open field-level yield-monitor or agri-food company dataset for Poland was found; John Deere Operations Center, Climate FieldView, Trimble and processor/collector records are proprietary and require farmer/company agreements. Treat them as a possible validation source only through collaboration, not as an open dataset.

### Inferences

- For a Skalbmierz model, the realistic open-data hierarchy is: **GUS NUTS2 yields for regional bias/trend → GUS SATMIROL gmina maps for spatial pattern → COBORU local trial sites for phenology/potential yield → farmer/commercial yield maps for true field validation**. Each step trades coverage for independence.
- FADN is useful for **management typology and economic plausibility** (N/P/K expenditure, crop mix, farm type), not for parcel calibration. Its regional aggregation and commercial-farm selection make it a weak yield validator for a single gmina.
- IUNG long-term trials are valuable for **structural model checks** (N response, rotation, soil carbon, water holding), not for spatial validation. Their management is controlled and often high-input, so they share COBORU’s selection bias.
- GUS SATMIROL is best treated as a **spatial prior/pseudo-validation layer**, not as independent ground truth: it is satellite-derived and may use the same Sentinel-2 predictors as the parcel model.

### Gaps

- No open field-level multi-year yield observations for Poland; no open field-level N, pesticide, variety or tillage records.
- GUS BDL yields stop at NUTS2; gmina-level yields are only experimental/satellite (SATMIROL) and start in 2022.
- FADN microdata are request-only, anonymised, without addresses or field IDs; the sample is commercial farms only.
- Producer-group, processor and machinery-telemetry data are commercial/confidential; no open catalogue found.
- SATMIROL has no documented bulk API; extracting a consistent gmina time series may require map/feature requests or a data request to GUS.

## 3. What remote-sensing products can provide independent yield/phenology proxies?

### Takeaway

The open remote-sensing stack is strong for **crop type, crop presence and phenology** — Copernicus HRL Crop Types (10 m, annual 2017–present), HR-VPP LAI/NDVI/FAPAR/PPI (10 m, daily from Oct 2016), Sentinel-1/2 time series and WorldCereal 2021 — but there is **no independent, operational, field-level yield product for Poland**. JRC MARS is a 10 km agro-meteorological/model system with country/regional yield forecasts, and GYGA is a model-based potential-yield benchmark. **EuroCrops does not cover Poland**, and AgMIP is a model-intercomparison network, not an observational yield archive.

### Cited Findings

| Product / URL | Variables | Space / time | Access / join |
|---|---|---|---|
| [Sentinel-2 L2A](https://dataspace.copernicus.eu/) | 10–60 m reflectance; derive NDVI, NDWI, red-edge indices, LAI/fAPAR/fCOVER with SNAP | 10 m; 2015–present, c. 5-day revisit | open Copernicus; CDSE/Planetary Computer/AWS; zonal stats by parcel/date |
| [Copernicus HR-VPP](https://custom-scripts.sentinel-hub.com/custom-scripts/copernicus_services/hrvpp) | NDVI, LAI, FAPAR, PPI daily; 10-daily seasonal trajectories; yearly phenology/productivity parameters | 10 m; daily from Oct 2016, EEA39 | Copernicus Land data policy; open; zonal time series by parcel |
| [ESA S2Toolbox LAI/FAPAR/FCOVER ATBD](https://step.esa.int/docs/extra/ATBD_S2ToolBox_V2.1.pdf) | LAI, FAPAR, FCOVER at 10 m (3 bands) or 20 m (8 bands) | Sentinel-2 acquisitions; 2015–present | open algorithm; run in SNAP/APEx; reproducible per parcel |
| [Sentinel-1](https://dataspace.copernicus.eu/) | C-band VV/VH backscatter, coherence; cloud-independent structure/soil signal | 10 m; 2014–present, 6–12 day | open Copernicus; zonal stats by parcel/date |
| Landsat 8/9 ([NASA](https://science.nasa.gov/mission/landsat-8/)) | 30 m optical; NDVI, phenology | 30 m; 2013–present, 16-day | open USGS; useful for pre-2016/longer history, coarse for small parcels |
| [Copernicus HRL Crop Types](https://land.copernicus.eu/en/products/high-resolution-layer-croplands/crop-types-2017-present-raster-10-m-europe-yearly) | crop type raster, 18 classes incl. wheat; confidence layer | 10 m; annual 2017–present, EEA38 | Copernicus open; DOI 10.2909/9db29b07-5968-4ce0-8351-1e356b3d7d47; zonal by parcel/year |
| [ESA WorldCereal 2021](https://esa-worldcereal.org/en/products/global-maps) | temporary crops, winter cereals, spring cereals, maize, irrigation; confidence | 10 m; 2021 only (more products planned by end 2026) | CC BY 4.0; Zenodo DOI 10.5281/zenodo.7875105; zonal by parcel |
| [JRC MARS AGRI4CAST data portal](https://agri4cast.jrc.ec.europa.eu/dataportal) | daily agro-meteorology at 10 km; 10-daily fAPAR 2002–2025; crop calendars NUTS0/NUTS1; harmonised sub-national crop statistics NUTS0–NUTS3 for wheat, barley, maize, sunflower, sugar beet | Europe; 1980–2025 for weather | free JRC data; join by grid cell/NUTS/year |
| [JRC MARS Atlas — crop monitoring](https://agri4cast.jrc.ec.europa.eu/mars-atlas/crop-monitoring) | crop development stage, relative soil moisture in root zone, precipitation around sowing/flowering/harvest, heat wave around flowering; winter wheat | gridded maps/graphs; current season + archive | free; visual/analysis, not parcel labels |
| [JRC MARS Bulletin](https://joint-research-centre.ec.europa.eu/monitoring-agricultural-resources-mars/jrc-mars-bulletin_en) | monthly crop condition and quantitative yield forecasts | EU/country/regional; monthly, archive since 2007 | free PDF; country/regional, not field |
| [Global Yield Gap Atlas — Poland](https://www.globalyieldgap.org/poland) | actual and potential wheat yield, yield gap, water productivity, climate zones, weather/soil/cropping-system data | country, climate zone, reference weather station; Poland | CC BY-NC-SA 4.0; commercial licence required; Excel download link currently HTTP 500 (2026-11-21) |
| [GYGA gridded yield-potential maps](https://doi.org/10.5281/zenodo.12209708) | 30-arc-second global maps of rainfed/irrigated wheat, maize, rice yield potential | 30 arcsec; static (2024 release) | open Zenodo; model-based, not observations |
| [EuroCrops v1](https://github.com/maja601/EuroCrops) / [EuroCrops v2.0](https://essd.copernicus.org/articles/18/4075/2026) | harmonised parcel crop declarations (HCAT), multi-year | EU; v2 covers 2008–2023, 18 paying agencies, 47 M parcels, 21 Mha | CC BY-SA 4.0 / JRC open data; **no Poland** |
| [Fields of the World — Poland](https://source.coop/ftw/harmonized-field-data) | crop-field polygons, field blocks, crop attribute where declared | Poland; 2025/2026 crop-field editions (10,653,830 features in the catalogue), 2025 field blocks (12,955,563) | “other” licence (ARiMR source); GeoParquet/PMTiles; spatial join |
| [GUS SATMIROL maps](https://geo.stat.gov.pl/app/cat/mapy?keyword=rolnictwo) | satellite crop area and winter-wheat yield/condition | gmina; 2022–2026 | public map; experimental; not independent of Sentinel-2 |

- **HRL Crop Types** is 10 m, annual 2017–present, with 18 crop classes; the validation report gives **F-score >85% at crop-group level (6 classes)** and **>80% at aggregation level (11 classes)**, validated for 2018 and 2021 — [CLMS validation report](https://land.copernicus.eu/en/technical-library/validation-report-croplands-2017-present/@@download/file). It maps “wheat” but not winter vs spring wheat.
- **WorldCereal 2021** is the only global 10 m seasonal crop product available now: temporary crops, winter cereals, spring cereals, maize and irrigation; “cereals” includes wheat, barley and rye, so it cannot separate wheat from barley — [WorldCereal global maps](https://esa-worldcereal.org/en/products/global-maps). More products are promised by end 2026.
- **HR-VPP** provides daily 10 m NDVI/LAI/FAPAR/PPI from October 2016, plus 10-daily seasonal trajectories and yearly phenology/productivity parameters — [Copernicus HR-VPP custom scripts](https://custom-scripts.sentinel-hub.com/custom-scripts/copernicus_services/hrvpp). This is the best open field-scale phenology product for 2016–2025.
- **S2Toolbox** gives LAI/FAPAR/FCOVER at 10 m (3-band) or 20 m (8-band); validation over crops is generally good, with LAI uncertainty increasing at high LAI — [S2Toolbox ATBD](https://step.esa.int/docs/extra/ATBD_S2ToolBox_V2.1.pdf).
- **JRC MARS** is not field-scale: daily weather is interpolated on a **10 × 10 km grid**, fAPAR is 10-daily, crop calendars are NUTS0/NUTS1, and yield forecasts are country/regional — [AGRI4CAST data portal](https://agri4cast.jrc.ec.europa.eu/dataportal). Its value is regional context, model forcing and phenology windows, not parcel labels.
- **GYGA Poland** gives actual and potential yields at country/climate-zone/weather-station level; the Poland page names IUNG-PIB agronomists and says the country information comes from Eurostat — [GYGA Poland](https://www.globalyieldgap.org/poland). Actual yield is statistical, potential yield is model-based, so it is a benchmark, not an independent observation.
- **EuroCrops has no Poland.** The v1 participating-country list includes Austria, Belgium, Czechia, Germany, Denmark, Estonia, Spain, France, Croatia, Lithuania, Latvia, Netherlands, Portugal, Romania, Sweden, Slovenia, Slovakia — not Poland — [EuroCrops GitHub](https://github.com/maja601/EuroCrops). EuroCrops v2.0 covers 18 paying agencies for 2008–2023 but its JRC coverage list (be2, be3, bg, cz, de4, dea, dk, ee, es, fi, fr, ie, iti1, nl, si, sk) also has no Poland — [JRC EuroCropsV2 FTP](https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/DRLL/EuroCropsV2/).
- **Fields of the World** provides ready-made Poland crop-field polygons for 2025/2026 and field blocks for 2025, sourced from ARiMR; the Poland collection is licensed “other”, while the global 2024/2025 product is CC BY 4.0 — [FTW harmonized field data](https://source.coop/ftw/harmonized-field-data), [FTW global data](https://source.coop/ftw/global-data).

### Inferences

- Use **HRL Crop Types** for a 2017–2025 crop mask/rotation proxy, **HR-VPP/Sentinel-1/2** for field-scale phenology (start/peak/end of season, heading-like transitions), and **WorldCereal 2021** as a one-year independent crop-presence check.
- Do **not** treat NDVI/LAI as yield labels without field calibration. They are useful as covariates or phenology proxies, but the relationship to grain yield is conditional on variety, N, disease and water.
- JRC MARS is useful for **regional water balance/heat stress context** and for checking whether the model’s seasonal pattern matches an independent agro-meteorological system; it cannot validate a parcel.
- GYGA is useful to **bound potential yield** and to compare the model’s potential-yield level, but not to validate spatial or interannual variation.
- EuroCrops and AgMIP should be dropped from the Poland validation plan; they do not provide Polish parcel observations or a Polish observational yield archive.

### Gaps

- No open, independent, field-level yield map for Poland. The closest are GUS SATMIROL (satellite-derived, experimental) and commercial yield monitors (restricted).
- WorldCereal is 2021-only; HRL validation is published for 2018/2021, with 2022 included in the product user manual but not a full independent validation; 2024/2025 accuracy is less certain.
- Sentinel-2 has cloud gaps and mixed pixels in small, fragmented parcels; Sentinel-1 has speckle and geometry effects; neither directly measures grain yield.
- GYGA’s Poland Excel download returned **HTTP 500** on 2026-11-21; the page itself is up, but the data may need a request to Wageningen/GYGA.
- EuroCrops cannot be used for Poland; a Poland addition would require a future ARiMR/GSA open-data release.
- AgMIP is a model intercomparison network, not an observational dataset; no Poland parcel yield observations were found there.

## 4. Where can we get sowing/harvest dates, crop rotation, nitrogen/fertiliser use, variety choice and field boundaries at field or gmina scale?

### Takeaway

**Field boundaries and 2025/2026 crop declarations are now open** through ARiMR’s LPIS/GSA geoportal (public since 11 Dec 2025; legal basis effective 5 Mar 2026), and Fields of the World republishes them as GeoParquet. **Historical crop rotation before 2025 is not open**: GSA layers exist only for 2025 and 2026; HRL Crop Types (2017–present) is the only annual open crop-type series, and EuroCrops has no Poland. **Sowing/harvest dates** are best from COBORU trial reports (site-level) and from Sentinel-1/2 or HR-VPP phenology (parcel-level); PEP725 adds ground BBCH observations but access is by email. **Field-level N and variety choice are not available**; only NUTS2 fertiliser statistics, farm-level FADN, COBORU trial management ranges and COBORU recommended-variety lists.

### Cited Findings

| Dataset / URL | What it gives | Space / time | Access / join |
|---|---|---|---|
| [ARiMR Geoportal — GSA declared crops](https://geoportal.arimr.gov.pl/) | declared crop, crop group, scheme, declared area, parcel geometry; no farmer ID | parcel; campaigns **2025 and 2026 only**; c. 10.7 M parcels/year | public, free, no registration; WFS `geoportal-w2.arimr.gov.pl/geoserver/gsa_public/wfs` (50,000 features/request); spatial join |
| [ARiMR LPIS](https://www.gov.pl/web/arimr/geoportal-arimr---serwis-z-danymi-przestrzennymi) | reference parcels, cadastral ID, maximum eligible area (MKO), land cover, TUZ, GAEC layers | parcel; **current state only**; 37,128,715 reference parcels, 13,131,953 MKO, 34,902,547 land-cover features | public; WFS `geoportal-w1.arimr.gov.pl/geoserver/lpis_public/wfs` (9,999 features/request); shapefiles by voivodeship |
| [Fields of the World — Poland](https://source.coop/ftw/harmonized-field-data) | crop-field polygons and field blocks, with declared crop where available | 2025/2026 crop fields; 2025 blocks | GeoParquet/PMTiles; “other” licence; spatial join |
| [Copernicus HRL Crop Types](https://land.copernicus.eu/en/products/high-resolution-layer-croplands/crop-types-2017-present-raster-10-m-europe-yearly) | annual crop type, incl. wheat; confidence layer | 10 m; 2017–present | open; zonal by parcel/year; rotation proxy with classification error |
| [COBORU WPDO reports](https://coboru.gov.pl/pl/publikacje) | per-site sowing, heading, wax, harvest; a1/a2; management table | trial sites; 2016–2025 (plus 2014/2015 PDFs; pre-2016 on request) | PDF; site-year; no coordinates |
| [PEP725](https://pep725.eu/dataset) | ground phenology, BBCH phases, incl. winter wheat heading/harvest; 16 M observations, 151 plants, 97 phases | Europe; long record, station-level; Poland via IMGW | data by email; API in development; sample CC BY 4.0; coverage uneven |
| [HR-VPP](https://custom-scripts.sentinel-hub.com/custom-scripts/copernicus_services/hrvpp) | NDVI/LAI/FAPAR/PPI daily; seasonal trajectories; phenology metrics | 10 m; Oct 2016–present | open; derive start/end/peak by parcel |
| [JRC MARS crop calendars](https://agri4cast.jrc.ec.europa.eu/download/dataportal_resources/static_data/cropcalendar.zip) | sowing/vegetative/ripening-harvest windows for wheat, maize, rice | NUTS0/NUTS1; static/updated | free; coarse seasonal windows, not field dates |
| [GUS BDL fertiliser subject P3410](https://bdl.stat.gov.pl/api/v1/subjects/P3410?format=json) / [P3532](https://bdl.stat.gov.pl/api/v1/subjects/P3532?format=json) | mineral fertiliser use per ha of agricultural land (new definition), N/P/K | NUTS2; 2020 and 2023 only | CC BY 4.0 API; not annual, not gmina, not field |
| [Polish FADN](https://fadn.pl/publikacje/wyniki-standardowe-2/wyniki-standardowe-srednie-wazone) | farm-level production, costs, inputs, fertiliser costs, subsidies; microdata include crop areas | farm; annual 2004–2024 | public aggregates; microdata on request; no addresses/field IDs |
| [COBORU WPDO Table 2](https://coboru.gov.pl/Publikacje_COBORU/Wyniki_PDO/WPDO_235_Zboza_ozime_2025.pdf) | trial conditions: soil value/complex, pH, forecrop, N/P/K mean/min/max, sowing density | trial series; annual | PDF; aggregate ranges, not per-site |
| [COBORU Listy Odmian Zalecanych (LOZ)](https://coboru.gov.pl/pl/publikacje) | recommended varieties by voivodeship | voivodeship; annual | PDF; recommendation, not farmer adoption |
| [COBORU variety register / descriptive lists](https://coboru.gov.pl/pl/publikacje) | registered varieties, traits, disease resistance, quality | national; annual | PDF/search; not field choice |

- **ARiMR opened LPIS and GSA publicly on 11 Dec 2025**, following the KSEP amendment; the legal obligation took effect **5 Mar 2026** — [ARiMR announcement](https://www.gov.pl/web/arimr/arimr-otwiera-dane-przestrzenne-ze-swoich-zasobow), [legal summary](https://gruntownie.eu/blog/geoportal-arimr-dzialka-rolna-uprawy-tuz-2026). The GSA layers contain declared crops and schemes but **no farmer, application or parcel identifier**; the LPIS layers carry the cadastral parcel ID — [fiboa PL data survey](https://github.com/fiboa/data-survey/blob/main/data/PL.md).
- **Only 2025 and 2026 GSA campaign layers are published**; there is no open historical GSA time series. LPIS is published as the **current state** and refreshed weekly; historical parcel boundaries are not in the public product — [fiboa PL data survey](https://github.com/fiboa/data-survey/blob/main/data/PL.md).
- **GSA feature counts and limits:** about 10.7 M parcels per campaign; the GSA WFS returns at most 50,000 features per request; LPIS WFS at most 9,999 — [fiboa PL data survey](https://github.com/fiboa/data-survey/blob/main/data/PL.md).
- **Fields of the World Poland** catalogue lists 10,653,830 crop-field features for the 2025/2026 editions and 12,955,563 field blocks for 2025, sourced from ARiMR; the collection licence is “other”, so check ARiMR’s terms before redistribution — [FTW harmonized field data](https://source.coop/ftw/harmonized-field-data).
- **COBORU is the best ground truth for sowing/heading/harvest dates** in the region: 2025 świętokrzyskie dates are available per site (Chroberz 2024-10-18 / 2025-05-26 / 2025-08-18; Modliszewice 2024-10-17 / 2025-06-01 / 2025-08-20; Słupia 2024-10-10 / 2025-05-28 / 2025-08-13) — [COBORU świętokrzyskie 2025](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf).
- **PEP725** has 16 M plant-phenological observations, 151 plants plus 91 cultivars, 97 BBCH phases, including winter wheat; the dataset page says direct downloads are currently unavailable and data must be requested by email, with an API under development; the sample is 2014–2017 Austria–Germany and CC BY 4.0 — [PEP725 dataset](https://pep725.eu/dataset). IMGW is a PEP725 partner, so Polish observations may exist, but coverage and crop-phase density are not guaranteed.
- **GUS BDL fertiliser data are not annual and not gmina.** The BDL subjects for mineral fertiliser use (new definition) have years 2020 and 2023 and level 3 (NUTS2) — [BDL subject P3410 metadata](https://bdl.stat.gov.pl/api/v1/subjects/P3410?format=json). This is too coarse for parcel N calibration.
- **FADN is the only farm-level management source**, but its unit is the farm, not the field; it has crop areas, production, input costs and subsidies, and microdata are request-only — [FADN 2024 standard results](http://fadn.pl/wp-content/uploads/2026/03/SR_2024_www.pdf).
- **COBORU management data are aggregate ranges.** Table 2 reports the percentage of trials by soil complex, pH class and forecrop, and N/P/K mean/min/max, but not the N rate at each site — [COBORU WPDO 235](https://coboru.gov.pl/Publikacje_COBORU/Wyniki_PDO/WPDO_235_Zboza_ozime_2025.pdf).
- **Variety choice is not observed at farm level.** COBORU publishes recommended varieties by voivodeship (LOZ) and descriptive lists, but these are recommendations/traits, not the varieties actually sown in Skalbmierz — [COBORU publications](https://coboru.gov.pl/pl/publikacje).

### Inferences

- For 2025–2026, a Skalbmierz parcel can be joined to **GSA crop declaration + LPIS geometry** directly; for 2017–2024, use **HRL Crop Types** as a rotation proxy, accepting classification error and the wheat/barley/rye confusion.
- There is no open way to reconstruct **historical crop rotation before 2017** at parcel level; even 2017–2024 relies on a classified raster, not farmer declarations. This is a major limitation for a rotation-sensitive model.
- Sowing/harvest dates can be derived at parcel scale from **Sentinel-1/2 or HR-VPP** (e.g. green-up, peak, senescence, harvest drop), but these are land-surface phenology metrics, not management dates. COBORU dates are true management observations at trial sites and should be used to validate the retrieval.
- For N, the practical options are: (i) FADN farm-level N/P/K costs/quantities (request), (ii) COBORU trial N ranges (aggregate), (iii) IUNG long-term trial treatments (site-specific, request), or (iv) a farmer survey. There is no open field-level N product.
- For variety, use COBORU LOZ/descriptive lists as a **prior on the varietal mix**, not as observed adoption; if variety matters, a local farmer survey is required.

### Gaps

- No open historical GSA before 2025; no open parcel-level crop rotation for 2015–2024; HRL is the only annual proxy and has classification error.
- LPIS is current-state only; historical field boundaries are not public.
- No field-level N, pesticide, tillage or variety data; FADN is farm-level and request-only; COBORU management is aggregate.
- PEP725’s Polish coverage and crop-phase density are unknown; access is by email and the API is not yet available.
- COBORU trial dates are not parcel dates and the trial fields are not geolocated.
- No open dataset of actual variety adoption by farm/gmina.
- A future parcel-level product is planned but not available now: **S2MUR** (System Satelitarnego Monitorowania Upraw Rolnych), run by KOWR with IUNG-PIB, is scheduled for completion on **31 Dec 2027** and promises parcel-level drought/yield-loss models and APIs — [KOWR S2MUR](https://www.gov.pl/web/kowr/system-satelitarnego-monitorowania-upraw-rolnych). Do not use it as a 2015–2025 source.

## 5. Which datasets are suitable for calibration vs independent validation, and what are the main selection/measurement biases?

### Takeaway

**COBORU PDO is calibration-grade for phenology and potential yield, but not for farmer yield**: it is a high-management, small-plot, variety-trial network, and its 2025 świętokrzyskie yields (101–132 dt/ha) are roughly 1.8–2.3× the national average (56.5 dt/ha). **Independent field-level validation is the binding constraint**: GUS BDL is NUTS2 aggregate, GUS SATMIROL is satellite-derived and not independent of Sentinel-2, FADN is farm-level/request-only, and commercial yield maps are restricted. The best independent checks available now are **ground phenology (PEP725/COBORU dates)**, **independent crop masks (HRL/WorldCereal)**, **regional statistics (GUS/Eurostat/JRC MARS)**, and **local COBORU holdout sites** — with explicit caveats.

### Cited Findings

| Dataset | Best role | Why | Main caveat |
|---|---|---|---|
| COBORU WPDO winter wheat, 2016–2025 (plus 2014–2015) | **Calibration** of phenology, potential yield, a1/a2 response; local holdout | true sowing/heading/wax/harvest dates; a1/a2 yields; grain moisture; disease/lodging; management table | high-management trial stations; small plots; variety mean; no field coordinates; no site-specific N; yields not farmer-representative |
| COBORU other crops / organic trials | Rotation/crop context; phenology generalisation | separate crop series; organic trials have no synthetic inputs | not winter wheat; different management; not parcel-level |
| IUNG long-term trials (Osiny, Grabów) | **Process calibration** of N/rotation/soil/water | long records, controlled treatments, soil and management metadata | single sites; not spatial; data access uncertain; high-input/controlled |
| Polish FADN 2004–2024 | **Management typology / economic plausibility**; possibly validation if microdata granted | farm-level production/costs/inputs, subsidies; representative of commercial farms; microdata include crop areas | farm-level only; no field IDs/addresses; >€4,000 SO; request-only; 2025 FSDN transition |
| GUS BDL NUTS2 yields (variable 4332) | **Regional bias/trend validation** | official, annual, consistent, CC BY 4.0 API | NUTS2 only; area-harvested denominator; no field variance |
| GUS SATMIROL gmina yields | **Spatial prior / pseudo-validation** | only open gmina-level yield product; 37 crops; 2022–2026 | experimental, satellite-derived; may share Sentinel-2 predictors; no bulk API; short record |
| Eurostat `apro_cpsh1` / `apro_cpnhr` | **Cross-check of national/regional yields** | independent official statistics; NUTS2; updated 2026-11-20 | aggregate; no field variance; national humidity definitions differ |
| JRC MARS agro-meteorology / fAPAR / crop calendars | **Independent environmental context / phenology windows** | 10 km daily weather 1980–2025; fAPAR 2002–2025; crop calendars | coarse; model-based; not field yield |
| GYGA Poland | **Potential-yield benchmark** | actual vs potential yield, climate zones, water productivity | model-based potential; country/climate-zone; CC BY-NC-SA; Excel link 500 |
| PEP725 | **Independent ground phenology validation** | true BBCH observations, independent of COBORU/remote sensing | data by email; Poland coverage uncertain; station, not parcel |
| HR-VPP / Sentinel-1/2 phenology | **Parcel-level phenology validation / covariates** | 10 m, daily/5-day, 2016–present; independent of COBORU | retrieval error; cloud/speckle; land-surface phenology ≠ management dates |
| HRL Crop Types / WorldCereal 2021 | **Independent crop mask/rotation check** | 10 m annual crop type; WorldCereal seasonal crop presence | classification error; wheat/barley/rye confusion; WorldCereal 2021 only |
| Commercial yield maps (John Deere, Climate FieldView, Trimble) | **True field-level validation** | actual machine yield maps, field-scale | proprietary; farmer-by-farmer permission; convenience sample; calibration/measurement error |
| [EuroCrops](https://github.com/maja601/EuroCrops) / [AgMIP](https://agmip.org/) | **Not usable for Poland** | no Polish parcel data / model ensemble, not observations | do not use as validation |

- **COBORU trial yields vs national average:** 2025 świętokrzyskie a1/a2 yields were 121.9/131.9 (Słupia), 101.0/110.9 (Modliszewice) and 117.9/131.6 dt/ha (Chroberz) — [COBORU świętokrzyskie 2025](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf). The GUS national winter-wheat yield was **56.5 dt/ha in 2025** and the 2026 preliminary estimate is **52.8 dt/ha** — [GUS 2025 final estimate](https://publikacje.new.stat.gov.pl/file/196943/download?token=xVyfu3Ly), [GUS 2026 preliminary](https://publikacje.new.stat.gov.pl/file/229041/download?token=qVAgW742). The trial/national ratio is therefore c. 1.8–2.3, not a small bias.
- **a2 is not farmer practice:** it includes increased N, fungicides and growth regulators; a1 is the average level — [COBORU WWPO 2026](https://coboru.gov.pl/Publikacje_COBORU/Wstepne_wyniki_PDO/WWPO_PO_zboza_ozime_2026.pdf). Pooling a1/a2 into one “trial mean” mixes two management systems.
- **Grain moisture is measured, but the yield standard is unclear:** the 2025 świętokrzyskie table gives harvest moisture of 7.4–10.1% and yields of 101–132 dt/ha; no 14% standardisation note was found in the extracted text — [COBORU świętokrzyskie 2025](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf). If the model outputs 14%-moisture yield, this is a measurement mismatch to resolve before calibration.
- **GUS BDL is NUTS2, not gmina:** variable 4332 is published at region/voivodeship (NUTS2) level; a 2025 query returns 16 voivodeship records — [BDL API](https://bdl.stat.gov.pl/api/v1/data/by-variable/4332?format=json&unit-level=2&year=2025). Using it as if it were a gmina observation would pseudo-replicate the same value across many parcels and understate uncertainty.
- **SATMIROL is satellite-derived and experimental:** the GUS Geostatistical Portal describes annual experimental satellite estimates for 37 crops and yield/condition for winter wheat, winter rape and maize, 2022–2026 — [GUS Geostatistical Portal](https://geo.stat.gov.pl/app/cat/mapy?keyword=rolnictwo). It is not an independent ground survey, and if the parcel model uses Sentinel-2, it is not independent of the predictors.
- **FADN is commercial-farm accounting:** the field of observation is farms above €4,000 SO; microdata are request-only and anonymised, with no addresses — [FADN 2024 standard results](http://fadn.pl/wp-content/uploads/2026/03/SR_2024_www.pdf). It cannot validate a single gmina parcel and may underrepresent small farms.
- **FADN/FSDN change:** from reporting year 2025 the network becomes FSDN, with the FADN framework until 2024 — [RI/CC 1750](https://fadn.pl/wp-content/uploads/2025/02/RICC-1750-Standard-Results-v-February-2025.pdf). Any 2025–2026 FADN comparison is transitional/provisional.
- **HRL/WorldCereal errors:** HRL Crop Types has F-score >85% at crop-group level and >80% at aggregation, validated for 2018/2021 — [CLMS validation](https://land.copernicus.eu/en/technical-library/validation-report-croplands-2017-present/@@download/file). WorldCereal groups wheat, barley and rye as “cereals”, so it cannot validate a wheat-specific mask — [WorldCereal](https://esa-worldcereal.org/en/products/global-maps).
- **GYGA is a benchmark, not an observation:** actual yield is statistical, potential yield is model-based; the Poland page says the country information comes from Eurostat and names IUNG-PIB agronomists — [GYGA Poland](https://www.globalyieldgap.org/poland). The Excel download returned HTTP 500 on 2026-11-21.
- **EuroCrops/AgMIP are not Polish validation sources:** EuroCrops has no Poland — [EuroCrops GitHub](https://github.com/maja601/EuroCrops); AgMIP is a model intercomparison network, not a field data archive — [AgMIP](https://agmip.org/).

**Main biases to report explicitly**

- **Selection bias (sites):** COBORU stations are chosen for variety testing, are high-management/high-fertility, and a2 adds N, fungicides and growth regulators; they are not a random sample of Skalbmierz fields — [COBORU WWPO 2026](https://coboru.gov.pl/Publikacje_COBORU/Wstepne_wyniki_PDO/WWPO_PO_zboza_ozime_2026.pdf). FADN covers commercial farms above €4,000 SO, not small farms — [FADN 2024](http://fadn.pl/wp-content/uploads/2026/03/SR_2024_www.pdf). Commercial yield maps are a farmer-by-farmer convenience sample.
- **Measurement bias (plots/yield):** COBORU yields are small-plot, variety-mean values with measured harvest moisture (7–10% in 2025), and the 14%-moisture standard is not explicit in the extracted table — [COBORU świętokrzyskie 2025](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf). Yield monitors have their own calibration, lag and grain-flow errors.
- **Aggregation bias:** GUS BDL yields are NUTS2 — [BDL API](https://bdl.stat.gov.pl/api/v1/data/by-variable/4332?format=json&unit-level=2&year=2025); SATMIROL is gmina — [GUS Geostatistical Portal](https://geo.stat.gov.pl/app/cat/mapy?keyword=rolnictwo); JRC MARS is 10 km — [AGRI4CAST](https://agri4cast.jrc.ec.europa.eu/dataportal). None resolves a field.
- **Circularity:** SATMIROL is satellite-derived and may share Sentinel-2 predictors with the parcel model; IUNG SMSR uses a climatic water balance and soil-retention categories, conceptually similar to an FAO-56 bucket, so it is not an independent water-stress validation — [SATMIROL](https://stat.gov.pl/statystyki-eksperymentalne/gospostrateg/satmirol-satelitarna-identyfikacja-i-monitorowanie-upraw-na-potrzeby-statystyki-rolnictwa/), [SMSR](https://susza.iung.pulawy.pl/).
- **Temporal bias:** GSA is 2025/2026 only — [fiboa PL](https://github.com/fiboa/data-survey/blob/main/data/PL.md); WorldCereal is 2021 only — [WorldCereal](https://esa-worldcereal.org/en/products/global-maps); HRL validation is 2018/2021 — [CLMS validation](https://land.copernicus.eu/en/technical-library/validation-report-croplands-2017-present/@@download/file). A 2015–2025 validation cannot be built from these alone.

### Inferences

- **Calibration:** COBORU 2016–2020 for phenology/potential yield, with a1 and a2 separate; IUNG long-term trials for N/rotation/soil response; FADN microdata (if granted) for management typology. Do not calibrate a farmer-yield model on a2 trial yields.
- **Testing:** COBORU 2021–2025 (site-level holdout), with Chroberz/Modliszewice/Słupia as a local holdout if they were not used in calibration. This is still the same trial network, so it tests temporal transfer, not spatial transfer to Skalbmierz farms.
- **Independent validation:** GUS BDL NUTS2 / Eurostat for regional bias and trend; GUS SATMIROL for gmina spatial pattern with a “satellite-derived, not ground truth” flag; PEP725/HR-VPP for phenology; HRL/WorldCereal for crop mask/rotation; commercial yield maps only if a farmer collaboration is available.
- **The model’s poor COBORU skill is consistent with the biases:** trial sites are high-fertility, high-management, often deep-soil/loess or alluvial sites; water is rarely the main limit; a2 removes disease/lodging constraints. A water-driven FAO-56/SWAP model should not be expected to explain trial yield variation unless soil, groundwater and management are much better constrained.
- **Best pragmatic validation design for Skalbmierz:** (i) map 2025/2026 winter-wheat parcels from GSA; (ii) extract HR-VPP/S2 phenology and compare to Chroberz/Słupia dates; (iii) compare model yield to GUS SATMIROL gmina and GUS NUTS2, not as point truth but as bounds; (iv) seek 5–20 farmer yield maps/field records for true field validation; (v) report the selection/measurement biases explicitly.
- **What not to do:** do not use EuroCrops, AgMIP, GYGA or WorldCereal as if they were parcel yield observations; do not treat GUS NUTS2 as gmina data; do not pool a1/a2; do not ignore grain moisture.

### Gaps

- No true field-level, multi-year yield observations for Skalbmierz; the closest open data are trial sites (Chroberz c. 16–18 km) and gmina satellite estimates (2022–2026).
- No independent field-level management data (N, variety, tillage, sowing date) for the same parcels; FADN is farm-level and request-only.
- Commercial yield-monitor data are the most promising true validation source but are proprietary and require farmer cooperation; no open catalogue or sample was found.
- GUS SATMIROL is not independent of Sentinel-2 and has no documented bulk API; its 2022–2026 record is short for climate variability.
- PEP725 Polish coverage, crop-phase density and access delay are unknown; the API is not yet available.
- COBORU has no trial-field coordinates or site-specific N; its pre-2016 series is incomplete online; its yields’ moisture standard is not explicit in the extracted table.
- GYGA’s Poland Excel download is currently broken (HTTP 500), and its licence is non-commercial; it is a benchmark, not a validation dataset.
- No open historical GSA before 2025 and no open parcel-level rotation before 2017; HRL is the only annual proxy and has wheat/barley/rye confusion.

### Practical source shortlist for the Skalbmierz model

1. **Calibration/phenology:** COBORU WPDO winter wheat 2014–2025, especially the świętokrzyskie regional reports and the local sites Chroberz/Słupia/Modliszewice; re-parse moisture, height, 1000-grain weight, lodging and disease.
2. **Regional validation:** GUS BDL variable 4332 (NUTS2, CC BY 4.0 API) and Eurostat `apro_cpnhr` (NUTS2).
3. **Gmina spatial prior:** GUS SATMIROL/Geostatistical Portal 2022–2026, with a “satellite-derived/experimental” flag.
4. **Parcel phenology:** Copernicus HR-VPP LAI/NDVI 10 m daily from Oct 2016; Sentinel-1/2 time series; validate against COBORU dates.
5. **Crop mask/rotation:** Copernicus HRL Crop Types 2017–present; ARiMR GSA 2025/2026; Fields of the World Poland 2025/2026; WorldCereal 2021 as a one-year check.
6. **Management context:** FADN standard results and, if granted, microdata; IUNG long-term trials/GLTEN-BonaRes metadata; IUNG SMSR gmina drought/KBW.
7. **True field validation:** farmer yield maps / commercial telemetry, only via explicit collaboration; otherwise state that independent field-level validation is unavailable.
