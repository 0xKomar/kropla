# Stop calibrating, start validating Polish farmland

The model does not need another portal; it needs observations independent of its own pedotransfer chain. The repo has fixed two visible defects from November — `run.py` now uses **35 declared wheat parcels** and a **200 cm root zone** — but validation still has no skill: **r = −0.19**, **−1.2% leave-one-year-out skill** versus a trend-only benchmark, and calibrated SWAP/WOFOST **RMSE 39.9 dt/ha** against a **24.3 dt/ha** site-mean baseline ([VALIDATION.md](VALIDATION.md)). The largest gains now come from **parcel soil class**, **site-specific water-table depth**, **direct soil-moisture observations** and **independent texture/retention data**. A minimum stack is days-to-weeks away; the gold standard — field probes, farmer yield maps, drainage records — needs one to three seasons.

## The binding constraint is independence, not coverage

The November review audited an all-wheat, 0–100 cm model rescaled to the 2025 GUS mean; its headline numbers were r ≈ −0.10, 97.5% soil-factor variance and 167 vs 144 mm AWC ([docs/problems.md](docs/problems.md)). The repo has moved to 35 declared wheat parcels (42.5% of sampled arable area), a 265 mm median 0–200 cm AWC and 99.6% soil-factor variance ([VALIDATION.md](VALIDATION.md)). Numbers changed; the inferential problem did not: yield level is still calibrated to the GUS mean it is tested against, validation is NUTS2 while the model is parcel/gmina, and retention processes are absent.

**Priority ranking.** The top two are not satellite products. A 1.5 m water table halved COBORU bias from **−25.2 to −10.6 dt/ha** and cut water loss from **27% to 13%**; the trial's reported soil class instead of SoilGrids cut RMSE from **38.6 to 35.1 dt/ha** and raised between-site r from **0.10 to 0.26** ([docs/problems_response.md](docs/problems_response.md)). Those gains exceed anything a new ET product has shown for Polish wheat.

| Rank | Dataset | Tier | Marginal gain | Access |
|---|---|---|---|---|
| 1 | **1:5000 soil map** (GUGiK/PODGiK), GML plus `operat`/fiszki | Minimum | Parcel soil class replaces 250 m texture; largest soil gain | WMS public; GML/`operat` request; weeks |
| 2 | **PIG-PIB MHP/PSH wells plus EUGM** | Minimum | Site-specific water-table depth; largest missing process | MHP/PSH request; EUGM open; weeks |
| 3 | **Copernicus SWI/SSM 1 km plus IUNG pF** | Minimum | First direct test of simulated soil moisture | Open; IUNG request; days–weeks |
| 4 | **LUCAS 2018, GIOŚ 2025, EU-HYDI** | Minimum/Gold | Independent texture, BD and retention/K; tests AWC bias | ESDAC request; days–weeks |
| 5 | **COBORU re-parse, SATMIROL, BDL 4332** | Minimum | Phenology, a1/a2 potential yield, gmina prior, NUTS2 trend | Open PDF/API; days |
| 6 | **IMGW homogeneous series, AgERA5, E-OBS** | Minimum | Quantifies IDW error; supplies radiation, humidity, wind | Open; days |
| 7 | **Wody Polskie plus Sojka/Kęsicka/AgHMM** | Gold/Lowland | Only calibration-grade GWT, outflow and ditch-level data | Request-only; months |
| 8 | **GYGA, JRC MARS, AgMIP-Wheat** | Minimum | Potential-yield and regional-forecast envelope | Open/non-commercial; days |

The **minimum viable stack** is rows 1–6 and 8: it tests crop mask, forcing, seasonal soil-moisture anomalies and whether yield beats a constant or trend, but not absolute yield, capillary rise or drainage. The **gold standard** adds three to five instrumented loess parcels (10/20/40/60 cm probes, bulk density, retention at −10/−33/−1500 kPa), two to three seasons of yield maps, **5–20 farmer fields**, PEP725, full COBORU 2007–2015, Bank Gleb, AgHMM and a cropland ET tower; only that quantifies field-scale error.

## What to add, component by component

### Soil moisture, ET and groundwater: test the water balance, not the yield

