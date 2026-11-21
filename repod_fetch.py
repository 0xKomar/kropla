"""Download open Polish field datasets from RepOD (Dataverse, repod.icm.edu.pl).

Only tabular files and readmes are fetched (no photo archives). Files land in
data/raw/poland_obs/repod/<doi-suffix>/ (gitignored); a manifest goes to
data/poland_obs/repod_manifest.csv.

Usage: uv run python repod_fetch.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from dzialki.sources import cached_get

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw" / "poland_obs" / "repod"
API = "https://repod.icm.edu.pl/api"

DATASETS = {
    "LOJGHI": "Brody PL-Brd cropland station, PULS: 30-min meteo + SWC 10 cm, 2011-2013",
    "THSTWE": "CARINA field data Poland 2022-25: yields of camelina/carinata, 5 sites",
    "8AUOTQ": "CARINA soil analysis Poland: texture, SOC, yield, 5 sites",
}
KEEP = (".tab", ".csv", ".txt", ".pdf")


def main():
    rows = []
    for suffix, what in DATASETS.items():
        meta = json.loads(cached_get(f"{API}/datasets/:persistentId/",
                                     {"persistentId": f"doi:10.18150/{suffix}"}, min_interval=1.0))
        v = meta["data"]["latestVersion"]
        out = RAW / suffix
        out.mkdir(parents=True, exist_ok=True)
        for f in v["files"]:
            df = f["dataFile"]
            name = df["filename"]
            if not name.lower().endswith(KEEP) or f.get("restricted"):
                continue
            # .tab is Dataverse's ingested copy; ask for the original upload when there is one
            params = {"format": "original"} if df.get("originalFileFormat") else None
            data = cached_get(f"{API}/access/datafile/{df['id']}", params, binary=True,
                              min_interval=1.0, timeout=300)
            if params:
                ext = {"text/csv": ".csv", "text/tab-separated-values": ".tsv"}.get(
                    df.get("originalFileFormat"), Path(df.get("originalFileName") or name).suffix)
                name = (df.get("originalFileName") or Path(name).stem + ext)
            (out / name).write_bytes(data)
            rows.append(dict(doi=f"10.18150/{suffix}", dataset=what, file=name, bytes=len(data),
                             path=str((out / name).relative_to(ROOT))))
            print(f"{suffix}: {name} ({len(data)/1e6:.1f} MB)")
    man = ROOT / "data" / "poland_obs" / "repod_manifest.csv"
    man.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(man, index=False)


if __name__ == "__main__":
    main()
