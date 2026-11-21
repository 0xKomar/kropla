# Drainage, melioration and water-retention datasets for a per-parcel model in Poland

*Scope: test area gmina Skalbmierz (powiat kazimierski, świętokrzyskie; loess, deep water table, former Russian partition) and drained lowlands (Wielkopolska, Pomerania, Lower Silesia/Lubusz). Research date 2026-11-21. Links were opened or status-checked on that date unless marked otherwise. `[JS]` means the page is JavaScript-heavy and could not be fully read as text; access status is then flagged as unverified.*

**Access legend:** **OPEN** = direct download, no registration. **OPEN+REG** = free registration or request form. **REQUEST** = written application to the institution; may involve a fee, agreement or waiting time. **NC** = non-commercial licence. **RESTRICTED** = not publicly available. **PARTIAL** = some layers open, others restricted.

## 1. What drainage/melioration data exist — and which are public vs request-only?

### Takeaway
The authoritative register of ditches, subsurface drains, weirs and ditch profiles is held by Wody Polskie and is request-only; the open national stack is BDOT10k SWRM (ditch lines), MPHP10k (hydrography and catchments), NMT 1 m (terrain) and EGiB/ULDK (parcels and land use). No comprehensive open national dataset maps tile drains or the full set of drainage structures.

### Cited Findings

