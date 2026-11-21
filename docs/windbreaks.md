# Where a windbreak helps and where it is not needed (`dzialki/shelter.py`, `parcel_plan.py`)

1. **Obstacles from BDOT10k around the field (500 m)**, with heights estimated from attributes:
   - buildings: 3 m per storey + 2 m;
   - forest 20 m, small forest 15 m, woodland strip 12 m, young woodland 6 m;
   - orchards 4 m;
   - tree rows 12 m, hedges 2.5 m, single trees or groups 12 m.

   The list is saved as `data/plan/<parcel>_obstacles.csv` (what, height, distance, direction,
   how far it shelters).
2. **Today's shelter.** For each of 16 wind directions, the wind reduction behind every obstacle
   follows shelterbelt curves of the Brandle et al. (2004) type:
   - porous rows: ~50 % at 1–6 H, fading to 0 at 15 H;
   - solid or dense obstacles: ~60 % up to 4 H, fading to 0 at 10 H.

   The directions are weighted by their share of April–July wind power (IMGW). Result: the share of
   drying wind the field is already sheltered from.
3. **Edges.** The boundary is cut into ~25 m pieces. New 10 m tree rows are added greedily, each
   time on the piece that adds the most shelter per metre. Adding stops when a piece adds less than
   half of the best piece's gain (minimum 2 points per 100 m). Each piece gets a status:
   *proposed*, *already sheltered*, *building / forest on it*, *little drying wind from this
   side*, or *optional (small gain)*. Rows are not proposed where the field has no dry-year
   shortfall.
4. **Water effect.** Penman-Monteith ET0 is computed with the wind reduced by the field-mean
   sheltered share. Running that through the drought water balance gives the dry-year shortfall for
   open field, today, and with the new rows.

| Parcel | Sheltered today | With new rows | New rows | Evaporation Apr–Sep | Dry-year shortfall |
|---|---|---|---|---|---|
| Skalbmierz, vegetables on loess | 9 % | 32 % | 170 m (west edge; south end already sheltered by trees) | −4.6 % | 98 → 83 mm |
| Skalbmierz, winter wheat on loess | 17 % | — | none (no water shortfall) | — | 0 mm |
| Pniewy, grassland on sand | 15 % | 29 % | 225 m (west edge; east edge = forest) | −3.2 % | 415 → 390 mm |

**Limits:**
- Heights are estimated, and the shelter curves come from the literature; nothing is measured here.
- Only the wind term of evaporation changes. Warmer, more humid air in the lee, root competition and
  shading at the field edge are not modelled.
- Gaps between obstacles and how porous they are are idealised.
