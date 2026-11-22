"""Prepare reusable historical IMGW station/year partitions for parcel reports."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import requests

from dzialki import imgw


def parse_span(text: str) -> list[int]:
    start, sep, end = text.partition(":")
    years = list(range(int(start), int(end if sep else start) + 1))
    if not years or years[0] < 1900 or years[-1] >= date.today().year:
        raise argparse.ArgumentTypeError("Choose a year or inclusive START:END range of closed years.")
    return years


def archive_key(url: str) -> str:
    return hashlib.sha1((url + "{}").encode()).hexdigest()



def prepare_current_daily(args, stations: list[int]) -> tuple[list[dict], list[dict]]:
    """Fetch one archive per month, then write the existing station/year format."""
    today = date.today()

    def load_month(month):
        url = imgw.monthly_archive_url(today.year, month)
        path = (args.archive_cache or imgw.sources.CACHE) / archive_key(url)
        if month == today.month and args.archive_cache is None:
            # The publishing month can change in place. Check live instead of
            # stamping yesterday's cached ZIP as a new source observation.
            try:
                response = requests.get(url, timeout=(5, 15))
                response.raise_for_status()
                raw = response.content
            except requests.RequestException:
                raw = None
        else:
            raw = path.read_bytes() if path.is_file() else (None if args.archive_cache else imgw._get(url))
        dec = {
            "year": today.year, "month": month, "source_url": url,
            "raw_sha256": hashlib.sha256(raw).hexdigest() if raw else None,
            "raw_bytes": len(raw) if raw else 0,
        }
        if raw is None:
            return dec | {"status": "source_unavailable"}, None
        try:
            frame = imgw.decode_monthly_archive(raw)
        except (zipfile.BadZipFile, OSError, ValueError) as exc:
            return dec | {"status": "source_invalid", "error": str(exc)}, None
        return dec | {"status": "available" if frame is not None else "no_rows"}, frame

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        months = list(executor.map(load_month, range(1, today.month + 1)))
    partitions = []
    for code in stations:
        entry = {"kind": "daily", "station": code, "year": today.year, "source": "current_months"}
        frames = [frame[frame.code == code].drop(columns="code") for _, frame in months if frame is not None]
        if not frames:
            partitions.append(entry | {"status": "source_unavailable"})
            continue
        frame = pd.concat(frames)
        frame = frame.loc[~frame.index.duplicated()].sort_index()
        if frame.empty:
            partitions.append(entry | {"status": "no_rows"})
            continue
        path = imgw.prepared_path(args.output, "daily", code, today.year)
        # Keep an earlier usable snapshot if the present source is temporarily incomplete.
        existing = imgw.read_prepared(path, "daily", today.year)
        if existing is not None:
            frame = frame.combine_first(existing).sort_index()
        imgw.write_prepared(path, "daily", frame, checked_on=today if args.archive_cache is None else None)
        partitions.append(entry | {
            "status": "prepared", "partition": str(path.relative_to(args.output)),
            "partition_bytes": path.stat().st_size, "rows": len(frame), "latest": frame.index[-1].date().isoformat(),
        })
    return partitions, [record for record, _ in months]



def verify_missing(output: Path, records: list[dict]) -> None:
    """Inventory an affected archive year once and mark only confirmed absent partitions."""
    today = date.today()
    missing = {
        (row["kind"], row["year"]) for row in records
        if row.get("status") == "source_unavailable" and row["year"] < today.year
    }
    for kind, year in sorted(missing):
        base = imgw.DAILY if kind == "daily" else imgw.HOURLY
        try:
            with requests.get(f"{base}{year}/", timeout=(2, 5)) as response:
                response.raise_for_status()
                links = set(re.findall(r'href="(' + str(year) + r'_\d{2,3}_s\.zip)"', response.text))
        except requests.RequestException:
            continue
        # An error page or a year still published in mixed-station months is inconclusive.
        if not any(len(name.split("_")[1]) == 3 for name in links) or (
            kind == "daily" and any(len(name.split("_")[1]) == 2 for name in links)
        ):
            continue
        for row in records:
            if (row["kind"], row["year"]) != (kind, year) or row.get("status") != "source_unavailable":
                continue
            code = row["station"]
            if f"{year}_{code:03d}_s.zip" in links:
                continue
            path = imgw.prepared_path(output, kind, code, year).with_suffix(".absent")
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="ascii") as marker:
                marker.write(today.isoformat() + "\n")
            os.replace(marker.name, path)
            row["status"] = "source_absent"

def report_build_status(records: list[dict], years: dict) -> int:
    """Allow local gaps while rejecting builds missing an entire historical input year."""
    for kind, span in years.items():
        covered = {row["year"] for row in records if row["kind"] == kind and row["status"] == "prepared"}
        missing = set(span) - covered
        if missing:
            print(f"Missing all {kind} data for {sorted(missing)}")
            return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    station_group = parser.add_mutually_exclusive_group(required=True)
    station_group.add_argument("--stations", nargs="+", type=int, choices=sorted(imgw.STATIONS))
    station_group.add_argument("--all-stations", action="store_true")
    parser.add_argument("--daily", type=parse_span, help="Year or inclusive START:END")
    parser.add_argument("--hourly", type=parse_span, help="Year or inclusive START:END")
    parser.add_argument("--daily-current", action="store_true", help="Prepare published current-year monthly archives.")
    parser.add_argument("--archive-cache", type=Path, help="Read original ZIPs from this cache only")
    parser.add_argument("--workers", type=int, default=6, choices=range(1, 9))
    parser.add_argument(
        "--report-lookback", type=int, choices=range(11), metavar="0..10",
        help="Prepare the full weather input window for reports dated this year or up to N years ago.",
    )
    args = parser.parse_args()
    if args.report_lookback is not None:
        if args.daily or args.hourly:
            parser.error("--report-lookback selects its own daily and hourly ranges.")
        year = date.today().year
        earliest = year - args.report_lookback
        # A report before sowing uses the previous ten seasons and a year of soil-water warmup.
        args.daily = range(earliest - 11, year)
        args.hourly = range(earliest - 3, year)
        args.daily_current = True
    stations = sorted(imgw.STATIONS) if args.all_stations else list(dict.fromkeys(args.stations))
    years = {"daily": args.daily or [], "hourly": args.hourly or []}
    jobs = [(kind, station, year) for kind, span in years.items() for station in stations for year in span]
    if not jobs and not args.daily_current:
        parser.error("Provide --daily, --hourly or --daily-current.")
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
    if args.archive_cache is None:
        verify_missing(args.output, records)
    current_sources = []
    if args.daily_current:
        partitions, current_sources = prepare_current_daily(args, stations)
        records.extend(partitions)
    wall_seconds = time.perf_counter() - started
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "format": imgw.PREPARED_FORMAT, "provider": "IMGW-PIB",
        "prepared_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "wall_seconds": wall_seconds, "offline_cache_only": args.archive_cache is not None,
        "stations": stations, "records": records, "current_months": current_sources,
    }
    # Each run records its own manifest; partition replacement is atomic.
    manifest_file = args.output / f"manifest-{time.time_ns()}.json"
    manifest_file.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    count = sum(row["status"] == "prepared" for row in records)
    print(f"Prepared {count}/{len(records)} station/year partitions in {wall_seconds:.3f} s. {manifest_file}")
    if args.report_lookback is not None:
        return report_build_status(records, years)
    return 0 if count == len(records) and all(month["status"] == "available" for month in current_sources) else 1


if __name__ == "__main__":
    raise SystemExit(main())
