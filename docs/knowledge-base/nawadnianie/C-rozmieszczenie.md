# Irrigation layout research (Poland: hose reel + big gun / boom, stationary sets, drip)

Legend: [V] = verified in a fetched/search-result source; [U] = unverified (recalled from standard handbooks/domain knowledge, check before showing to farmers).
Research limits: several fetches failed (NC State pages, Ghinassi PDF 403, Compag 2023 403, LibreTexts Table 12.7 body not retrieved). The exact wind-vs-spacing table was NOT retrieved.

## 1. Design rules

### 1.1 Hose reel / traveling gun lane spacing
| Rule | Value | Src |
|---|---|---|
| Normal lane spacing, big gun | 70-80 % of wetted diameter D (70-75 % "optimum"); acceptable range 60-85 % of field-measured D | [V] NC State https://content.ces.ncsu.edu/hard-hose-and-cable-tow-traveler-irrigation-systems ; Ghinassi ASABE 2014 |
| Calm-air maximum | 80 % of D (e.g. D=300 ft -> 240 ft) | [V] LibreTexts 12.5.02 https://workforce.libretexts.org/Bookshelves/Water_Systems_Technology/Irrigation_Systems_Management_(AET_021)/12%3A_Moved-Lateral_Gun_and_Traveler_Sprinkler_Systems/12.05%3A_Travelers/12.5.02%3A_Field_Layout |
| Windy (<=10 mph = 4.5 m/s) | 60 % of D adequate (D=440 ft, spacing 264 ft) | [V] same page (Table 12.7 referenced) |
| Static-set (Missouri EQ327) | 70 % at 0 mph, 60 % at 10 mph, 50 % above 10 mph; general 65-80 % | [V] https://extension.missouri.edu/publications/eq327 |
| With flattened profile (rotation-speed control in centre sector) | 90-95 % of D still acceptable (88/92 % without) | [V] Ghinassi & Pezzola 2014 https://flore.unifi.it/retrieve/e398c37c-09cd-179a-e053-3705fe0a4cff/Ghinassi%20and%20Pezzola-ASABE%20Montreal%202014.pdf |
| Both wind speed and wind direction vs towpath matter; tighter spacing for crosswind, avoid wind-parallel towpath/night operation | | [V] MDPI AgriEngineering 8(3) 102, doi 10.3390/agriengineering8030102 |

Proposed wind table for backend (interpolated from the verified points above; exact Table 12.7 [U]):
| Wind at gun height | spacing / D |
|---|---|
| 0-1.5 m/s (calm) | 0.80 |
| 1.5-3 m/s | 0.75 |
| 3-4.5 m/s | 0.65-0.70 |
| 4.5-6.5 m/s | 0.60 |
| >6.5 m/s | 0.50 or advise "do not irrigate / night only" |
Use the simulator (section 2) to verify; the table is just the starting S for the search.

Practical geometry [V from LibreTexts Ex 12.6]: R=220 ft, lane spacing 264 ft (60 % D), first-lane setback from field edge 88 ft (= 0.4 R), central angle beta = 270 deg, travel 110 ft/h, depth 1.94 in, rate 0.49 in/h.
- Sector angle: 200-270 deg typical; the dry wedge (90-160 deg) points backward at the hose/towpath so the track is not flooded and the wheels/hose are dry. 220-240 deg is the common recommendation [U for exact range; 270 verified as example].
- Start/end of run: the gun is on the end with full pattern, so allow runout of ~0.5 R beyond the lane end (or accept under-irrigation at the first/last ~0.5R). Reduce sector to part-circle (e.g. 180 deg) at field edges to avoid wetting roads/neighbours [U].
- Headland: field edge setback of ~0.4 R from lane to boundary (as above) with lane 1 at S/2..0.4R; leave the last strip for partial overlap rather than a full extra lane.
- Lane length is about hose length (+ cable/pull-out). Polish typical hose-reel: PE hose 90-140 mm x 300-500 m [U].

