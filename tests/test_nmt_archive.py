import json
import re
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from dzialki import nmt_archive, terrain

DATA = bytes(range(251)) * 1300
TAG = '"v1"'


@contextmanager
def origin(fault):
    class Files(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.send_response(200)
            self.send_header("ETag", 'W/"weak"' if fault == "weak" else TAG)
            self.send_header("Content-Length", str(len(DATA)))
            self.end_headers()

        def do_GET(self):
            span = self.headers.get("Range")
            start, end = 0, len(DATA) - 1
            if span:
                assert self.headers["If-Match"] == TAG
                start, end = map(int, re.fullmatch(r"bytes=(\d+)-(\d+)", span).groups())
            self.send_response(206 if span and fault != "ignored" else 200)
            self.send_header("ETag", '"v2"' if span and fault == "changed" else TAG)
            self.send_header("Content-Length", str(end - start + 1))
            if span:
                self.send_header(
                    "Content-Range",
                    f"bytes {start}-{end}/{len(DATA) + (fault == 'size')}",
                )
            self.end_headers()
            body = DATA[start : end + 1]
            try:
                self.wfile.write(body[:1234] if fault == "truncated" and span else body)
            except (ConnectionResetError, BrokenPipeError):
                pass

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Files) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/a.asc"
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize(
    "fault", [None, "weak", "ignored", "changed", "size", "truncated", "serial"]
)
def test_parallel_source_and_full_fallback(tmp_path, monkeypatch, fault):
    monkeypatch.setattr(nmt_archive, "official", lambda url: True)
    monkeypatch.setattr(nmt_archive, "MIN_SIZE", 1)
    monkeypatch.setattr(nmt_archive.sources, "CACHE", tmp_path)
    monkeypatch.setenv(
        "KOWR_NMT_ARCHIVE_TRANSFER", "serial" if fault == "serial" else "parallel"
    )
    ledger = tmp_path / "ledger"
    monkeypatch.setenv("KOWR_NMT_TRANSFER_LEDGER", str(ledger))
    out = tmp_path / "native.asc"
    with origin(fault) as url:
        nmt_archive.fetch_archive(url, out, terrain._replace_file)
    before = ledger.read_bytes()
    rows = list(map(json.loads, before.splitlines()))
    assert out.read_bytes() == nmt_archive.sources.cache_path(url).read_bytes() == DATA
    out.unlink()
    nmt_archive.fetch_archive(url, out, terrain._replace_file)
    assert ledger.read_bytes() == before and out.read_bytes() == DATA
    if fault is None:
        assert [r["status"] for r in rows] == [200, 206, 206, 206, 206]
        assert sum(r["bytes"] for r in rows) == len(DATA)
        assert all(r["ok"] and r["mode"] == "range" for r in rows)
    else:
        assert rows[-1]["mode"] == ("full" if fault == "serial" else "fallback")
        assert rows[-1]["status"] == 200 and rows[-1]["bytes"] == len(DATA)
        if fault == "truncated":
            assert any(not r["ok"] and r["bytes"] == 1234 for r in rows[:-1])
