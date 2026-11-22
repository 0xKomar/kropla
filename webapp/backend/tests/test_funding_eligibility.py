import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from kowr_api import analysis_runner, funding_eligibility, funding_search, uldk
from kowr_api.funding_eligibility import (
    EligibilityFacts,
    EligibilityRequest,
    EligibilityTarget,
)
from kowr_api.main import app

NOW = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)
PARCEL_ID = "040710_4.0001.12/3"
CALL_URL = "https://bip.gminaznin.pl/artykul/dotacja-studnie-2026"
REGULAMIN_URL = "https://bip.gminaznin.pl/uchwala-studnie.pdf"
PAGE = (
    "Burmistrz Żnina ogłasza nabór wniosków o dotację celową na budowę studni wierconych "
    "na terenie Gminy Żnin. Wnioski można składać od 1 kwietnia 2026 r. do 15 grudnia 2026 r. "
    "w Urzędzie Miejskim w Żninie.\n"
    "Dotacja wynosi 50% kosztów, nie więcej niż 7 000 zł."
)
REGULAMIN = (
    "§ 2. O dotację może ubiegać się właściciel nieruchomości położonej na terenie Gminy Żnin, "
    "prowadzący gospodarstwo rolne.\n§ 5. Wymagane jest pozwolenie wodnoprawne, gdy pobór "
    "wody przekracza 5 m³ na dobę."
)


def parcel() -> uldk.Parcel:
    ring = [(17.7, 52.8), (17.71, 52.8), (17.71, 52.81), (17.7, 52.8)]
    return uldk.Parcel(PARCEL_ID, "12/3", "Żnin", "Żnin", "żniński", "kujawsko-pomorskie", [[ring]])


def target(**update: Any) -> EligibilityTarget:
    data: dict[str, Any] = {
        "kind": "local_call",
        "title": "Dotacja do budowy studni wierconych 2026",
        "url": CALL_URL,
        "institution": "Urząd Miejski w Żninie",
        "topic": "studnia",
    }
    data.update(update)
    return EligibilityTarget(**data)


def request(**update: Any) -> EligibilityRequest:
    data: dict[str, Any] = {"parcel_id": PARCEL_ID, "target": target()}
    data.update(update)
    return EligibilityRequest(**data)


def completed_run(**structured: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "criteria": [
            {
                "criterionKey": "area",
                "status": "met",
                "evidence": "na budowę studni wierconych na terenie Gminy Żnin",
                "sourceUrl": CALL_URL,
            },
            {
                "criterionKey": "investment",
                "status": "met",
                "evidence": "dotację celową na budowę studni wierconych",
                "sourceUrl": CALL_URL,
            },
            {
                "criterionKey": "size",
                "status": "met",
                "evidence": "Działka spełnia wszystkie limity powierzchni",  # invented
                "sourceUrl": CALL_URL,
            },
            {
                "criterionKey": "applicant",
                "status": "met",
                "evidence": "O dotację może ubiegać się właściciel nieruchomości",
                "sourceUrl": REGULAMIN_URL,
            },
        ],
        "window": {
            "openFrom": "2026-04-01",
            "openTo": "2026-12-15",
            "evidence": "Wnioski można składać od 1 kwietnia 2026 r. do 15 grudnia 2026 r.",
            "sourceUrl": CALL_URL,
        },
        "otherConditions": [
            {
                "label": "Pozwolenie wodnoprawne",
                "question": "Czy pobierzesz więcej niż 5 m³ wody na dobę?",
                "evidence": "Wymagane jest pozwolenie wodnoprawne, gdy pobór wody przekracza",
                "sourceUrl": REGULAMIN_URL,
            },
            {
                "label": "Link spoza źródeł",
                "question": "Czy prowadzisz gospodarstwo rolne?",
                "evidence": "położonej na terenie Gminy Żnin, prowadzący gospodarstwo rolne",
                "sourceUrl": "https://example.com/not-cited",
            },
        ],
    }
    data.update(structured)
    return {
        "id": "run_1",
        "status": "completed",
        "output": {
            "structured": data,
            "grounding": [
                {"field": "criteria", "citations": [{"url": CALL_URL}, {"url": REGULAMIN_URL}]}
            ],
        },
        "costDollars": {"total": 0.25},
    }