### 1.2 Depth, rate, flow formulas
- Depth: d [mm] = 1000 * Q[m3/h] / (v[m/h] * W[m]), W = lane spacing S (average depth over the lane strip). US form [V]: d_g = 96.3 q_s/(W_p v_t). Inverse: v = 1000 Q / (S d).
- Reel speed is machine-limited (typically ~10-300 m/h [U]); gross dose d_gross = d_net/Ea; Ea ~ 0.65-0.80 for guns [U] (0.75 used in LibreTexts example [V]).
- Avg application rate under sector (SI): i_avg [mm/h] = 1000 Q / ( (beta/360) * pi * R^2 ) [m3/h, m]. Equivalent US form [V]: A_r = 11035/beta * q/R^2 (W_p in LibreTexts is wetted radius: check with example 0.49 in/h).
- Peak instantaneous rate at a point is larger (triangular radial profile: peak ~3x circle avg; real guns 1.5-2x) [U]. Take simulated kernel maximum.
- Required traveler flow [V Eq 12.13]: q_s = C_n W L /(Ea 43560) * (Ns/Nt)(Ts/To) * Ii/(Ii-Td).
- Pump power [U, hydraulics]: P_kW = Q[m3/h] * H[m] / (367 * eta). e.g. 40 m3/h at 7 bar (70 m), eta .6 -> 12.7 kW (fits tractor PTO).
- Gun pressure along lane: p_gun = p_reel - friction(Hazen-Williams, C~150 hard hose [V Table 12.10]) - 0.0981 bar/m * dz; turbine/reel loss ~10 psi = 0.7 bar [V], supply to reel in total commonly 5-8 bar [U]. Q ~ sqrt(p) and D shrinks with lower p => use 1 m DEM dz along lane to flag pressure collapse on uphill pulls.

### 1.3 Stationary sprinklers (rotary / pulse on Al or PE laterals)
- Spacing as % of wetted diameter (classical rule) [U] : square 50-55 %, triangular 60-65 % (calm); reduce by 5-10 points per ~10-15 km/h wind. Missouri [V]: 70/60/50 % for 0/10/>10 mph, "65-80 %" general.
- Full-coverage geometric limit for circles of radius r: triangular lattice spacing sqrt(3)*r = 0.87 D; practical lower due to profile.
- Lateral hydraulics: pressure variation along lateral <=20 % of operating pressure (flow variation <=10 %) [U, standard]; use Christiansen F factor for multi-outlet pipe friction.
- Boundary: sprinklers at half spacing inside boundary; use part-circle (180 deg/90 deg) heads on edges and corners [U].
- Average rate [V big gun stationary, via USDA-based pub]: AR = 96.3 Q/(WD)^2-type formulas; for the rectangular grid just i = Q/(S_l * S_m) (mm/h = 1000 q[m3/h]/(S_l S_m)).
- Sets: n_sets = ceil(N_sprinklers_total / N_per_lateral_position); set time = d_gross/i; moves of Al pipes 6 m sections.

### 1.4 Drip / T-tape (strawberries, vegetables, orchards) [U for numbers]
- Lateral runs along the planting rows (row direction is an input/estimated from imagery); lateral length from allowable emitter-flow variation 10 % (EU>=90 %); T-tape 16 mm typical 100-300 m on flat ground, shorter on slope >2 % (pressure-compensating drippers extend).
- Emitter spacing by texture: sand 0.2-0.3 m, loam 0.3-0.5 m, clay 0.5-0.75 m. Dose per set = emitter q * time; run time t = d_gross * row_spacing*emitter_spacing / q.
- Use per-pixel soil water properties to define zones => separate valves/blocks per soil zone.

### 1.5 Uniformity metrics and targets
- CU (Christiansen) = 100 * (1 - sum|x_i - x_mean| / (n * x_mean)).
- DU_lq = 100 * mean(lowest 25 % of catch)/mean(all).
- Targets [U for exact thresholds; consistent with Ghinassi 2014 using DUlq and CU as acceptance]: travelers CU >= 75-80 %, DU_lq >= 60-65 % acceptable; stationary solid set CU >= 80-85 %, DUlq >= 70 %. Excellent >= 90 / 80. Use "coverage fraction with depth >= 0.8*target" additionally.
- Over-spacing is the main cause of poor performance [V Ghinassi].

