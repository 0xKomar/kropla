import json
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from kowr_api import analysis_runner, funding_search, uldk
from kowr_api.funding_search import Area, SearchSpec
from kowr_api.main import app

TODAY = date(2026, 11, 22)
NOW = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)
ZNIN = Area("Żnin", "żniński", "kujawsko-pomorskie")
PARCEL_ID = "040710_4.0001.12/3"


GENITIVE = (
    "stycznia",
    "lutego",
    "marca",
    "kwietnia",
    "maja",
    "czerwca",
    "lipca",
    "sierpnia",
    "września",
    "października",
    "listopada",
    "grudnia",
)


def page_for(data: dict[str, Any]) -> str:
    """Synthetic page text that states the summary's dates and amounts in Polish forms."""
    lines = [str(data.get("program") or "Ogłoszenie")]
    start = funding_search.parse_date(data.get("open_from"))
    end = funding_search.parse_date(data.get("open_to"))
    if start:
        lines.append(f"Nabór rozpoczyna się {start.strftime('%d.%m.%Y')} r.")
    if end:
        lines.append(f"Wnioski można składać do {end.day} {GENITIVE[end.month - 1]} {end.year} r.")
    lines += [f"Dofinansowanie: {data.get('rate') or ''}, {data.get('cap') or ''}."]
    return " ".join(lines)


def result(
    url: str,
    published: str = "2026-03-25T00:00:00.000Z",
    *,
    text: str | None = None,
    **summary: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "is_call": True,
        "farmer_relevant": True,
        "program": "Dotacja do budowy studni wierconych 2026",
        "institution": "Urząd Miejski w Żninie",
        "area": "Gmina Żnin",
        "level": "gmina",
        "topic": "studnia",
        "open_from": "2026-04-01",
        "open_to": "2026-04-15",
        "rate": "50% kosztów",
        "cap": "do 7 000 zł",
        "eligible": "właściciele nieruchomości na terenie gminy",
    }
    data.update(summary)
    return {
        "url": url,
        "title": "Ogłoszenie",
        "publishedDate": published,
        "summary": json.dumps(data),
        "text": page_for(data) if text is None else text,
    }


WELL = result("https://bip.gminaznin.pl/artykul/dotacja-studnie-2026")


@pytest.fixture(autouse=True)
def isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(funding_search.CACHE_ENV, str(tmp_path / "cache"))
    for name in funding_search.KEY_ENVS:
        monkeypatch.delenv(name, raising=False)
    funding_search.clear_cache()


def call(r: dict[str, Any], area: Area = ZNIN) -> Any:
    return funding_search.to_call(r, area, TODAY)


# --------------------------------------------------------------------------- parsing


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-04-15", date(2026, 4, 15)),
        ("15.04.2026", date(2026, 4, 15)),
        ("od 1 do 15 kwietnia 2026", date(2026, 4, 15)),
        ("4 maj 2026", date(2026, 5, 4)),
        ("", None),
        ("kwiecień", None),
        ("2026-02-30", None),
        ("1999-01-01", None),
        (None, None),
    ],
)
def test_parse_date(text: object, expected: date | None) -> None:
    assert funding_search.parse_date(text) == expected


@pytest.mark.parametrize(
    ("open_from", "open_to", "status"),
    [
        (date(2026, 4, 1), date(2026, 4, 15), "closed"),
        (date(2027, 4, 1), date(2027, 4, 15), "upcoming"),
        (date(2026, 11, 1), date(2026, 12, 15), "open"),
        (None, date(2026, 11, 22), "open"),
        (date(2026, 11, 1), None, "unknown"),
        (None, None, "unknown"),
    ],
)
def test_status_is_computed_from_dates(
    open_from: date | None, open_to: date | None, status: str
) -> None:
    assert funding_search.call_status(open_from, open_to, TODAY) == status


def test_status_ignores_the_model() -> None:
    item = call(result("https://bip.gminaznin.pl/a", status="open"))
    assert item is not None and item.status == "closed"


def test_gmina_name_matches_polish_declension() -> None:
    assert funding_search.mentions("urzad miejski w zninie", "Żnin")
    assert funding_search.mentions("budowy studni w gminie zlocieniec", "Złocieniec")
    assert funding_search.mentions("na terenie gminy nowy zmigrod", "Nowy Żmigród")
    assert funding_search.mentions("burmistrz opoczna", "Opoczno")
    assert not funding_search.mentions("gmina zmigrod", "Nowy Żmigród")
    assert not funding_search.mentions("gmina bedzino", "Żnin")


def test_voivodeship_matches_name_or_seat() -> None:
    assert funding_search.mentions_voivodeship("wfosigw w toruniu", "kujawsko-pomorskie")
    assert funding_search.mentions_voivodeship("wojewodztwa lodzkiego", "łódzkie")
    assert not funding_search.mentions_voivodeship("zachodniopomorskie", "pomorskie")


# --------------------------------------------------------------------------- filtering


