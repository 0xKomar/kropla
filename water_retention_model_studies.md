# Physics-based water retention modelling for farm parcels — studies, tools, plan

*Research note, 2026-11-21. Goal: replace the simple "bucket" in `dzialki/model.py` with a physics-based soil-water model driven by the data we already pull (soil map, SoilGrids, IMGW weather, GUS yields), plus groundwater and drainage, so we can simulate retention measures (controlled drainage, ponds, rewetting, more soil organic matter) per parcel.*

## 1. What the current pipeline does, and what it can't do
`model.water_balance` is a FAO-56 single-layer bucket: plant-available water (field capacity minus wilting point, from SoilGrids) for 0–100 cm, Hargreaves ET0 from IMGW Tmax/Tmin, a fixed winter-wheat Kc curve, and the FAO-33 yield response. It is a reasonable baseline (FAO-56 is the standard), but it has **no groundwater, no capillary rise, no drains or ditches, no runoff or infiltration limits, and starts full on 1 March**. Those are exactly the processes that melioration and retention measures change, so to answer "what if we restore retention?" we need a model that includes them.

## 2. The physics in brief
- **Water moving through the soil (Richards equation):** ∂θ/∂t = ∂/∂z [K(h)(∂h/∂z + 1)] − S(h). Here θ is how much water the soil holds, h is the soil suction, K is how easily water flows through the soil, and S is water taken up by roots. Most Polish models use it ([Kuczuk & Pospolita 2014](https://yadda.icm.edu.pl/baztech/element/bwmeta1.element.baztech-1a337629-e728-404f-b209-03740e4e3f17/c/kuczuk_pospolita_modelling_4_2014.pdf), [2018](https://yadda.icm.edu.pl/baztech/element/bwmeta1.element.baztech-5920b907-2fd2-415f-8cd9-2be3c73333cf/c/kuczuk_pospolita_modeling_2_2018.pdf)).
- **Soil hydraulic properties (van Genuchten–Mualem):** each soil layer is described by θr, θs, α, n and Ks, which set how much water it holds and how fast water moves at a given suction. For Europe these are mapped at 250 m in **EU-SoilHydroGrids** (Tóth et al. 2017, [ESDAC](https://esdac.jrc.ec.europa.eu/node/49322), [JRC catalogue](https://data.jrc.ec.europa.eu/dataset/jrc-esdac-108), doi 10.1002/hyp.11203), for 7 depths down to 2 m. Free registration is needed. The direct ESDAC link may have expired; try the JRC catalogue.
- **Lower boundary (groundwater):** the water table and the pull of water upward from it (capillary rise). This matters most where groundwater is shallow. In a maize study it supplied about 41% of crop water use with the water table at 1 m, but only 6% at 2 m ([PMC5318869](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5318869/)). Kroes et al. 2018 ([HESS 22:2937](https://hess.copernicus.org/articles/22/2937/2018/)) show that ignoring capillary rise, and the drained water that comes back up, significantly underestimates yields.
- **Drains and ditches:** flow into drains at given depth and spacing (Hooghoudt/Ernst equations), and a weir or gate in the outlet holding the water level up (controlled drainage). These are built into SWAP and DRAINMOD.
- **Crop growth:** either a simple yield-response factor (FAO-33, what we use now) or a crop growth model (WOFOST, AquaCrop) that responds to water stress day by day.

## 3. Studies most relevant to us
| Study | Model | Where | Key result for us |
|---|---|---|---|
| de Wit et al. 2024, *J. Hydrol.* 628:130432 ([open access](https://edepot.wur.nl/645842)) | **SWAP** calibrated with PEST | 4 Dutch sandy fields, ≥5 years of measurements | Measured groundwater and soil moisture were reproduced accurately. With controlled drainage plus water fed back in (subirrigation), crop water use rose by **38–206 mm in dry years**, depending on how easily water moves through the subsoil. The added water needed was 664–728 mm. |
| Sustainability 2019, 11(15):4201 ([MDPI](https://mdpi.com/2071-1050/11/15/4201)) | **DRAINMOD**, calibrated and validated | Wielkopolska, tile-drained field | Closing drain outlets from 1–15 March raised the water table by **10–41 cm** and cut outflow by about **80%** (Mar–Sep). Starting later dropped the effect to 8–50%. Tested on a wet, a normal and a dry year (2014/2017/2018). |
| Kęsicka et al. 2023, *Appl. Sci.* 13:9077 ([MDPI](https://mdpi.com/2076-3417/13/16/9077/htm)) | DRAINMOD + climate scenarios | Wielkopolska | 108 controlled-drainage scenarios. Starting on 1 March works best; also reduces nitrate loss. |
| Bajkowski et al. 2024, *J. Water Land Dev.* 61:86–95 (doi 10.24425/jwld.2024.150263) | Ditch storage calculation | Poland, German-era ditch system | A fixed weir used **25%** of the ditch system's storage; adjustable weirs raised this to **42–65%**. |
| Agronomy 2023, 13(2):404 ([MDPI](https://mdpi.com/2073-4395/13/2/404)) | **SWAT** (calibrated 2010–2017) | Bystra catchment, eastern Poland (loess) | Scenarios for 2041–50: a pond on each farm vs. large reservoirs. Ponds raise water availability and reduce erosion. Closest catchment-scale analogue for loess areas such as Skalbmierz. |
| Smarzyńska & Miatkowski ([PAN](https://www.czasopisma.pan.pl//Content/100915/PDF/Smarzy%C5%84ska%20Miatkowski.pdf)) | SWAT | Zgłowiączka, central Poland | Tile drainage gives **78%** of the catchment's water yield. Drainage dominates lowland catchment hydrology. |
| AquaCrop, JECAM Wielkopolska 2024 ([Agronomy 14:854](https://mdpi.com/2073-4395/14/4/854)) | **AquaCrop** + Sentinel-2 NDVI | Polish fields | Winter wheat yield error 1.9–14.3% of the mean. Driving it with NDVI beat using leaf-area measurements. Reviewers noted water-stress results were not validated. |
| WOFOST, Opole (potato) ([PDF](https://agro.icm.edu.pl/agro/element/bwmeta1.element.agro-article-6bd0900c-b701-4a37-a443-c03ad354b5e9/c/Yield_prediction_for.pdf)) | **WOFOST 7.1** | Opole voivodeship | WOFOST is calibrated to Polish conditions and follows yield drops in drought years. |
| ITP-PIB 2022 ([PDF](https://www.kpodr.pl/wp-content/uploads/2023/11/Retencja-na-gruntach-zmeliorowanych.pdf)) | Review | Poland | **+1% soil organic matter ≈ +10 mm** water held in the top 30 cm. About 44% of farmland is drained. |
| Kozłowski & Komisarek 2018, *Soil Sci. Annual* ([DOAJ](https://doaj.org/article/ee9b3b6e7781490b8e2ddebd913d2c0d)) | LiDAR terrain indices | Central Poland moraine | Depth-to-water and the wetness index (TWI) were the terrain measures most strongly linked to soil properties. Supports using the LiDAR terrain model to find wet spots and depressions. |

**Gaps found:** no published HYDRUS or SWAP calibration for winter wheat on Polish loess, and no Polish study that measures in mm how much water reviving German-era drainage would hold. A calibrated model for our parcels would itself be new work.

## 4. Tools (open source, usable from Python)
| Tool | What it does | Python | Fit for us |
|---|---|---|---|
| **SWAP** (Wageningen) | Richards equation for soil water + groundwater + drains/ditches with **controlled drainage weirs** + optional WOFOST crop growth | **pySWAP** 0.3.9 ([PyPI](https://pypi.org/project/pyswap), [docs](https://zawadzkim.github.io/pySWAP/)), a wrapper around the SWAP program; a Docker image is provided | **Best single fit.** One model covers soil, groundwater, drains, ditch weirs and crop. Already used for controlled drainage (de Wit 2024). |
| **HYDRUS-1D** | Reference model for water movement in the unsaturated soil (Richards equation) | [phydrus](https://github.com/phydrus/phydrus) (needs compiled HYDRUS 4.08) | Rigorous soil physics, but no drains, ditches or crop growth. |
| **DRAINMOD** | Field drainage and controlled drainage (water table, outflow) | None (Windows program) | Proven in Wielkopolska, but harder to automate. |
| **AquaCrop-OSPy** | FAO water-driven crop yield model with groundwater depth | `pip install aquacrop` ([docs](https://aquacropos.github.io/aquacrop)); FAO released official Python code for v7.3 | Good per-parcel yield under water stress; simple, calibrated in Poland. |
| **PCSE / WOFOST 7.3/8.1** | Crop growth, potential vs. water-limited yield | `pip install pcse` | Strong crop model, simple soil water. |
| **SWAT** | Catchment hydrology (ponds, reservoirs, tile drains) | SWAT+ with Python tools | For gmina/catchment scenarios (ponds, mill ponds), not single parcels. |

## 5. Inputs: what we have and what to add
| Input | Source | Status |
|---|---|---|
| Daily weather (P, Tmax, Tmin; wind and humidity for full Penman-Monteith) | IMGW synop (have); ERA5-Land as alternative | ✔ have P/T; add humidity and wind for Penman-Monteith |
| Soil layers & van Genuchten parameters | EU-SoilHydroGrids 250 m, 7 depths; soil map 1:5000 for parent rock and soil type (have) | ✖ download (registration) |
| Field capacity / wilting point | SoilGrids wv0033 / wv1500 (have) | ✔ |
| Depth to groundwater, aquifer lithology | PIG-PIB hydrogeological map MHP 1:50k, first-aquifer layer (PPW-WH): depth to water, water-table contours, flow directions ([PIG-PIB](https://www.pgi.gov.pl/en/services/geological-information/hydrogeologicznej.html), [metadata catalogue](https://metadane.pgi.gov.pl)); PSH monitoring wells | ✖ find WMS/GIS (unverified) |
| Drains, ditches | BDOT10k ditch layer (SWRM); Wody Polskie drainage register; old maps (see `german_melioration_report.md`) | ✖ |
| Terrain, depressions, wetness | LiDAR terrain model NMT 1 m (Geoportal) → TWI, depth-to-water, sink filling | ✖ |
| Crop | crop-type subagent (in progress) | ⏳ |
| Validation | GUS yields (have); Copernicus satellite soil moisture SWI 1 km; Sentinel-2 NDVI; IMGW/IUNG drought indices | partly |

## 6. Recommended approach
1. **Step 1, in our own code (days):** upgrade the bucket.
   - Use several soil layers (0–30 / 30–60 / 60–100 / 100–200 cm) with parameters from SoilGrids or EU-SoilHydroGrids.
   - Add runoff with the SCS curve number (soil group from the soil map, slope from the terrain model).
   - Add capillary rise from the PIG groundwater depth (FAO-56 Annex 8 / Liu et al. type functions).
   - Run the model continuously from autumn so the soil starts each season in a realistic state, instead of assuming full on 1 March.
   - Switch to Penman-Monteith ET0.
   - Validate against GUS regional yields 2005–2025 (already wired up) and Copernicus SWI.
2. **Step 2, SWAP through pySWAP (weeks), per parcel group:** group parcels by soil type, soil-map complex, groundwater-depth class and drainage. Run SWAP with WOFOST wheat for each group and scenario:
   - (a) current state
   - (b) controlled drainage from 1 March (weir crest 30–60 cm below the surface)
   - (c) ditch retention with adjustable weirs (25% → 65% storage use)
   - (d) +1% soil organic matter (adjusted water-holding parameters)
   - (e) rewetting of depressions and old wetlands

   Outputs per parcel: actual crop water use, transpiration deficit, groundwater recharge, drain outflow, water-limited yield → revenue.
3. **Step 3, catchment (optional):** SWAT+ for the gmina's catchments, to test ponds and mill ponds against downstream flow and erosion (Bystra 2023 setup).
4. **Calibration and honesty:** without field soil-moisture or groundwater measurements, calibrate the year-to-year pattern to GUS yields and Copernicus SWI, and borrow parameter ranges from de Wit 2024 and the Wielkopolska DRAINMOD studies. Report scenario results as ranges.

**For Skalbmierz specifically:** deep loess and a deep water table make capillary rise negligible, and tile drainage is rare. Here the relevant retention levers are runoff/erosion control (terraces, balks, field ponds), soil organic matter and valley-floor ponds. Controlled-drainage scenarios belong in a drained lowland gmina in the former German areas (Wielkopolska, Pomerania, Lower Silesia, Warmia-Masuria).
