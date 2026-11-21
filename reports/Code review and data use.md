# Code review and data use

*Review date: 2026-11-21. Reviewed commit: `56f6b39` (`Merge branch 'feature/drought-causes'`). Working tree was clean during the review. All Python modules compile; `pytest` is not installed in the main `.venv`, so the tests in `tests/` were not run.*

## Short answer

**The implementation used the earlier review and two of the research notes, but almost none of the final dataset report.**

Evidence from the commit history:

- `4c3405a` — “address review in `docs/problems.md`” — the main fixes are real: declared crops, wheat-only bucket, 200 cm root zone, Rosetta/SoilGrids reconciliation, BDL zero handling, leave-one-year-out benchmark, `wheat_index_dt_ha` relabelling, limitations block.
- `d9a35e8` — “Plug-test literature soil/stress parameters” — used **HYPRES** from the soil-hydraulics note.
- `237d61a` / `e4af360` — groundwater work — used **PIG-PIB MWP wells** and the **Fan et al. 1 km water-table map**.
- `56f6b39` — drought-cause model — uses the 1:5000 WMS texture codes, but not the GML/`operat` data recommended in the report.

| Research input | Used in code? | Where |
|---|---|---|
| `docs/problems.md` review | **Yes, substantially** | `docs/problems_response.md`, `VALIDATION.md`, `run.py`, `swap_parcel.py`, `coboru_validate.py`, `yield_links.py`, `sources.py` |
| Soil hydraulics note | **Yes** | HYPRES in `coboru_validate.py:92-140`, `lit_tests.py` |
| Groundwater note | **Partial** | PIG-PIB MWP + Fan map in `dzialki/groundwater.py`, `gw_heads.py`; no EUGM, no PIG MHP/PSH request |
| Weather note | **Partial** | fuller IMGW station table/altitudes in `dzialki/imgw.py`; `run.py` still uses old 3-station IDW, no AgERA5/E-OBS/elevation correction |
| Crop note | **Partial** | extra COBORU fields (disease, lodging, wax ripeness); no SATMIROL, HRL Crop Types or HR-VPP |
| Drainage note | **No** | Wody Polskie / ITP-PIB / Sojka / Kęsicka / AgHMM appear only in docs, not code |
| Final report `reports/Farm model validation datasets.md` | **Essentially no** | Written at 17:32, after the last model commits at 17:16; EUGM, LUCAS, EU-HYDI, Copernicus SWI/SSM, AgERA5, E-OBS, SATMIROL, EUPTFv2 and Wody Polskie appear only in reports/notes, not in executable code |

So: **yes to the review and a few notes, no to the report’s main dataset recommendations.** The code did not adopt the new validation data sources.

## Code review — current `main` at `56f6b39`

I compiled all Python modules successfully. `pytest` is not installed in the main `.venv`, so I could not run the test suite; that is itself a reproducibility problem.

### P0 — correctness and model consistency

#### 1. The live farmer report uses a much lower soil-water capacity than the validated model

`parcel_report.py:88-95` picks `AWC_BY_COMPLEX` from `dzialki/waterhistory.py:54-56` before SoilGrids/Rosetta. On the 137 parcels with both estimates:

- `AWC_BY_COMPLEX`: mean **170.6 mm**
- `run.py` Rosetta 0–200 cm: mean **268.1 mm**
- correlation **−0.05**, mean difference **−97.5 mm**

`waterhistory.history` then uses `taw = awc_mm * min(zr, 1.0)` (`waterhistory.py:180`), i.e. a 1 m root zone, while `run.py` uses 0–200 cm. The farmer-facing 10-season water history is therefore much drier than the model the project claims to have harmonised. This directly contradicts `docs/knowledge-base/modele-i-walidacja.md` (“TAW z SoilGrids+Rosetta, 0–200 cm”).

**Fix:** use `soilhydro.profiles_for_points` or a single agreed AWC definition in both paths; if the live report intentionally uses 1 m, label and recalibrate it.

#### 2. The drought-cause decomposition contaminates its own reference state

In `dzialki/drought.py:311-332`, `layers` switches to `REFERENCE_SOIL` when `act["soil"]` is false, but:

- `hg = "ABCD".index(r.hydro_group)` still uses the *actual* soil’s hydrologic group;
- `capillary_lambda_m(r.layers, ...)` still uses the *actual* soil layers.

So the “well-buffered reference parcel” is not fixed, and the Shapley values for soil/runoff/groundwater are not a clean decomposition. This propagates into `main_cause`, `main_fixable_cause` and the `why` text.

**Fix:** derive CN and capillary rise from `layers` and a reference hydrologic group whenever `act["soil"]` is false, then re-run the decomposition.

#### 3. Soil profiles are extrapolated to 2.5 m from a single topsoil code