def test_known_well_call_is_kept_with_fields() -> None:
    item = call(WELL)
    assert item is not None
    assert (item.level, item.topic, item.status) == ("gmina", "studnia", "closed")
    assert (item.open_from, item.open_to) == (date(2026, 4, 1), date(2026, 4, 15))
    assert item.rate == "50% kosztów" and item.cap == "do 7 000 zł"
    assert item.source_domain == "bip.gminaznin.pl"
    assert item.published == date(2026, 3, 25)


@pytest.mark.parametrize(
    "bad",
    [
        result("https://bip.gminaznin.pl/a", is_call=False),
        result("https://bip.gminaznin.pl/a", farmer_relevant=False),
        result("https://bip.bedzino.pl/a", area="Gmina Będzino"),
        result("https://www.opoczno.pl/a", area="gmina Rokiciny"),
        result("javascript:alert(1)"),
        result("ftp://bip.gminaznin.pl/a"),
        result("https://bip.gminaznin.pl/a", topic="inne"),
        result("https://bip.gminaznin.pl/a", level="sołectwo"),
        result(
            "https://bip.gminaznin.pl/a", program="Dotacja do przydomowych oczyszczalni ścieków"
        ),
        result("https://bip.gminaznin.pl/a", open_from="2025-03-01", open_to="2025-03-15"),
        result("https://kujawsko-pomorskie.pl/en/news/retain-water", level="wojewodztwo"),
        result("https://znin.pl/wiadomosci/umowy-dotacyjne-dla-spolek-wodnych-podpisane"),
        result(
            "https://www.gov.pl/web/uw-x/spolki-wodne-otrzymaly-umowy-z-dotacjami", level="kraj"
        ),
        result("https://news.example.pl/a", open_from="", open_to=""),
    ],
)
def test_junk_is_dropped(bad: dict[str, Any]) -> None:
    assert call(bad) is None


def test_moja_woda_dropped_but_local_rainwater_kept() -> None:
    national = result(
        "https://www.gov.pl/web/nfosigw/mikroretencja-w-domach",
        program="Mikroretencja w domach i ogrodach",
        level="kraj",
        topic="retencja",
    )
    local = result(
        "https://bip.gminaznin.pl/deszczowka",
        program="Dotacja do zbierania deszczówki",
        topic="deszczowka",
    )
    assert call(national) is None
    assert call(local) is not None


def test_regional_call_needs_this_voivodeship() -> None:
    fund = {"level": "wojewodztwo", "topic": "retencja", "program": "Mała retencja"}
    here = result("https://wfosigw.torun.pl/a", area="", institution="WFOŚiGW w Toruniu", **fund)
    other = result("https://wfos.krakow.pl/a", area="województwo małopolskie", **fund)
    overview = result(
        "https://portal.example.pl/a",
        area="województwo małopolskie; województwo kujawsko-pomorskie",
        **fund,
    )
    assert call(here) is not None
    assert call(other) is None
    assert call(overview) is None


def test_national_calls_only_from_gov_pl() -> None:
    fields = {"level": "kraj", "topic": "zadrzewienia", "area": "cały kraj"}
    official = result("https://www.gov.pl/web/arimr/zadrzewienia", **fields)
    blog = result("https://blog.example.pl/zadrzewienia", **fields)
    assert call(official) is not None
    assert call(blog) is None


def test_voivode_page_on_gov_pl_is_regional() -> None:
    item = call(
        result(
            "https://www.gov.pl/web/uw-kujawsko-pomorski/nabor-spolki-wodne",
            level="kraj",
            topic="spolka_wodna",
            area="województwo kujawsko-pomorskie",
        )
    )
    assert item is not None and item.level == "wojewodztwo"


def test_rate_without_money_is_dropped() -> None:
    item = call(result("https://bip.gminaznin.pl/a", rate="do 40 ha", cap="nie podano"))
    assert item is not None and item.rate is None and item.cap is None


def test_dedupe_prefers_office_and_fills_missing_dates() -> None:
    fund = {"level": "wojewodztwo", "topic": "retencja", "area": "województwo kujawsko-pomorskie"}
    office = result(
        "https://funduszeue.kujawsko-pomorskie.pl/nabor",
        program="Środki na małą retencję",
        open_from="2026-10-16",
        open_to="",
        **fund,
    )
    news = result(
        "https://swiecieon.pl/60-mln-na-mala-retencje",
        program="Rozwój małej retencji",
        open_from="2026-10-16",
        open_to="2026-12-15",
        **fund,
    )
    calls = [c for r in (news, office, WELL, WELL) if (c := call(r)) is not None]
    selected = funding_search.select_calls(calls, TODAY)
    assert [c.source_domain for c in selected] == [
        "funduszeue.kujawsko-pomorskie.pl",
        "bip.gminaznin.pl",
    ]
    assert selected[0].status == "open" and selected[0].open_to == date(2026, 12, 15)


