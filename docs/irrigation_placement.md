# Where to place irrigation so the water is used efficiently

This note covers the research behind `dzialki/irrigation_layout.py` and `irrigation_plan.py`, and what the code does. Longer equipment tables and older research notes are in [knowledge-base/nawadnianie](knowledge-base/nawadnianie/README.md) (A: equipment, B: scheduling, C: placement).

```
uv run --no-sync python irrigation_plan.py 302406_5.0403.118/2 [--flow 40 --radius 38 --hose 350 --sector 240 --dose 25]
```

## 1. What decides efficiency (in order of money lost)

1. **Irrigate where it pays at all** (`docs/farm_economics.md`). On Pniewy sands, cereals, maize and sugar beet lose money even with perfect placement, while on Skalbmierz potatoes irrigation pays. Placement comes second to this.
2. **Machine capacity vs area.** One 40 m³/h reel replaces 4.5 mm/day on about 12 ha (A = Q·h·Ea / 10·ETc). If a pass takes longer than the dose lasts (25 mm / 4.5 mm/day ≈ 5.6 days), the last lanes are always late. The plan says how many machines are needed, or which area to drop.
3. **Lane spacing vs wind.** Over-spacing is the main cause of poor uniformity (Ghinassi & Pezzola, ASABE 2014). NRCS Practice Standard 442 sets towpath spacing as a share of the wetted diameter D: **65 % in calm air (< 0.45 m/s), 60 % at 0.45–2.2 m/s, 50 % at 2.2–4.5 m/s, 45 % above** ([NRCS 442 VT 2017](https://efotg.sc.egov.usda.gov/api/CPSFile/21967/442_VT_CPS_Sprinkler_System_2017)). Extension guides allow 60–85 % of the field-measured D ([NC State](https://content.ces.ncsu.edu/hard-hose-and-cable-tow-traveler-irrigation-systems)). The 80 % "rule of thumb" applies to calm air only.
4. **Lane direction and edges.** Lanes along the long axis mean fewer moves. Lanes across the prevailing wind give a more even pattern. On slopes over 2 %, lanes along the contour avoid pressure swings (0.098 bar per metre of height) and runoff channels. The first lane goes about 0.35 R in from the edge, and the dry wedge of a 200–270° sector points back at the reel, so the road, the neighbour and the towpath stay dry.
5. **Time of day.** Wind drift and evaporation losses are 15.4 % by day vs 8.5 % at night for solid sets, and 9.8 % vs 5.0 % for moving laterals (Playán et al. 2005, *Agric. Water Manag.* 76:139–159, [abstract](https://ideas.repec.org/a/eee/agiwat/v76y2005i3p139-159.html)). Run the reel at night or early morning when wind is under 2–3 m/s.
6. **Application rate vs soil intake.** A 40 m³/h gun with R = 38 m and a 240° sector puts down about 13 mm/h on average, with higher peaks. Loess (8–10 mm/h) and clay (4–5 mm/h) can't take that, and slopes reduce intake further (×0.8 at 6–8 %, ×0.6 at 8–12 %; Missouri EQ327). Use a smaller nozzle or lower pressure, two lighter passes, or a boom.
7. **Dose and timing** (scheduling, `B-harmonogram.md`): trigger at RAW (Polish practice: keep readily available water), dose ≤ soil storage, leave 10–20 % room for rain. In the bucket, the room-for-rain rule uses less water (`tests/test_economics.py`).

## 2. What the code does

For each parcel, `irrigation_layout.plan` works through these steps:

1. **Candidate lane directions:** the long and short axis of the minimum rotated rectangle, the three longest edges, across the June–August prevailing wind (IMGW stations, 10 m wind × 0.7 at gun height), and along the contour when the slope is ≥ 2 % (LiDAR NMT).
2. **Spacing:** 50 %, the NRCS value for the wind, 70 % and 80 % of D. Each is tried with no setback or a 0.35 R setback and 5 lane offsets. An "equalised" variant uses n = ceil(W / S_max) lanes spaced W/n.
3. **Runs:** lanes are clipped to the parcel, cut to the hose length (reels at both headlands when the field is longer), and runs under 60 m are dropped.
4. **Simulation** on a 2 m grid. The gun kernel k(r) ∝ 1 − (r/R)^1.6 is normalised to the flow, with a dry rear wedge. Wind moves the pattern 0.04 R per m/s downwind and stretches it 3 % per m/s downwind, and R shrinks 2 % per m/s. The kernel is stamped every 2 m along each run at the reel speed v = 1000 Q·Ea / (S·dose).
5. **Score:** the share of pumped water landing on the parcel at 80–130 % of the target dose, minus 0.5 points per run (setting up a run costs labour). Also reported: CU (Christiansen), DU of the low quarter, the share of the field under 80 % of the dose, and the share sprayed off the field.
6. **Checks and advice:** application rate vs intake by top-soil texture and slope; pressure change along each run from LiDAR heights at the run ends; whether one machine keeps up; whether a strip is narrower than the gun's wetted width; and the night-time rule.

Speed: 90 layouts take 1.8 s on a 10 ha test field, and 172 layouts take 17 s on a 46 ha field. The full `irrigation_plan.py` run on that field took 71 s, most of it fetching wind, soil and LiDAR. That is above the brief's 30 s per parcel, so cache the wind rose or reduce the offsets before this goes into the web report.

### Results

| parcel | ha | best layout | water landing usefully, best / rule of thumb | CU | sprayed off the field | notes |
|---|---|---|---|---|---|---|
| 302406_5.0403.118/2 (Pniewy, loam) | 45.9 | long axis, 53 m (70 % D), 13 m setback, 28 runs | **93.7 % / 77.9 %** | 80.3 / 75.0 % | 1.4 / 4.9 % | a pass takes 18.5 days: 4 machines, or ~14 ha with one |
| 260305_5.0014.181/11 (Skalbmierz, loess) | 14.9 | short axis, 53 m, 13 m setback | **90.8 % / 77.9 %** | 74.0 / 71.8 % | 1.1 / 4.2 % | 13 mm/h vs ~9 mm/h intake: runoff risk, lighter passes |
| 260305_5.0010.417/2 (Skalbmierz strip) | 1.7 | one central lane | 75.8 % / 75.3 % | 55 % | 2.4 % | ~50 m wide strip < 76 m wetted width: the edges stay dry, a boom suits better |

On wide fields, the right spacing and setback put **13–16 points more of the pumped water on the crop**. At 1.5–3 thousand m³/ha a year and 0.74 zł/m³, that is worth about 150–350 zł/ha a year in water and energy alone. It is worth more as yield on the under-watered quarter of the field.

## 3. Limits

- **The wind distortion and kernel shape are assumptions.** They should be calibrated with a catch-can test of the farmer's gun. Ballistic models like SIRIAS (Montero et al., *Irrig. Sci.* 2001) are the next step.
- **Machine data:** the radius and flow of the farmer's nozzle and pressure come from the catalogue (`A-katalog-sprzetu.md`). Pressure loss in the hose is not modelled.
- **Obstacles:** buildings, roads and power lines are kept dry only through the parcel boundary and setback. The `keep_off` input for BDOT10k objects is not yet fed from data.
- **LiDAR:** when the GUGiK NMT service is not reached, the slope and pressure checks are skipped and the plan says so.
- **Stationary sprinklers and drip:** the rules are in `C-rozmieszczenie.md` §1.3–1.4, but there is no optimiser for them yet.
