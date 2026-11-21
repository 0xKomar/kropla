"""Build the national BDOT10k spatial index from the nine official class GeoParquets."""

import argparse
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
from pyproj import CRS
from shapely import bounds, from_wkb, is_empty, is_missing

from dzialki import bdot, bdot_index

SOURCE = "https://opendata.geoportal.gov.pl/bdot10k/schemat2021/GeoParquet/"
# National GeoParquet exports spell out the official attributes. Keep the
# same values as the SHP reader, including the descriptive fields in the report.
FIELDS = {
    "KAT_ZARZAD": "KATEGORIAZARZADZANIA",
    "KLASA_DROG": "KLASADROGI",
    "MATE_NAWIE": "MATERIALNAWIERZCHNI",
    "SZER_NAWIE": "SZEROKOSCNAWIERZCHNI",
    "NUMER_DROG": "NUMERDROGI",
    "FOBUD": "FUNKCJAOGOLNABUDYNKU",
    "ZRO_DANYCH": "ZRODLODANYCHGEOMETRYCZNYCH",
    "NAZWA_DROG": "NAZWADROGI",
    "POCZ_WERSJ": "POCZATEKWERSJIOBIEKTU",
    "RODZAJ": "RODZAJ",
    "NAZWA": "NAZWA",
    "SZEROKOSC": "SZEROKOSC",
}
REQUIRED = {
    "SKDR_L": ("SZEROKOSCNAWIERZCHNI", "NAZWADROGI"),
    "SWRM_L": ("SZEROKOSC", "NAZWA"),
    "SWRS_L": ("SZEROKOSC", "NAZWA"),
    "SWKN_L": ("SZEROKOSC", "NAZWA"),
}


def scalar(value):
    return value.isoformat() if isinstance(value, (date, datetime)) else value


def import_class(db, code, pf, first_id):
    metadata = json.loads(pf.schema_arrow.metadata[b"geo"])
    geometry_name = metadata["primary_column"]
    geometry = metadata["columns"][geometry_name]
    crs = CRS.from_user_input(geometry["crs"])
    if crs.to_epsg() != 2180 or geometry["encoding"] != "WKB":
        raise ValueError(f"Unexpected BDOT geometry metadata for {code}.")
    names = set(pf.schema_arrow.names)
    if not {geometry_name, "POCZATEKWERSJIOBIEKTU", *REQUIRED.get(code, ())} <= names:
        raise ValueError(f"Missing required BDOT columns for {code}.")
    keys = {old: new for old, new in FIELDS.items() if new in names}
    next_id = first_id
    skipped_empty = 0
    for batch in pf.iter_batches(
        batch_size=20_000, columns=[geometry_name, *keys.values()]
    ):
        columns = batch.to_pydict()
        raw = columns.pop(geometry_name)
        geom = from_wkb(raw)
        candidate = ~(is_empty(geom) | is_missing(geom))
        limits = bounds(geom)
        if not np.isfinite(limits[candidate]).all():
            raise ValueError(f"Nonfinite feature bound in {code}.")
        features = []
        rtree = []
        for row in np.flatnonzero(candidate):
            west, south, east, north = limits[row]
            metadata = {
                old: scalar(columns[new][row])
                for old, new in keys.items()
                if columns[new][row] not in (None, "")
            }
            features.append(
                (next_id, code, raw[row], json.dumps(metadata, ensure_ascii=False))
            )
            rtree.append((next_id, west, east, south, north))
            next_id += 1
        db.executemany("INSERT INTO features VALUES (?, ?, ?, ?)", features)
        db.executemany("INSERT INTO bounds VALUES (?, ?, ?, ?, ?)", rtree)
        skipped_empty += len(raw) - len(features)
    count = next_id - first_id
    if count + skipped_empty != pf.metadata.num_rows:
        raise ValueError(
            f"Read a different feature count than the source metadata in {code}."
        )
    db.execute("INSERT INTO classes VALUES (?, ?)", (code, count))
    return count, skipped_empty


def build(inputs: Path, output: Path):
    from pyarrow.parquet import ParquetFile

    inputs_by_class = {code: inputs / f"OT_{code}.parquet" for code in bdot.LAYERS}
    absent = [code for code, path in inputs_by_class.items() if not path.is_file()]
    if absent:
        raise ValueError(f"Missing BDOT class files: {', '.join(absent)}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".bdot-build-", dir=output.parent
    ) as temporary:
        staging = Path(temporary) / output.name
        rows = {}
        next_id = 1
        with closing(sqlite3.connect(staging)) as db:
            db.executescript(
                "PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + bdot_index.SCHEMA
            )
            for code, path in inputs_by_class.items():
                with ParquetFile(path) as source:
                    count, skipped_empty = import_class(db, code, source, next_id)
                rows[code] = {
                    "features": count,
                    "empty": skipped_empty,
                    "source": SOURCE + path.name,
                    "input_bytes": path.stat().st_size,
                }
                next_id += count
                print(
                    f"{code}: {count:,} features, {skipped_empty:,} empty", flush=True
                )
            manifest = {
                "created_utc": datetime.now(UTC).isoformat(),
                "crs": "EPSG:2180",
                "classes": rows,
            }
            db.execute(
                "INSERT INTO metadata VALUES ('snapshot', ?)", (json.dumps(manifest),)
            )
            db.execute(f"PRAGMA user_version = {bdot_index.SCHEMA_VERSION}")
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("National BDOT SQLite consistency check failed.")
        os.replace(staging, output)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-dir",
        type=Path,
        required=True,
        help="Nine complete official OT_*.parquet files.",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.source_dir, args.output), ensure_ascii=False))
    except (OSError, sqlite3.Error, ValueError, KeyError, ImportError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