`dzialki/drought.py:102-116` ignores the `markers` argument and extends the last known texture to 250 cm. In `data/drought/Pniewy/parcels.csv`, the first parcel is `pl:0-250` from only `PODLOZE1`, giving TAW **26 mm** against the reference’s **158 mm** and a “soil” contribution of **+172 mm**. That is likely a large overstatement when the subsoil is loam/clay.

**Fix:** use `MIAZSZOSC1..5` markers, cap the profile at the known depth, and fill unknown subsoil from SoilGrids/Rosetta or mark it unknown.

#### 4. The drought model is fitted to a biased parcel subset

`drought_causes.py:189-191` keeps only parcels with `crop_share >= 0.5`, a known crop group and a mapped soil profile. The Pniewy run models **78 of 153** parcels. `summary.json` reports `modelled: 78`, but `crop_groups_area_share`, cause shares and measure gains are all computed on that subset, not the gmina.

**Fix:** add the excluded area/crop mix, or use inverse-probability weights; otherwise the headline “main cause” shares are not representative.

### P1 — statistical and integration bugs

#### 5. Crop-area estimation mixes two different sampling weights

`run.py:149-151` computes `crop_shares` by area-weighted unique parcels, while `arable_ha` is point-based (`arable_hits / len(pts)`). `run.py:177-178` weights the yield mean by whole parcel area, not wheat area; `run.py:189` multiplies the point-based arable area by the parcel-area-weighted wheat share. The two are not the same estimator.

For the current sample:

- wheat share by unique-parcel area: **42.5%**
- wheat share by parcel count: **30.7%**
- 35/148 parcels are declared wheat.

Large parcels are overrepresented in the unique-parcel set. Use point-count weights or inverse inclusion probabilities, and weight the wheat mean by `area_ha * crop_share` if the output is meant per wheat hectare. Otherwise the `wheat_ha_estimate` and water-use totals are biased.

#### 6. The groundwater “head” variant is a threshold, not the head model

`coboru_validate.py:187`:

```python
model_kw["gwl"] = (-max(wtd * 100, 80.0) if wtd <= 2.0
                   else -200.0 if wtd <= 4.0
                   else None)
```

A site with a 3.5 m water table is simulated with a constant 2 m table. The `gwl="head"` result is therefore not the head model; it is a three-bin approximation. Since the report’s conclusion “groundwater is not the main cause” rests on this test, add a continuous-depth run and a sensitivity band, or label the result as a threshold experiment.

#### 7. `norm_class` drops IIA/IIB site-years

`coboru_validate.py:92-114` has `CLASS_TEXTURE` entries for I, II, IIIA, IIIB, IVA, IVB, V, VI, but `norm_class` only maps bare `III`→`IIIA` and `IV`→`IVA`. `IIA` and `IIB` return `None`; `class_soil` then returns `None` and those site-years error out. That is why the class/HYPRES variants have 263 common site-years while the SoilGrids variant has 305. Add IIA/IIB mappings or map them to II, then re-run the common-site comparison.

#### 8. The groundwater head model has unverified axis-order assumptions

`gw_heads.py:40` sends the NMT point list as `northing easting`, and `gw_heads.py:61` assigns `WSP_X_1992` to easting. If either the PIG-PIB layer or the NMT point service uses the opposite order, the entire head model is wrong. The reported median well-minus-NMT difference of −0.11 m is reassuring, but it is not a coordinate-order proof. Add a known benchmark point and an explicit CRS/axis assertion. Also, `loo_head` (`gw_heads.py:99-107`) adds neighbour residuals from the in-sample global fit; that is slightly optimistic. Use LOO residuals for the neighbours or a proper spatial cross-validation.

#### 9. There are now three different “winter wheat” parameterisations

- `run.py` / `model.py`: Kc end 0.4, root 0–200 cm, Rosetta TAW ~268 mm.
- `waterhistory.py`: Kc end 0.30, root 1 m, `AWC_BY_COMPLEX` TAW ~171 mm.
- `drought.py`: root 50–150 cm depending on crop; Kc end 0.4 for winter cereal.

This is the same inconsistency the review flagged, moved into the new report path. Consolidate one crop/soil parameter table and make every module import it.

#### 10. The best HYPRES setup is not the default

`lit_tests.py` finds that HYPRES with soil-class texture and h3 −8000/−10000 gives RMSE **31.2** all years and **30.5** on 2021–25, better than the previous 35.1/37.1 and much better than 39.9. `docs/problems_response.md` recommends it as the default. But `swap_parcel.py` still defaults to `rdc=120`, `hlim3h=-500`, `hlim3l=-900` and SoilGrids, and `coboru_validate`’s production variants still use the old setup. If someone runs `swap_parcel.py`, they do not get the best configuration the project has found. Wire the best setup into a named default or a config/CLI variant.

