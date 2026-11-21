# Response to `reports/Code review and data use.md`

Branch `fix/code-review`. Each point was checked against the code before any change.

| # | Point | Verdict | What changed |
|---|---|---|---|
| 1 | Live report (`parcel_report.py` / `waterhistory.py`) uses `AWC_BY_COMPLEX` ≈ 171 mm and 1 m roots vs Rosetta 0–200 cm ≈ 268 mm | **Agreed** | Not changed here: these modules belong to the live-report work by other contributors. Proposed fix below. |
| 2 | Drought reference parcel used the actual soil's hydrologic group and capillary lift | **Agreed, a real bug** | `build_runs` derives all soil-dependent parameters (available water, hydrologic group, capillary λ) from the soil state of each run. Test: the reference deficit is identical for every parcel (`tests/test_drought.py`). |
| 3 | Profiles extrapolated to 2.5 m from one topsoil code; `pl` parcel TAW 26 mm | **Partly agreed** | By the soil-map convention, a symbol without an underlay means the same texture through the mapped 150 cm, and all rooting depths are ≤ 150 cm. So the extension is not the error. The error was Rosetta's very low water capacity for loose sand (0.032). The central estimate now uses at least the FAO-56 minimum for sand (0.05); the dry bound (pF 2.2) keeps Rosetta. Documented in `profile_from_soil_map`. |
| 4 | Shares computed on a filtered subset | **Agreed** | `summary.json` reports the points excluded, by reason, and says that shares describe the modelled agricultural area. |
| 5 | Mixed estimators (unique-parcel area vs point counts) | **Agreed** | `drought_causes.py` weights parcels by sample points. `run.py` still mixes them (left as is; `run.py` is superseded by the drought module for drought work). |
| 6 | Groundwater "head" variant is a threshold, not the head model | **Agreed, and worse than reported** | 2–4 m water tables were set to −200 cm, exactly the bottom of the SWAP column. SWAP rejects that, so **all those site-years failed silently** and dropped out of the comparison. Now −195 cm. Added a bracketing variant (`head_strict`: 2–4 m = free drainage); 84 cached failures cleared. |
| 7 | `IIa`/`IIb` site-years dropped | **Agreed** | Mapped to II. Also cleared 354 cached "no soil data" failures, which would otherwise keep those site-years out. Common sample 263 → 271. |
| 8 | Axis order unverified; LOO neighbour residuals optimistic | **Agreed** | `gw_heads.check_axis_order()` checks two known NMT heights (Poznań 81.7 m, Skalbmierz area 252.8 m). `main()` asserts that well levels agree with LiDAR (median abs < 2 m; swapped axes would give tens of metres). LOO is now exact (Sherman-Morrison refit without the held-out well). Result: median error 2.12 m (was 2.11): the optimism was negligible. |
| 9 | Three winter-wheat parameterisations | **Agreed** | See the proposal below. |
| 10 | Best HYPRES setup not the default | **Agreed** | `swap_parcel.py --preset lit` (default) = soil-map texture by depth → HYPRES, h3 −8000/−10000 cm, 200 cm roots; `--preset legacy` keeps the old setup. The help text says that even this setup is worse than the site-mean baseline. |
| 11 | `deficit_wv_mm` is not a 0–200 cm estimate | **Agreed** | Labelled as a scaled 0–100 cm proxy (comment, summary note, renamed key). |
| 12 | "variance share" is a squared correlation | **Agreed** | Renamed to `corr2_assumed_soil_factor_vs_index`. |
| P2 | Scripts run on import | **Agreed** | `lit_tests.py`, `lit_tests2.py`, `groundwater_test.py` now have `main()` guards. |
| P2 | `pytest` not installable | **Agreed** | `[dependency-groups] dev = ["pytest"]`. `uv run --no-sync python -m pytest tests`: 16 tests pass (including `test_drought.py`). |
| P2 | Stale COBORU input cache, mazowiecki n = 8 skill, `nmt_window`/`bdot` CRS, SoilGrids date | Agreed | Not done in this pass. |
| — | Final dataset report not used in code | **Agreed** | Now used: EUGM groundwater series, IMGW leave-one-station-out, COBORU phenology dates (`validate_inputs.py`). Still not used: LUCAS, EU-HYDI, SWI/SSM, AgERA5/E-OBS, SATMIROL, EUPTFv2, Wody Polskie (registration or request needed; satellite paused by the user). |

## Re-run results after the fixes

COBORU, 271 common site-years (`groundwater_test.py`, `lit_tests.py`):

| Variant | RMSE dt/ha | Bias | r between sites |
|---|---|---|---|
| Soil class, free drainage | 35.3 | −22.6 | 0.27 |
| Uniform 1.5 m water table | 30.4 | −11.2 | 0.01 |
| Head-model water table (3-bin / strict) | 33.6 / 34.9 | −18.1 / −21.8 | 0.22 / 0.28 |
| H6 HYPRES + T&A, test 2021–25 | 30.2 (site-mean baseline 23.5) | −14.8 | 0.22 |

The conclusions stand. Site-specific groundwater helps a little. The uniform-table gain comes
from compensating the bias, and it destroys the ranking between sites. No setup beats the
site-mean baseline on absolute yield.

## Proposal for #1 and #9 (needs the live-report owners)

One parameter source, imported everywhere:
- **Soil water:** `dzialki.drought.taw_mm(profile_from_soil_map(...), root_cm)`, i.e. soil-map
  texture by depth, Rosetta at pF 2.0 with the FAO-56 floor, and the pF 2.2 band. It is parcel-scale (the
  1:5000 map) and has a stated uncertainty. SoilGrids+Rosetta 0–200 cm stays as the fallback
  where the map has no texture.
- **Crops:** `dzialki.drought.CROPS` (Kc nodes, rooting depth, p, Ky) for every module; the
  winter-cereal calendar was checked against COBORU dates (`validate_inputs.py phenology`).
- `waterhistory.py` would import both instead of `AWC_BY_COMPLEX` and its own Kc table.