def test_sort_open_then_upcoming_then_closed_then_unknown() -> None:
    raws = [
        result("https://bip.gminaznin.pl/1", open_from="", open_to="", program="Studnie A"),
        result("https://bip.gminaznin.pl/2", program="Studnie B"),
        result(
            "https://bip.gminaznin.pl/3", open_from="2027-03-01", open_to="", program="Studnie C"
        ),
        result(
            "https://bip.gminaznin.pl/4", open_to="2026-12-01", open_from="", program="Studnie D"
        ),
    ]
    calls = [c for r in raws if (c := call(r)) is not None]
    selected = funding_search.select_calls(calls, TODAY)
    assert [c.status for c in selected] == ["open", "upcoming", "closed", "unknown"]


# --------------------------------------------------------------------------- service


def fake_searcher(results: dict[str, list[dict[str, Any]]]) -> Any:
    seen: list[str] = []

    def search(spec: SearchSpec) -> list[dict[str, Any]]:
        seen.append(spec.name)
        if spec.name not in results:
            raise funding_search.SearchError(f"{spec.name}: HTTP 500")
        return results[spec.name]

    search.seen = seen  # type: ignore[attr-defined]
    return search


ALL_OK: dict[str, list[dict[str, Any]]] = {
    name: [] for name in ("gmina_uchwala", "gmina_spolki", "wfosigw", "wojewoda", "arimr")
}


def test_query_plan_is_bounded_and_names_the_area() -> None:
    plan = funding_search.query_plan(ZNIN, TODAY)
    assert len(plan) <= funding_search.MAX_SEARCHES
    assert any("Gmina Żnin" in s.query for s in plan)
    assert any("kujawsko-pomorskie" in s.query for s in plan)
    assert any("kujawsko-pomorski " in s.query for s in plan)  # "Wojewoda kujawsko-pomorski"
    arimr = next(s for s in plan if s.name == "arimr")
    assert arimr.include_domains == ("gov.pl",) and arimr.start > date(2026, 5, 1)


def test_disabled_without_key_makes_no_http(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_http(*args: object, **kwargs: object) -> None:
        raise AssertionError("no HTTP without a key")

    monkeypatch.setattr(httpx.Client, "post", no_http)
    out = funding_search.local_funding(PARCEL_ID, ZNIN, now=NOW)
    assert out.status == "disabled" and out.items == [] and out.note


def test_search_area_keeps_items_and_says_they_were_found_automatically() -> None:
    search = fake_searcher({**ALL_OK, "gmina_woda": [WELL]})
    out = funding_search.search_area(ZNIN, now=NOW, searcher=search)
    assert out.status == "ok"
    assert [c.url for c in out.items] == [WELL["url"]]
    assert out.note is not None and "automatycznie" in out.note
    assert len(search.seen) == len(funding_search.query_plan(ZNIN, TODAY))


def test_all_searches_failing_is_an_error_not_an_exception() -> None:
    out = funding_search.search_area(ZNIN, now=NOW, searcher=fake_searcher({}))
    assert out.status == "error" and out.items == [] and out.note == funding_search.NOTE_ERROR


def later(monkeypatch: pytest.MonkeyPatch, delta: timedelta) -> None:
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + delta.total_seconds())


def test_partial_failure_is_kept_briefly_then_searched_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = fake_searcher({"gmina_woda": [WELL]})
    out = funding_search.local_funding(PARCEL_ID, ZNIN, now=NOW, searcher=first)
    assert out.status == "ok" and out.note is not None and "niepełna" in out.note
    second = fake_searcher({**ALL_OK, "gmina_woda": [WELL]})
    again = funding_search.local_funding(PARCEL_ID, ZNIN, now=NOW, searcher=second)
    assert second.seen == [] and again.note == out.note  # no new paid plan right away
    assert not list((funding_search.cache_dir()).glob("*.json"))  # never on disk
    later(monkeypatch, funding_search.RETRY_TTL + timedelta(minutes=1))
    funding_search.local_funding(PARCEL_ID, ZNIN, now=NOW, searcher=second)
    assert second.seen  # searched again


def test_error_is_not_retried_on_every_request() -> None:
    failing = fake_searcher({})
    assert funding_search.local_funding(PARCEL_ID, ZNIN, now=NOW, searcher=failing).status == (
        "error"
    )
    calls = len(failing.seen)
    out = funding_search.local_funding(PARCEL_ID, ZNIN, now=NOW, searcher=failing)
    assert out.status == "error" and len(failing.seen) == calls


def test_daily_plan_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(funding_search.DAILY_PLANS_ENV, "1")
    ok = fake_searcher({**ALL_OK, "gmina_woda": [WELL]})
    assert funding_search.local_funding(PARCEL_ID, ZNIN, now=NOW, searcher=ok).status == "ok"
    other = fake_searcher({**ALL_OK, "gmina_woda": [WELL]})
    out = funding_search.local_funding("040711_2.0001.1", ZNIN, now=NOW, searcher=other)
    assert out.status == "error" and out.note == funding_search.NOTE_BUSY and other.seen == []
    # The cached gmina is still served.
    cached = funding_search.local_funding(PARCEL_ID, ZNIN, now=NOW, searcher=other)
    assert cached.status == "ok" and other.seen == []


