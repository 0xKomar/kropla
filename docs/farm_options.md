# Checking every option on every parcel: crop, sowing date, soil, runoff, pond

`farm_options.py` runs each option through the calibrated drought model (`dzialki/drought.py`) and values it in money (`dzialki/economics.py`). It does this for every arable parcel in the gmina sample of `drought_causes.py`: Pniewy has 73 parcels on sands, Skalbmierz 114 on loess. The weather is IMGW 2005–2025. Prices are GUS 2023–25 and costs come from the WODR/PODR 2025 budgets. The yield response has three variants: low (GUS fit), central (mean) and high (FAO-33). Gains are per hectare and year and are net of each option's own cost. One run takes about 50 s per gmina.

```
uv run --no-sync python farm_options.py --gmina Pniewy      # -> data/economics/options_Pniewy.{json,png}
```

## Results (after the review fixes of 2026-11-22: weather bugs, prudent prices, yield levels)

| option | Pniewy (sand) | Skalbmierz (loess) | Kruszwica area (Kujawy) |
|---|---|---|---|
| **catch crops / +1 % organic matter** | +5.7 mm in dry years; **+48 zł/ha/yr**; pays on 100 % of the area | 0 mm; 0 | +3.9 mm; +26; 100 % |
| **no-till with residue mulch** | +7.5 mm; +336 (water part only **+36**) | 0 mm; +300 (all cost savings and eco-scheme) | +9.4 mm; +354 (water part +54) |
| **subsoiling, light soils only** | **+18 mm; +54**; 84 % of the area | 3 parcels; −74 | +12 mm; +6; 52 % |
| **keeping runoff on the field** (slope ≥ 2 %) | 0 mm; −100 | 0 mm; −100 | 6 parcels; 0 mm; −100 |
| **spring crops sown 10 days earlier** | no benefit in the water model; −86 | −1 | −69 |
| **better cereal / rapeseed / maize for the soil complex** | median 0; 46 % of the area gains ≥ 200 zł/ha (mostly maize on sand → rapeseed / triticale / rye) | median +1 517; 79 % (wheat / maize → rapeseed) | median +926; 79 % |
| **pond as the water source** (stored water 3.1 zł/m³ + pumping 0.74) | water worth 0.79 zł/m³: never | potatoes 3.6 zł/m³: pays only with a cheap pond (≤ ~10–15 zł/m³ to dig) | 0.56 (p90 2.8): no |

## What this means for a farmer

1. **Crop choice is the biggest lever.** It is worth thousands of zł/ha; every other option is worth tens to hundreds.
   - On light sand, grain maize loses money in most years. Rapeseed (on the better complexes), triticale or rye do better, also at low prices.
   - On loess and in Kujawy, rapeseed comes out ahead of wheat at prudent prices. Rotation caps it at about one year in 3–4, so the advice is "more rapeseed in the rotation", not "rapeseed everywhere".
   - Potatoes and sugar beet are left out of the crop-change advice unless the farmer already grows them: they need a contract, storage and machinery, and the potato price swings 2–3× between years.
2. **Soil measures help on sand, little on loess.** On loess the soil already holds enough water.
   - Catch crops cost almost nothing with the eco-scheme and add +25–50 zł/ha a year on sand.
   - Subsoiling adds ~18 mm in dry years on light soils and roughly pays for itself.
   - No-till pays mostly through saved ploughing and the eco-scheme. Its water effect is small (+7.5 mm), and a 13-year Polish trial found no consistent difference in stored water.
3. **Keeping runoff on the field does not save water on these parcels.** Sand soaks the rain up, and loess loses only ~4–6 % of it as runoff (`pond_supply.md`). It is still worth doing against erosion on loess slopes, but that benefit is not valued here.
4. **Earlier sowing: the water model cannot show a benefit.** Moving the season 10 days earlier does not lower the deficit in the bucket. The yield benefit IUNG reports (late sowing of spring barley in the third decade of April costs >20 % in some years) comes from phenology: tillering in cool weather, flowering before the heat. The bucket does not model that. Keep the agronomic advice "do not sow late", but the model gives no money figure for it.
5. **A pond is a water source only for high-value crops on loess or loam, and only if it is cheap to dig.** It is not an option on sand. It also needs irrigation equipment, which is valued separately in `farm_economics.py`. There, irrigating potatoes is close to break-even only on light soils in dry regions and with a good contract (`farm_economics.md` §4).

## Limits

- **Crop suitability by IUNG soil complex is a simplified table** (`SUITS`, [U]). Rotation, the contract market (beet, potatoes) and a farm's machinery are not checked.
- **Yields depend only on water and the regional potential.** Fertility, pH, disease and cultivar are not modelled, so a crop's advantage on poor soil can be overstated.
- **The water effects of mulch, subsoiling and organic matter are scenario assumptions** from FAO-56 and the Polish literature cited above, not measurements. Polish results on no-till and soil water are mixed.
- **Costs marked [U] have no Polish source.** The eco-scheme rates are 2025 estimates (MRiRW point value ~92.8 zł).
