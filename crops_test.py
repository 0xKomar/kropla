"""Run the per-parcel crop lookup on the test parcels and write data/crops/parcels_crops.csv."""
import argparse
from pathlib import Path

import pandas as pd

from dzialki.crops import crop_for_parcels

ROOT = Path(__file__).resolve().parent

ap = argparse.ArgumentParser()
ap.add_argument("geojson", nargs="?", default=str(ROOT / "data/test/parcels.geojson"))
ap.add_argument("--year", type=int, default=2025)
ap.add_argument("--out", default=str(ROOT / "data/crops/parcels_crops.csv"))
ap.add_argument("--no-raster", action="store_true", help="disable EUCROPMAP fallback")
a = ap.parse_args()

df = crop_for_parcels(a.geojson, year=a.year, fallback_raster=not a.no_raster, verbose=True)
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
df.to_csv(a.out, index=False)
pd.set_option("display.width", 250, "display.max_columns", 30, "display.max_colwidth", 40)
print(df.drop(columns=["raster_class_name"]).to_string(index=False))
print("\ncrop counts:\n", df["crop_code"].value_counts().to_string())
print(f"\nwritten {a.out}")