def test_success_is_cached_per_gmina_on_disk(tmp_path: Path) -> None:
    first = fake_searcher({**ALL_OK, "gmina_woda": [WELL]})
    funding_search.local_funding(PARCEL_ID, ZNIN, now=NOW, searcher=first)
    files = list((tmp_path / "cache").glob("*.json"))
    assert [f.name for f in files] == [f"v{funding_search.PLAN_VERSION}-040710_4.json"]

    funding_search.clear_cache()  # memory gone, disk stays
    second = fake_searcher({})
    other_parcel = "040710_4.0002.7"
    cached = funding_search.local_funding(other_parcel, ZNIN, now=NOW, searcher=second)
    assert second.seen == [] and cached.items[0].url == WELL["url"]

    later = datetime(2026, 12, 5, tzinfo=UTC)
    funding_search.clear_cache()
    third = fake_searcher({**ALL_OK})
    funding_search.local_funding(PARCEL_ID, ZNIN, now=later, searcher=third)
    assert third.seen  # older than 7 days


def test_cached_status_is_recomputed(tmp_path: Path) -> None:
    upcoming = result("https://bip.gminaznin.pl/s", open_from="2026-11-25", open_to="2026-12-10")
    search = fake_searcher({**ALL_OK, "gmina_woda": [upcoming]})
    out = funding_search.local_funding(PARCEL_ID, ZNIN, now=NOW, searcher=search)
    assert out.items[0].status == "upcoming"
    later = datetime(2026, 11, 28, tzinfo=UTC)  # within the cache TTL
    again = funding_search.local_funding(PARCEL_ID, ZNIN, now=later, searcher=fake_searcher({}))
    assert again.items[0].status == "open"


def test_exa_request_shape_and_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["key"] = request.headers["x-api-key"]
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"results": [WELL, "junk"]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    spec = funding_search.query_plan(ZNIN, TODAY)[-1]
    results = funding_search.exa_search(client, "test-key", spec)
    assert results == [WELL]
    body = captured["body"]
    assert captured["key"] == "test-key"
    assert body["includeDomains"] == ["gov.pl"] and body["type"] == "auto"
    assert body["contents"]["summary"]["schema"]["properties"]["open_to"]["type"] == "string"

    failing = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    with pytest.raises(funding_search.SearchError, match="HTTP 500"):
        funding_search.exa_search(failing, "test-key", spec)


def test_exa_rate_limit_is_retried_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(funding_search, "RATE_LIMIT_PAUSE_S", 0)
    answers = iter([httpx.Response(429), httpx.Response(200, json={"results": []})])
    client = httpx.Client(transport=httpx.MockTransport(lambda r: next(answers)))
    assert funding_search.exa_search(client, "k", funding_search.query_plan(ZNIN, TODAY)[0]) == []


def test_time_budget_returns_what_finished() -> None:
    import threading

    release = threading.Event()

    def search(spec: SearchSpec) -> list[dict[str, Any]]:
        if spec.name != "gmina_woda":
            release.wait(2)
        return [WELL]

    specs = funding_search.query_plan(ZNIN, TODAY)
    found, failed = funding_search.run_searches(specs, search, budget_s=0.3)
    release.set()
    assert list(found) == ["gmina_woda"]
    assert sorted(failed) == sorted(s.name for s in specs if s.name != "gmina_woda")


# --------------------------------------------------------------------------- HTTP route


def parcel() -> uldk.Parcel:
    ring = [(17.7, 52.8), (17.71, 52.8), (17.71, 52.81), (17.7, 52.8)]
    return uldk.Parcel(PARCEL_ID, "12/3", "Żnin", "Żnin", "żniński", "kujawsko-pomorskie", [[ring]])


def test_route_disabled_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_runner, "resolve_parcel", lambda pid: parcel())
    response = TestClient(app).get("/api/funding/local", params={"parcel_id": PARCEL_ID})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "disabled"
    assert (body["commune"], body["county"], body["voivodeship"]) == (
        "Żnin",
        "żniński",
        "kujawsko-pomorskie",
    )


def test_route_returns_items(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_runner, "resolve_parcel", lambda pid: parcel())
    monkeypatch.setenv("EXA_KEY", "test-key")
    monkeypatch.setattr(
        funding_search,
        "exa_search",
        lambda client, key, spec: [WELL] if spec.name == "gmina_woda" else [],
    )
    response = TestClient(app).get("/api/funding/local", params={"parcel_id": PARCEL_ID})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["items"][0]["status"] == funding_search.call_status(
        date(2026, 4, 1), date(2026, 4, 15), date.today()
    )


def test_route_survives_unexpected_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_runner, "resolve_parcel", lambda pid: parcel())

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(funding_search, "local_funding", boom)
    response = TestClient(app).get("/api/funding/local", params={"parcel_id": PARCEL_ID})
    assert response.status_code == 200 and response.json()["status"] == "error"