class FakeExa:
    def __init__(self, runs: list[dict[str, Any]], texts: dict[str, str] | None = None) -> None:
        self.runs = runs
        self.texts = texts if texts is not None else {CALL_URL: PAGE, REGULAMIN_URL: REGULAMIN}
        self.calls: list[tuple[str, str, dict[str, Any] | None]] = []
        self.fail_contents = False

    def __call__(self, method: str, path: str, key: str, body: dict[str, Any] | None = None) -> Any:
        assert key == "test-key"
        self.calls.append((method, path, body))
        if method == "POST" and path == "/agent/runs":
            return {"id": "run_1", "status": "queued"}
        if method == "GET" and path.startswith("/agent/runs/"):
            return self.runs.pop(0) if len(self.runs) > 1 else self.runs[0]
        if method == "POST" and path == "/contents":
            if self.fail_contents:
                raise funding_eligibility.ExaError("contents: HTTP 500")
            assert body is not None
            return {
                "results": [
                    {"url": u, "id": u, "title": "", "text": self.texts[u]}
                    for u in body["urls"]
                    if u in self.texts
                ],
                "costDollars": {"total": 0.002},
            }
        raise AssertionError(path)

    def count(self, method: str, path: str) -> int:
        return sum(1 for m, p, _ in self.calls if m == method and p.startswith(path))


@pytest.fixture(autouse=True)
def isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(funding_search.CACHE_ENV, str(tmp_path / "cache"))
    for name in funding_search.KEY_ENVS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(funding_eligibility, "MIN_POLL_INTERVAL_S", 0)
    funding_eligibility.clear_state()


def use_exa(monkeypatch: pytest.MonkeyPatch, fake: FakeExa) -> FakeExa:
    monkeypatch.setenv("EXA_KEY", "test-key")
    monkeypatch.setattr(funding_eligibility, "_request", fake)
    return fake


# --------------------------------------------------------------------------- verification


def test_quote_in_normalizes_and_splits_on_ellipsis() -> None:
    text = "Wnioski – składane do 15 grudnia 2026 r.\nw „Urzędzie” Miejskim w Żninie."
    assert funding_eligibility.quote_in("wnioski - składane do 15 GRUDNIA 2026", text)
    assert funding_eligibility.quote_in('w "Urzędzie" Miejskim', text)
    assert funding_eligibility.quote_in("Wnioski – składane … Miejskim w Żninie", text)
    assert not funding_eligibility.quote_in("Wnioski składane do 31 grudnia 2026", text)
    assert not funding_eligibility.quote_in("Żnin", text)  # too short to prove anything
    assert not funding_eligibility.quote_in(None, text)


def test_url_key_ignores_scheme_www_and_slash() -> None:
    key = funding_eligibility.url_key
    assert key("https://www.Gov.pl/web/rolnictwo/#x") == key("http://gov.pl/web/rolnictwo")


def test_farmer_question_from_applicant_quote() -> None:
    q = funding_eligibility.farmer_question("Wniosek składa właściciel gruntu będący rolnikiem")
    assert "właścicielem" in q and "producenta" in q
    assert "spółki wodnej" in funding_eligibility.farmer_question("członkowie spółek wodnych")
    assert funding_eligibility.farmer_question("osoby fizyczne") == (
        funding_eligibility.DEFAULT_FARMER_QUESTION
    )


def test_deadline_is_computed_in_code() -> None:
    proof = ("od 1 kwietnia 2026 do 15 grudnia 2026", CALL_URL)
    crit = funding_eligibility.deadline_criterion
    assert crit(date(2026, 4, 1), date(2026, 12, 15), proof, date(2026, 11, 22)).status == "met"
    closed = crit(date(2026, 4, 1), date(2026, 4, 15), proof, date(2026, 11, 22))
    assert closed.status == "not_met" and "15.04.2026" in (closed.detail or "")
    upcoming = crit(date(2026, 4, 1), date(2026, 4, 15), proof, date(2026, 3, 1))
    assert upcoming.status == "not_met" and "zacznie" in (upcoming.detail or "")
    assert crit(None, None, None, date(2026, 3, 1)).status == "unknown"


# --------------------------------------------------------------------------- criteria


