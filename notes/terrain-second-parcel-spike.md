# Terrain integration spike for a second parcel

On 2026-11-21, I ran the Parcels terrain CLI at `c8c8b6c` for Czaplice (`200702_2.0006.118`), a benchmark parcel distinct from the Zakrzów demo. The 300 m buffer is the CLI default. The run used Python 3.12.15 on macOS arm64 with the terrain dependencies pinned by the repository lock.

## Reproduce

Start from a fresh checkout of the tested revision and use the same time caps.

```sh
uv sync --locked
export MPLBACKEND=Agg MPLCONFIGDIR="$(mktemp -d)"
.venv/bin/python - <<'PYCODE'
import subprocess
import sys
import time

command = [sys.executable, "parcel_terrain.py", "200702_2.0006.118", "--buffer", "300"]
for name, cap in (("cold", 110), ("cache reuse", 72)):
    start = time.monotonic()
    try:
        outcome = subprocess.run(command, timeout=cap).returncode
    except subprocess.TimeoutExpired:
        outcome = "time cap reached"
    print(f"{name}: {time.monotonic() - start:.1f}s ({outcome})")
PYCODE
```

A cold run starts with no files in `data/cache/` and `data/raw/nmt/`. A fully warm run requires one successful run that populated both caches. End-to-end timings include process startup and, when reached, figure generation. Outputs, when produced, go to `data/terrain/200702_2.0006.118.{json,png}`.

## Measured result

- **Cold attempt reached the 110.0 s cap.** The cache held ten HTTP responses from the ULDK lookup and nine GUGiK NMT index queries. ULDK returned an EPSG:2180 polygon covering **0.947 ha**. The selector chose two 2025 1 m LiDAR sheets, `N-34-105-C-a-3-1` and `N-34-104-D-b-4-2`.
- **The index-warm retry reached the 72.0 s cap.** A trace at 45 s showed the process reading the HTTPS response body for the first selected raster, `82687_1711860_N-34-105-C-a-3-1.asc` on `opendata.geoportal.gov.pl`. A separate HEAD request to the second raster returned HTTP 200 in 3.88 s and advertised 36,411,750 bytes. That measured metadata access only.
- Both attempts ended with zero local raster files and no JSON or PNG for Czaplice. Flow, the IMGW wind stage and figure generation were never reached. Complete warm-run latency remains unknown. This cold attempt exceeded the challenge’s preferred 30 s per parcel.

## Date, crop and API handoff

- [Terrain](../parcel_terrain.py) takes a parcel ID and buffer. Adding `--date 2024-07-18 --crop wheat` produced an argparse error with exit code 2. [The NMT index selection](../dzialki/terrain.py) searches 2026–2018 and ranks by resolution, source and vintage, with no date cutoff. Terrain results need source vintages and model provenance.
- [Crop lookup](../dzialki/crops.py) accepts an annual declaration year. [The parcel SWAP CLI](../swap_parcel.py) accepts an integer season and weather mode. It reports the annual declared crop as metadata and simulates winter wheat. The sowing and harvest overrides in the model builder still use wheat. [Parcel NDVI research](../ndvi_fields.py) takes a commune and year range and selects winter wheat fields.
- Let the backend expose terrain as a separate evidence section. Keep EPSG:2180 for source coordinates unless they are explicitly transformed. Include units, source vintages and availability. Treat the fixed CN 78 and 20/35/50 mm runoff values as scenarios. The two fixed southern-Poland IMGW stations and their April–July 2023–2025 wind summary are unsuitable for local Czaplice evidence.
- The current CLI indexes the first ULDK result without checking for an empty response. Use a total deadline for raster retrieval and preserve the confirmed parcel boundary if terrain is unavailable. The API needs distinct states for invalid ID, confirmed no match, provider timeout and partial data. Agree with the model owner on date-aware assessment and crop support before generating recommendations. Keep requested and supported dates and crops explicit and verify independence for two request dates.
