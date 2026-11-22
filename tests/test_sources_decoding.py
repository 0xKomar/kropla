from types import SimpleNamespace

from dzialki import sources


def _resp(body: bytes, ctype: str, encoding):
    return SimpleNamespace(status_code=200, content=body, headers={"Content-Type": ctype}, encoding=encoding,
                           text=body.decode(encoding or "iso-8859-1"))


def test_fresh_and_cached_answers_decode_the_same(tmp_path, monkeypatch):
    body = '<?xml version="1.0" encoding="UTF-8"?><FIELDS PODLOZE1="płi"/>'.encode()
    monkeypatch.setattr(sources, "CACHE", tmp_path)
    fresh = sources.cached_get("https://example.invalid/wms", {"a": 1}, min_interval=0,
                               transport=lambda *a, **k: _resp(body, "text/xml", "ISO-8859-1"))
    cached = sources.cached_get("https://example.invalid/wms", {"a": 1}, min_interval=0)
    assert fresh == cached and 'PODLOZE1="płi"' in fresh


def test_declared_charset_is_respected():
    body = "zażółć".encode("cp1250")
    assert sources._decode(_resp(body, "text/plain; charset=windows-1250", "windows-1250")) == "zażółć"