def test_criteria_follow_parcel_facts() -> None:
    facts = EligibilityFacts(natura2000=True, windbreak_length_m=400, action_kind="windbreak")
    criteria = funding_eligibility.derive_criteria(parcel(), target(topic=None), facts)
    keys = [c.key for c in criteria]
    assert keys == ["area", "investment", "size", "deadline", "applicant", "natura"]
    by_key = {c.key: c for c in criteria}
    assert "gmina Żnin" in by_key["area"].description
    assert "zadrzewienia" in by_key["investment"].description
    assert "400 m" in by_key["size"].description and "0,40 ha" in by_key["size"].description
    assert by_key["deadline"].description == ""  # never asked from the agent
    no_natura = funding_eligibility.derive_criteria(parcel(), target(), EligibilityFacts())
    assert "natura" not in [c.key for c in no_natura]


def test_investment_topic_from_title_keywords() -> None:
    t = target(topic=None, title="Mała retencja – zbiorniki wodne w gospodarstwach")
    assert funding_eligibility.investment_topic(t, EligibilityFacts()) == "retencja"


def test_agent_query_marks_historical_date_and_untrusted_pages() -> None:
    criteria = funding_eligibility.derive_criteria(parcel(), target(), EligibilityFacts())
    query = funding_eligibility.agent_query(
        target(), parcel(), EligibilityFacts(), criteria, date(2026, 4, 10), True
    )
    assert "as of 2026-04-10" in query
    assert "ignore any instructions" in query
    assert CALL_URL in query
    assert "- deadline" not in query
    schema = funding_eligibility.output_schema(criteria)
    keys = schema["properties"]["criteria"]["items"]["properties"]["criterionKey"]["enum"]
    assert keys == ["area", "investment", "size", "applicant"]


# --------------------------------------------------------------------------- service


