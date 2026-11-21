import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from dzialki import archive_cache, terrain


class ArchiveCacheTests(unittest.TestCase):
    def test_waiting_writer_reuses_completed_file(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            "os.environ", {archive_cache.ENV: tmp}
        ):
            path = archive_cache.directory("nmt", Path("unused")) / "sheet.asc"
            path.parent.mkdir()
            attempting = threading.Event()
            values = []

            def read_after_writer():
                attempting.set()
                with archive_cache.writer_lock(path):
                    values.append(path.read_text())

            with archive_cache.writer_lock(path):
                worker = threading.Thread(target=read_after_writer, daemon=True)
                worker.start()
                self.assertTrue(attempting.wait(2))
                lock_path = path.with_name(".sheet.asc.lock")
                with closing(sqlite3.connect(lock_path, timeout=0)) as contender:
                    with self.assertRaises(sqlite3.OperationalError):
                        contender.execute("BEGIN EXCLUSIVE")
                path.write_text("finished")
            worker.join(2)
            self.assertEqual(values, ["finished"])

    def test_same_sheet_label_preserves_distinct_provider_urls(self):
        head = b"ncols 1\nnrows 1\nxllcorner 0\nyllcorner 0\ncellsize 1\nNODATA_value -9999\n"
        first = {"godlo": "sheet", "year": 2026, "url_do_pobrania": "https://example.com/a.asc"}
        second = {**first, "url_do_pobrania": "https://example.com/b.asc"}
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict("os.environ", {archive_cache.ENV: tmp}),
            patch.object(terrain, "RAW", Path(tmp)),
            patch.object(terrain.sources, "cached_get", side_effect=[head + b"2\n", head + b"3\n"]) as get,
        ):
            for sheet, elevation in ((first, 2), (second, 3), (first, 2)):
                header, grid = terrain._read_sheet(sheet)
                self.assertEqual(header["source_url"], sheet["url_do_pobrania"])
                self.assertEqual(grid[0, 0], elevation)
            self.assertEqual(get.call_count, 2)