| Dataset | Access | URL / endpoint | Variables | Coverage, resolution, time | How it supports the model |
|---|---|---|---|---|---|
| **Wody Polskie drainage inventory** (inwentaryzacja urządzeń melioracji wodnych) | **REQUEST** | [Project page](https://www.gov.pl/web/wody-polskie/inwentaryzacja-urzadzen-melioracji-wodnych-oraz-gruntow-zmeliorowanych-na-terenie-wybranych-zarzadow-zlewni-panstwowego-gospodarstwa-wodnego-wody-polskie) | Ditch lines, subsurface drain lines ("sączki drenarskie"), structures (weirs, culverts), longitudinal ditch profiles, technical-condition assessment, 5 cm orthophoto, areas of beneficial influence | 15 Zarządy Zlewni; rural and mixed rural gminas; project 2024–2025, completion declared 31 Dec 2025 | Primary source for drain lines, ditch cross-sections and weir crests; depth/spacing may require the detailed operaty; request GeoPackage/Shapefile |
| **Wody Polskie SIGW data sharing** | **REQUEST**, some **OPEN** layers | [SIGW page](https://www.gov.pl/web/wody-polskie/udostepnianie-danych-z-systemu-informacyjnego-gospodarowania-wodami) | JCW, flood-risk maps, PGW boundaries; open layers plus request forms | National | Route for requesting melioration extracts; not a public melioration WMS |
| **BDOT10k, class SWRM** (rów melioracyjny) | **OPEN** | [Geoportal BDOT10k](https://www.geoportal.gov.pl/pl/dane/baza-danych-obiektow-topograficznych-bdot10k/); [class list](https://www.wodgik.katowice.pl/www/pobierz/wykaz_BDOT10k.pdf) | Ditch centre lines; SWRM01 = ditch collecting (zbiorczy), SWRM02 = ordinary ditch (zwykły); no dedicated tile-drain or weir class | Poland; 1:10,000; current, updated periodically | Open ditch network; use as labels/seeds for LiDAR ditch detection and as the geometry for ditch-storage calculations |
| **BDOT10k, classes PT / PTWP** | **OPEN** | [Geoportal BDOT10k](https://www.geoportal.gov.pl/pl/dane/baza-danych-obiektow-topograficznych-bdot10k/) | Land cover (PT) and water bodies (PTWP): ponds, lakes, rivers, other water bodies | Poland; 1:10,000; current | Pond/water-body and land-cover context; not a drainage or water-table layer |
| **MPHP10k** (Mapa Podziału Hydrograficznego Polski) | **OPEN**, CC BY 4.0 | [dane.gov.pl dataset 2167](https://dane.gov.pl/pl/dataset/2167,mapa-podzialu-hydrograficznego-polski-w-skali-110) | Hydrographic network, river/lake identifiers, catchment and water-divide boundaries | Poland plus transboundary Odra/Vistula fragments; 1:10,000; version modified 2023-12-15; WMS resource listed | Catchment boundaries, upstream area, routing context; not a drainage-device register |
| **NMT** (Numeryczny Model Terenu) | **OPEN** | [Geoportal NMT](https://www.geoportal.gov.pl/pl/dane/numeryczny-model-terenu-nmt/) | Bare-earth elevation; derived slope, TWI, depth-to-water index, sink depth, ditch cross-sections, pond storage | Poland; primary 1 m grid, alternative 5 m; ALS; tiles from 2000–2019 and 2018+ | Primary open dataset for ditches, depressions, ponds and ditch capacity; not for tile drains |
| **ULDK** (parcel locator) | **OPEN** | [ULDK](https://uldk.gugik.gov.pl/) | Parcel geometry (WKB), parcel ID; not a reliable land-use source | All Polish parcels; current | Parcel geometry for joining model results |
| **EGiB / KIEG / WFS** | **OPEN/PARTIAL** | [EGiB page](https://www.geoportal.gov.pl/pl/dane/ewidencja-gruntow-i-budynkow-egib/); [KIEG WMS](https://integracja.gugik.gov.pl/cgi-bin/KrajowaIntegracjaEwidencjiGruntow); [EGiB WFS](https://mapy.geoportal.gov.pl/wss/service/PZGIK/EGIB/WFS/UslugaZbiorcza) | Parcels, buildings, land-use class (użytki gruntowe), class contours; owner data restricted | Poland; 385 maintaining entities; current; bulk GeoParquet/GPKG via "Dane powiatowe" since 2025/2026 | Parcel land use and boundaries; not crop type; land-use layers absent in some powiaty |
| **Soil-agricultural map 1:5,000** (mapa glebowo-rolnicza) | **REQUEST** | No single national endpoint; powiat geodetic office (PODGiK) or voivodeship marshal's office | Soil type, texture, peat/organic soils, agricultural suitability complex, parent material | Local sheets; 1:5,000 | Stratify parcels by soil/peat; validate 250 m SoilGrids; identify wet valley floors |
| **PIG-PIB MHP 1:50k and PSH wells** | **REQUEST** [JS] | [PSH data page](https://www.pgi.gov.pl/psh/dane-hydrogeologiczne-psh.html); [PSH main](https://www.pgi.gov.pl/psh.html) | MHP first aquifer (PPW-WH): depth to water table, water-table contours, flow directions; PSH wells: groundwater-level time series | Poland; MHP 1:50,000; PSH point network | Lower boundary and initial groundwater table for SWAP; regional validation, not field-scale calibration |
| **GIS Mokradła Polski** (ITP-PIB) | **REQUEST** | [bagna.pl description](https://bagna.pl/wiedza/ochrona-torfowisk/321-system-gis-mokradla); [ITP-PIB system](https://www.itp.edu.pl/GIS_mokradla/) [JS, intermittently unavailable] | Wetland/peatland vector layers and descriptive database | Poland; national wetland/peatland coverage | Peatland/wetland extent and type for rewetting scenarios; not water-table time series |
| **Historical German/Polish maps** | **NC / REQUEST** | [Mapster](http://igrek.amzp.pl); [mapywig](http://mapywig.org); [szukajwarchiwach](https://www.szukajwarchiwach.gov.pl); [IH PAN pastmaps](https://atlas.ihpan.edu.pl/pastmaps/) | Pre-drainage ditches, wetlands, ponds, old channels, mill ponds; Messtischblatt 1:25k, KDR 1:100k, WIG 1:25k/1:100k, Mapa Kwatermistrzostwa 1843 | Poland/Central Europe; 1:25,000–1:100,000; 1843–1945 | Restoration targets and historic drainage layout; georeferencing error is tens of metres, so not calibration data |
| **OpenStreetMap ditches/weirs** | **OPEN**, ODbL | [OSM](https://www.openstreetmap.org) | `waterway=ditch`, `waterway=drain`, `waterway=weir`; volunteer-mapped | Global; coverage in rural Poland is incomplete | Supplementary ditch/structure inventory where BDOT10k is incomplete; not authoritative |

Additional verified details:

- The Wody Polskie inventory project explicitly lists **subsurface drain lines ("sączki drenarskie")**, ditch profiles, structures, a **5 cm orthophoto** and an assessment of technical condition among its outputs; it covers **15 Zarządy Zlewni**, including **Kielce and Sandomierz** (the wider Skalbmierz region) and **Poznań, Leszno, Gorzów Wielkopolski, Koszalin, Opole and Zielona Góra** (the main drained lowlands) — [Wody Polskie project page](https://www.gov.pl/web/wody-polskie/inwentaryzacja-urzadzen-melioracji-wodnych-oraz-gruntow-zmeliorowanych-na-terenie-wybranych-zarzadow-zlewni-panstwowego-gospodarstwa-wodnego-wody-polskie).
- Vector access to the melioration register requires an application; the Wody Polskie QGIS presentation names "sączki drenarskie" as an example layer and states that vector delivery requires a request — [QGIS Poland 2025 presentation, PDF](https://www.qgis.pl/spotkania/2025/prezentacje/1_04_Mateusz_Nowakowski_Dane_w_zasobach_Wod_Polskich.pdf).
- The register is a public record open to inspection, but it is not published as a bulk open dataset; SIGW distinguishes "open data" from "data on request" — [SIGW page](https://www.gov.pl/web/wody-polskie/udostepnianie-danych-z-systemu-informacyjnego-gospodarowania-wodami).
- BDOT10k contains about **60 million objects** and has been free for any use since **31 July 2020**; the SWRM class is split into **SWRM01 (ditch collecting)** and **SWRM02 (ordinary ditch)** — [Geoportal BDOT10k](https://www.geoportal.gov.pl/pl/dane/baza-danych-obiektow-topograficznych-bdot10k/); [class list](https://www.wodgik.katowice.pl/www/pobierz/wykaz_BDOT10k.pdf).
- MPHP10k is **CC BY 4.0**, in PUWG 1992, and the dane.gov.pl metadata record was last modified **2023-12-15** — [dane.gov.pl API record](https://api.dane.gov.pl/1.4/datasets/2167).
- NMT is free for any use and can be downloaded as 1 m or 5 m grids; WMS/WMTS/WCS/WFS endpoints are published — [Geoportal NMT](https://www.geoportal.gov.pl/pl/dane/numeryczny-model-terenu-nmt/).
- EGiB is maintained by **385 entities** (starosts and five gminas); KIEG is a single WMS for the whole country; a national **WFS** and bulk **GeoParquet/GPKG** packages were added in 2025/2026. Land-use ("użytki gruntowe") layers exist but are not complete in all powiaty — [EGiB page](https://www.geoportal.gov.pl/pl/dane/ewidencja-gruntow-i-budynkow-egib/).
- ULDK returns parcel geometry and attributes, and may fall back to LPIS geometry where powiat EGiB vector coverage is missing; it does **not** provide crop declarations — [EGiB page](https://www.geoportal.gov.pl/pl/dane/ewidencja-gruntow-i-budynkow-egib/).
- Mapster holds **11,296 Messtischblatt 1:25,000 sheets (181.33 GB)** and **2,821 KDR 1:100,000 sheets (65.62 GB)**, for non-commercial use — [Mapster](http://igrek.amzp.pl).
- mapywig.org is split into Polish and English subsites and distributes scans, not georeferenced layers — [mapywig](http://mapywig.org).
- The Polish State Archives (`szukajwarchiwach.gov.pl`) hold fonds of drainage cooperatives and melioration offices; useful search terms are **"Wassergenossenschaft"**, **"Meliorationsbauamt"**, **"Wasserbuch"** and **"spółka wodna"**. Most files are not digitised and must be ordered in the reading room — [szukajwarchiwach](https://www.szukajwarchiwach.gov.pl). Wody Polskie also inherited the former WZMiUW drainage archives, held at the Zarządy Zlewni (request).
- The IH PAN pastmaps portal covers the **Mapa Kwatermistrzostwa 1843**. Skalbmierz was in the Russian partition, so the Kwatermistrzostwa and WIG maps are the primary historical sources; the German Messtischblatt series is not the main source there — [IH PAN pastmaps](https://atlas.ihpan.edu.pl/pastmaps/).

### Inferences

- The minimum open drainage stack for a parcel model is **BDOT10k SWRM + NMT 1 m + MPHP10k + EGiB/ULDK**; it gives ditch lines, terrain, catchment context and parcels, but not tile drains or weirs.
- For any claim about controlled drainage in the lowlands, the **Wody Polskie register is the gating dataset**: without drain depth/spacing and weir crest, SWAP/DRAINMOD can only be run in scenario mode with assumed parameters.
- Skalbmierz is loess with a deep regional water table and no German-era drainage records; tile drainage is likely rare, so the realistic local retention levers are **field ponds, ditches, depressions, erosion-control structures and soil organic matter**, not controlled drainage. The Wody Polskie Kielce/Sandomierz extract is still useful for ditch lines, structures and the 5 cm orthophoto.
- The lowland test gminas are well covered by the inventory (Poznań, Leszno, Gorzów, Koszalin, Opole, Zielona Góra), so requests should be sent early; the project finished at the end of 2025 but no public download was found as of 2026-11-21.
- If the Wody Polskie extract lacks drain depth/spacing, the county starostwo's **operaty melioracyjne** (detailed drainage designs) and the local **spółka wodna** records are the next place to ask; they are not centralised.
- Historical maps are best used to answer "where was the pre-drainage wet ground?" and to prioritise rewetting/pond restoration, not to calibrate a hydrological model.
- For land use, use **EGiB użytki** where complete, otherwise **BDOT10k PT** or **CLC**; there is no open Polish parcel-level crop dataset (LPIS is restricted; EuroCropsV2 does not cover Poland — see §3).

### Gaps

- No public WMS, GeoPackage or bulk download of the Wody Polskie melioration register was found; access is by written request at the Zarząd Zlewni, and the scope of what is released (full profiles, orthophoto, drain lines) is not guaranteed.
- No open national layer of the full set of drainage structures (weirs, culverts, gates) exists; BDOT10k SWRM contains ditch lines only. BDOT500 may contain isolated engineering objects locally, but it is not a drainage register and its coverage/attributes vary by powiat.
- PIG-PIB MHP/PSH has no bulk open API that could be verified; the pages are JavaScript-heavy and request/registration status should be confirmed directly.
- EGiB land-use layers are incomplete in some powiaty; owner data are restricted.
- LPIS/ARiMR parcel crop declarations are not open; EuroCropsV2 covers 12 member states but not Poland.
- County "operaty melioracyjne" (detailed drainage designs) and water-cooperative records are dispersed in starostwo/spółka wodna archives and are not catalogued in a national dataset.

## 2. What field experiments and monitoring data exist on controlled drainage, ditches, drains, water tables and retention?

### Takeaway
Poland has a small but directly relevant evidence base: DRAINMOD studies in central Poland/Wielkopolska (Sojka et al. 2019, 2020; Kęsicka et al. 2023) and a six-system agro-hydro-meteorological monitoring network (AgHMM/INOMEL). These provide calibration-grade groundwater-table, outflow and ditch-level data, but the raw series are request-only and no open Polish data paper was found. Europe's strongest methodological analogue is de Wit et al. 2024 (SWAP, Netherlands); no separate open data DOI was found, while Rodríguez-Lache et al. 2025 provides an open SWAP notebook but is scenario-based.

### Cited Findings

| Study / dataset | Access | URL / DOI | Site and period | Variables | Calibration/validation value |
|---|---|---|---|---|---|
| **Sojka et al. 2019**, *Sustainability* 11(15):4201 | Paper **OPEN**; raw data **REQUEST** | [DOI 10.3390/su11154201](https://doi.org/10.3390/su11154201) | Central Poland; DRAINMOD; years 2014 (average), 2017 (wet), 2018 (dry); drain spacing 7 and 14 m; initial GWT 0.4, 0.6, 0.8 m; CD start 1/15 March, 1/15 April | Groundwater table (GWT), subsurface outflow, surface runoff; CD vs free drainage | Best Polish source for CD response: GWT rise **10–33 cm** (7 m spacing) and **10–41 cm** (14 m); outflow reduction about **80%** when outflow is blocked on 1 March, **8–50%** when delayed |
| **Sojka et al. 2020**, *Agronomy* 10(5):625 | Paper **OPEN**; data **REQUEST** | [DOI 10.3390/agronomy10050625](https://doi.org/10.3390/agronomy10050625) | Central-western Poland; DRAINMOD; RCP4.5; 2021–2050 and 2071–2100; 7/14 m spacing; same initial GWT and CD dates | GWT, drainage outflow, surface runoff under climate scenarios | Climate-sensitivity of CD; shows how starting date and initial GWT change effectiveness |
| **Kęsicka et al. 2023**, *Water* 15:1814 | Paper **OPEN** CC BY; data **REQUEST** | [DOI 10.3390/w15101814](https://doi.org/10.3390/w15101814) | Wielkopolska; field GWT monitoring 2019–2020; DRAINMOD calibrated and validated; simulations for 10 dry/wet/normal years 1961–2020; 36 CD and 9 FD combinations | GWT, drainage outflow, surface runoff, NO3-N concentration and load | Direct calibration/validation case; CD retained up to **22 kg NO3-N/ha**; useful for both hydrology and water quality |
| **Kęsicka et al. 2023**, *Applied Sciences* 13:9077 | Paper **OPEN** CC BY; data **REQUEST** | [DOI 10.3390/app13169077](https://doi.org/10.3390/app13169077) | Wielkopolska; DRAINMOD; 108 CD and 27 FD combinations; SSP370 climate scenarios | GWT, drainage outflow, surface runoff, N and P reduction | Scenario envelope for CD under climate change; earliest CD start (1 March) most effective; outflow may increase in wet years |
| **Kanecka-Geszke et al. 2022**, *J. Water Land Dev.* (AgHMM/INOMEL) | Paper **OPEN**; data **REQUEST** from ITP-PIB | [DOI 10.24425/jwld.2021.139037](https://doi.org/10.24425/jwld.2021.139037) | Six melioration systems in Poland; vegetation seasons; project INOMEL | Daily/weekly soil moisture 0–60 cm, GWT at quarters, ditch water levels at dams, flow in watercourses, meteorology; UAV and Sentinel observations | The only Polish monitoring system found that combines **GWT + ditch water level at dams + flow + soil moisture** across multiple systems; strongest calibration target for weir operation if data are released |
| **Bajkowski et al. 2024**, *J. Water Land Dev.* 61:86–95 | Paper **OPEN**; data **REQUEST** | [DOI 10.24425/jwld.2024.150263](https://doi.org/10.24425/jwld.2024.150263) | Retention ditch system (R-E ditch and branches), pre/post modernisation | Ditch geometry, longitudinal slopes, cross-sections, weir heights, dead/usable/geometric storage | Ditch-storage validation: dead storage **2% → 1%**, usable storage **23% → 41%**, total utilisation **25% → 42%** after replacing one fixed structure with seven adjustable/crest structures |
| **de Wit et al. 2024**, *J. Hydrology* 628:130432 | Paper **OPEN**; separate data DOI **not found** | [DOI 10.1016/j.jhydrol.2023.130432](https://doi.org/10.1016/j.jhydrol.2023.130432); [open copy](https://edepot.wur.nl/645842) | Four Dutch sandy fields; at least five years of measurements; SWAP calibrated with PEST; controlled drainage with subirrigation (CD-SI) | GWT, soil moisture, crop water use, drain/subirrigation volumes | Best European SWAP CD-SI calibration analogue; shows large dry-year crop-water benefits; data access must be requested from authors |
| **Rodríguez-Lache et al. 2025**, *Agric. Water Manag.* 322:109973 + Zenodo notebook | Notebook **OPEN** CC BY 4.0 | [DOI 10.1016/j.agwat.2025.109973](https://doi.org/10.1016/j.agwat.2025.109973); [Zenodo 17721827](https://doi.org/10.5281/zenodo.17721827) | Exploratory scenario analysis with SWAP; tile-drained fields | SWAP model setup and scenarios for controlled drainage | Reproducible SWAP CD template; **not** a field calibration dataset |
| **ITP-PIB 2022**, "Retencja na gruntach zmeliorowanych" | **OPEN** PDF | [PDF](https://www.kpodr.pl/wp-content/uploads/2023/11/Retencja-na-gruntach-zmeliorowanych.pdf) | Poland; review and synthesis | Drained area, reconstruction needs, peatland degradation, SOM-water retention rule | Context and planning numbers: **44%** of farmland drained, **23%** of drained land needs rebuilding/modernisation, **4.0 M ha** arable + **0.4 M ha** grassland with tile drainage; **+1% SOM ≈ +10 mm** water in 0–30 cm |

Additional verified details:

- Sojka et al. 2019 used DRAINMOD with **7 and 14 m** drain spacing, initial GWT of **40, 60 and 80 cm** below surface, and CD start dates of **1 and 15 March and 1 and 15 April**; the ~80% outflow reduction applies to blocking on 1 March, and the effect falls to **8–50%** with later blocking — [DOI 10.3390/su11154201](https://doi.org/10.3390/su11154201).
- Kęsicka et al. 2023 calibrated and validated DRAINMOD against **2019–2020** field GWT monitoring in Wielkopolska, then ran **36 CD and 9 FD** combinations for **10 years between 1961 and 2020**; the CD case retained up to **22 kg NO3-N/ha** — [DOI 10.3390/w15101814](https://doi.org/10.3390/w15101814).
- The AgHMM system measured soil moisture in the **0–60 cm** profile, groundwater levels at quarters and testing points, water levels in ditches and at dam structures, and flow in watercourses; it was supplemented by **7-day weather forecasts**, UAV and Sentinel observations — [DOI 10.24425/jwld.2021.139037](https://doi.org/10.24425/jwld.2021.139037).
- Bajkowski et al. 2024 replaced one fixed concrete structure with **seven** new damming structures (four plastic adjustable weirs, two permanent crest weirs, one disc regulator in a culvert), which raised usable storage from **23% to 41%** of geometric storage and total utilisation from **25% to 42%** — [DOI 10.24425/jwld.2024.150263](https://doi.org/10.24425/jwld.2024.150263).
- ITP-PIB reports **4.4 M ha** of wetlands (about **14%** of Poland), of which **30%** are peatlands; practically **100%** of Polish peatlands show drainage traces and about **80%** are significantly degraded; of **1.3 M ha** of peatlands only **202,000 ha (15%)** are living peatlands — [ITP-PIB PDF](https://www.kpodr.pl/wp-content/uploads/2023/11/Retencja-na-gruntach-zmeliorowanych.pdf).
- The same report states the rule: an increase of soil organic matter by **1%** raises retention in the **0–30 cm** layer by **10 mm**, i.e. **100 m³/ha** — [ITP-PIB PDF](https://www.kpodr.pl/wp-content/uploads/2023/11/Retencja-na-gruntach-zmeliorowanych.pdf).

### Inferences

- For a drained lowland gmina, the defensible calibration targets are the **Sojka/Kęsicka GWT and outflow ranges** and, if released, the **AgHMM ditch water levels and flows**. A model without those data should be labelled "scenario/exploratory", not "calibrated".
- A two-year calibration (Kęsicka 2019–2020) is short relative to climate variability; use Sojka's three contrasting years (2014 average, 2017 wet, 2018 dry) and the 1961–2020 simulation envelope to test robustness.
- Bajkowski's storage percentages are a **validation target for ditch-weir scenarios**, not a dynamic calibration: compute geometric/dead/usable storage from NMT cross-sections and weir crests, then compare the utilisation ratio with 25% (fixed) and 42% (adjustable).
- Skalbmierz should not be used to calibrate controlled drainage; the Sojka/Kęsicka/AgHMM evidence should be transferred only as parameter ranges for a drained lowland gmina.
- The absence of open raw data means the model should report uncertainty bands (e.g. outflow reduction 50–80%, GWT rise 10–41 cm) rather than a single calibrated number.

### Gaps

- No open Polish dataset with raw groundwater-table, drain-outflow and ditch-level time series was found; all Polish calibration-grade data are request-only.
- No Polish data paper with coordinates, metadata and full time series was found.
- de Wit et al. 2024 is open access, but no separate data DOI or repository deposit was found in the sources checked; request from the authors.
- Polish calibration records are short (2–3 years) and from a small number of fields; representativeness for Pomerania/Lower Silesia is unproven.
- No open Polish rewetted-peatland water-table time series was found (see §4).
- Weir operation records (crest settings, gate changes) are not published; the AgHMM data are the closest.
- In the sources checked, no open dataset from SGGW or UP Poznań was found; their drainage/melioration work appears mainly in papers and reports rather than repositories.

## 3. What remote-sensing and land-cover data can map ditches, ponds, wetlands, depressions and drainage structures?

### Takeaway
LiDAR NMT 1 m is the primary open dataset for ditches, depressions and pond storage; Sentinel-1/2 and Copernicus land-cover layers map wetness, ponds and wetlands at 10–30 m but cannot resolve field ditches or subsurface drains. BDOT10k SWRM is the open ditch vector; historical maps add the pre-drainage layout; drainage structures require the Wody Polskie inventory or field survey.

### Cited Findings

| Dataset | Access | URL / endpoint | Variables | Coverage, resolution, time | Use and limits |
|---|---|---|---|---|---|
| **Sentinel-1** (C-band SAR) | **OPEN** | [Copernicus Data Space](https://dataspace.copernicus.eu) | Backscatter, coherence, polarimetry; wet-soil and surface-water indicators | Global; ~10 m; 2014–present; 6–12 day revisit | Wetness and flooding; not ditch geometry; vegetation and roughness complicate interpretation |
| **Sentinel-2** (multispectral) | **OPEN** | [Copernicus Data Space](https://dataspace.copernicus.eu) | 13 bands; NDVI, NDWI, NDMI; crop and wetness indices | Global; 10/20/60 m; 2015–present; ~5 day revisit | Ponds, wet fields, crop status; 10 m pixels cannot resolve 1–3 m field ditches |
| **NMT 1 m** | **OPEN** | [Geoportal NMT](https://www.geoportal.gov.pl/pl/dane/numeryczny-model-terenu-nmt/) | Bare-earth elevation; slope, TWI, depth-to-water, sink depth, cross-sections | Poland; 1 m; ALS; multi-year tiles | Best open dataset for ditch detection, depression storage and ditch capacity; vegetation/culvert smoothing can hide small features |
| **BDOT10k SWRM** | **OPEN** | [Geoportal BDOT10k](https://www.geoportal.gov.pl/pl/dane/baza-danych-obiektow-topograficznych-bdot10k/) | Ditch centre lines; SWRM01/SWRM02 | Poland; 1:10,000; current | Authoritative open ditch vector; no tile drains, no structures; small ditches may be omitted |
| **CORINE Land Cover (CLC)** | **OPEN** | [CLMS CLC](https://land.copernicus.eu/en/products/corine-land-cover) | 44 land-cover/land-use classes, including inland marshes and peat bogs | Europe; 100 m raster, 25 ha minimum mapping unit; 1990, 2000, 2006, 2012, 2018 | Wetland/agriculture context; too coarse for ditches or small ponds |
| **HRL Water and Wetness** | **OPEN** | [CLMS HRL W&W](https://land.copernicus.eu/en/products/high-resolution-layer-water-and-wetness) | Permanent water, temporary water, wet surfaces, soil wetness | Europe; 10 m and 100 m; 2012–2018, 3-yearly; Sentinel-1/2 based | Best pan-European wetness layer for wetlands and wet fields; national projections on request; not a water-table map |
| **JRC Global Surface Water (GSW)** | **OPEN** | [GSW Explorer](https://global-surface-water.appspot.com/) | Water occurrence, seasonality, monthly water presence, transitions | Global; 30 m; monthly 1984–2024 (41 years); Landsat | Ponds, reservoirs and larger water bodies; misses small field ponds and ditches |
| **ESA WorldCover** | **OPEN** | [WorldCover](https://esa-worldcover.org/en) | 11 land-cover classes, including permanent water and herbaceous wetland | Global; 10 m; 2020 and 2021; Sentinel-1/2 | Baseline land cover and wetland screening; only two epochs |
| **EuroCropsV2** | **OPEN**, CC BY 4.0 | [JRC catalogue](https://data.jrc.ec.europa.eu/dataset/b9fb9e67-78a9-4327-9d59-39a928d812d3); [FTP README](https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/DRLL/EuroCropsV2/readme.md) | Parcel-level crop declarations, harmonised to HCAT v4; geometry, area, crop code | 12 EU member states; ~47 million parcels, ~21 million ha; 2008–2023; NUTS regions **be2, be3, bg, cz, de4, dea, dk, ee, es, fi, fr, ie, iti1, nl, si, sk** — **no Poland** | Crop/land-use context for neighbouring countries; cannot be used for Polish parcels |
| **OpenStreetMap** | **OPEN**, ODbL | [OSM](https://www.openstreetmap.org) | `waterway=ditch`, `waterway=drain`, `waterway=weir` | Global; volunteer coverage; incomplete in rural Poland | Supplementary ditch/weir mapping; useful for training labels where present |
| **Historical maps** | **NC / REQUEST** | [Mapster](http://igrek.amzp.pl); [mapywig](http://mapywig.org); [IH PAN](https://atlas.ihpan.edu.pl/pastmaps/) | Pre-drainage ditches, wetlands, ponds, old channels | Poland/Central Europe; 1:25,000–1:100,000; 1843–1945 | Restoration targets and historic drainage layout; scans not georeferenced, error of tens of metres |

Additional verified details:

- HRL Water and Wetness provides **10 m and 100 m** products for **2012–2018** at **3-yearly** intervals, derived from Sentinel-1 and Sentinel-2; national projections can be requested from the CLMS service desk — [CLMS HRL W&W](https://land.copernicus.eu/en/products/high-resolution-layer-water-and-wetness).
- GSW maps **41 years** of water observations and was updated for **2024**; it is free and open — [GSW Explorer](https://global-surface-water.appspot.com/).
- WorldCover provides **10 m** global land cover for **2020 and 2021**, based on Sentinel-1 and Sentinel-2 — [WorldCover](https://esa-worldcover.org/en).
- CLC has **44 thematic classes**, a **25 ha** minimum mapping unit, **100 m** raster, and is updated every **six years**, most recently **2018** — [CLMS CLC](https://land.copernicus.eu/en/products/corine-land-cover).
- EuroCropsV2 covers **12 member states**, **~47 million parcels** and **~21 million ha** for **2008–2023**, under **CC BY 4.0**; the FTP coverage list does **not** include Poland — [JRC catalogue](https://data.jrc.ec.europa.eu/dataset/b9fb9e67-78a9-4327-9d59-39a928d812d3); [FTP README](https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/DRLL/EuroCropsV2/readme.md).
- EuroCrops v1 also lists no Poland among its participating countries — [EuroCrops GitHub](https://github.com/maja601/eurocrops).
- Mapster's Messtischblatt and KDR collections are described in §1; they are scans for non-commercial use, not georeferenced layers — [Mapster](http://igrek.amzp.pl).

### Inferences

- For ditch mapping, the practical method is **NMT-derived linear depressions and break-lines**, calibrated against **BDOT10k SWRM** centrelines; Sentinel-2 10 m is too coarse for typical 1–3 m field ditches.
- For ponds and depressions, combine **NMT sink filling** (storage-volume curve) with **GSW** (larger water bodies) and **Sentinel-2/WorldCover** (small water/wetland patches).
- For wetlands and peatlands, use **HRL Water and Wetness 10 m** plus **CLC 411/412** and **GIS Mokradła**; HRL is better than CLC for small wet patches, but neither gives water-table depth.
- No open remote-sensing product maps **drainage structures** (weirs, culverts, gates) or **subsurface drains**; these require the Wody Polskie register or field survey.
- Historical maps are the only source for the pre-drainage ditch/pond layout in many lowlands; use them for restoration targeting, not for quantitative calibration.
- EuroCropsV2 cannot supply Polish parcel crop types; Polish crop data must come from ARiMR/LPIS under agreement or from own Sentinel-2 classification.

### Gaps

- No open ditch centreline dataset with structures; BDOT10k SWRM has lines only.
- No open subsurface drain map; tile drains are invisible to Sentinel/LiDAR.
- Sentinel-2 resolution is insufficient for field ditches; Sentinel-1 wetness is indirect and affected by vegetation/roughness.
- Historical maps are mostly not georeferenced; Mapster is non-commercial and mapywig distributes scans.
- EuroCropsV2 has no Poland; LPIS is restricted.
- HRL Water and Wetness ends in 2018; no newer pan-European 10 m wetness layer was verified.

## 4. What data quantify soil organic matter / rewetting effects on water retention — and can they validate +1% SOM ≈ +10 mm?

### Takeaway
No single dataset directly validates the +1% SOM ≈ +10 mm rule. The best test is a spatial regression of available water capacity (SoilGrids field capacity minus wilting point) on SOC, texture and bulk density, cross-checked against measured retention curves in EU-HYDI and LUCAS/GIOS SOM distributions. For rewetting, Peat-DBase, GIS Mokradła, HRL Water and Wetness and NMT give peat extent, peat properties and storage, but there is no open Polish rewetted-peat water-table time series.

### Cited Findings

| Dataset | Access | URL / endpoint | Variables | Coverage, resolution, time | Use for SOM/rewetting |
|---|---|---|---|---|---|
| **SoilGrids 2.0** | **OPEN**, CC BY 4.0 | [soilgrids.org](https://soilgrids.org); [DOI 10.5194/soil-7-217-2021](https://doi.org/10.5194/soil-7-217-2021) | SOC, clay, silt, sand, bulk density, CEC, pH, volumetric water content at 33 kPa (`wv0033`) and 1500 kPa (`wv1500`), depth to bedrock | Global; 250 m; 6 depths (0–5, 5–15, 15–30, 30–60, 60–100, 100–200 cm); static v2.0 | Compute AWC = `wv0033` − `wv1500`; regress on SOC/texture/BD to test the +10 mm rule; map current SOM baseline |
| **EU-SoilHydroGrids** | **OPEN+REG**, ODbL | [ESDAC page](https://esdac.jrc.ec.europa.eu/content/3d-soil-hydraulic-database-europe-1-km-and-250-m-resolution) | Saturated water content, field capacity, wilting point, Ks, Mualem–van Genuchten parameters | Europe; 250 m and 1 km; 7 depths to 2 m; GeoTIFF; 2017; registration requested | Direct SWAP/HYDRUS parameters; check whether SOM-driven parameter changes are consistent with the +10 mm rule |
| **LUCAS Soil** (topsoil OC) | **OPEN+REG** | [ESDAC LUCAS SOC](https://esdac.jrc.ec.europa.eu/themes/topsoil-soil-organic-carbon-lucas) | Topsoil organic carbon at LUCAS points (0–20 cm); predicted OC map and standard error | EU; point shapefile + GeoTIFF; LUCAS campaigns 2009/2012/2015/2018 | Spatial SOM baseline and uncertainty; not a direct water-retention measurement |
| **ESDAC SOC changes 2009–2018** | **OPEN+REG** | [ESDAC dataset](https://esdac.jrc.ec.europa.eu/content/SOC-changes-2009-18) | SOC change in croplands and grasslands | EU; 2009–2018 | Plausible rates of SOM change for scenario calibration; not water retention |
| **EU-HYDI** (European Hydropedological Data Inventory) | **REQUEST** | [ESDAC page](https://esdac.jrc.ec.europa.eu/content/european-hydropedological-data-inventory-eu-hydi) | Soil water retention curves, hydraulic conductivity, texture, organic carbon, bulk density, land use, location | Europe; 18 countries, 29 institutions, >18,000 samples | Best measured dataset to derive the SOM–AWC relationship and test the +10 mm rule; access via ESDAC request |
| **GIOS Monitoring Chemizmu Gleb Ornych** | **OPEN** | [GIOS page](https://www.gov.pl/web/gios/monitoring-jakosci-gleby-i-ziemi) | SOM/humus, pH, P, K, Mg, micronutrients; soil chemistry | Poland; **216 points**; 5-year cycles since **1995**; XLSX 1995–2025 | SOM trend validation at 216 points; no water-retention measurements |
| **IUNG SMSR soil-moisture monitoring** | **OPEN web**, raw data **REQUEST** | [SMSR stations](https://susza.iung.pulawy.pl/mwgst/); [method](https://susza.iung.pulawy.pl/mwg/) | Soil moisture and pF (water availability) at stations; crop/soil context | Poland; **21 stations**; April–October; data 2020–2026 | Validate modelled soil moisture and drought stress; not groundwater table |
| **Peat-DBase** | **OPEN** (check release status) | [ESDAC peatlands page](https://esdac.jrc.ec.europa.eu/themes/petlands-monitoring-and-mapping); [ESSD preprint](https://essd.copernicus.org/preprints/essd-2025-432/) | Peat depth, carbon content, bulk density, site characteristics | Global; **265,935 unique peat cores** (January 2026); point data | Peat depth/C stock for rewetting and subsidence scenarios; not water-table time series |
| **GIS Mokradła Polski** | **REQUEST** | [bagna.pl](https://bagna.pl/wiedza/ochrona-torfowisk/321-system-gis-mokradla) | Wetland/peatland extent, type, descriptive database | Poland; national; vector layers on request | Target peatland/wetland restoration; combine with Peat-DBase and NMT |
| **ITP-PIB 2022** | **OPEN** PDF | [PDF](https://www.kpodr.pl/wp-content/uploads/2023/11/Retencja-na-gruntach-zmeliorowanych.pdf) | Drained area, peatland degradation, SOM-water retention rule | Poland | Provides the **+1% SOM ≈ +10 mm** rule and the peatland context (80% degraded; 202k ha living peatland) |

Additional verified details:

- EU-SoilHydroGrids provides **7 depths to 2 m**, **250 m and 1 km** resolution, **GeoTIFF**, **ODbL**, and requires registration; variables include saturated water content, field capacity, wilting point, Ks and Mualem–van Genuchten parameters — [ESDAC page](https://esdac.jrc.ec.europa.eu/content/3d-soil-hydraulic-database-europe-1-km-and-250-m-resolution).
- EU-HYDI contains data from **18 countries**, **29 institutions** and **more than 18,000 soil samples**, with soil physical, chemical and hydrological properties including water retention — [ESDAC page](https://esdac.jrc.ec.europa.eu/content/european-hydropedological-data-inventory-eu-hydi).
- The GIOS monitoring network has **216 measurement-control points** on agricultural soils across Poland, sampled in **5-year cycles starting in 1995**, with an XLSX file covering **1995–2025** — [GIOS page](https://www.gov.pl/web/gios/monitoring-jakosci-gleby-i-ziemi).
- IUNG's soil-moisture monitoring has run since **2008**, covers **April–October**, and publishes station data for **2020–2026** for **21 stations**, including RZD Błonie-Topola, SD Baborówko, SD Osiny, SD Jelcz-Laskowice, RZD Werbkowice, RZD Żelisławki and others — [SMSR stations](https://susza.iung.pulawy.pl/mwgst/).
- Peat-DBase contained **265,935 unique peat soil cores** in January 2026 and compiles peat depth, carbon content, bulk density and site characteristics; the first associated article is an ESSD preprint — [ESDAC peatlands page](https://esdac.jrc.ec.europa.eu/themes/petlands-monitoring-and-mapping).
- ITP-PIB reports **4.4 M ha** of wetlands (14% of Poland), **1.3 M ha** of peatlands, only **202,000 ha (15%)** of living peatland, and about **80%** of peatlands significantly degraded — [ITP-PIB PDF](https://www.kpodr.pl/wp-content/uploads/2023/11/Retencja-na-gruntach-zmeliorowanych.pdf).

### Inferences

- A direct test of the +10 mm rule is possible without new field work: compute **AWC = wv0033 − wv1500** at 0–30 cm from SoilGrids, regress AWC on SOC, clay, silt and bulk density (with a SOC × clay interaction), and predict the change for **+1% SOM**. Convert SOM to SOC with the conventional **Van Bemmelen factor 1.724** (1% SOM ≈ 0.58% SOC); check the units of `wv0033`/`wv1500` before multiplying by 300 mm.
- Expect a **texture-dependent range**, not a universal 10 mm: the same SOM increase holds more water in sandy/loamy soils than in clay-rich or compacted soils. Report the result as a range (e.g. 5–20 mm) and show the regression uncertainty.
- EU-HYDI is the best **measured** dataset for the retention curve; SoilGrids/LUCAS provide spatial coverage but are partly modelled. Use EU-HYDI to validate the shape of the SOM–AWC relationship, and SoilGrids/LUCAS to map it.
- GIOS's 216 points are suitable for **SOM trend validation** (direction and plausible rate of change) but not for the 10 mm rule, because they lack paired water-retention measurements.
- For rewetting, estimate storage as **ΔWTD × drainable porosity** using peat depth/C/BD from Peat-DBase, peat extent from GIS Mokradła, and depression/ditch storage from NMT; validate the storage ratio against Bajkowski's ditch-storage percentages and against literature values for peat specific yield. Do not present this as a calibrated water-table model without field data.
- HRL Water and Wetness and Sentinel-1/2 can monitor the **surface expression** of rewetting (wet area, vegetation change), but not the water table itself.

### Gaps

- No open Polish dataset pairs SOM with measured water-retention curves at the same points; the +10 mm rule cannot be directly validated from GIOS or LUCAS alone.
- EU-HYDI is request-only, and its Polish coverage/sample count is unknown.
- LUCAS point density in Poland may be sparse; check before using it as a regional calibration set.
- No open Polish rewetted-peatland water-table time series was found; Peat-DBase has peat properties but no dynamic water table.
- Peat-DBase's release status and Polish coverage were not confirmed; the page describes an open-source database but the download route is not yet clear.
- The +10 mm rule is a planning rule, not a universal pedotransfer function; it should be tested locally and reported with texture-specific uncertainty.

## 5. Which datasets can calibrate a SWAP/DRAINMOD-style controlled-drainage scenario, and which are only descriptive?

### Takeaway
Calibration-grade data are **Tier A** (Sojka 2019/2020, Kęsicka 2023, AgHMM/INOMEL); the Polish Tier A data are all request-only, and the Dutch de Wit data were not located in a repository. **Tier B** datasets parameterise the model (EU-SoilHydroGrids, SoilGrids, Wody Polskie inventory, BDOT10k SWRM, NMT, MPHP, PIG MHP). **Tier C** datasets are descriptive/stratification only (global drained-area map, CLC, HRL, GSW, WorldCover, historical maps, IMGW context). **Tier D** datasets validate specific retention claims (Bajkowski ditch storage, LUCAS/EU-HYDI/GIOS SOM, IUNG SMSR soil moisture, Peat-DBase/GIS Mokradła rewetting potential). For Skalbmierz, only Tiers B–D apply; Tier A is transferred from Wielkopolska.

### Cited Findings

| Tier | Dataset | What it calibrates or constrains | Verdict |
|---|---|---|---|
| **A. Calibration/validation** | Sojka et al. 2019, 2020 | GWT rise and outflow reduction under CD; effect of spacing, initial GWT and start date | **Calibrate/validate** lowland CD (request data) |
| **A. Calibration/validation** | Kęsicka et al. 2023 (Water, Appl. Sci.) | DRAINMOD GWT/outflow/NO3-N; climate scenarios | **Calibrate/validate** lowland CD and water quality (request data) |
| **A. Calibration/validation** | AgHMM/INOMEL (Kanecka-Geszke et al. 2022) | Soil moisture 0–60 cm, GWT, ditch water levels at dams, flow | **Calibrate/validate** ditch-weir operation (request data) |
| **A. Calibration/validation** | de Wit et al. 2024 (NL) | SWAP CD-SI calibration with PEST; multi-year field data | **Transfer/validate** SWAP setup; data not located |
| **B. Parameterisation** | EU-SoilHydroGrids | Van Genuchten parameters, FC/WP, Ks at 7 depths | **Parameterise** SWAP/HYDRUS |
| **B. Parameterisation** | SoilGrids | FC/WP, SOC, texture, bulk density | **Parameterise** and test SOM scenarios |
| **B. Parameterisation** | Wody Polskie drainage inventory | Drain lines, depth/spacing where recorded in operaty, ditch geometry, weir crest, structures | **Parameterise** SWAP/DRAINMOD (request) |
| **B. Parameterisation** | BDOT10k SWRM | Ditch network and type | **Parameterise/stratify** ditch scenarios |
| **B. Parameterisation** | NMT 1 m | Ditch cross-sections, depression/pond storage, slopes | **Parameterise** ditch/pond storage |
| **B. Parameterisation** | MPHP10k | Catchment boundaries and upstream area | **Parameterise** catchment context |
| **B. Parameterisation** | PIG-PIB MHP/PSH | Initial/lower groundwater table, regional GWT | **Parameterise** lower boundary (request) |
| **C. Descriptive** | Global map of artificially drained agricultural areas (Feick et al. 2005) | Fraction of each 5 arcmin cell artificially drained | **Describe** national/continental context only; too coarse for calibration |
| **C. Descriptive** | CLC, HRL Water and Wetness, GSW, WorldCover | Land cover, wetness, water bodies, wetlands | **Describe/stratify**; not calibration |
| **C. Descriptive** | Historical maps (Messtischblatt, KDR, WIG, Kwatermistrzostwa) | Pre-drainage ditches, wetlands, ponds | **Describe** restoration targets; not calibration |
| **C. Descriptive** | IMGW river gauges and weather | River level/discharge, precipitation, temperature | **Describe/validate outlet**; not field drainage |
| **D. Retention validation** | Bajkowski et al. 2024 | Ditch storage utilisation with fixed vs adjustable weirs | **Validate** ditch-storage scenarios |
| **D. Retention validation** | LUCAS, EU-HYDI, GIOS, SoilGrids | SOM distribution, retention curves, SOM trend | **Validate** +1% SOM ≈ +10 mm claim |
| **D. Retention validation** | IUNG SMSR | Soil moisture/pF time series | **Validate** soil-moisture dynamics |
| **D. Retention validation** | Peat-DBase, GIS Mokradła | Peat depth/C/BD, wetland extent | **Validate** rewetting potential/storage |

Model-input mapping:

| SWAP/DRAINMOD input | Dataset | Status |
|---|---|---|
| Daily precipitation, temperature, ET0 | IMGW public API/archives; ERA5-Land alternative | Open |
| Soil hydraulic parameters (θs, θfc, θwp, Ks, van Genuchten) | EU-SoilHydroGrids | Open+registration |
| FC/WP and SOC/texture/BD | SoilGrids | Open |
| Drain lines, depth, spacing, pipe diameter | Wody Polskie inventory / operaty | Request |
| Ditch geometry and longitudinal profile | NMT 1 m + BDOT10k SWRM + Wody Polskie profiles | Open + request |
| Weir crest, gate operation, ditch water level | Wody Polskie inventory + AgHMM | Request |
| Initial and lower groundwater table | PIG-PIB MHP/PSH; AgHMM | Request |
| Calibration targets: GWT, drain outflow, NO3-N | Sojka 2019/2020; Kęsicka 2023; AgHMM | Request |
| Validation: soil moisture/pF | IUNG SMSR; Sentinel-1/2 soil moisture | Open |
| Crop and land use | EGiB użytki; BDOT10k PT; CLC; own Sentinel-2 classification | Partial; no open LPIS |

Additional verified details:

- The global map of artificially drained agricultural areas is a **5 arcmin × 5 arcmin** (roughly 6–9 km depending on latitude) ASCII grid giving the fraction of each cell equipped for drainage; it is based on national statistics (FAO AQUASTAT, ICID, CEMAGREF), the Global Croplands Dataset and the Global Map of Irrigation Areas; the authors recommend it only for **continental or global** assessments — [Goethe University page](https://www.geo.uni-frankfurt.de/f7/global-map-of-artificially-drained-agricultural-areas-45218077).
- SWAP combines Richards-equation soil water, groundwater, drains/ditches, controlled drainage weirs and optional WOFOST crop growth; DRAINMOD is the model used in the Wielkopolska calibration studies and is proven for CD there — [de Wit et al. 2024](https://doi.org/10.1016/j.jhydrol.2023.130432); [Kęsicka et al. 2023](https://doi.org/10.3390/w15101814).
- The Wody Polskie inventory and the AgHMM network are the two datasets that can supply **ditch water level at dams** and **weir operation**, which are the controlling variables for CD scenarios — [Wody Polskie project](https://www.gov.pl/web/wody-polskie/inwentaryzacja-urzadzen-melioracji-wodnych-oraz-gruntow-zmeliorowanych-na-terenie-wybranych-zarzadow-zlewni-panstwowego-gospodarstwa-wodnego-wody-polskie); [AgHMM](https://doi.org/10.24425/jwld.2021.139037).
- The global drained-area map is not a substitute for the Wody Polskie register; its 5 arcmin cells are far larger than a gmina and its attribute is a fraction, not a drain network — [Goethe University page](https://www.geo.uni-frankfurt.de/f7/global-map-of-artificially-drained-agricultural-areas-45218077).

### Inferences

- A defensible lowland CD calibration requires **Tier A + Tier B**: Sojka/Kęsicka/AgHMM for GWT/outflow/ditch levels, Wody Polskie for drain geometry/weirs, EU-SoilHydroGrids for soil hydraulics, NMT/BDOT10k for ditches, PIG MHP for the lower boundary.
- Without the Wody Polskie and AgHMM/Kęsicka/Sojka data, run SWAP/DRAINMOD only as **scenario mode** with parameter ranges and label outputs "exploratory"; do not call them calibrated.
- For Skalbmierz, use Tier B–D: NMT for loess gullies, ponds and depressions; BDOT10k for ditches; EGiB/BDOT10k/CLC for land use; IUNG SMSR/Sentinel for soil moisture; SoilGrids/EU-HYDI for SOM; historical maps for pre-drainage ponds/wetlands. Controlled-drainage claims should be transferred from Wielkopolska, not calibrated locally.
- Use Tier D to validate retention scenarios: Bajkowski for ditch storage; SoilGrids + EU-HYDI for SOM–AWC; Peat-DBase + GIS Mokradła for rewetting storage.
- Priority acquisition: (1) Wody Polskie extract for the target gmina; (2) open stack BDOT10k/NMT/MPHP/EGiB; (3) PIG MHP/PSH; (4) IUNG SMSR nearest station; (5) Sojka/Kęsicka/AgHMM raw data; (6) EU-HYDI/LUCAS for the SOM test.
- Request wording for Wody Polskie: ask for the **"ewidencja urządzeń melioracji wodnych i zmeliorowanych gruntów"** for the gmina, in **GeoPackage or Shapefile**, including **rowy, sączki drenarskie, budowle melioracyjne (zastawki, jazy, przepusty), profile podłużne and ocena stanu technicznego**; cite the public-inspection right under the Water Law and follow the [SIGW request procedure](https://www.gov.pl/web/wody-polskie/udostepnianie-danych-z-systemu-informacyjnego-gospodarowania-wodami).
- Report uncertainty from: 250 m soil data vs parcel scale; 1 m NMT vs ditch width; BDOT10k omission of small ditches; request-only drainage geometry; short calibration records; and the empirical nature of the +10 mm SOM rule.

### Gaps

- All Polish Tier A calibration data are request-only; de Wit data were not located. There is no open Polish drain-outflow/water-table dataset.
- No open weir-operation records; AgHMM is the closest but not public.
- No open rewetted-peat water-table series for Poland.
- No open Polish parcel crop data; LPIS is restricted and EuroCropsV2 excludes Poland.
- 250 m SoilGrids/EU-SoilHydroGrids are coarse for individual parcels; local 1:5,000 soil maps are needed to stratify.
- The global drained-area map is too coarse for gmina/parcel calibration; it is context only.
- The +10 mm SOM rule is not a universal pedotransfer function; local testing is required.
