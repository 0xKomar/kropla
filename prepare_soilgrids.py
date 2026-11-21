"""Prepare a Polish window of official 250 m SoilGrids retention means."""

from concurrent.futures import ThreadPoolExecutor
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from rasterio.shutil import copy as copy_raster
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds, Window
import argparse
import hashlib
import json
import rasterio
import time
import numpy as np

from dzialki.soilgrids import BANDS, DEPTHS, PROPERTIES, SOURCE_RECORDS

CLOUD = "https://storage.googleapis.com/isric-share-soilgrids/pre-release"
BOUNDS = (13.9, 48.95, 24.25, 55.05)
def read_layer(layer):
    prop, depth = layer
    url = f"{CLOUD}/{prop}/{prop}_{depth}_mean.tif"
    start = time.monotonic()
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="8",
                      GDAL_HTTP_MAX_RETRY="0"):
        with rasterio.open("/vsicurl/" + url) as source:
            exact = from_bounds(*transform_bounds("EPSG:4326", source.crs, *BOUNDS, densify_pts=81),
                                transform=source.transform)
            row, column = int(np.floor(exact.row_off)), int(np.floor(exact.col_off))
            height = int(np.ceil(exact.row_off + exact.height)) - row
            width = int(np.ceil(exact.col_off + exact.width)) - column
            window = Window(column, row, width, height)
            profile = source.profile.copy()
            profile.update(width=width, height=height, transform=source.window_transform(window))
            values = source.read(1, window=window)
    print(prop, depth, len(values), round(time.monotonic()-start, 3), flush=True)
    return (profile, values, {"property":prop,"depth":depth,"source_url":url,
                              "raw_array_sha256":hashlib.sha256(values).hexdigest(),
                              "seconds":round(time.monotonic()-start,4),
                              "valid_cells":int(np.count_nonzero(values != profile["nodata"]))})


def export_cog(prepared: Path, destination: Path) -> Path:
    """Publish a byte-range-readable copy with an exact native 250 m grid."""
    with TemporaryDirectory(dir=destination.parent) as workspace:
        staged = Path(workspace) / "retention.tif"
        with rasterio.open(prepared) as source:
            if source.descriptions != BANDS or source.res != (250, 250) or source.nodata != -32768:
                raise ValueError("Expected the prepared 250 m SoilGrids retention raster")
            copy_raster(source, staged, driver="COG", COMPRESS="ZSTD",
                        PREDICTOR="STANDARD", BLOCKSIZE=256, OVERVIEWS="NONE")
            with rasterio.open(staged) as ready:
                if (
                    ready.crs != source.crs or ready.shape != source.shape
                    or ready.transform != source.transform or ready.nodata != source.nodata
                    or ready.descriptions != source.descriptions
                    or ready.dtypes != source.dtypes
                    or ready.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") != "COG"
                ):
                    raise ValueError("COG changed SoilGrids metadata")
                for _, window in ready.block_windows(1):
                    if not np.array_equal(ready.read(window=window), source.read(window=window)):
                        raise ValueError("COG changed native SoilGrids cells")
        staged.replace(destination)
    return destination


def main():
    parser = argparse.ArgumentParser(description="Clip native ISRIC SoilGrids 250 m retention means to Poland")
    parser.add_argument("output", type=Path)
    parser.add_argument("--from-prepared", type=Path, help="Export an existing 250 m raster as a COG")
    args = parser.parse_args()
    destination = args.output
    if destination.exists():
        raise SystemExit(f"Destination exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if args.from_prepared:
        print(export_cog(args.from_prepared, destination))
        return
    started = time.monotonic()
    layers = [(prop, depth) for prop in PROPERTIES for depth, _ in DEPTHS]
    metadata = []
    with ThreadPoolExecutor(max_workers=2) as executor:
        reader = executor.map(read_layer, layers)
        first_profile, first_values, first_metadata = next(reader)
        temporary = destination.with_suffix(".partial.tif")
        with rasterio.open(temporary, "w", **(first_profile | {"count":len(layers),"blockxsize":256,
            "blockysize":256, "compress":"deflate", "predictor":2})) as output:
            output.update_tags(product="ISRIC SoilGrids 2.0", native_grid="250m", license="CC BY 4.0",
                               statistic="mean", bands="field capacity then wilting point, depths ascending")
            for index, (profile, arr, record) in enumerate(chain([(first_profile, first_values, first_metadata)], reader), 1):
                if profile != first_profile or arr.dtype != np.int16:
                    raise ValueError("The two native bands and depths must have identical source grids")
                output.write(arr, index)
                output.set_band_description(index, f'{record["property"]}_{record["depth"]}_mean')
                metadata.append(record)
        temporary.rename(destination)
    with rasterio.open(destination) as dataset:
        meta = {"file_bytes":destination.stat().st_size,"seconds":round(time.monotonic()-started,3),
                "width":dataset.width,"height":dataset.height,"bounds":list(dataset.bounds),"bands":metadata,
                "license_url":"https://creativecommons.org/licenses/by/4.0/",
                "citations":SOURCE_RECORDS}
    destination.with_suffix(".json").write_text(json.dumps(meta,indent=2)+"\n")
    print(json.dumps(meta,indent=2))


if __name__ == "__main__":
    main()
