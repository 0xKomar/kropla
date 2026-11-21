"""Optional shared source archives for independent model worker processes."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

ENV = "PARCELS_ARCHIVE_CACHE"
REPORT_TIMEOUT_S = 900


def directory(product: str, fallback: Path) -> Path:
    configured = os.environ.get(ENV)
    return Path(configured).expanduser().resolve() / product if configured else fallback


@contextmanager
def writer_lock(path: Path) -> Iterator[None]:
    """Let concurrent workers acquire a source artifact once on a shared volume."""
    if not os.environ.get(ENV):
        yield
        return
    # SQLite supplies a portable advisory file lock, including process-exit cleanup.
    lock = path.with_name(f".{path.name}.lock")
    with closing(sqlite3.connect(lock, timeout=REPORT_TIMEOUT_S)) as db:
        db.execute("BEGIN EXCLUSIVE")
        try:
            yield
        finally:
            db.rollback()
