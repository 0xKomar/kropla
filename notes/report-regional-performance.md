# Parcel report with prepared regional sources

A first HTTP request for a new parcel in the Łomża pilot returned the full report in **7.976 s**. The host already had archive-exact NMT, county BDOT10k and historical IMGW partitions. ULDK and soil requests remained live. No per-parcel report was prepared. Independent first requests in Łomża and Zakrzów completed within 8 s with their respective archive snapshots. Provider-empty requests still depend on source transfers.

## Timing

| Request | Source state | Time | Result |
| --- | --- | ---: | --- |
| Original `354b3d1`, Czaplice `200702_2.0006.118` | No local source data; CLI | 602.89 s model wall | FINISHED, 10 water seasons |
| Optimized candidate `ecf7c1c`, same Czaplice request | Empty local source directories and no regional snapshot; fresh API and worker | 225.318 s HTTP (223.8 s worker) | 202 after 30.005 s, eventually 200 with 10 water seasons and 9 candidate actions |
| Regional candidate, held-out parcel `200702_2.0001.81` | Fresh API and worker, regional static data prepared; first report for this parcel | 7.976 s HTTP | 200 on first request, 10 water seasons, 9 candidate actions |
| Regional candidate, original parcel `200702_2.0006.118` | New API process after the held-out request; regional data and incidental provider caches retained | 4.309 s HTTP | 200 on first request, 10 water seasons, 9 candidate actions |
| Regional candidate, held-out parcel `260305_5.0022.240` in Zakrzów | Fresh API and worker in a second prepared region | 5.987 s HTTP | 200 on first request, 10 water seasons, 6 candidate actions |
| Regional candidate, `200702_2.0001.81`, maize on 18 January 2024 | Fresh API and worker; provider caches retained from that parcel's prior run | 1.615 s HTTP | 200 on first request, 10 water seasons, 9 candidate actions |

The first five rows use winter wheat and 18 July 2024. Timing starts at the first request for the HTTP rows and excludes API startup. The reported HTTP times include startup of the analysis subprocess, provider access, model, report assembly and delivery. Comparing the original CLI payload after the web parser against the prepared HTTP response for the same parcel and input, only `generated_at` and `compute_seconds` differ. That includes the 19 layers, nine actions, ten water seasons and source entries.

- Original CLI: ULDK 3.61 s, terrain 599.19 s. Terrain's cumulative stages were 506.6 s through DEM, 596.7 s through acquisition and BDOT rasterization, then 0.8 s flow and 1.6 s subsequent model work. BDOT and weather can overlap terrain, so concurrent durations cannot be summed as wall time.
- Optimized cold API: 2.11 s ULDK and 221.14 s terrain, including 219.2 s through native DEM acquisition. Concurrent BDOT preparation took 74.81 s. Water including soil wait took 8.04 s and wind took 7.19 s. The client polled every 3 s after 202, so the observed full-response time includes the polling interval. The cold API payload matches the prepared API payload apart from generation time and worker timing.
- Held-out regional request: 5.17 s resolving parcel geometry at ULDK, 1.90 s terrain including 0.553 s of pond ULDK and 0.088 s of vector building, 0.46 s inflow ULDK, 0.04 s risk, and 0.01 s layers. The parallel stages reported 1.52 s soil, 1.58 s water including soil wait, and 0.02 s wind. The geometry and ownership lookups still depend on the provider. A separate local repeat of the prepared Czaplice worker peaked at about 290 MiB resident memory on macOS, excluding the API process.
- A new request outside the prepared NMT bounds still falls back to the original archive paths. Selecting fewer BDOT members reduces transfer volume, but measured remote selective download still exceeded 30 s. Nationwide and provider-outage response times remain unmeasured.

## What to prepare

Prepare region bounds in EPSG:2180 and include at least the analysis buffer for all parcels to be served. Run these commands at the repository root, after `uv sync --locked`.

```sh
uv run --locked python -m dzialki.nmt_region 700483 586806 701326 587748 --output-dir /srv/parcels/nmt-pilot
uv run --locked python -c 'from dzialki.bdot import prepare; print(prepare("2007"))'
uv run --locked python prepare_imgw.py --output /srv/parcels/imgw-pilot --stations 295 280 385 --daily 2014:2024
uv run --locked python prepare_imgw.py --output /srv/parcels/imgw-pilot --stations 295 280 --hourly 2021:2023
```

When starting the API, set `KOWR_NMT_REGION=/srv/parcels/nmt-pilot` and `PARCELS_IMGW_PREPARED=/srv/parcels/imgw-pilot`. The generated NMT and IMGW directories can be mounted read-only to report workers. BDOT uses the checkout's `data/raw/bdot` path. For a first-query measurement, restart the API, use an unseen parcel within the region, and time the complete response. A 202 response only records progress. If that happens, continue the identical query until the report is returned. The existing analysis timeout still applies.

