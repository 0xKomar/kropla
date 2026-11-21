# First-report acceptance on three frozen locations

On 21 November 2026 we drew one point per independent window in western, central and eastern Poland with seed `202611212137`. The scenario was winter wheat on 18 July 2024. Each point and terrain mode received its own fresh process, client and application data directory. Selection went through the running Vite/API proxy. The clock started at selection and stopped when the final response arrived. Three-second polling followed HTTP 202.

Shared inputs were IMGW partitions for all configured stations and a Copernicus SWI daily snapshot containing 755,044 cells in Poland’s bounding rectangle for 18 July 2024. EGiB, BDOT10k and NMT were fetched live. The official nationwide EGiB and all-nine-class BDOT10k downloads were still incomplete. The model used no prepared data specific to the selected parcels and no saved reports.

## Native terrain, three complete results

| Region and point (longitude, latitude) | Parcel | Lookup | Final native response | Native NMT |
| --- | --- | ---: | ---: | --- |
| West, 16.9353065, 51.9591594 | 301104_5.0001.363 | 0.480 s | 200 in 132.900 s | Four 1 m 2024 sheets |
| Centre, 19.4416365, 51.7401343 | 106103_9.0001.100/20 | 0.912 s | 200 in 133.251 s | Two 1 m sheets, 2022 and 2025 |
| East, 22.3183442, 50.9224127 | 060705_2.0016.941 | 0.981 s | 200 in 181.544 s | Four 1 m 2025 sheets |

All three gave initial HTTP 202 at about 30.5–31.0 seconds with the selected boundary available. The final reports included all ten seasons 2015–2024, actual observed SWI for 18 July 2024, and wind based on IMGW stations. Native recommendations numbered 5, 5 and 4 respectively. The reports identify post-analysis terrain vintages. **No full native report arrived within 30 seconds.**

## Explicit 5 m overview, first trial

The same frozen points returned valid boundaries. No complete overview was delivered in this trial. East reached a WCS transfer timeout and returned HTTP 502 in 29.188 s. The WCS connection closed unexpectedly for west and centre, which returned HTTP 502 in 54.869 s and 75.620 s, with concurrent source tasks still in progress before the worker exited.

Separate engineering comparisons with prepared regional inputs verified that a 5 m WCS grid may be used for an overview. They also found that only 2 of 9 modeled pond locations and 2 of 8 modeled weirs stayed within 10 m when switching from native to 5 m terrain, so overview omits those siting claims. It retains supported water assessment and general soil advice. These engineering runs used different locations from the frozen acceptance sample.

## Preparation evidence

- Three unrelated official EGiB source row groups contained 196,535 valid features. They each indexed in 1.00–1.06 s from local range extracts. From an isolated API with networking disabled, six point and ID checks returned HTTP 200 in 1.07–3.69 ms. Those are local lookup timings on source subsets. The whole observed official export had 38,909,091 rows and 4.59 GB.
- Historic IMGW preparation produced 999 of 1,008 station/year partitions for the requested date span. The missing partitions were recorded in the manifest. Every frozen native report covered all ten years using the available station evidence.
- National BDOT storage requires all nine class files to publish. The native cohort used the original county data. No class was supplied by a partial national index.

See the [shared data setup](../docs/national-report-data.md) for the preparation commands and attribution.

## Follow-up on native archive latency

A fresh Vite and API session with an empty application cache searched for a separate Zakrzów parcel, `260305_5.0022.229/6`. The shared input volume held an independently prepared regional 1 m native NMT grid (2023) and the official archive for powiat 2603. IMGW and SWI used the same nationwide prepared inputs. The public catalog, parcel lookup, soil and neighbouring attribution remained live. The first HTTP 200 arrived 8.291 s from selection, including 1.309 s for lookup and 6.982 s for the report request. The report included all ten seasons, SWI for 18 July 2024, and six supported recommendations. It disclosed that some neighbour IDs were unavailable. Server-Timing measured 3.5 s for NMT including the live catalog, 0.8 s for flow, and less than 0.005 s for archive preparation on the shared volume.

This regional measurement leaves the frozen cold cohort unchanged. A bounded probe divided one official 31.56 MB native archive into six concurrent ranges. At the 32.30 s stop, the transfer had yet to complete. The first reported incomplete range had delivered 1.25 MB, so this probe offered no basis for a native first-report guarantee using live downloads. See [how to enable the shared archive cache](../docs/national-report-data.md#współdzielony-magazyn-pobieranych-danych).

A separate cold Gowarzewo test requested `302106_2.0002.774/7`, winter wheat, on 21 November 2026. The fresh process began with an empty shared archive volume, nationwide IMGW partitions, and the July 2024 SWI snapshot. Lookup took 1.511 s. The first HTTP 202 arrived at 31.523 s without a partial report; the final HTTP 200 arrived at **199.975 s**. Native 1 m terrain came from the 2024 NMT archive. The worker took 197.357 s, including 190.9 s in NMT, 153.49 s in concurrent BDOT10k preparation, 1.9 s for the flow calculation, and 1.02 s on the water path. The result had ten season entries and IMGW wind. Daily IMGW ended on 31 October so the selected day's shortage assessment was unavailable and the report withheld actions. The available SWI snapshot also did not cover the requested date.

## Prepared COG through local HTTP Range

The tested Czaplice rectangle was prepared before drawing points with seed 498439. It contained two official 2025 1 m source sheets. The first newly tested parcel covered by the rectangle and its 300 m buffer was 200702_2.0006.119. A fresh Vite/API runtime with empty application caches returned a complete native report for winter wheat on 18 July 2024 in **6.394 s**. That includes a 4.314 s live selection and a 2.079 s report request. The report contained ten water seasons, the requested-date SWI, county BDOT10k and six recommendations. The model measured 0.1 s for NMT. A loopback-only range server delivered 1,130,496 bytes across eight HTTP 206 responses and both sheets. The two complete COG objects total 14,744,482 bytes. IMGW and SWI came from national prepared inputs. The BDOT archive covered all of powiat 2007 and was local. Parcel lookup and soil data came from live official services.

The cross-sheet regression compares the exact window and its source metadata against the normal native archive path. Removing a COG file gives an HTTP 404 and exercises fallback to the prepared native archive. The loopback measurements apply to a prepared region. A remotely hosted source, the complete national COG and BDOT datasets, and a cold nationwide sub-30-second result remain unverified.
