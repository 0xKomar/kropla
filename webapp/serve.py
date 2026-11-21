"""Launch the hosted API and frontend with the local launcher's data configuration."""

import os
from pathlib import Path

import uvicorn

from dev import source_env

if __name__ == "__main__":
    data_root = Path(os.environ.get("PARCELS_DATA_ROOT", "/var/data"))
    env = source_env(data_root if data_root.is_dir() else None)
    if Path("/opt/imgw/v1").is_dir():
        env.setdefault("PARCELS_IMGW_PREPARED", "/opt/imgw")
    if "KOWR_SWI_CACHE" not in env and Path("/opt/swi/manifest.json").is_file():
        env.setdefault("PARCELS_SWI_STATIC_URL", "/opt/swi")
    os.environ.update(env)
    uvicorn.run("kowr_api.hosted:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
