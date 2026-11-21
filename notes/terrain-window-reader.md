# Czaplice elevation window from GUGiK WCS

Tested on 2026-11-21 for parcel `200702_2.0006.118` in Czaplice, using the ULDK boundary from the earlier [full-sheet test](https://github.com/NeonFeline/Parcels/pull/10). The ULDK polygon covers 9,466.49 m². The measurements below start with its projected bounds already available.

## What the services returned

- **Point.** GUGiK `GetHByXY` returned **124.9 m** in 1.11 s (5 bytes) for an interior PUWG92 point using `x=587328.1601683545` (northing) and `y=700870.7085057579` (easting). The easting-first call returned 96.7 m in 2.17 s from the transposed location. [GUGiK point service](https://services.gugik.gov.pl/nmt/)
- **Small window around the point.** The 64 × 64 WCS window at 1 m requested spacing arrived in 2.57 s (84,240 bytes). About 81% of adjacent full rows and columns were identical, with changes roughly every five cells. This is consistent with oversampling locally coarser data. The window covers part of the parcel and is too small for a 300 m buffer.
- **Parcel and 300 m buffer.** The independently validated 5 m window covers a 770 × 840 m rectangle in EPSG:2180 with west 700485, south 586905, east 701255 and north 587745. The numeric north-up ASCII grid has 154 columns, 168 rows, all 25,872 cells valid, and elevations of 117.74–130.35 m in PL-EVRF2007-NH. The 377 pixel centres inside the ULDK polygon ranged from 118.87 to 124.35 m. The header confirms the requested location and spacing. The horizontal CRS comes from the WCS request since the ASCII grid carries no embedded CRS. [GUGiK numerical WCS](https://www.geoportal.gov.pl/pl/usluga/uslugi-pobierania-wcs/)
- **Larger transfers.** A 1 m request over the full buffered window received 1,411,001 bytes before the 25 s cap. The published GeoTIFF example returned an XML service error with HTTP 200. In the earlier full-sheet test, the selected 1 m archive transfers produced no report within either attempt (110 s cold and 72 s with the index cached).

The 1 m WCS sample at the interior point was 122.91 m. The 5 m cell containing it was 122.78 m. A second check used three exact 5 m cell centres. The point service gave 126.3, 124.8 and 129.6 m, and the raster contained 126.02, 122.78 and 129.10 m. The point response supplies a scalar without a date or explicit vertical datum. The reason for the remaining differences is unverified. Point samples and rendered WMS imagery provide no elevation grid for slope or flow.

The archive index identified separate 2025 LiDAR sheets. The WCS response identifies its mosaic and vertical datum through the coverage request but supplies no per-pixel vintage or native resolution. Preserve that uncertainty when displaying results. Treat crop and analysis date independently. A buffered rectangle is a local computation window and supplies no evidence of complete watershed coverage.

## Reproduce the WCS read

Use the current repository Python lock, Python 3.12 and `curl`. The module validates numeric elevation coverage before caching a file.

```sh
uv sync --locked
cache_dir="$(mktemp -d)"
for attempt in cold warm; do
  /usr/bin/time -p .venv/bin/python -m dzialki.nmt_window \
    700788.261328623 587209.636093424 700954.261841752 587442.696503783 \
    --cache-dir "$cache_dir"
done
.venv/bin/python -m unittest discover -s tests -p test_nmt_window.py
```

One read with an empty local cache took **17.84 s** including transport, validation and saving the 531,679-byte response. The next process read and validated the same local file in **0.05 s**. An earlier direct HTTP transfer of the same window took 11.78 s. The cache is an explicit reusable snapshot, with no freshness promise. These are timings for a single terrain source on one parcel. Full analysis, other parcels and nationwide coverage were outside this test.
