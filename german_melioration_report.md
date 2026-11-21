# German-era melioration in Poland — sources, evidence and how to use them

*Report, 2026-11-21. Purpose: find where pre-1945 German drainage systems (and the hydrology they managed) are documented, and how that knowledge could guide restoring water retention on farmland. Items marked **[unverified]** could not be opened or confirmed during research.*

## Summary
- Pre-1945 drainage in the former German provinces (Pomerania, Silesia, East Prussia, Lubusz, Greater Poland) was built mainly in 1850–1918 and 1926–1930 by water cooperatives (*Wassergenossenschaften*). Their plans survive in **Polish State Archives**, **Wody Polskie** (inherited WZMiUW archives) and **Geheimes Staatsarchiv PK (Berlin)**.
- Old topographic maps (**Messtischblatt 1:25k**, KDR 1:100k, Urmesstischblatt) show the pre- and early-drainage water network: wetlands, ditches, mill ponds, old channels. Most are free scans; a few are already georeferenced.
- These systems were designed to **remove** water quickly (one-way drainage). Restoring retention today means mostly **controlling outflow** (adjustable weirs, *zastawki*), rewetting drained peat and depressions, and raising soil organic matter — not simply rebuilding the old layout.
- Measured gains: adjustable weirs raised used ditch storage from **25% to 42–65%** (Bajkowski et al. 2024); +1% soil organic matter ≈ **+10 mm (100 m³/ha)** retention in the top 30 cm (ITP-PIB 2022).

## 1. Pre-1945 German drainage records
- **Polish State Archives** — https://www.szukajwarchiwach.gov.pl. Search for fonds like "Wassergenossenschaft", "Meliorationsbauamt", "Wasserbuch" and "spółka wodna".
  - Examples: Deichinspektion Elbing 1727–1938 (zespol/150139), Wasserbauamt Dirschau 1861–1920 (zespol/150207).
  - Landratsamt and Regierung fonds in Szczecin, Koszalin, Wrocław, Opole, Olsztyn, Gorzów, Poznań and Bydgoszcz usually contain cooperative files.
  - Mostly not digitised; ask the reading room for copies. Which fonds hold actual drainage plans: [unverified].
- **Wody Polskie, Zarządy Zlewni** (inherited the WZMiUW archives) — the official register of drainage systems (*ewidencja urządzeń melioracji wodnych*). Anyone can view it free of charge: Prawo wodne art. 196, Dz.U. 2020 poz. 1165. Apply in writing to the local Zarząd Zlewni. Often includes German drainage plans.
- **Geheimes Staatsarchiv PK, Berlin**, Rep. 87 — files on drainage cooperatives in the former eastern provinces. Search the catalogue via deutsche-digitale-bibliothek.de / archivportal-d.de.
- **Pilecki Institute archive guides** — https://archiwum.instytutpileckiego.pl (has a "Wasserwirtschaft und Landeskultur" section).
- Intensive drainage periods (ITP-PIB 2022): 1850–1918 and 1926–1930.

## 2. Historical topographic maps
| Source | Series | Access |
|---|---|---|
| http://mapywig.org | Messtischblatt 1:25k, KDR 1:100k, WIG, Austrian 1:75k, Russian 1- and 3-verst | Scans, **not georeferenced** |
| http://igrek.amzp.pl (Mapster) | Messtischblatt, KDR, WIG, AT/RU | Scans plus a sheet index [WMS unverified] |
| https://kartenforum.slub-dresden.de | Messtischblätter 1886–1945 | Georeferenced, WMS/WCS [eastern coverage unverified] |
| https://davidrumsey.georeferencer.com | KDR 1:100k (1893) | Georeferenced, WMTS/XYZ |
| geoportal.gov.pl → Dane archiwalne | Polish topographic maps 1950s–70s | WMS/WMTS [endpoint unverified] |
| https://atlas.ihpan.edu.pl/pastmaps/ | **Mapa Kwatermistrzostwa 1:126k (1843), Congress Poland — covers Skalbmierz** | Georeferenced viewer, CC BY-NC |
| https://maps.arcanum.com | Austrian military surveys 2 and 3 (Galicia) | Viewer; XYZ access is paid |
| https://iaepan.edu.pl/galicja/ | Josephine survey of Galicia 1779–83, 1:28.8k | Viewer |
| polona.pl | Single sheets | Scans |

## 3. Current drainage datasets
- **Wody Polskie drainage inventory**, finished 12 Dec 2025 in 15 Zarządy Zlewni, produced digital vector data. No public WMS; request extracts from the Zarząd Zlewni.
  https://www.gov.pl/web/wody-polskie/wody-polskie-zakonczyly-inwentaryzacje-urzadzen-melioracji-wodnych-oraz-gruntow-zmeliorowanych-na-terenie-15-zarzadow-zlewni
- **QGIS plugin "Wody Polskie WMS"** (MPHP10k, PPSS drought layers). It has no melioration layers.
- **BDOT10k** (free GML): layer SWRM holds watercourses including drainage ditches; layer PTWP holds water bodies.
- **GUS BDL** has no drained-area figures per gmina. Available instead:
  - P3470 small retention — voivodeship level only
  - variable 472069 — gmina spending on melioration (budget chapter 01008)

## 4. Restoring water retention: programmes and evidence
- **Drought plan PPSS 2021–2027** (Dz.U. 2021 poz. 1615), 27 actions; an update (aPPSS) is in draft. Wody Polskie runs a "Retencja dla rolnictwa" programme.
- **ITP-PIB 2022, "Retencja na gruntach zmeliorowanych":**
  - About 44% of farmland is drained; about 23% of it needs rebuilding.
  - About 4.0 M ha of arable land has tile drainage.
  - About 80% of peatlands are degraded.
  - **+1% soil organic matter ≈ +10 mm (100 m³/ha) retention in the top 30 cm.**
  - It recommends controlled outflow (ditch gates, *zastawki*).
- **Bajkowski et al. 2024**, J. Water Land Dev. 61:86–95, doi:10.24425/jwld.2024.150263. A German-style fixed weir used 25% of the ditch system's storage capacity; adjustable weirs raised this to 42–65% (storage from 1,503 to 3,276 m³).
- **KSOW 2025 e-poradnik** — https://ksow.pl/files/portal/Publikacje/Melioracje_retencja_wodna_e-poradnik_2025.pdf

## 5. Workflow for one gmina
1. Get the map sheets: Messtischblatt / WIG 1:25k; for the Russian partition, Mapa Kwatermistrzostwa 1843; for Galicia, Austrian maps.
2. Georeference in QGIS: sheet corners in EPSG:4314, 10–20 ground control points, polynomial-2 or TPS transform, then reproject to EPSG:2180. Expect 10–30 m error.
3. Digitise old wetlands, ponds and mill ponds, old river channels and ditches.
4. Overlay on:
   - ULDK parcels
   - BDOT10k SWRM/PTWP
   - the drainage register
   - the soil map (2z/3z complexes and muck soils indicate wet ground)
   - the LiDAR terrain model NMT 1 m (wetness index, depressions)
5. Score parcels: historical wetland now arable, depression or high wetness index, an existing ditch where a gate could go, wet or organic soil. Storage ≈ ditch volume × 25–65%.
6. **Skalbmierz** (Russian partition, loess): there are no German records. Use Mapa Kwatermistrzostwa 1843, Russian maps of ~1910, WIG 1930s maps and Polish 1:10k maps from the 1960s–70s. On loess, mill ponds and erosion-control structures matter more than tile drains.
