"""Prepare reusable historical IMGW station/year partitions for parcel reports."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path

from dzialki import imgw


def parse_span(text: str) -> list[int]:
    start, sep, end = text.partition(":")
    years = list(range(int(start), int(end if sep else start) + 1))
    if not years or years[0] < 1900 or years[-1] >= date.today().year:
        raise argparse.ArgumentTypeError("Choose a year or inclusive START:END range of closed years.")
    return years


def archive_key(url: str) -> str:
    return hashlib.sha1((url + "{}").encode()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    station_group = parser.add_mutually_exclusive_group(required=True)
    station_group.add_argument("--stations", nargs="+", type=int, choices=sorted(imgw.STATIONS))
    station_group.add_argument("--all-stations", action="store_true")
    parser.add_argument("--daily", type=parse_span, help="Year or inclusive START:END")
    parser.add_argument("--hourly", type=parse_span, help="Year or inclusive START:END")
    parser.add_argument("--archive-cache", type=Path, help="Read original ZIPs from this cache only")
    parser.add_argument("--workers", type=int, default=6, choices=range(1, 9))
    args = parser.parse_args()
    stations = sorted(imgw.STATIONS) if args.all_stations else list(dict.fromkeys(args.stations))
    years = {"daily": args.daily or [], "hourly": args.hourly or []}
    jobs = [(kind, station, year) for kind, span in years.items() for station in stations for year in span]
    if not jobs:
        parser.error("Provide --daily, --hourly or both.")
    raw_get = imgw._get

    def prepare(job):
        kind, code, year = job
        url = imgw.station_archive_url(kind, code, year)
        key = archive_key(url)
        read_started = time.perf_counter()
        raw_path = (args.archive_cache or imgw.sources.CACHE) / key
        cache_hit = raw_path.is_file()
        raw = raw_path.read_bytes() if cache_hit else (None if args.archive_cache else raw_get(url))
        read_seconds = time.perf_counter() - read_started
        record = {
            "kind": kind, "station": code, "year": year, "source_url": url,
            "raw_sha256": hashlib.sha256(raw).hexdigest() if raw else None,
            "raw_bytes": len(raw) if raw else 0, "raw_cache_hit": cache_hit, "raw_access_seconds": read_seconds,
        }
        if raw is None:
            return record | {"status": "source_unavailable"}

        transform_started = time.perf_counter()
        # Decode original bytes without issuing a second source request.
        decoder = imgw._decode_daily_archive if kind == "daily" else imgw._decode_hourly_archive
        try:
            frame = decoder(raw)
        except (zipfile.BadZipFile, OSError, ValueError) as exc:
            return record | {"status": "source_invalid", "error": str(exc)}
        if frame is None or frame.empty:
            return record | {"status": "no_rows"}
        path = imgw.prepared_path(args.output, kind, code, year)
        imgw.write_prepared(path, kind, frame)
        return record | {
            "status": "prepared", "partition": str(path.relative_to(args.output)),
            "partition_bytes": path.stat().st_size, "rows": len(frame),
            "decode_and_write_seconds": time.perf_counter() - transform_started,
        }

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        records = list(executor.map(prepare, jobs))
    wall_seconds = time.perf_counter() - started
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "format": imgw.PREPARED_FORMAT, "provider": "IMGW-PIB",
        "prepared_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "wall_seconds": wall_seconds, "offline_cache_only": args.archive_cache is not None,
        "stations": stations, "records": records,
    }
    # Each run records its own manifest; partition replacement is atomic.
    manifest_file = args.output / f"manifest-{time.time_ns()}.json"
    manifest_file.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    count = sum(row["status"] == "prepared" for row in records)
    print(f"Prepared {count}/{len(records)} station/year partitions in {wall_seconds:.3f} s. {manifest_file}")
    return 0 if count == len(records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