| Dataset (provider) | Variables | Scale, period, access | Independence | Best test / use |
|---|---|---|---|---|
| [IUNG-PIB ADMS](https://susza.iung.pulawy.pl/en/mwg/) | VWC and pF profiles, 21 station options | Points, 2020–2026 (since 2008, Apr–Oct); charts public, raw data/coordinates request; licence unverified | In-situ, regional, not geolocated publicly | Retention shape and seasonal pF; not parcel truth |
| [Copernicus SSM 1 km](https://land.copernicus.eu/en/products/soil-moisture/daily-surface-soil-moisture-v1.0) | Surface SM, top 2–5 cm | 1 km, 2014–present; open | Sentinel-1 retrieval; effective resolution coarser | Surface wetting/drying and anomaly r; not root zone |
| [Copernicus SWI 1 km v1/v2](https://land.copernicus.eu/en/products/soil-moisture/daily-soil-water-index-europe-v1-0-1km) | Root-zone soil-water index, multiple depths | 1 km; v1 2015–2025-07-12, v2 2025-07-13–; open | Model-derived from surface SM | Seasonal root-zone anomaly and drought timing; splice flag; not mm |
| [SMAP L4 9 km](https://nsidc.org/data/spl4smgp) / [H-SAF H26](https://hsaf.meteoam.it/products/soil-moisture) | Surface/root-zone SM, ET; ASCAT root-zone SM | 9 km, 2015–, 3-hourly; 10 km NRT, H141/H142 1992–2021; NASA login/CC BY 4.0 | Model/assimilation; retrieval plus root-zone model | Regional root-zone benchmark; 9 km ≈ 81 km²; H141/H142 end 2021 |
| [GLEAM / WaPOR / SSEBop / MOD16A2](https://www.gleam.eu/) | ETa, ET components, SMrz; biomass and water productivity | 0.1°/300 m/1 km/500 m; 2003–, 2018–, 2012–, 2000–; open/registration | Model or remote-sensing estimates | March–September ET totals and 10-day anomalies; no Polish wheat validation |
| [LSA SAF METREF/DMET](https://lsa-saf.eumetsat.int/en/data/products/evapotranspiration-and-turbulent-fluxes/) | Daily ET0 and ETa | 3 km; 2004–2020 plus NRT; CC BY 4.0 | Model/energy-balance product | Independent ET0 benchmark; DMET for ETa |
| [PIG-PIB MWP / EUGM](https://zenodo.org/records/21891416) | Groundwater level, depth to water table | ~1,470 PIG points, 198 EUGM points; weekly/daily or monthly; EUGM open, PIG request | Observed | Lower-boundary seasonality and free-drainage test; nearest well 19 km NNE, unconfined, 20 m deep |

IUNG pF is the only in-situ profile series, but coordinates are unpublished and the interface is charts, not CSV. SSM is a 2–5 cm retrieval; SWI is model-derived. SMAP/H-SAF are coarser model products; EUGM is the only open groundwater series, nearest well 19 km. **No open product validates absolute root-zone water at a parcel.**

### Crop yield and phenology: separate management truth from satellite priors

| Dataset (provider) | Variables | Scale, period, access | Independence | Best test / use |
|---|---|---|---|---|
| [ARiMR GSA](https://geoportal.arimr.gov.pl/) / [LPIS](https://www.gov.pl/web/arimr/geoportal-arimr---serwis-z-danymi-przestrzennymi) | Declared crop, group, area; reference parcels, eligible area, land cover | Parcel, GSA 2025/26, LPIS current; public WFS | Administrative | Crop mask, shares, geometry, arable filter; no history |
| [HRL Crop Types](https://land.copernicus.eu/en/products/high-resolution-layer-croplands/crop-types-2017-present-raster-10-m-europe-yearly) | Annual crop type, 18 classes incl. wheat | 10 m, 2017–present; open | Classification | Historical crop mask/rotation proxy; wheat not winter/spring; F-score >85% at group level |
| [HR-VPP](https://custom-scripts.sentinel-hub.com/custom-scripts/copernicus_services/hrvpp) | NDVI, LAI, FAPAR, PPI, phenology | 10 m, daily from Oct 2016; open | Land-surface retrieval | Parcel phenology vs COBORU; not a management date |
| [COBORU WPDO](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf) | a1/a2 yield, moisture, height, 1000-grain, lodging, disease, sowing/heading/harvest | Site-year, 2016–2025 plus 2014/15; free PDF | True trial management, high-input | Phenology and potential-yield calibration; a1/a2 separately; not farmer yield |
| [GUS BDL 4332](https://bdl.stat.gov.pl/api/v1/data/by-variable/4332?format=json&unit-level=2&year=2025) | Wheat yield | NUTS2, 1999–2025; CC BY 4.0 | Official aggregate | Regional bias/trend; not gmina |
| [GUS SATMIROL](https://geo.stat.gov.pl/app/cat/mapy?keyword=rolnictwo) | Satellite crop area, wheat yield/condition | Gmina, 2022–2026; public map, no bulk API | Satellite-derived, experimental | Spatial prior/pseudo-validation; 2026 preliminary |

COBORU is the only local management observation: true sowing, heading and harvest dates at **Chroberz (16–18 km), Słupia (43 km) and Modliszewice (99 km)**. But 2025 świętokrzyskie yields were **101–132 dt/ha** against a national winter-wheat average of **56.5 dt/ha** — a factor of 1.8–2.3 — so COBORU calibrates phenology and potential yield, not farmer yield ([COBORU 2025](https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf), [GUS 2025](https://publikacje.new.stat.gov.pl/file/196943/download?token=xVyfu3Ly)).

### Soil properties: measured texture is scarce, measured retention is scarcer

| Dataset (provider) | Variables | Scale, period, access | Independence | Best test / use |
|---|---|---|---|---|
| [1:5000 soil map](https://mapy.geoportal.gov.pl/wss/service/pub/guest/MapaGlebowoRolnicza/MapServer/WMSServer) | Complex, type, parent material, texture classes, profiles | Parcel polygons, 1960s–70s; WMS public, GML/`operat` request | Legacy survey | Parcel stratification and soil-class test; no hydraulics; texture purity 5–79% |
| [SoilGrids 2.0](https://soilgrids.org) | Clay, silt, sand, BD, SOC, `wv0033`, `wv1500`, 6 depths | 250 m, static; CC BY 4.0 | PTF/prediction | Prior and uncertainty band; not validation |
| [EU-SoilHydroGrids](https://esdac.jrc.ec.europa.eu/content/3d-soil-hydraulic-database-europe-1-km-and-250-m-resolution) / [EUPTFv2-LUCAS](https://esdac.jrc.ec.europa.eu/content/soil-hydraulic-properties-europe-using-euptfv2-and-lucas) | θs, FC, WP, Ks, VG; AWC plus uncertainty | 250 m/1 km, 7 depths (2017); 500 m topsoil (2018); ODbL/request | SoilGrids-derived vs LUCAS-based PTF | SWAP parameters vs independent topsoil check; neither validates SoilGrids at depth |
| [LUCAS 2018](https://esdac.jrc.ec.europa.eu/content/lucas-2018-topsoil-data) | Measured texture, BD, SOC, chemistry | 18,984 samples, 1,871 Polish, 0–20 cm; request | Measured, not field-representative | Regional texture/BD check; 1 point within 10 km, 7 within 20 km |
| [GIOŚ soil monitoring](https://www.gov.pl/web/gios/monitoring-jakosci-gleby-i-ziemi) | Texture, humus, pH, nutrients | 216 points, 5-year cycles 1995–2025; open | Measured | Regional texture/SOM trend; nearest 28 km; no retention/Ks |
| [EU-HYDI](https://esdac.jrc.ec.europa.eu/content/european-hydropedological-data-inventory-eu-hydi-database-0) | Measured retention and conductivity plus texture/BD | 281 Polish profiles/447 samples, Lublin; request | Measured | Best Polish PTF validator for θ33, θ1500, AWC, Ks; not Skalbmierz |
| [Bank Gleb Polski](https://www.ipan.lublin.pl/badania/bank-gleb-polski) / [GSHP](https://zenodo.org/records/6640246) / [SoilKsatDB](https://essd.copernicus.org/articles/13/1593/2021/) | Measured retention curves and Ks | ~1,000 Polish profiles; global compilations; request/open | Measured | Local profile and curve/Ks benchmark; coverage uncertain |

The 1:5000 map is the only parcel-scale geometric layer, but it has no hydraulic parameters and an 11-field validation found complete texture-class purity of only **5–79%** ([Stępień et al. 2024](https://ideas.repec.org/a/gam/jlands/v13y2024i11p1852-d1515487.html)). LUCAS has one point within 10 km, GIOŚ's nearest is 28 km, and EU-HYDI's measured profiles are in Lublin. AWC must be a band: the 0–200 cm median is **265 mm**, while at 0–100 cm Rosetta gives **147 mm** and SoilGrids `wv` **170 mm**, with **r = 0.36** ([VALIDATION.md](VALIDATION.md)).

### Drainage and retention: open data describe, request data calibrate

| Dataset (provider) | Variables | Scale, period, access | Independence | Best test / use |
|---|---|---|---|---|
| [Wody Polskie inventory](https://www.gov.pl/web/wody-polskie/inwentaryzacja-urzadzen-melioracji-wodnych-oraz-gruntow-zmeliorowanych-na-terenie-wybranych-zarzadow-zlewni-panstwowego-gospodarstwa-wodnego-wody-polskie) | Ditches, tile drains, weirs, profiles, orthophoto, condition | 15 Zarządy incl. Kielce/Sandomierz; 2024–25; request | Administrative survey | Drain geometry and weir crests; gating dataset for CD |
| [BDOT10k SWRM](https://www.geoportal.gov.pl/pl/dane/baza-danych-obiektow-topograficznych-bdot10k/) / [NMT 1 m](https://www.geoportal.gov.pl/pl/dane/numeryczny-model-terenu-nmt/) / [MPHP10k](https://dane.gov.pl/pl/dataset/2167,mapa-podzialu-hydrograficznego-polski-w-skali-110) | Ditch lines; bare-earth elevation; hydrography/catchments | 1:10k / 1 m / 1:10k; current, open | Topographic, LiDAR, map survey | Ditch network, cross-sections, pond storage, catchment context; no tile drains or structures |
| [Sojka 2019/2020](https://doi.org/10.3390/su11154201), [Kęsicka 2023](https://doi.org/10.3390/w15101814) | GWT, drain outflow, runoff, NO3-N under CD | Central Poland/Wielkopolska, 2014–2020; paper open, data request | Measured | Calibrate GWT rise and outflow reduction; request-only |
| [AgHMM/INOMEL](https://doi.org/10.24425/jwld.2021.139037) | Soil moisture 0–60 cm, GWT, ditch level at dams, flow | Six systems, Poland; paper open, ITP-PIB request | Measured | Only Polish ditch-weir calibration target |
| [Bajkowski 2024](https://doi.org/10.24425/jwld.2024.150263) / [de Wit 2024](https://doi.org/10.1016/j.jhydrol.2023.130432) / [Rodríguez-Lache 2025](https://doi.org/10.1016/j.agwat.2025.109973) | Ditch storage; SWAP CD-SI; open notebook | Poland/Netherlands; multi-year; paper/notebook open | Measured/method | Validate storage utilisation; transfer SWAP CD setup |

BDOT10k, NMT and MPHP map ditches, depressions and pond storage; they cannot see tile drains, weir crests or water tables. Calibration-grade Polish data are request-only. For Skalbmierz the retention levers are **ponds, ditches, depressions and SOM**, not controlled drainage; the [ITP-PIB](https://www.kpodr.pl/wp-content/uploads/2023/11/Retencja-na-gruntach-zmeliorowanych.pdf) **+1% SOM ≈ +10 mm** rule is a hypothesis.

### Weather and benchmarks: the forcing is defensible, the yield benchmark is not

| Dataset (provider) | Variables | Scale, period, access | Independence | Best test / use |
|---|---|---|---|---|
| [IMGW homogeneous series](https://klimat.imgw.pl/en/jednolite-serie-danych/) | Tmean, Tmax, Tmin, precipitation | 350 stations, 1951–2022 plus monthly; CSV | Observed | Truth set for replacing three-station IDW |
| [PL1GD-T](https://danepubliczne.imgw.pl/en/repository/PL1GD-T) / [G2DC-PL+](https://data.4tu.nl/articles/dataset/G2DC-PL_A_gridded_2_km_daily_climate_dataset_for_the_union_of_Polish_territory_and_the_Vistula_and_Odra_basins/12764888) | 1 km temperature; 2 km Tmin/Tmax/P/RH/wind | 1951–2020; 1951–2019; CC BY/open | Observed interpolation | 2015–2020 temperature; 2015–2019 precipitation/RH/wind; no radiation |
| [AgERA5 v2.0](https://cds.climate.copernicus.eu/datasets/sis-agrometeorological-indicators) | 27 variables incl. radiation, RH, wind, ET0 | 0.1°, 1979–present; Copernicus | Reanalysis, bias-corrected | Complete driver set and 2015–2025 backbone; not truth |
| [E-OBS v34.0e](https://cds.climate.copernicus.eu/datasets/insitu-gridded-observations-europe) | T, precipitation, RH, wind, radiation, 20-member ensemble | 0.1°/0.25°, 1950–2026-06-30; registration | Observational grid | Independent benchmark and uncertainty |
| [IUNG SMSR KBW](https://susza.iung.pulawy.pl/) / [EDO CDI](https://drought.emergency.copernicus.eu/tumbo/edo/map/) / [UFZ EDM](https://www.ufz.de/EuropeanDroughtMonitor/) | Climatic water balance, composite drought, 1 km indicators | Gmina/~5 km/1 km; operational, 2012– | Indicator/model | Water-stress validation; SMSR is close to the bucket, not independent |
| [GYGA](https://www.globalyieldgap.org/Poland) / [JRC MARS](https://agri4cast.jrc.ec.europa.eu/dataportal) / [AgMIP-Wheat](https://agmip.org/wheat-2/) | Actual/potential yield, forecasts, model ensemble | Country/climate zone, 10–25 km, site; open/registration | Model-based | Potential-yield and regional-trend envelope; not parcel observations |

The model uses measured IMGW humidity/wind and three-station IDW; test 3 found no COBORU skill–distance relationship, so station distance is not the main limit. What remains structural is radiation/humidity/wind consistency across 2015–2025, elevation correction and an independent ET0 check. AgERA5 supplies all drivers; PL1GD-T/G2DC-PL+ stop in 2020/2019; E-OBS gives an ensemble; IUNG KBW is bucket-like.

## Joining data without inventing skill

Work in **EPSG:2180**; reproject Copernicus/E-OBS (EPSG:4326), SMAP L4 (EPSG:6933) and MODIS (sinusoidal) before zonal statistics. Preserve parcel ID and TERYT, and area-weight by wheat area. Use ULDK/LPIS geometry, GSA/EGiB arable filter, and never infer wheat from NDVI.

For the crop mask, use **GSA 2025/26** as declared truth, **HRL 2017–2025** as the historical proxy, and **WorldCereal 2021** as a one-year check. HRL does not split winter/spring wheat; WorldCereal groups wheat, barley and rye. Sample GSA shares — wheat 42.5%, maize 19.7%, vegetables 14%, rapeseed 7.7%, potato 6.7% — are the right prior; the 5/20 wheat count was a parcel count, not an area share.

Convert satellite timestamps to Europe/Warsaw, allow ±1 day, and compare 8-day/dekadal products as period sums. Match layers: SoilGrids has six to 200 cm, ERA5-Land four (0–7, 7–28, 28–100, 100–289 cm), and IUNG depths must be requested. Convert pF with **pF = log₁₀|h|** (h in cm) and compare layer-weighted profile water, not one depth to a whole profile.

| Support | Area at 50.3°N | What it resolves | Join rule |
|---|---|---|---|
| 0.1° (AgERA5, ERA5-Land, GLEAM) | ~11.1 × 7.1 km ≈ **79 km²** | Gmina/regional | Gmina area-weighted mean; never a parcel |
| SMAP L4 9 km | ~**81 km²** | Regional | Containing pixel plus 3×3 |
| SMOS 25 km | ~**625 km²** | Regional context | Context only |
| Copernicus SSM/SWI 1 km | 1 km² | Field cluster | Parcel mean plus 3×3/5×5; effective resolution coarser |
| 250 m soil raster | **6.25 ha** | Sub-parcel | Area-weighted; report uncertainty |
| 500 m EUPTFv2 | **25 ha** | Field/topsoil | Area-weighted; topsoil only |
| Skalbmierz parcel | ~2 ha | Model unit | Keep parcel ID |
| Gmina | order **100 km²** | Administrative | Aggregation unit |

Correct temperature with a **0.6–0.65 K/100 m** lapse rate, precipitation by monthly quantile mapping separating frequency from intensity, radiation by clear-sky ratio, humidity in dewpoint space, and wind with a logarithmic 10 m→2 m profile. Recompute FAO-56 PM ET0; do not mix ET0 from one product with temperature from another.

Calibrate on **2015–2020**, validate on **2021–2025**, exclude **2025** (the GUS scaling year), hold out **2018**, and use leave-one-site/year splits. Pre-register constant-mean, site-past-mean and trend-only benchmarks. Report **bias, RMSE, ubRMSE, r, anomaly r, KGE (r/β/γ), n, support and period**. A yield model that cannot beat the constant mean has no skill; anomaly r below ~0.3 is not useful interannually.

**Independence ledger.** A validator's errors must not be shared with the model.

| Source | What it is | Can test | Cannot test |
|---|---|---|---|
| SoilGrids, EU-SoilHydroGrids, EUPTFv2, Rosetta | Related PTFs; EU-SoilHydroGrids is built from SoilGrids250m + EU-PTFs | PTF behaviour and priors | Soil truth or SoilGrids accuracy |
| SWI, SMAP L4, SMOS L4, H-SAF H26, GLEAM SMrz | Model-derived root-zone products | Seasonal anomalies, drought timing | Absolute profile water |
| GUS BDL NUTS2 | Official regional aggregate | Regional bias/trend | Gmina or parcel yield |
| COBORU WPDO | High-input variety trials | Phenology, a1/a2 potential yield, moisture | Farmer yield, field-scale variation |
| GUS SATMIROL | Satellite gmina yield | Spatial prior | Independent truth; may share S2 predictors |
| IUNG SMSR KBW | Climatic water balance with soil categories | Definitional drought-window check | Independent water stress; close to the bucket |
| ARiMR GSA/LPIS | Administrative declarations/geometry | Crop mask, shares, arable filter | Yield or management intensity |
| LUCAS, GIOŚ, EU-HYDI | Measured soil properties | Texture/BD/retention/K bias and PTF transfer | Field-scale truth; sparse/regional |
| PIG-PIB/EUGM | Observed groundwater | Lower-boundary seasonality at well scale | Parcel water table or capillary rise |
| COBORU dates, PEP725 | Observed phenology | Management timing, model phenology | Yield |

**Status checked 2026-11-21.** GSA 2025/26 is current, but 2026 is a campaign year; SATMIROL 2026 and GUS 2026 yields are preliminary. SWI v1 ends **2025-07-12** and v2 starts **2025-07-13**, so 2015–2025 is a splice. GLEAM 4.3b includes 2025 but was released **2026-09-21**; EUGM v1 is backed by a preprint. LUCAS 2022 is expected **Q1 2027**, PEP725 requests are closed for 2026, MOD16 Terra ceases **2026-12-01**, and S2MUR is due **31 December 2027**. Record versions and download dates in every table.

## A validation plan for Skalbmierz

**Days 1–5:** freeze versions and build the crop/forcing/phenology table — GSA/LPIS, HRL 2017–2025, AgERA5, IMGW stations, BDL 4332, SATMIROL, EUGM, GYGA; re-parse COBORU for moisture, height, 1000-grain weight, lodging, disease and separate a1/a2. Benchmark three-station IDW against all-station kriging, AgERA5 and E-OBS on **bias, RMSE, r, wet-day frequency and p95**, and compare FAO-56 PM ET0 with AgERA5/LSA SAF. This shows immediately whether forcing is defensible.

**Weeks 2–4:** download SSM/SWI 2015–2025, SMAP L4, GLEAM, WaPOR, SSEBop and MOD16A2; request IUNG, LUCAS, EU-HYDI and the 1:5000 GML; re-run wheat-only bucket/SWAP with soil class, a 0–200 cm AWC ensemble and a site water table. Compare soil moisture as **anomalies/seasonal cycles** and ETa as **March–September totals/10-day anomalies**.

**Months 1–6:** instrument three to five loess parcels (10/20/40/60 cm probes, bulk density, retention at −10/−33/−1500 kPa), collect two to three seasons of yield maps, request PIG MHP/PSH and Wody Polskie in parallel, and enlist 5–20 farmer fields. Separate calibration, validation, site holdouts and the 2018 dry-year stress test.

| Target | Metrics | Benchmark |
|---|---|---|
| Soil moisture | Bias, RMSE, ubRMSE, r, anomaly r, KGE (r, β, γ) by layer/season | Constant mean, persistence, SSM/SWI/IUNG |
| Yield | Bias, RMSE, r, leave-one-site-out, leave-one-year-out | Constant mean, site past mean, trend-only |
| Phenology | MAE days for sowing, heading, harvest | COBORU dates; HR-VPP |
| ET0/ETa | Bias, RMSE, seasonal totals, 10-day anomaly r | LSA SAF, AgERA5, ETa ensemble |
| Groundwater | Monthly anomaly r, lag 1–3 months, SGI | EUGM/PIG; free vs head-dependent boundary |
| Crop mask | Confusion matrix, F1, area bias | GSA 2025/26, HRL, WorldCereal |

Open data cannot validate **absolute parcel yield** (no open field-level observation), **capillary rise** (nearest well 19 km), **drain outflow/controlled drainage** (request-only), **SOM effects on retention** (no paired Polish dataset), **field-scale Ks** (regional profiles), **local convective precipitation** (no 1 km product after 2019), **absolute root-zone water** (model-derived) or **variety, N, disease and pre-2017 rotation** (not open). Say so; do not substitute a satellite product for truth.

### Drained lowlands: calibrate where the data exist

Skalbmierz is the wrong place to calibrate controlled drainage. It is loess with a deep regional water table, no German-era drainage records, and tile drainage is likely rare; local retention levers are ponds, ditches, depressions and SOM. Move the lowland test to two or three gminas covered by the Wody Polskie inventory in the **Poznań, Leszno, Gorzów Wielkopolski, Koszalin, Opole or Zielona Góra** catchments, where records exist and the water table is shallow.

A defensible lowland calibration needs **Tier A** observations: GWT, drain outflow, ditch level at dams, weir settings and soil moisture 0–60 cm. Polish Tier A is Sojka et al. (2014/2017/2018; 7/14 m spacing; initial GWT 0.4/0.6/0.8 m), Kęsicka et al. (2019–2020 Wielkopolska; 36 CD/9 FD; up to 22 kg NO3-N/ha) and AgHMM/INOMEL — all request-only. **Tier B** parameterises the model: Wody Polskie drains/weirs, NMT cross-sections, BDOT10k/MPHP, PIG MHP/PSH and EU-SoilHydroGrids. **Tier C** — CLC, HRL Water and Wetness, GSW, historical maps — describes wetness but cannot calibrate a water table.

| Lowland source | Variables | Site, period, access | Use |
|---|---|---|---|
| [Sojka 2019](https://doi.org/10.3390/su11154201), [2020](https://doi.org/10.3390/agronomy10050625) | GWT, outflow, runoff, CD vs free drainage | Central Poland, 2014/2017/2018; paper open, data request | Calibrate GWT rise (10–33 cm at 7 m, 10–41 cm at 14 m) and outflow reduction (~80% blocking 1 March, 8–50% delayed) |
| [Kęsicka 2023](https://doi.org/10.3390/w15101814) | GWT, outflow, runoff, NO3-N | Wielkopolska, 2019–2020; paper open, data request | Calibrate/validate CD hydrology and quality |
| [AgHMM/INOMEL](https://doi.org/10.24425/jwld.2021.139037) | Soil moisture 0–60 cm, GWT, ditch level, flow | Six systems; paper open, ITP-PIB request | Only Polish ditch-weir operation target |
| [Bajkowski 2024](https://doi.org/10.24425/jwld.2024.150263) | Ditch geometry, weir heights, storage | Poland; paper open, data request | Validate usable storage 23%→41%, total 25%→42% |

Ask Wody Polskie for the **"ewidencja urządzeń melioracji wodnych i zmeliorowanych gruntów"** for the target gmina, in GeoPackage/Shapefile, including **rowy, sączki drenarskie, budowle melioracyjne (zastawki, jazy, przepusty), profile podłużne and ocena stanu technicznego**, citing the Water Law public-inspection right and SIGW. Ask ITP-PIB for AgHMM/INOMEL raw series and the Sojka/Kęsicka authors for DRAINMOD records. If they arrive, calibrate one year, validate another, and report **10–41 cm GWT rise** and **8–80% outflow reduction** as an envelope; if not, run scenario mode and label it **exploratory, not calibrated**.

## Gaps and data requests

| Missing data | Institution | Request | Priority | Delay |
|---|---|---|---|---|
| IUNG station coordinates and pF/VWC | IUNG-PIB, susza@iung.pulawy.pl | Nearest station to Skalbmierz; 2020–2025 profiles; depth metadata; licence | High | Weeks |
| Site-specific water-table depth and series | PIG-PIB (MHP/PSH) | First-aquifer depth for parcels; nearest shallow unconfined well | High | Weeks–months |
| Parcel soil class and profile cards | PODGiK Kazimierza Wielka / marshal | 1:5000 GML plus `operat`/fiszki texture and profiles | High | Weeks–months |
| Measured texture, BD, retention, Ks | ESDAC / IAPAN | LUCAS 2018, EU-HYDI, EUPTFv2 500 m, Bank Gleb profiles | High | Days–weeks |
| COBORU pre-2016 and site N | COBORU, redakcja@coboru.gov.pl | 2007–2015 winter-wheat site-years; per-site N/P/K; 14% moisture standard | Medium | Weeks–months |
| Historical crop declarations | ARiMR | GSA 2017–2024 layers or aggregated rotation product | Medium | Months; may be refused |
| Polish wheat phenology | PEP725 | Polish winter-wheat BBCH; API when reopened | Medium | 2027 |
| Drainage geometry and weir operation | Wody Polskie Kielce/Sandomierz; lowland Zarządy | Melioration register extract, ditch profiles, structure condition | High for lowlands | Months |
| GWT, outflow, ditch levels | ITP-PIB AgHMM; Sojka/Kęsicka authors | Raw 2019–2020 Wielkopolska and six-system series | High for lowlands | Months |
| Farmer yield maps and management | Farmer collaboration | 5–20 fields, 2–3 seasons, yield monitor/weighbridge, N, variety, sowing | Highest for yield | 1–3 seasons |

## Bottom line: half the water balance, almost none of the yield

Open data can validate roughly half of the water-balance chain: forcing against 350 IMGW stations and AgERA5/E-OBS; seasonal soil-moisture anomalies against SWI/SSM and IUNG pF; ET0 against LSA SAF; regional groundwater against EUGM/PIG; texture and PTF transferability against LUCAS, GIOŚ and EU-HYDI; crop mask and phenology against GSA, HRL and COBORU. Much of that is days-to-weeks work.

It cannot validate **absolute parcel yield**, nor capillary rise, drain outflow, controlled drainage, SOM retention or field-scale Ks. The model loses to a constant or site-mean benchmark on the only yield data; more portals will not fix that. The minimum stack tests water-balance skill and improves soil/groundwater inputs. The gold standard — probes, farmer yield maps, drainage records — is the only path to retention/drainage calibration and needs one to three seasons. Until then, label the output a screening index and report constant-mean and trend benchmarks beside every number.

## References

- COBORU. 2025. *WPDO 235 — Zboża ozime 2025*; *świętokrzyskie regional report*. https://coboru.gov.pl/PlikiWynikow/43_2025_WPDO_1_PSZO.pdf
- Copernicus and ESDAC. AgERA5, ERA5-Land, SSM/SWI, HRL, HR-VPP; LUCAS, EU-HYDI, EU-SoilHydroGrids, EUPTFv2. https://cds.climate.copernicus.eu/; https://land.copernicus.eu/; https://esdac.jrc.ec.europa.eu/
- GUS, IUNG-PIB and PIG-PIB. BDL 4332, SATMIROL; drought/soil moisture; MWP and EUGM. https://bdl.stat.gov.pl/; https://susza.iung.pulawy.pl/; https://zenodo.org/records/21891416
- Sojka et al. 2019, *Sustainability* 11:4201; Kęsicka et al. 2023, *Water* 15:1814; Kanecka-Geszke et al. 2022, *J. Water Land Dev.*; Bajkowski et al. 2024, *J. Water Land Dev.* 61:86–95.
- Repo: `docs/problems.md`, `docs/problems_response.md`, `VALIDATION.md`, `data/out/summary.json`.