## 2. Simulation of patterns
Literature [V search results]:
- SIRIAS (Montero, Tarjuelo, Carrion, Irrig. Sci. 2001; I/II) https://link.springer.com/article/10.1007/s002710000031 and https://link.springer.com/article/10.1007/s002710000032 : takes radial catch test as input, ballistic drop trajectories with drag coefficient, wind distortion, overlap; CU error ~2.7 % validated.
- Ballistic basis: Fukui et al. 1980; Seginer et al. 1991 (K-factor drag corr.); Tarjuelo et al. 1994; Playan et al. 2006 (Ebro validation).
- Spanish J. Agric. Res. ballistic model for spray plates https://sjar.revistas.csic.es/index.php/sjar/article/view/5507 ; core.ac.uk/download/36015648.pdf and 268301183.pdf (search hits, not read).
- Review: "Mathematical problems and solutions in sprinkler irrigation" https://agris.fao.org/search/es/records/64724d33e17b74d2224fbe86
- Ador-Sprinkler, CATCH3D, SPACE Pro: exist as desktop software [U; not found in searches, no details verified].
- 2023 Compag paper on VRI for hose-reel rain guns (water distribution of self-propelled rain guns, few works) https://air.unipr.it/retrieve/c501986a-a2ff-4cbb-914d-64a33fe6023c/1-s2.0-S0168169923005148-main.pdf (403, only abstract-level).

Simple backend model (numpy, <1 s per layout candidate):
1. Radial kernel k(r) for a gun of flow Q, wetted radius R: use parametrised profile k(r) = p0 * (1 - (r/R)^a)^b normalised so integral over the sector = Q (a=1.5..2, b=1 gives a flat-ish centre with falling tail; triangular a=1,b=1; "elliptical" a=2,b=0.5) [U – calibrate shape against manufacturer data or Ghinassi curves]. Sector mask: zero in the rear (360-beta) wedge.
2. Wind: shift/stretch ellipse: R_down = R(1 + c w), R_up = R(1 - c w), centre drifts downwind by ~ c2 w R, c ~ 0.02-0.03 per m/s [U]; conserve volume. Replace by SIRIAS-style ballistic if time.
3. Line integration for travelling gun: cross-lane profile P(y) = integral k(x,y)dx (1-D table), depth(x,y) = P(y - y_lane)/v (v can vary along lane: v(s)); for ends do a 2-D sum of kernels at 1-2 m steps (400 m lane x 80x80 kernel = trivially fast with scipy.signal/FFT or add-at stamping).
4. Sum lanes (add depth rasters), clip by parcel mask at 2-5 m grid; compute CU, DUlq, coverage, waste = water outside mask.
5. Stationary sets: stamp kernel (full/part-circle) at each position; sum over positions in the same set for rate maps, over sets for depth maps.
Run time: 20 ha at 2 m grid = 50k cells; 100 candidate layouts well under 30 s.

