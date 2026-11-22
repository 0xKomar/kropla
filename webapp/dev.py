"""Start the Parcels API and web app from a fresh local checkout."""

import argparse
import os
import shutil
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from zipfile import BadZipFile

if __package__:
    from . import imgw_release
else:
    import imgw_release

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "webapp" / "backend"
FRONTEND = ROOT / "webapp" / "frontend"
PYTHON = Path("Scripts/python.exe") if os.name == "nt" else Path("bin/python")
PREPARED_DATA = {
    "KOWR_PARCEL_INDEX": "egib.sqlite3",
    "PARCELS_BDOT_INDEX": "bdot.sqlite3",
    "PARCELS_IMGW_PREPARED": "imgw",
    "PARCELS_SOILGRIDS_RETENTION": "soilgrids-retention.tif",
    "KOWR_SWI_CACHE": "swi.sqlite3",
    "KOWR_NMT_REGION": "nmt",
    "KOWR_NMT_COG_MANIFEST": "nmt-cog/index.json",
    "KOWR_NMT_COG_CATALOG": "nmt-cog/catalog.json",
    "PARCELS_ARCHIVE_CACHE": "live-archives",
}


def wait_for(url: str, process: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + 15
    while process.poll() is None and time.monotonic() < deadline:
        try:
            with urlopen(url, timeout=0.5) as response:
                if response.status == 200:
                    return
        except (URLError, TimeoutError):
            time.sleep(0.2)
    raise RuntimeError(f"Usługa nie uruchomiła się pod {url}. Sprawdź komunikaty powyżej.")


def prepared_env(data_root: Path | None) -> dict[str, str]:
    env = os.environ.copy()
    static_base = env.get("PARCELS_STATIC_DATA_URL")
    if static_base:
        origin = static_base.rstrip("/")
        env.setdefault("PARCELS_BDOT_PACKS", f"{origin}/bdot")
        env.setdefault("KOWR_NMT_COG_BASE_URL", f"{origin}/nmt")
        env.setdefault("PARCELS_EGIB_PACKS", f"{origin}/egib")
        env.setdefault("PARCELS_SWI_STATIC_URL", f"{origin}/swi")
        env.setdefault("PARCELS_IMGW_STATIC_URL", f"{origin}/imgw")
        env.setdefault("PARCELS_SOILGRIDS_STATIC_URL", f"{origin}/soilgrids/retention.tif")
    if data_root is not None:
        root = data_root.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Katalog przygotowanych danych musi być katalogiem.")
        for key, name in PREPARED_DATA.items():
            item = root / name
            if item.exists():
                env.setdefault(key, str(item))
    return env


def source_env(data_root: Path | None) -> dict[str, str]:
    env = prepared_env(data_root)
    imgw_url = env.get("PARCELS_IMGW_STATIC_URL")
    if imgw_url and not env.get("PARCELS_IMGW_PREPARED"):
        try:
            imgw = imgw_release.bootstrap(imgw_url, ROOT / "data" / "prepared-release" / "imgw")
            env["PARCELS_IMGW_PREPARED"] = str(imgw)
        except (OSError, ValueError, TypeError, KeyError, BadZipFile) as exc:
            print(f"Pakiet IMGW jest niedostępny. Aplikacja spróbuje użyć danych publicznych ({exc}).")
    return env


def start(api_port: int, web_port: int, data_root: Path | None = None) -> int:
    env = source_env(data_root)
    tools = {name: shutil.which(name) for name in ("uv", "node", "pnpm")}
    for name, path in tools.items():
        if path is None:
            raise RuntimeError(f"Brakuje polecenia {name}. Sprawdź wymagania w webapp/README.md.")
    node = str(tools["node"])
    major = subprocess.check_output(
        [node, "-p", "process.versions.node.split('.')[0]"],
        text=True,
    ).strip()
    if major != "24":
        raise RuntimeError(f"Aplikacja wymaga Node.js 24. Aktywna wersja główna to {major}.")

    uv = str(tools["uv"])
    sync_env = env.copy()
    sync_env.pop("VIRTUAL_ENV", None)
    for project in (ROOT, BACKEND):
        subprocess.run(
            [uv, "sync", "--locked", "--inexact"],
            cwd=project,
            check=True,
            env={**sync_env, "UV_PROJECT_ENVIRONMENT": str(project / ".venv")},
        )
    subprocess.run(
        [str(tools["pnpm"]), "install", "--frozen-lockfile"],
        cwd=FRONTEND,
        check=True,
    )

    env.setdefault("PARCELS_PYTHON", str(ROOT / ".venv" / PYTHON))
    print("Ładuję biblioteki analityczne przed uruchomieniem aplikacji.", flush=True)
    subprocess.run(
        [
            env["PARCELS_PYTHON"],
            "-c",
            "import parcel_report; import parcel_terrain; from scipy.sparse.csgraph import dijkstra",
        ],
        cwd=ROOT,
        env=env,
        check=True,
        timeout=120,
    )

    api_url = f"http://127.0.0.1:{api_port}"
    web_url = f"http://127.0.0.1:{web_port}"
    processes: list[subprocess.Popen[bytes]] = []
    try:
        api = subprocess.Popen(
            [
                str(BACKEND / ".venv" / PYTHON),
                "-m",
                "uvicorn",
                "kowr_api.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(api_port),
            ],
            cwd=BACKEND,
            env=env,
        )
        processes.append(api)
        wait_for(f"{api_url}/api/health", api)
        site = subprocess.Popen(
            [
                node,
                str(FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"),
                "--host",
                "127.0.0.1",
                "--port",
                str(web_port),
                "--strictPort",
            ],
            cwd=FRONTEND,
            env={**os.environ, "KOWR_API_URL": api_url},
        )
        processes.append(site)
        wait_for(f"{web_url}/api/health", site)
        print(f"Parcels działa pod {web_url}/. Zatrzymaj przez Ctrl+C.", flush=True)
        while all(process.poll() is None for process in processes):
            time.sleep(0.2)
        return next((process.returncode for process in processes if process.returncode), 1)
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-port", default=8000, type=int)
    parser.add_argument("--web-port", default=5173, type=int)
    parser.add_argument("--data-root", type=Path, help="Wspólny katalog przygotowanych danych")
    arguments = parser.parse_args()
    if arguments.api_port == arguments.web_port or not all(
        1024 <= port <= 65535 for port in (arguments.api_port, arguments.web_port)
    ):
        parser.error("Podaj różne porty z zakresu 1024–65535.")
    try:
        return start(arguments.api_port, arguments.web_port, arguments.data_root)
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
