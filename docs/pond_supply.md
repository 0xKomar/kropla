# Linking pond sites to the drought shortfall (`pond_supply.py`, `dzialki/ponds.py`)

**What it does.** For each pond site that `parcel_terrain.py` finds on LiDAR (a basin behind a
1.5 m dam, its volume, surface and contributing catchment), it runs a daily pond water balance for
2004–2025, coupled with the parcel's crop water balance from `dzialki/drought.py`:

- **In:** catchment runoff (SCS-CN with the catchment slope, arable cover, the parcel's soil group and wetness) plus rain on the pond.
- **Out:** open-water evaporation (1.05 × ET0), seepage (assumed 1–15 mm/d by soil category), overflow.
- **Use:** on in-season days when the crop is stressed, the parcel is irrigated back to half of the readily available water (80 % efficiency, ≤ 25 mm/d), only from water actually in the pond.
- **Output:** the share of the dry-year shortfall the pond covers. Band: CN ±5 and seepage ×0.5/×2. A sizing run shows how coverage grows with a dug pond (2 m deep).

**Run:** `uv run --no-sync python pond_supply.py [parcel_id ...]` → `data/ponds/pond_supply.{json,png}`.

## Reasonableness checks

| Check | Result | Verdict |
|---|---|---|
| Water budget closes | error 0.000 m³ on every run | ✔ (found and fixed: a −1e-13 m³ rounding gave NaN storage → "free" irrigation; a pond that started half full lent the dry years water it never collected; it now starts empty) |
| Catchment runoff vs measured Polish loess catchment: 3.7 % of rain, 0–8.6 % by year (Janicki et al. 2025) | loess: **4.2–5.9 %** mean, 0.3–16 % by year (median 2.9–4.6 %) | ✔ mean; wet years run high. **Found and fixed:** silt/loam soils had been put in hydrologic group C (12 % runoff); USDA puts them in B. This also lowers runoff in the drought model. |
| Runoff on loose sand | 0.25 % of rain | plausible: rain infiltrates |
| Pond empties by August | loess vegetable parcel 76 % of years with the small LiDAR basins; sand 100 % | consistent with small farm ponds drying out in summer |

## Results (three test parcels)

| Parcel | Crop / soil | Dry-year shortfall | LiDAR pond sites (1.5 m dam) | Covered | Dug 2 m pond: volume → covered (band) |
|---|---|---|---|---|---|
| Skalbmierz 271/2 | winter wheat on loess, 8.7 % slope | **0 mm** | 48–830 m³, fill every year | not needed | — |
| Skalbmierz 417/2 | **vegetables on loess**, 8.9 % slope, 1.7 ha | **105 mm = 1,780 m³** | 113–138 m³ | **3–4 %** | 500 m³ → 20 %; 1,000 → 37 % (26–40); **2,000 → 56 % (35–71)**; 4,000 → 61 % (33–88) |
| Pniewy 75/1 | grassland on loose sand, 5.6 % slope, 4 ha | **407 mm = 16,400 m³** | 1,076–4,157 m³ | **~1 %** | any size → ≤ 2 % |

What it tells a farmer:
- **Loess with summer crops: a pond can work, but only a dug one of ~1,000–2,000 m³** (3–6 % of the
  parcel's area), which covers roughly 40–55 % of a dry-year shortfall. Natural LiDAR basins are too
  small (~120 m³). Beyond ~2,000 m³ the limit is the water that runs off, not the size.
- **Loose sand: runoff-fed ponds don't work.** Rain soaks in, so ponds stay empty. A pond there
  could only be fed by groundwater. Near Pniewy the Brody piezometers show a 1.7 m water table, so
  a dug pond reaching it might work, but we can't model that yet (our water-table model misses the
  shallow layer, see `docs/obs_validation.md`).
- **Loess with winter cereals: no pond needed.**

## Limits

- Catchment soil and wetness are taken from the target parcel (proxy); catchment land use is assumed arable.
- Seepage rates are assumed (no Polish farm-pond measurements used); they dominate the low band.
- No snowmelt or frozen-soil runoff, no groundwater exchange, no evaporation reduction by shading.
- Irrigation is idealised (on stress days, no labour or energy limits); costs are not included.
- **Not validated against a real pond.** The runoff part is checked against a measured catchment; the pond storage and irrigation parts are physics plus assumptions.