```sh
curl -fsS --get http://127.0.0.1:8000/api/report \
  --data-urlencode parcel_id=200702_2.0001.81 \
  --data-urlencode date=2024-07-18 \
  --data-urlencode crop=winter_wheat -o pilot-report.json \
  -w 'HTTP %{http_code}, time %{time_total}s\n'
```

### Ingestion sizing

| Source | Pilot preparation and storage | Extrapolation or coverage limit |
| --- | --- | --- |
| NMT | 0.794 km² Czaplice query rectangle across two full native 1 m sheets. About 73 MB of original ASCII and 42 MB of mapped arrays. WFS indexing and conversion of already-held original bytes took 3.02 s. | A single full 1 m Float32 raster over 313,933 km² is about 1.26 TB before overlaps, nodata, source archives, multiple vintages or compression. This is a dimensional estimate. Use prepared areas rather than implying national availability. |
| BDOT10k | County 2007 source ZIP 76.81 MB. Selected report-compatible compressed members consumed about 17.09 MB transfer and 17.16 MB on disk. The first spatial query in an unseen window took 0.271 s from the prepared county archive. | Repeating the pilot size for each of 380 county-level units would be roughly 6.5 GB selected or 29.2 GB full. This is uniform-workload arithmetic. Dense areas and provider schemas vary. County boundaries and expected neighboring regions must be planned explicitly. |
| IMGW | Three daily stations × 11 archived years and two wind stations × 3 years. 39 ZIPs with 2,842,313 source bytes, 64,560 rows, and 336,822 bytes in prepared NumPy partitions. Source acquisition plus the CSV-format benchmark took 9.70 s daily and 8.52 s hourly. Replaying exact ZIPs into the final NumPy format took 0.122 s and 0.039 s respectively. | Same years across the 56 catalogued stations gives 616 daily and 168 hourly partitions. Pilot mean-byte scaling gives about 75.0 MB of ZIPs and 7.35 MB of partitions before provenance and filesystem overhead. Scaling measured pilot batch times by station count yields about 7 min of acquisition under the same availability, concurrency and host limits. Actual nationwide ingestion was outside this measurement. |

Prepared IMGW daily and wind available to the Czaplice model were identical to the original raw-archive calculation on 3,852 weighted dates. In five in-process trials the median read/parse/weight+wind query was 0.043 s from prepared partitions and 0.144 s from local original ZIPs. The larger gain comes from fetching inputs outside the request. `--archive-cache` allows offline replay of a separately materialized original archive cache.

Zakrzów also tested a separate provisioning run. The 42 IMGW partitions took 14.155 s to acquire and prepare (3.83 MB input ZIPs, 389 kB prepared). BDOT took 23.557 s over HTTP ranges, with 10.34 MB of physical disk allocation for an archive with a 36.24 MB logical size. This illustrates that even county/source preparation time varies materially by area and provider response.

## Refresh and provenance

- NMT stays tied to official sheet identifiers, archive URL, vintage and resolution. Rebuild the complete regional manifest in a new directory, verify coverage and sample grid parity, then point the runtime at it. Retain and identify the previous snapshot for reproduction.
- BDOT reads only the exact county archive members it already uses, or the complete archive. Update the snapshot outside a request and switch to the replacement after checking the source archive; selected cache filenames version the local layout. County lookup and source provenance remain the same.
- Historical IMGW partitions are keyed by format, kind, station and year. The preparation manifest records original URLs, byte hashes and preparation time. For upstream revisions, fetch a fresh source snapshot and publish new partitions from it. Current-year data continues through the existing source path. Requested dates still bound the report's observations. The published source and report limitations refer to the original providers.
- Keep source caches and manifests outside version control. GUGiK provides NMT and BDOT10k free of charge. IMGW-PIB requires attribution and identification of transformed data under its public reuse terms. Review the applicable terms when redistributing the prepared snapshots.

[GUGiK source access](https://pzgik.geoportal.gov.pl/imap/resources/pzgik_shop/index.jsp) · [IMGW reuse terms](https://danepubliczne.imgw.pl/pl/introduction) · [Statistics Poland administrative breakdown](https://statystykaregionalna.new.stat.gov.pl/jednostki-terytorialne/podzial-administracyjny-polski) · [Statistics Poland land area](https://stat.gov.pl/files/gfx/portalinformacyjny/pl/defaultaktualnosci/5468/7/22/1/powierzchnia_i_ludnosc_w_przekroju_terytorialnym_2025.pdf)