def test_route_unknown_parcel_is_404(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(pid: str) -> uldk.Parcel:
        raise analysis_runner.AnalysisError(404, "Nie znaleziono działki.")

    monkeypatch.setattr(analysis_runner, "resolve_parcel", missing)
    client = TestClient(app)
    assert client.get("/api/funding/local", params={"parcel_id": PARCEL_ID}).status_code == 404
    assert client.get("/api/funding/local", params={"parcel_id": "Zakrzów 1"}).status_code == 422


# --------------------------------------------------------------------------- review regressions


@pytest.mark.parametrize(
    ("text", "commune"),
    [
        ("gmina gniezno", "Gniew"),
        ("gmina bialobrzegi", "Biała"),
        ("urzad miasta kolobrzeg", "Koło"),
        ("gmina brzesko", "Brzeg"),
        ("starostwo klodzko", "Kłodawa"),
        ("gmina nowe warpno", "Nowe Miasto"),
        ("gmina stare babice", "Stare Miasto"),
    ],
)
def test_other_gminas_sharing_a_prefix_do_not_match(text: str, commune: str) -> None:
    assert not funding_search.mentions(text, commune)


@pytest.mark.parametrize(
    ("text", "commune"),
    [
        ("burmistrz gniewu", "Gniew"),
        ("w bialej", "Biała"),
        ("w brzegu", "Brzeg"),
        ("gmina klodawa", "Kłodawa"),
        ("w nowym miescie", "Nowe Miasto"),
        ("urzad gminy w wieliczce", "Wieliczka"),
        ("zlocienca", "Złocieniec"),
        ("gmina skalbmierz", "Gmina Skalbmierz"),
    ],
)
def test_declined_forms_still_match(text: str, commune: str) -> None:
    assert funding_search.mentions(text, commune)


LIPNO = Area("Lipno", "lipnowski", "kujawsko-pomorskie")


def test_homonymous_gmina_in_another_region_is_dropped() -> None:
    fields = {"program": "Dotacja do studni", "institution": "Urząd Gminy Lipno"}
    here = result("https://bip.lipno.pl/studnie", area="Gmina Lipno", **fields)
    other_powiat = result(
        "https://bip.gminalipno.pl/studnie", area="Gmina Lipno, powiat leszczyński", **fields
    )
    other_region = result(
        "https://lipno.example.pl/studnie", area="Gmina Lipno, województwo wielkopolskie", **fields
    )
    assert funding_search.to_call(here, LIPNO, TODAY) is not None
    assert funding_search.to_call(other_powiat, LIPNO, TODAY) is None
    assert funding_search.to_call(other_region, LIPNO, TODAY) is None


def test_gmina_query_names_powiat_and_voivodeship() -> None:
    plan = funding_search.query_plan(ZNIN, TODAY)
    for spec in plan:
        if spec.name.startswith("gmina_"):
            assert "powiat żniński" in spec.query and "kujawsko-pomorskie" in spec.query


def test_call_only_for_public_bodies_is_dropped() -> None:
    fekp = result(
        "https://funduszeue.kujawsko-pomorskie.pl/mala-retencja",
        level="wojewodztwo",
        topic="retencja",
        area="województwo kujawsko-pomorskie",
        program="Mała retencja (FEKP)",
        institution="Urząd Marszałkowski",
        open_from="2026-10-16",
        open_to="2026-12-15",
        rate="100%",
        cap="do 200 tys. euro",
        eligible="jednostki samorządu terytorialnego, PGW Wody Polskie, nadleśnictwa",
    )
    assert call(fekp) is None


def test_regional_call_without_applicant_shows_no_amount() -> None:
    renovation = result(
        "https://bip.lodzkie.pl/renowacja",
        level="wojewodztwo",
        topic="retencja",
        area="województwo łódzkie",
        program="Renowacja zbiorników wodnych 2026",
        open_from="2026-11-01",
        open_to="2026-12-20",
        rate="do 40%",
        cap="do 100 000 zł",
        eligible="",
    )
    item = call(renovation, Area("Opoczno", "opoczyński", "łódzkie"))
    assert item is not None and item.rate is None and item.cap is None


@pytest.mark.parametrize(
    ("eligible", "expected"),
    [
        ("osoby z terenu gminy", True),
        ("gminy i spółki wodne", True),
        ("rolnicy, gminy", True),
        ("Państwowe Gospodarstwo Wodne Wody Polskie", False),
        ("gminy, powiaty", False),
        (None, None),
        ("wnioskodawcy", None),
    ],
)
def test_farmer_can_apply(eligible: str | None, expected: bool | None) -> None:
    assert funding_search.farmer_can_apply(eligible) is expected


def test_status_uses_polish_calendar_day() -> None:
    # 23:30 UTC on 15 April is already 16 April in Poland: the 1-15 April call is closed.
    late = datetime(2026, 4, 15, 23, 30, tzinfo=UTC)
    out = funding_search.search_area(
        ZNIN, now=late, searcher=fake_searcher({**ALL_OK, "gmina_woda": [WELL]})
    )
    assert out.items[0].status == "closed"


def test_portal_and_bip_copies_are_merged() -> None:
    lodzkie = Area("Opoczno", "opoczyński", "łódzkie")
    fields = {
        "level": "wojewodztwo",
        "topic": "spolka_wodna",
        "area": "województwo łódzkie",
        "program": "Dotacje dla spółek wodnych",
        "eligible": "spółki wodne",
    }
    portal = result(
        "https://www.lodzkie.pl/spolki", institution="Marszałek", open_from="2026-03-01", **fields
    )
    bip = result(
        "https://bip.lodzkie.pl/spolki",
        institution="Urząd Marszałkowski Województwa Łódzkiego",
        open_from="2026-03-16",
        open_to="2026-03-31",
        **fields,
    )
    calls = [c for r in (portal, bip) if (c := funding_search.to_call(r, lodzkie, TODAY))]
    selected = funding_search.select_calls(calls, TODAY)
    assert [c.source_domain for c in selected] == ["bip.lodzkie.pl"]


def test_closed_national_calls_are_left_to_the_catalogue() -> None:
    fields = {"level": "kraj", "topic": "zadrzewienia", "area": "cały kraj", "eligible": "rolnicy"}
    closed = result("https://www.gov.pl/web/arimr/zadrzewienia", **fields)
    open_ = result(
        "https://www.gov.pl/web/arimr/nawadnianie",
        program="Nawadnianie w gospodarstwie",
        open_from="2026-11-01",
        open_to="2026-12-31",
        **{**fields, "topic": "nawadnianie"},
    )
    calls = [c for r in (closed, open_, WELL) if (c := call(r)) is not None]
    selected = funding_search.select_calls(calls, TODAY)
    assert [c.source_domain for c in selected] == ["gov.pl", "bip.gminaznin.pl"]
    assert selected[0].topic == "nawadnianie"


def test_call_must_be_about_water_whatever_the_topic() -> None:
    lgd = result(
        "https://bip.gminaznin.pl/lgd",
        program="Opracowanie koncepcji Smart Village 1.6",
        topic="nawadnianie",
    )
    assert call(lgd) is None


# --------------------------------------------------------------------------- analysis date


def test_past_analysis_date_limits_publication_date_and_status() -> None:
    plan = funding_search.query_plan(ZNIN, date(2026, 4, 10), historical=True)
    assert all(s.end == date(2026, 4, 10) for s in plan)
    assert all(s.end is None for s in funding_search.query_plan(ZNIN, TODAY))

    out = funding_search.search_area(
        ZNIN,
        today=date(2026, 4, 10),
        now=NOW,
        searcher=fake_searcher({**ALL_OK, "gmina_woda": [WELL]}),
    )
    [well] = out.items
    assert well.status == "open"  # open on the analysis day, closed today
    assert out.note is not None and "10.04.2026" in out.note

    before = funding_search.search_area(
        ZNIN,
        today=date(2026, 3, 1),
        now=NOW,
        searcher=fake_searcher({**ALL_OK, "gmina_woda": [WELL]}),
    )
    assert before.items == []  # published after the analysis date


def test_exa_request_carries_end_date_only_for_past_dates() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"results": []})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    spec = SearchSpec("gmina_woda", "q", date(2025, 1, 1))
    funding_search.exa_search(client, "k", spec)
    funding_search.exa_search(
        client, "k", SearchSpec("gmina_woda", "q", date(2025, 1, 1), end=date(2026, 4, 10))
    )
    assert "endPublishedDate" not in bodies[0]
    assert bodies[1]["endPublishedDate"].startswith("2026-04-10")


