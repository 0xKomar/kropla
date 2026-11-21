"""Export explicit 5 km cells from a validated national BDOT SQLite index."""

import argparse
import base64
import gzip
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from shapely import from_wkb
from shapely.geometry import box

from dzialki import bdot, bdot_index, bdot_packs

QUERY = """
SELECT f.id, f.code, f.geometry, f.attrs
FROM bounds r CROSS JOIN features f ON f.id=r.id
WHERE r.west <= ? AND r.east >= ? AND r.south <= ? AND r.north >= ?
ORDER BY f.id
"""
MAX_BATCH_TILES = 100
MAX_BATCH_BYTES = 256 * 1024**2


def generate(
    index: Path, output: Path, edition: str, tiles, budget: int, reserve: int = 0
) -> dict:
    tiles = sorted(set(map(tuple, tiles)))
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", edition) or output.exists():
        raise ValueError("Choose a new output directory and a valid immutable edition")
    if not (0 < len(tiles) <= MAX_BATCH_TILES and 0 < budget <= MAX_BATCH_BYTES):
        raise ValueError("Invalid tile count or byte budget")
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema": bdot_packs.SCHEMA,
        "edition": edition,
        "grid_m": bdot_packs.GRID_M,
        "crs": "EPSG:2180",
        "source": bdot_packs.SOURCE_URL,
        "classes": list(bdot.LAYERS),
        "tiles": {},
    }
    consumed = 0
    with tempfile.TemporaryDirectory(
        prefix=".bdot-packs-", dir=output.parent
    ) as temporary:
        stage = Path(temporary) / "ready"
        (stage / "tiles").mkdir(parents=True)
        with bdot_index.open_index(index, tuple(bdot.LAYERS)) as db:
            for x, y in tiles:
                west, south = x * bdot_packs.GRID_M, y * bdot_packs.GRID_M
                east, north = west + bdot_packs.GRID_M, south + bdot_packs.GRID_M
                tile = box(west, south, east, north)
                name = bdot_packs.tile_name(x, y)
                features = [
                    [
                        id_,
                        code,
                        base64.b64encode(raw).decode("ascii"),
                        json.loads(attrs),
                    ]
                    for id_, code, raw, attrs in db.execute(
                        QUERY, (east, west, north, south)
                    )
                    if from_wkb(raw).intersects(tile)
                ]
                payload = json.dumps(
                    {"edition": edition, "tile": name, "features": features},
                    ensure_ascii=False,
                    separators=(",", ":"),
                ).encode()
                blob = gzip.compress(payload, compresslevel=6, mtime=0)
                consumed += len(blob)
                if (
                    len(payload) > bdot_packs.MAX_DECODED
                    or len(blob) > bdot_packs.MAX_PACK
                    or consumed > budget
                    or shutil.disk_usage(stage).free < reserve + len(blob)
                ):
                    raise ValueError(
                        f"Static BDOT export exceeded its byte budget at {name}"
                    )
                (stage / "tiles" / f"{name}.json.gz").write_bytes(blob)
                manifest["tiles"][name] = {
                    "features": len(features),
                    "bytes": len(blob),
                    "sha256": hashlib.sha256(blob).hexdigest(),
                }
        manifest["bytes"] = consumed
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        os.rename(stage, output)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--edition", required=True)
    parser.add_argument(
        "--tile",
        nargs=2,
        type=int,
        action="append",
        required=True,
        metavar=("X_INDEX", "Y_INDEX"),
    )
    parser.add_argument("--max-bytes", type=int, default=16 * 1024**2)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                generate(
                    args.index, args.output, args.edition, args.tile, args.max_bytes
                ),
                indent=2,
            )
        )
    except (OSError, ValueError, bdot_index.PreparedBdotUnavailable) as exc:
        parser.exit(1, f"{exc}\n")
