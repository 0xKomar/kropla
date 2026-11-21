"""Launch the hosted API and frontend with the local launcher's data configuration."""

import os
from pathlib import Path

import uvicorn

from dev import source_env

if __name__ == "__main__":
    data_root = Path(os.environ.get("PARCELS_DATA_ROOT", "/var/data"))
    os.environ.update(source_env(data_root if data_root.is_dir() else None))
    uvicorn.run("kowr_api.hosted:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