def test_past_analysis_date_has_its_own_cache_entry() -> None:
    search = fake_searcher({**ALL_OK, "gmina_woda": [WELL]})
    funding_search.local_funding(PARCEL_ID, ZNIN, now=NOW, searcher=search)
    runs = len(search.seen)
    funding_search.local_funding(
        PARCEL_ID, ZNIN, now=NOW, searcher=search, analysis_date=date(2026, 4, 10)
    )
    assert len(search.seen) == 2 * runs


def test_route_rejects_future_analysis_date(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_runner, "resolve_parcel", lambda pid: parcel())
    future = (datetime.now(UTC) + timedelta(days=3)).date().isoformat()
    response = TestClient(app).get(
        "/api/funding/local", params={"parcel_id": PARCEL_ID, "date": future}
    )
    assert response.status_code == 422


def test_rate_word_is_not_a_pond() -> None:
    assert not funding_search.water_related(
        funding_search.norm("Stawka dotacji dla przedsiębiorców")
    )
    assert funding_search.water_related(funding_search.norm("Budowa stawu małej retencji"))


def test_past_analysis_date_drops_undated_pages() -> None:
    undated = result("https://bip.gminaznin.pl/artykul/studnie-bez-daty", published="")
    out = funding_search.search_area(
        ZNIN,
        today=date(2026, 4, 10),
        now=NOW,
        searcher=fake_searcher({**ALL_OK, "gmina_woda": [undated]}),
    )
    assert out.items == []


# --------------------------------------------------------------------------- verification

