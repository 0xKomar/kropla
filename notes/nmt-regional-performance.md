# Native NMT regional cache

The report uses the same GUGiK archive cells, selected sheet priority, EPSG:2180 placement, elevation units, 300 m default buffer and flow operations with or without a regional snapshot. The archive sheets disclose their source and vintage. These describe the available elevation source rather than a reconstruction of terrain for the report date.

## Prepare a region

1. Choose a rectangle in EPSG:2180 (west, south, east, north). Include at least the configured terrain buffer beyond the parcel boundaries to be served.
2. Build a snapshot in a new directory, then provide the same directory to the report process:

   ```sh
   uv run --locked python -m dzialki.nmt_region 700483 586806 701326 587748 \
     --output-dir /absolute/path/nmt-czaplice
   export KOWR_NMT_REGION=/absolute/path/nmt-czaplice
   ```

The preparation writes the manifest after all selected arrays have been built. If the requested processing rectangle extends outside the snapshot, the source-linked array is missing or invalid, or the local mosaic contains gaps, the normal archive lookup runs. The snapshot pins an operational inventory with a recorded preparation timestamp. Prepare a separate directory before changing the configured snapshot. Store the binary arrays and metadata for serving. The tool also retains the original ASCII files for auditing/rebuilding, but these are optional for serving a complete snapshot.

The manifest deduplicates an older variant of the same sheet if an equal-or-higher-priority variant covers its entire footprint. An older variant that covers distinct ground is kept. Different sheet names remain separate even when their footprints intersect. Separate region directories can double-count a shared sheet. A new request still derives parcel-specific flow and other results.

## Measurements

The measurements used GUGiK archive sheets from the selected WFS inventory and compared elevation arrays and full sheet metadata against main `354b3d18` before these changes. Six real 1 m windows matched byte for byte. Each used a 300 m border, with total rectangular areas of 0.51–0.72 km². Held-out parcels included `200702_2.0001.81`, `260305_5.0022.240`, `260305_4.0002.490` and `260305_5.0022.229/6`. Prepared local reads took 6.4–12.0 ms on the first read and 0.76–1.90 ms median for the six subsequent reads per parcel. On two cold local-cache runs where both metadata paths were measured, parallel WFS took 3.07–3.10 s versus 3.67–4.63 s sequentially. Earlier sequential calls under different network load took 9.4–11.2 s. These figures cover terrain acquisition only. The report also times the local vectors and neighboring parcel lookups independently.

- **Zakrzów** — provisioned rectangle 2.115 km². One 2023 sheet with 5.154 km² footprint, 37,257,943 B ASCII, 21,401,336 B binary and a 1,180 B manifest. Index preparation plus conversion with a previously downloaded exact archive took 2.08 s.
- **Czaplice** — provisioned rectangle 0.794 km² including the buffers for both tested parcels. Two distinct 2025 sheets with 9.699 km² combined unique footprint, 72,851,160 B ASCII, 42,098,244 B binary and a 2,133 B manifest. Each sheet accounted for 36.41–36.44 MB ASCII and 21.04–21.06 MB binary. Cold index calls and conversion of predownloaded exact archives took 3.02 s.
- **On demand** — six full archive objects advertised 31.2–38.4 MB per sheet. In this run all six transfers hit the 60 s benchmark cap after 2.2–5.5 MB per sheet. The cap was set by the benchmark. The report still uses the official archive fallback, subject to its existing report lifecycle.

Three live 1 m WCS calls for the full buffered rectangles did not complete within their 25 s read cap. Small 64 × 64 WCS extracts returned in 1.09 s (Czaplice) and 1.24 s (Zakrzów). Both had 81% identical adjacent full rows and columns. Compared with native archive elevations bilinearly sampled at the same centres, Czaplice had mean/max absolute differences of 1.74/2.24 m and Zakrzów 0.19/0.79 m. The WCS service offers useful regional queries but a grid labelled 1 m can contain coarser source data and carries no per-pixel vintage. It is therefore separate from the report's native archive path. [GUGiK WCS](https://www.geoportal.gov.pl/pl/usluga/uslugi-pobierania-wcs/) · [GUGiK NMT](https://www.geoportal.gov.pl/pl/dane/numeryczny-model-terenu-nmt/)

## Sizing scenarios

The two observed source footprints imply 4.15–4.34 MB of binary and 7.23–7.51 MB of ASCII per km². Round up to **4.5–5.5 MB/km²** binary-only or **12–15 MB/km²** retaining both formats to allow for edge coverage, overlap and indexing overhead. These are planning assumptions for one modern 1 m coverage with no repeated archives across regions. Areas dominated by finer native resolutions, partially filled sheets or multiple retained vintages take more space.

- A **400–1,500 km² county-sized region** projects to about **1.8–8.3 GB binary** or **4.8–22.5 GB with ASCII**. The observed 4.85–5.15 km² per sheet suggests roughly 80–310 sheets before boundaries and overlaps.
- Poland's land area including inland waters, about **311,900 km²**, projects to **1.4–1.7 TB binary** or **3.7–4.7 TB with ASCII**, before archival retention. Roughly 61,000–65,000 sheets at the observed footprint imply a simple manifest of order 60–80 MB. That is a storage extrapolation. A nationwide serving deployment would require indexing or spatial partitioning the manifest, controlled bulk ingestion and an independent coverage test. [Statistics Poland](https://stat.gov.pl/files/gfx/portalinformacyjny/pl/defaultaktualnosci/5515/1/27/1/maly_rocznik_statystyczny_polski_2025.pdf)