#### 11. `deficit_wv_mm` is not a 0–200 cm wv estimate

`run.py:168-169` computes `awc_wv_0_100_mm * (root_cm / 100)`. That assumes the 100–200 cm layer has the same AWC as the top 100 cm. It is a rough illustration, not an independent estimate. Either download the 100–200 cm `wv` layers and compute the real value, or label it “scaled 0–100 cm proxy”.

#### 12. `share_of_index_variance_from_assumed_soil_factor` is a squared correlation, not a variance share

`run.py:185` uses `np.corrcoef(...) ** 2` between `kompleks_factor` and `wheat_index_dt_ha`. Because the index is a product, this is not an additive variance decomposition. It is a useful descriptive number, but rename it to `corr2_soil_factor_vs_index` or fit the corresponding regression.

### P2 — smaller issues

- `lit_tests.py`, `lit_tests2.py` and `groundwater_test.py` execute on import; add `if __name__ == "__main__":` to avoid side effects.
- `coboru_validate.py` caches `(soil, weather)` in `data/coboru/inputs` keyed only by site-year; changing `village_soil` or weather logic silently reuses stale inputs. Add a version/hash.
- `yield_links` reports mazowiecki with n=8 and a 75.9% LOO skill using five predictors and a quadratic trend. That is almost certainly overfit; `VALIDATION.md` correctly says “n too small”, but the summary still advertises the number. Suppress the skill or use a one-predictor model.
- `nmt_window.py` depends on external `curl` and a strict ASCII-grid header order; `bdot.py` assumes EPSG:2180 without reading the `.prj`. Add a CRS check and document the external dependency.
- `parcel_report.py` hardcodes `SoilGrids data_date: "2020"`; derive it from the response or label it “SoilGrids 2.0 (static)”. Minor provenance issue.
- `pytest` is not in the main `pyproject.toml`/`.venv`; the tests in `tests/` cannot be run by a fresh `uv sync`. Add a dev dependency or a separate test project.
- The docs are ahead of the code: `docs/knowledge-base/modele-i-walidacja.md` says one SoilGrids+Rosetta 0–200 parameterisation, but the live report uses `AWC_BY_COMPLEX`; `docs/problems_response.md` says “all analyses” use the same soil water, which is false for `drought.py` and `waterhistory.py`.

## What is genuinely better

The agent did address the core criticism honestly:

- declared crops are now used; the bucket runs only on 35 declared wheat parcels;
- the 0–200 cm root zone and Rosetta/SoilGrids comparison are reported;
- BDL “not available” zeros are dropped;
- the validation now excludes the calibration year, uses a quadratic trend and reports leave-one-year-out skill against a trend-only benchmark;
- the README and `summary.json` now state that the output is an index, not a yield prediction;
- `four_tests.py` is a useful diagnostic, and the groundwater/soil/HYPRES experiments are a real improvement over the earlier “no skill” report.

The main remaining problem is **not more features — it is that the live report and the validated model still use different soil-water capacities and different wheat parameterisations.** Fix that first, then decide whether to add the new datasets from the report.

## Evidence and reproduction

Key checks used:

```bash
# commit and usage audit
git log --oneline -15
grep -RIn "EUGM\|LUCAS\|EU-HYDI\|AgERA5\|E-OBS\|SATMIROL\|Wody Polskie\|EUPTF" \
  --include="*.py" --include="*.md" . | grep -v .venv

# AWC inconsistency
.venv/bin/python - <<'PY'
import pandas as pd
from dzialki.waterhistory import AWC_BY_COMPLEX
p = pd.read_csv("data/out/parcels.csv")
p["lookup"] = p.kompleks.map(AWC_BY_COMPLEX)
q = p[p.awc_0_200_mm.notna() & p.lookup.notna()]
print(q[["awc_0_200_mm", "lookup"]].describe())
print(q.awc_0_200_mm.corr(q.lookup))
print((q.lookup - q.awc_0_200_mm).mean())
PY

# compile check
.venv/bin/python -m compileall -q dzialki run.py parcel_report.py drought_causes.py
```

Useful result files:

- `data/out/summary.json` — 35 wheat parcels, 0–200 cm Rosetta mean 271.2 mm, validation r −0.19, LOO skill −1.2%.
- `data/coboru/four_tests/summary.json` — A/B/C/D tests, 263 common site-years.
- `data/coboru/lit_tests/summary.json` — HYPRES variants, best RMSE 31.2 all years / 30.5 test.
- `data/coboru/calibration_summary.json` — calibrated test RMSE 39.9 versus site-mean 24.3.
- `data/drought/Pniewy/parcels.csv` — `pl:0-250` profile and TAW 26 mm.
- `data/yield_links/summary.json` — mazowiecki n=8, 75.9% LOO skill (overfit).