ZNIN_PAGE = (
    "Burmistrz Żnina informuje. WNIOSKI MOŻNA SKŁADAĆ W TERMINIE OD 1 KWIETNIA DO 15 KWIETNIA "
    "2026 r. Dotacja wynosi 50% nakładów, nie więcej niż 7 000,00 zł. Data publikacji: 25.03.2026"
)


def test_dates_quote_and_amounts_found_in_page_are_verified() -> None:
    item = call(
        result(
            "https://bip.gminaznin.pl/a",
            text=ZNIN_PAGE,
            quote="wnioski można składać w terminie od 1 kwietnia do 15 kwietnia 2026 r.",
            cap="do 7 000,00 zł",
        )
    )
    assert item is not None and item.verified
    assert (item.open_from, item.open_to) == (date(2026, 4, 1), date(2026, 4, 15))
    assert item.rate == "50% kosztów" and item.cap == "do 7 000,00 zł"
    assert item.evidence == "wnioski można składać w terminie od 1 kwietnia do 15 kwietnia 2026 r."


def test_unverified_quote_falls_back_to_page_text_around_the_date() -> None:
    item = call(
        result(
            "https://bip.gminaznin.pl/a",
            text=ZNIN_PAGE,
            quote="Wnioski przyjmujemy do 30 kwietnia 2026 r.",  # not on the page
            cap="do 7 000,00 zł",
        )
    )
    assert item is not None and item.verified
    assert item.evidence is not None and "DO 15 KWIETNIA" in item.evidence
    assert "30 kwietnia" not in item.evidence


def test_date_missing_from_page_is_dropped_and_status_is_not_open() -> None:
    # The model reads "15 grudnia" but the page states no deadline: never a green 'open'.
    page = "Od 16 października 2026 rusza nabór wniosków na małą retencję. Gmina Żnin."
    item = call(
        result(
            "https://bip.gminaznin.pl/a",
            text=page,
            program="Mała retencja",
            topic="retencja",
            open_from="2026-10-16",
            open_to="2026-12-15",
            quote="Od 16 października 2026 rusza nabór",
        )
    )
    assert item is not None
    assert (item.open_from, item.open_to) == (date(2026, 10, 16), None)
    assert item.status == "unknown" and item.verified
    assert item.rate is None and item.cap is None  # "50%" and "7 000" are not on the page


def test_no_date_verifies_keeps_official_item_without_dates() -> None:
    page = "Nabór wniosków o dotację na studnie. Termin minie z końcem stycznia. Gmina Żnin."
    item = call(
        result(
            "https://bip.gminaznin.pl/a",
            text=page,
            open_from="2026-01-01",
            open_to="2026-01-31",
            quote="Termin minie z końcem stycznia.",
        )
    )
    assert item is not None and not item.verified
    assert (item.open_from, item.open_to, item.status) == (None, None, "unknown")
    assert item.evidence == "Termin minie z końcem stycznia."


def test_result_without_page_text_shows_no_dates_or_amounts() -> None:
    item = call(result("https://bip.gminaznin.pl/a", text=""))
    assert item is not None
    assert (item.open_from, item.open_to, item.rate, item.cap) == (None, None, None, None)
    assert item.evidence is None and not item.verified


@pytest.mark.parametrize(
    ("day", "text"),
    [
        (date(2026, 4, 15), "termin: 2026-04-15"),
        (date(2026, 4, 15), "do 15.04.2026 r."),
        (date(2026, 4, 5), "do 05/04/2026"),
        (date(2026, 4, 15), "do 15 kwietnia 2026 r."),
        (date(2026, 4, 15), "do 15 KWIETNIA 2026"),
        (date(2026, 4, 1), "od 1 do 15 kwietnia 2026"),
        (date(2026, 3, 1), "w dniach 1-31.03.2026"),
        (date(2026, 3, 1), "od 01.03 do 31.03.2026"),
        (date(2026, 9, 30), "Program na 2026 rok. Wniosek składa się do 30 września."),
        (date(2026, 10, 10), "Nabór w październiku 2026: do 10 października."),
        (date(2026, 12, 15), "do 15 XII 2026"),
        (date(2026, 5, 4), "od 4 maja 2026"),
        (date(2026, 9, 1), "od 1 września 2026"),
        (date(2026, 10, 1), "od 1 pazdziernika 2026"),
    ],
)
def test_find_date_accepts_polish_and_numeric_forms(day: date, text: str) -> None:
    assert funding_search.find_date(day, text) is not None


@pytest.mark.parametrize(
    ("day", "text"),
    [
        (date(2026, 4, 15), "do 15 kwietnia 2025 r."),  # another year
        (date(2026, 4, 15), "do 15.04.2025"),
        (date(2026, 4, 15), "do 25 kwietnia 2026"),
        (date(2026, 4, 5), "kwota 1 500 zł, 2026"),
        (date(2026, 9, 30), "Program na 2025 rok. Wniosek składa się do 30 września."),
        (date(2026, 12, 30), "Data ogłoszenia: 30.12.2026"),  # page metadata
        (date(2026, 2, 6), "piątek, 6 lutego 2026 Zarząd Województwa ogłasza nabór"),
        (date(2026, 12, 30), "Ostatnio zmieniany: 30.12.2026 - 13:53"),
        (date(2026, 4, 15), ""),
    ],
)
def test_find_date_rejects_other_dates(day: date, text: str) -> None:
    assert funding_search.find_date(day, text) is None


