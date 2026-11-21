"""Serve the production frontend and API from one origin."""

from pathlib import Path

from fastapi.staticfiles import StaticFiles

from kowr_api.main import app

frontend = Path(__file__).resolve().parents[2] / "frontend" / "dist"
app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