## 3. Layout optimisation on irregular polygons
Literature/code [search hits]:
- No mature open-source sprinkler/lane-layout tool found. E-rrigation https://github.com/ishaanjav/E-rrigation (mobile app, circle-overlap geometry, no algorithm described) [V, weak].
- windfarmGA (R) GA for turbines in irregular polygons, analogous https://erised.las.iastate.edu/CRAN/web/packages/windfarmGA/windfarmGA.pdf ; Dagstuhl SoCG 2024 polygon packing GA https://drops.dagstuhl.de/storage/00lipics/lipics-vol293-socg2024/LIPIcs.SoCG.2024.83/LIPIcs.SoCG.2024.83.pdf [tangential].
- Patents on head-position optimisation: https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8285421.
Approach recommendation (own design, [U]):
- Lanes are a 1-D family: parameters (theta, offset). Exhaustive scan of theta (candidates: polygon edge directions, longest axis of minimum rotated rectangle, perpendicular to prevailing wind, along/across contour) x offset in 8-10 steps => <=~500 evaluations. No GA needed.
- Orientation heuristics: along the long axis minimises number of lanes/moves and hose-reel repositionings; on slopes prefer lanes along contour (gun pulled across slope; reduces runoff channelling, pressure change) unless slope < 2 %; limit lane dz to keep pressure ok.
- Min useful strip: drop lanes whose covered polygon area < ~0.3 * S * L or whose cost/benefit low; merge slivers by shifting spacing slightly (S' <= S_max) so lanes divide width evenly: n = ceil(width/S_max), S' = width/n.
- Obstacles (BDOT10k roads, ditches, buildings, power lines, trees): subtract from lane chord; lane segments shorter than min length (e.g. 100 m) are dropped or served by boom / stationary sprinkler; wet-zone exclusion for roads (do not spray roads: shrink sector, enlarge setback).
- Stationary: candidate points on rotated triangular/square lattice (offset/angle scan) + greedy max-marginal coverage fill for the border (submodular => (1-1/e) guarantee) or ILP (OR-tools) set cover on 5 m grid; cap by N sprinklers given.
- Hydrants: candidates along polygon boundary near roads/ditches/water source; a hydrant can feed lanes on both sides (reel pulled out to either side), so hydrant spacing ~ 2S along a main on the boundary; require dist(hydrant, lane start) <= reel cable, run length <= hose length - 10 m.

## 4. Spatially variable irrigation
- Pivot VRI (brief; rare in PL): speed control (pie sectors) vs zone control; zones from soil maps, elevation, NDVI [V] https://extension.umn.edu/irrigation/variable-rate-irrigation , https://workforce.libretexts.org/Bookshelves/Water_Systems_Technology/Irrigation_Systems_Management_(AET_021)/13%3A_Center_Pivots_and_Lateral_Moves/13.07%3A_Variable_Rate_Irrigation , https://extension.usu.edu/crops/research/precision-irrigation-guide-for-center-pivots
- Hose reel: speed along the lane is the only dose control (cross-lane fixed). Reel speed varies along the lane as hose layer builds on the drum unless regulated (patent) [V https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/4445643]. Commercial GPS speed/dose control on reels (Bauer, Irrifrance, Komet) [U]. Rotation speed control improves profile [V Ghinassi 2014]. VRI for rain guns 2023 Compag (above).
- Our use: per-pixel target dose d_t(x,y) = (theta_FC - theta_WP)(Rosetta per layer) * root depth * MAD (0.4-0.5) clipped by TWI/slope runoff penalty; along-lane speed profile v(s) = 1000 Q /(S * mean_cross d_t(s)); smooth to machine acceleration limits; aim lanes through soil zone boundaries consistently; sandy zones get lower dose/more frequent, depressions/high TWI get less.

## 5. Scheduling one machine
- Interval = d_net / ETc (ETc = Kc ET0; peak PL July ET0 ~4-5 mm/d [U]). Cycle time of machine must be <= interval.
- Capacity: A_max [ha] = Q h Ea /(10 ETc) with h productive hours/day (16-20 after moves, ~1-2 h/lane for moves [U]). Required hours: h_req = 10 A ETc /(Ea Q). Example Q=40 m3/h, ETc=5, Ea=.7, h=20 -> 11.2 ha; 20 ha needs 36 h/day => infeasible, implement deficit.
- Deficit: Ya/Ym relative: 1 - Ya/Ym = Ky (1 - ETa/ETm) (FAO-33; Ky maize ~1.25, potato ~1.1, wheat ~1.15, sugar beet ~1.0, cabbage ~0.95 [U recalled]). Priority per m3: Ky_stage * Ym * price / ETm; greedy allocate to the highest marginal value until capacity exhausted; prefer critical stages (potato tuber set/bulking, maize silking, strawberry fruiting).
- Literature: optimal scheduling of irrigation machines, single- and multi-field, tree enumeration https://ascelibrary.com/doi/10.1061/%28ASCE%290733-9437%281989%29115%3A5%28862%29 ; UK hosereel-raingun LP, 7-day horizon, max financial return https://informahealthcare.com/doi/abs/10.1057/jors.1989.160 ; integer-programming thesis treating fields as jobs on single machine https://eprints.soton.ac.uk/464974/1/903635.pdf ; TUM thesis multi-field deficit https://mediatum.ub.tum.de/doc/1596656/74ekhk2rbnehkq76jmlz6h8ga.pdf ; MPC https://arxiv.org/pdf/2306.08715 (all via search snippets).
- Practical: single-machine, sequence-dependent move times, due dates (day depletion reaches MAD) -> EDF (earliest due date) rolling horizon with value weights; each lane = job (duration L/v + move). Move time between parcels from road network distance / 15 km/h + setup 1-2 h.

## 6. Runoff and slopes
- Rule [V]: avoid runoff when application rate <= final intake rate (often reached after hours) https://extension.missouri.edu/publications/eq327 ; max rates by texture/slope: coarse sand 1.5-2.0 in/h (38-51 mm/h) at 0-5 %, 1.0-1.5 at 5-8 %, 0.75-1.0 at 8-12 %; light sandy 0.75-1.0, 0.5-0.8, 0.4-0.6 in/h; Rain Bird heavy clay on 12 % slope accepts <= 0.06 in/h (~1.5 mm/h) https://www.rainbird.com/media/9605 ; Missouri 20 % reduction for 6-8 % slope. Tabled values overestimate (MSU thesis https://d.lib.msu.edu/etd/23297/OBJ/download).
- Backend: slope reduction factor on infiltration cap: 0-5 % none, 6-8 % x0.8, 9-12 % x0.6, 13-20 % x0.4 [U beyond 6-8 %]. Ponding check: Green-Ampt (Mein-Larson) t_p = Ks*psi*dtheta / (i (i-Ks)) for i > Ks, with Ks from Rosetta. Compare to wetted passing time per pixel (chord/v) and per-rotation pulse; if i_peak > cap -> reduce rate: lower pressure/smaller nozzle, increase v with two passes (halve depth), use boom (lower rate, 24-40 m swath [U]), orient lane across slope, break up depressions (LiDAR sinks) by lower dose there, or recommend drip.
- Hose-reel big gun average rates 10-25 mm/h and peaks higher [from task brief; calc above].

## 7. Poland-specific constraints [U]
- Equipment: hose reels (Bauer, Irrifrance, Komet, Nelson/Rain Bird, domestic brands) with big guns (30-60 m3/h, R 30-50 m) or boom (Bauer Rainboom, lower rate); aluminium/PE lateral sets with rotary/pulse heads; T-tape/drip for strawberries, vegetables, orchards.
- Narrow strips (20-60 m x 300-1000 m): D=80-100 m gun overspills 30-100 %: rely on single lane along strip with part-circle sector, boom, or small nozzle; report waste% explicitly. Small irregular parcels: lanes crossing parcel boundaries waste on neighbours; evaluate only own parcels, group by farmer.
- Water: wells (limited Q; check pump), ponds (suction lift <= ~6-7 m), ditches (melioracja, water societies) - may require pozwolenie wodnoprawne above ordinary-use limits (check Prawo wodne). Power: 400 V electric pump vs tractor PTO pump: determines hydrant/main line placement; supply line length costs pressure (HW losses). Hydrants must be near source/road; reel needs tractor access along headland.

## 8. Proposed backend algorithm (pseudo)
```
inputs: parcel polygon, DEM(1m), soil rasters, BDOT obstacles, wind(dir,speed), machine{Q, R(D), p, hose L, beta, vmin,vmax}
S0 = f_wind(D)  (table sec 1.1)
for theta in candidate_angles(polygon, wind, contour):
  for off in linspace(0, S0, 8):
     S = width/ceil(width/S0)       # equalise spacing
     lanes = clip(rotate_lines(theta,S,off), polygon - obstacles - setback(0.4R))
     split lanes > hose L; drop < Lmin; assign hydrants
     for each lane: dz profile, pressure check; target dose profile d_t(s) from soil/TWI zones
        v(s) = clip(1000Q/(S*d_t(s)/Ea), vmin, vmax)
     depth = sum_lanes line_integral_kernel(lane, v(s), wind)     # sec 2
     score = w1*coverage(>=0.8 d_t) + w2*CU + w3*DUlq - w4*waste - w5*runoff_flag - w6*n_moves
pick best; report lanes, hydrants, run order (nearest-neighbour from water source, wind-friendly time),
  durations, depth map, runoff map, CU/DU, m3, hours.
capacity: h_req = 10*A*ETc/(Ea*Q)  vs  hours available -> if infeasible, allocate by Ky value (greedy) and show deficit.
```
Fallback alternatives automatically if waste > 30 % or runoff: boom / stationary / drip suggestion.