@pytest.mark.parametrize(
    ("quote", "expected"),
    [
        ("wnioski można składać w terminie od 1 kwietnia", True),
        ("Wnioski  można\nskładać – w terminie OD 1 KWIETNIA", True),  # whitespace, dash, case
        ("WNIOSKI MOŻNA SKŁADAĆ … nie więcej niż 7 000,00 zł", True),  # parts from two places
        ("Burmistrz Żnina informuje [...] Dotacja wynosi 50% nakładów", True),
        ("WNIOSKI MOŻNA SKŁADAĆ ... nie więcej niż 9 000,00 zł", False),  # one part invented
        ("od 1 do 30 kwietnia 2026", False),
        ("2026 r.", False),  # too short to prove anything
        ("", False),
        (None, False),
    ],
)
def test_quote_in(quote: str | None, expected: bool) -> None:
    assert funding_search.quote_in(quote, ZNIN_PAGE) is expected


@pytest.mark.parametrize(
    ("value", "text", "expected"),
    [
        ("do 7 000 zł", "nie więcej niż 7 000,00 zł", True),
        ("7000 zł", "do 7.000 zł", True),
        ("50% kosztów", "50 % kosztów kwalifikowanych", True),
        ("do 200 tys. euro", "maksymalnie 200 000 euro", True),
        ("200 000 euro", "do 200 tys. euro", True),
        ("do 8 000 zł", "nie więcej niż 7 000 zł", False),
        ("50%, max 5 000 zł", "50% kosztów", False),
        ("do 1,5 mln zł", "do 1,5 mln zł", True),
    ],
)
def test_amount_in(value: str, text: str, expected: bool) -> None:
    assert funding_search.amount_in(value, text) is expected


def test_snippet_is_verbatim_and_clipped() -> None:
    text = "x " * 300 + "Wnioski do 15.04.2026 r. " + "y " * 300
    start = text.index("15.04")
    piece = funding_search.snippet(text, (start, start + 10))
    assert len(piece) <= funding_search.EVIDENCE_LIMIT + 2
    assert piece.startswith("…") and piece.endswith("…") and "Wnioski do 15.04.2026 r." in piece
    assert funding_search.quote_in(piece.strip("…"), text)


def test_merged_dates_from_a_duplicate_are_marked_verified() -> None:
    bip = result(
        "https://bip.gminaznin.pl/studnie",
        text="Dotacja do budowy studni wierconych 2026. Gmina Żnin.",
        open_from="",
        open_to="",
    )
    news = result("https://news.example.pl/studnie-znin")
    calls = [c for r in (bip, news) if (c := call(r)) is not None]
    selected = funding_search.select_calls(calls, TODAY)
    assert [c.source_domain for c in selected] == ["bip.gminaznin.pl"]
    assert selected[0].open_to == date(2026, 4, 15) and selected[0].verified


def test_exa_request_asks_for_page_text_and_quote() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"results": []})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    funding_search.exa_search(client, "k", funding_search.query_plan(ZNIN, TODAY)[0])
    contents = captured["body"]["contents"]
    assert contents["text"] == {"maxCharacters": funding_search.PAGE_TEXT_CHARS}
    assert "quote" in contents["summary"]["schema"]["properties"]


# --------------------------------------------------------------------------- review fixes


def test_range_start_does_not_verify_an_end_date() -> None:
    text = "Wnioski od 1 do 15 kwietnia 2026 r."
    assert funding_search.find_date(date(2026, 4, 1), text) is not None
    assert funding_search.find_date(date(2026, 4, 1), text, end=True) is None
    assert funding_search.find_date(date(2026, 4, 15), text, end=True) is not None


@pytest.mark.parametrize(
    "text",
    ["Zgodnie z § 1.3 regulaminu z 2026 r.", "pkt 3.4 uchwały nr XII/2026", "ust. 1.3 w 2026"],
)
def test_section_numbers_are_not_dates(text: str) -> None:
    assert funding_search.find_date(date(2026, 3, 1), text) is None
    assert funding_search.find_date(date(2026, 4, 3), text) is None


def test_amounts_need_the_same_unit() -> None:
    page = "ul. Polna 50, dotacja do 7 000 zł"
    assert not funding_search.amount_in("50% kosztów", page)
    assert funding_search.amount_in("do 7 000 zł", page)
    assert funding_search.amount_in("50%", "dotacja w wysokości 50 procent kosztów")
    assert funding_search.amount_in("200 000 euro", "do 200 tys. euro na grantobiorcę")
    assert not funding_search.amount_in("do 50 zł", "50% kosztów")