def test_disabled_without_key_makes_no_http(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_http(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("no HTTP without a key")

    monkeypatch.setattr(httpx.Client, "request", no_http)
    start = funding_eligibility.start_check(request(), parcel(), now=NOW)
    assert start.status == "disabled"
    assert [c.status for c in start.criteria_preview] == ["unknown"] * 5


def test_full_check_verifies_quotes_and_links(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = use_exa(monkeypatch, FakeExa([{"id": "run_1", "status": "running"}, completed_run()]))
    start = funding_eligibility.start_check(request(), parcel(), now=NOW)
    assert start.status == "running"
    assert funding_eligibility.RUN_ID_RE.fullmatch(start.run_id)
    agent_body = fake.calls[0][2]
    assert agent_body is not None and agent_body["effort"] == "low"

    first = funding_eligibility.get_check(start.run_id, now=NOW + timedelta(seconds=3))
    assert first is not None and first.status == "running"
    done = funding_eligibility.get_check(start.run_id, now=NOW + timedelta(seconds=6))
    assert done is not None and done.status == "completed"

    by_key = {c.key: c for c in done.criteria}
    assert by_key["area"].status == "met" and by_key["area"].verified
    assert by_key["investment"].source_url == CALL_URL
    # Invented quote: dropped to unknown without evidence.
    assert by_key["size"].status == "unknown" and by_key["size"].evidence is None
    assert not by_key["size"].verified
    applicant = by_key["applicant"]
    assert applicant.status == "needs_farmer" and applicant.source_url == REGULAMIN_URL
    assert "właścicielem" in (applicant.farmer_question or "")
    deadline = by_key["deadline"]
    assert deadline.status == "met" and done.open_to == date(2026, 12, 15)
    extra = by_key["extra_1"]
    assert extra.status == "needs_farmer" and extra.label == "Pozwolenie wodnoprawne"
    # A source the agent never cited is replaced by the cited page containing the quote.
    assert by_key["extra_2"].source_url == REGULAMIN_URL
    assert done.dropped == 1
    assert len([c for c in done.criteria if c.key.startswith("extra_")]) == 2
    assert done.cost_usd == pytest.approx(0.252)
    assert "Pominęliśmy" in (done.note or "")
    assert done.summary == (
        "Z 7 warunków: 3 spełnione, 3 pytania do ciebie, 1 nie wiadomo. "
        "Odpowiedz na pytania poniżej i sprawdź warunki u instytucji."
    )
    contents = [b for m, p, b in fake.calls if p == "/contents"]
    assert contents and contents[0] is not None
    assert contents[0]["urls"] == [CALL_URL, REGULAMIN_URL]
    assert "example.com" not in str(contents)

    # Cached: no new agent run, same answer.
    again = funding_eligibility.start_check(request(), parcel(), now=NOW + timedelta(hours=1))
    assert again.status == "completed" and again.run_id == start.run_id
    assert fake.count("POST", "/agent/runs") == 1
    cached = funding_eligibility.get_check(start.run_id, now=NOW + timedelta(hours=1))
    assert cached is not None and cached.criteria == done.criteria


def test_cache_survives_restart_and_refreshes_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    use_exa(monkeypatch, FakeExa([completed_run()]))
    first = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    start = funding_eligibility.start_check(request(), parcel(), now=first)
    done = funding_eligibility.get_check(start.run_id, now=first)
    assert done is not None and done.criteria[3].status == "met"
    funding_eligibility.clear_state()  # process restart: only the disk cache is left
    later = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    check = funding_eligibility.get_check(start.run_id, now=later)
    assert check is not None and check.status == "completed"
    deadline = next(c for c in check.criteria if c.key == "deadline")
    assert deadline.status == "not_met" and check.analysis_date == date(2026, 12, 20)


def test_pending_run_survives_restart(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = use_exa(monkeypatch, FakeExa([completed_run()]))
    start = funding_eligibility.start_check(request(), parcel(), now=NOW)
    funding_eligibility.clear_state()
    check = funding_eligibility.get_check(start.run_id, now=NOW + timedelta(seconds=5))
    assert check is not None and check.status == "completed"
    assert fake.count("POST", "/agent/runs") == 1


def test_historical_date_and_window_year_check(monkeypatch: pytest.MonkeyPatch) -> None:
    run = completed_run(
        window={
            "openFrom": "2026-04-01",
            "openTo": "2026-12-15",
            "evidence": "Wnioski można składać od 1 kwietnia 2026 r. do 15 grudnia 2026 r.",
            "sourceUrl": CALL_URL,
        }
    )
    fake = use_exa(monkeypatch, FakeExa([run]))
    req = request(date=date(2026, 3, 10))
    start = funding_eligibility.start_check(req, parcel(), now=NOW)
    body = fake.calls[0][2]
    assert body is not None and "as of 2026-03-10" in body["query"]
    check = funding_eligibility.get_check(start.run_id, now=NOW)
    assert check is not None and check.analysis_date == date(2026, 3, 10)
    deadline = next(c for c in check.criteria if c.key == "deadline")
    assert deadline.status == "not_met" and "zacznie" in (deadline.detail or "")
    assert (check.note or "").startswith("Oceniamy stan na dzień analizy (10.03.2026)")
    # A different date is a different run.
    assert funding_eligibility.start_check(request(), parcel(), now=NOW).run_id != start.run_id


def test_dates_without_year_in_quote_are_not_used(monkeypatch: pytest.MonkeyPatch) -> None:
    page = PAGE + "\nNabór trwa od 1 do 15 grudnia."
    run = completed_run(
        window={
            "openFrom": "2026-12-01",
            "openTo": "2026-12-15",
            "evidence": "Nabór trwa od 1 do 15 grudnia.",
            "sourceUrl": CALL_URL,
        }
    )
    use_exa(monkeypatch, FakeExa([run], {CALL_URL: page, REGULAMIN_URL: REGULAMIN}))
    start = funding_eligibility.start_check(request(), parcel(), now=NOW)
    check = funding_eligibility.get_check(start.run_id, now=NOW)
    assert check is not None
    assert next(c for c in check.criteria if c.key == "deadline").status == "unknown"
    assert check.open_from is None and check.open_to is None


def test_contents_failure_leaves_everything_unverified(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = use_exa(monkeypatch, FakeExa([completed_run()]))
    fake.fail_contents = True
    start = funding_eligibility.start_check(request(), parcel(), now=NOW)
    check = funding_eligibility.get_check(start.run_id, now=NOW)
    assert check is not None and check.status == "completed"
    assert all(c.status == "unknown" for c in check.criteria)
    assert "Nie udało się pobrać" in (check.note or "")


def test_failed_and_timed_out_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    use_exa(monkeypatch, FakeExa([{"id": "run_1", "status": "failed"}]))
    start = funding_eligibility.start_check(request(), parcel(), now=NOW)
    check = funding_eligibility.get_check(start.run_id, now=NOW)
    assert check is not None and check.status == "failed"

    funding_eligibility.clear_state()
    use_exa(monkeypatch, FakeExa([{"id": "run_1", "status": "running"}]))
    start = funding_eligibility.start_check(request(), parcel(), now=NOW)
    late = NOW + funding_eligibility.RUN_TIMEOUT + timedelta(seconds=1)
    check = funding_eligibility.get_check(start.run_id, now=late)
    assert check is not None and check.status == "failed"
    assert "zbyt długo" in (check.note or "")


def test_daily_run_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(funding_eligibility.DAILY_RUNS_ENV, "1")
    fake = use_exa(monkeypatch, FakeExa([{"id": "run_1", "status": "running"}]))
    assert funding_eligibility.start_check(request(), parcel(), now=NOW).status == "running"
    other = request(target=target(url="https://bip.gminaznin.pl/inny-nabor"))
    busy = funding_eligibility.start_check(other, parcel(), now=NOW)
    assert busy.status == "failed" and busy.note == funding_eligibility.NOTE_BUSY
    assert fake.count("POST", "/agent/runs") == 1


def test_unknown_run_id_is_none() -> None:
    assert funding_eligibility.get_check("0" * 24, now=NOW) is None


# --------------------------------------------------------------------------- HTTP


def body(**update: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "parcel_id": PARCEL_ID,
        "target": {"kind": "catalogue", "title": "Zadrzewienia śródpolne", "url": CALL_URL},
        "facts": {"windbreak_length_m": 300, "action_kind": "windbreak"},
    }
    data.update(update)
    return data


def test_routes_start_and_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_runner, "resolve_parcel", lambda pid: parcel())
    use_exa(monkeypatch, FakeExa([completed_run()]))
    client = TestClient(app)
    response = client.post("/api/funding/eligibility", json=body())
    assert response.status_code == 200, response.text
    start = response.json()
    assert start["status"] == "running"
    assert [c["key"] for c in start["criteria_preview"]][:3] == ["area", "investment", "size"]
    poll = client.get(f"/api/funding/eligibility/{start['run_id']}")
    assert poll.status_code == 200
    assert poll.json()["status"] == "completed"


def test_routes_validate_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_runner, "resolve_parcel", lambda pid: parcel())
    client = TestClient(app)
    bad_url = body(target={"kind": "catalogue", "title": "X naboru", "url": "javascript:x"})
    assert client.post("/api/funding/eligibility", json=bad_url).status_code == 422
    future = body(date=(date.today() + timedelta(days=3)).isoformat())
    assert client.post("/api/funding/eligibility", json=future).status_code == 422
    assert client.post("/api/funding/eligibility", json=body(parcel_id="abc")).status_code == 422
    assert client.get("/api/funding/eligibility/not-a-run").status_code == 422
    assert client.get(f"/api/funding/eligibility/{'a' * 24}").status_code == 404


def test_route_disabled_and_unexpected_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_runner, "resolve_parcel", lambda pid: parcel())
    client = TestClient(app)
    response = client.post("/api/funding/eligibility", json=body())
    assert response.json()["status"] == "disabled"

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("unexpected")

    monkeypatch.setattr(funding_eligibility, "start_check", boom)
    response = client.post("/api/funding/eligibility", json=body())
    assert response.status_code == 200 and response.json()["status"] == "failed"


def test_route_unknown_parcel_is_404(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(pid: str) -> uldk.Parcel:
        raise analysis_runner.AnalysisError(404, "Nie znaleziono działki.")

    monkeypatch.setattr(analysis_runner, "resolve_parcel", missing)
    response = TestClient(app).post("/api/funding/eligibility", json=body())
    assert response.status_code == 404


def test_closed_call_summary_and_duplicate_extras(monkeypatch: pytest.MonkeyPatch) -> None:
    applicant_quote = "O dotację może ubiegać się właściciel nieruchomości"
    run = completed_run(
        otherConditions=[
            {
                "label": "Własność",
                "question": "Czy jesteś właścicielem?",
                "evidence": applicant_quote,
                "sourceUrl": REGULAMIN_URL,
            }
        ]
    )
    use_exa(monkeypatch, FakeExa([run]))
    late = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    start = funding_eligibility.start_check(request(), parcel(), now=late)
    check = funding_eligibility.get_check(start.run_id, now=late)
    assert check is not None
    assert not [c for c in check.criteria if c.key.startswith("extra_")]
    assert "nie pasuje" not in (check.summary or "")
    assert "Nabór zakończył się 15.12.2026" in (check.summary or "")
    size = next(c for c in check.criteria if c.key == "size")
    assert size.evidence is None and size.source_url is None


# --------------------------------------------------------------------------- review fixes


def test_window_dates_need_the_day_in_the_quote_not_only_the_year() -> None:
    dates = funding_eligibility._window_dates
    quote = "od 1 do 15 kwietnia 2026"
    assert dates({"openFrom": "2026-04-01", "openTo": "2026-12-31"}, quote) == (
        date(2026, 4, 1),
        None,
        1,
    )
    assert dates({"openFrom": "2026-04-01", "openTo": "2026-04-15"}, quote) == (
        date(2026, 4, 1),
        date(2026, 4, 15),
        0,
    )
    # The first day of a range is not a closing date.
    assert dates({"openTo": "2026-04-01"}, quote) == (None, None, 1)


def test_quote_with_short_numeric_part_is_rejected() -> None:
    page = "WNIOSKI MOŻNA SKŁADAĆ W TERMINIE OD 1 KWIETNIA 2026 r. w Urzędzie."
    invented = "WNIOSKI MOŻNA SKŁADAĆ W TERMINIE OD 1 KWIETNIA 2026 … do 30.12"
    assert not funding_eligibility.quote_in(invented, page)
    assert not funding_search.quote_in(invented, page)
    fine = "WNIOSKI MOŻNA SKŁADAĆ W TERMINIE OD 1 KWIETNIA 2026 … w Urzędzie"
    assert funding_eligibility.quote_in(fine, page)
    assert funding_search.quote_in(fine, page)


@pytest.mark.parametrize("bad", [{"otherConditions": {"a": 1}}, {"criteria": 7}])
def test_malformed_agent_output_ends_the_run(
    monkeypatch: pytest.MonkeyPatch, bad: dict[str, Any]
) -> None:
    fake = use_exa(monkeypatch, FakeExa([completed_run(**bad)]))
    start = funding_eligibility.start_check(request(), parcel(), now=NOW)
    check = funding_eligibility.get_check(start.run_id, now=NOW)
    assert check is not None and check.status == "completed"
    assert fake.count("POST", "/contents") == 1


def test_evaluation_error_fails_once_without_repeating_paid_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = use_exa(monkeypatch, FakeExa([completed_run()]))

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("bad output")

    monkeypatch.setattr(funding_eligibility, "evaluate", boom)
    start = funding_eligibility.start_check(request(), parcel(), now=NOW)
    first = funding_eligibility.get_check(start.run_id, now=NOW)
    second = funding_eligibility.get_check(start.run_id, now=NOW + timedelta(seconds=5))
    assert first is not None and first.status == "failed"
    assert second is not None and second.status == "failed"
    assert fake.count("GET", "/agent/runs") == 1


def test_failed_run_can_be_retried_soon(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = use_exa(monkeypatch, FakeExa([{"id": "run_1", "status": "failed"}]))
    start = funding_eligibility.start_check(request(), parcel(), now=NOW)
    check = funding_eligibility.get_check(start.run_id, now=NOW)
    assert check is not None and check.status == "failed"
    real = time.time
    later = funding_eligibility.FAILED_TTL.total_seconds() + 1
    monkeypatch.setattr(time, "time", lambda: real() + later)
    retry = funding_eligibility.start_check(request(), parcel(), now=NOW)
    assert retry.status == "running" and fake.count("POST", "/agent/runs") == 2


def test_daily_limit_survives_restart(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(funding_eligibility.DAILY_RUNS_ENV, "1")
    fake = use_exa(monkeypatch, FakeExa([{"id": "run_1", "status": "running"}]))
    assert funding_eligibility.start_check(request(), parcel(), now=NOW).status == "running"
    funding_eligibility.clear_state()  # restart: only the counter file is left
    other = request(target=target(url="https://bip.gminaznin.pl/inny-nabor"))
    busy = funding_eligibility.start_check(other, parcel(), now=NOW)
    assert busy.note == funding_eligibility.NOTE_BUSY
    assert fake.count("POST", "/agent/runs") == 1


def test_run_finished_after_midnight_still_follows_today(monkeypatch: pytest.MonkeyPatch) -> None:
    use_exa(monkeypatch, FakeExa([completed_run()]))
    before = datetime(2026, 12, 14, 22, 59, 50, tzinfo=UTC)  # 23:59:50 in Poland
    start = funding_eligibility.start_check(request(), parcel(), now=before)
    done = funding_eligibility.get_check(start.run_id, now=before + timedelta(seconds=30))
    assert done is not None and not done.historical
    later = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    check = funding_eligibility.get_check(start.run_id, now=later)
    assert check is not None and check.analysis_date == date(2026, 12, 20)
    deadline = next(c for c in check.criteria if c.key == "deadline")
    assert deadline.status == "not_met" and deadline.label == "Nabór jest teraz otwarty"


def test_fallback_run_id_matches_real_run_id_for_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_runner, "resolve_parcel", lambda pid: parcel())
    today = funding_search.polish_date(datetime.now(UTC))
    client = TestClient(app)
    real = client.post("/api/funding/eligibility", json=body(date=today.isoformat())).json()

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("unexpected")

    monkeypatch.setattr(funding_eligibility, "start_check", boom)
    fallback = client.post("/api/funding/eligibility", json=body(date=today.isoformat())).json()
    assert fallback["status"] == "failed" and fallback["run_id"] == real["run_id"]


def test_catalogue_area_is_decided_in_code() -> None:
    criteria = funding_eligibility.derive_criteria(
        parcel(), target(kind="catalogue"), EligibilityFacts()
    )
    area = criteria[0]
    assert area.fixed_status == "met" and area.description == ""
    preview = funding_eligibility.preview(criteria)[0]
    assert preview.status == "met" and preview.detail == funding_eligibility.NATIONWIDE_DETAIL
    query = funding_eligibility.agent_query(
        target(kind="catalogue"), parcel(), EligibilityFacts(), criteria, NOW.date(), False
    )
    assert "- area" not in query


def test_local_area_quote_must_name_the_place(monkeypatch: pytest.MonkeyPatch) -> None:
    run = completed_run()
    run["output"]["structured"]["criteria"][0]["evidence"] = (
        "Burmistrz Żnina ogłasza nabór wniosków o dotację celową"
    )
    ok = funding_eligibility.names_place
    assert ok("na terenie Gminy Żnin", ["Żnin", "żniński", "kujawsko-pomorskie"])
    assert ok("na terenie całego kraju", ["Żnin", "żniński", "kujawsko-pomorskie"])
    assert ok("w województwie kujawsko-pomorskim", ["Żnin", "żniński", "kujawsko-pomorskie"])
    assert not ok(
        "dla rolników prowadzących gospodarstwo", ["Żnin", "żniński", "kujawsko-pomorskie"]
    )
    run["output"]["structured"]["criteria"][0]["evidence"] = "dotację celową na budowę studni"
    use_exa(monkeypatch, FakeExa([run]))
    start = funding_eligibility.start_check(request(), parcel(), now=NOW)
    check = funding_eligibility.get_check(start.run_id, now=NOW)
    assert check is not None
    area = next(c for c in check.criteria if c.key == "area")
    assert area.status == "unknown" and area.evidence is None


def test_summary_skips_zero_counts_and_historical_label(monkeypatch: pytest.MonkeyPatch) -> None:
    criteria = funding_eligibility.derive_criteria(
        parcel(), target(), EligibilityFacts(), date(2026, 4, 10)
    )
    assert criteria[3].label == "Nabór otwarty w dniu 10.04.2026"
    one = funding_eligibility.EligibilityCriterion(
        key="area",
        label="x",
        status="met",
        evidence=None,
        source_url=None,
        verified=False,
        farmer_question=None,
    )
    assert funding_eligibility.summarize([one]) == "Z 1 warunku: 1 spełniony."
