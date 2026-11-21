"""Build and retrieve a small, versioned archive of prepared IMGW partitions."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import shutil
import stat
import time
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

MAX_ARCHIVE = 24 * 1024**2
MAX_DECOMPRESSED = 64 * 1024**2
MAX_FILES = 4000
PARTITION = re.compile(r"v1/(daily|hourly)/[0-9]{4}/[0-9]+\.(npz|absent)")
RECEIPT = re.compile(r"manifest-[0-9]+\.json")


def _eligible(name: str) -> bool:
    return bool(PARTITION.fullmatch(name) or RECEIPT.fullmatch(name))


def _fetch(url: str, limit: int) -> bytes:
    origin = urlsplit(url)
    if (
        (
            origin.scheme != "https"
            and not (
                origin.scheme == "http"
                and origin.hostname in {"127.0.0.1", "localhost", "::1"}
            )
        )
        or not origin.hostname
        or origin.username
        or origin.password
        or origin.query
        or origin.fragment
    ):
        raise ValueError("IMGW release requires a versioned and trusted data URL")
    started = time.monotonic()
    contents = bytearray()
    with urlopen(
        Request(url, headers={"Accept-Encoding": "identity"}), timeout=4
    ) as response:
        if response.status != 200 or response.geturl() != url:
            raise ValueError("Unexpected IMGW release response")
        while chunk := response.read1(65536):
            contents.extend(chunk)
            if len(contents) > limit or time.monotonic() - started > 20:
                raise ValueError("IMGW release exceeded its transfer budget")
    return bytes(contents)


def build(prepared: Path, output: Path) -> Path:
    """Publish the manifest last so clients only see complete releases."""
    items = [
        (p.relative_to(prepared).as_posix(), p)
        for p in sorted(prepared.rglob("*"))
        if p.is_file()
    ]
    entries = [(name, path) for name, path in items if _eligible(name)]
    if not entries or not any(PARTITION.fullmatch(name) for name, _ in entries):
        raise ValueError("Expected prepared IMGW partitions")
    if (
        len(entries) > MAX_FILES
        or sum(path.stat().st_size for _, path in entries) > MAX_DECOMPRESSED
    ):
        raise ValueError("Prepared IMGW inputs exceed the release budget")
    output.mkdir(parents=True, exist_ok=True)
    index = output / "package.json"
    if index.exists():
        raise ValueError("Publish to a new versioned IMGW release directory")
    with TemporaryDirectory(dir=output) as workspace:
        stage = Path(workspace)
        archive = stage / "partitions.zip"
        with zipfile.ZipFile(
            archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as out:
            for name, path in entries:
                out.write(path, name)
        length = archive.stat().st_size
        if length > MAX_ARCHIVE:
            raise ValueError("Prepared IMGW archive exceeds the transfer budget")
        with archive.open("rb") as data:
            digest = hashlib.file_digest(data, "sha256").hexdigest()
        metadata = {
            "schema": 1,
            "size": length,
            "sha256": digest,
            "files": len(entries),
        }
        (stage / "package.json").write_text(json.dumps(metadata, separators=(",", ":")))
        archive.replace(output / archive.name)
        (stage / "package.json").replace(index)
    return index


def bootstrap(base: str, cache: Path) -> Path:
    """Install the content-identified input archive once, preserving explicit local inputs."""
    origin = base.rstrip("/")
    manifest = json.loads(_fetch(f"{origin}/package.json", 8192))
    digest, length, files = manifest["sha256"], manifest["size"], manifest["files"]
    if (
        manifest["schema"] != 1
        or not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
        or type(length) is not int
        or not 0 < length <= MAX_ARCHIVE
        or type(files) is not int
        or not 0 < files <= MAX_FILES
    ):
        raise ValueError("Invalid IMGW release manifest")
    installed = cache / digest
    if (installed / ".prepared").is_file():
        return installed
    payload = _fetch(f"{origin}/partitions.zip", length)
    if len(payload) != length or hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError("IMGW release archive checksum mismatch")
    cache.mkdir(parents=True, exist_ok=True)
    with (
        TemporaryDirectory(dir=cache) as workspace,
        zipfile.ZipFile(io.BytesIO(payload)) as zipped,
    ):
        staged = Path(workspace) / "prepared"
        staged.mkdir()
        members = zipped.infolist()
        if (
            len(members) != files
            or len({m.filename for m in members}) != files
            or sum(m.file_size for m in members) > MAX_DECOMPRESSED
            or any(
                not _eligible(m.filename) or stat.S_ISLNK(m.external_attr >> 16)
                for m in members
            )
            or not any(PARTITION.fullmatch(m.filename) for m in members)
        ):
            raise ValueError("Invalid files in the prepared IMGW archive")
        for member in members:
            destination = staged / member.filename
            destination.parent.mkdir(parents=True, exist_ok=True)
            with zipped.open(member) as source, destination.open("wb") as target:
                shutil.copyfileobj(source, target)
        (staged / ".prepared").touch()
        try:
            staged.rename(installed)
        except OSError:
            if not (installed / ".prepared").is_file():
                raise
    return installed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(build(args.prepared, args.output))


if __name__ == "__main__":
    main()
