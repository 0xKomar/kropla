import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from kowr_api import analysis_runner, contractors, funding_search, uldk
from kowr_api.contractors import Place, Spec, Town
from kowr_api.main import app

NOW = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)
PLACE = Place("Skalbmierz", "kazimierski", "świętokrzyskie", 20.40, 50.32)
PARCEL_ID = "260305_5.0022.271/2"
POND = contractors.SERVICES["pond"]

TOWNS = {
    "skalbmierz": Town("Skalbmierz", "kazimierski", "świętokrzyskie", 20.3986, 50.3169),
    "kazimierza wielka": Town(
        "Kazimierza Wielka", "kazimierski", "świętokrzyskie", 20.487, 50.2675
    ),
    "busko zdroj": Town("Busko-Zdrój", "buski", "świętokrzyskie", 20.719, 50.470),
    "kielce": Town("Kielce", "Kielce", "świętokrzyskie", 20.628, 50.866),
    "letkowice": Town("Łętkowice", "proszowicki", "małopolskie", 20.25, 50.22),
}


def geocode(name: str) -> list[Town]:
    town = TOWNS.get(funding_search.norm(name))
    return [town] if town else []


@pytest.fixture(autouse=True)
def isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(funding_search.CACHE_ENV, str(tmp_path / "cache"))
    for name in funding_search.KEY_ENVS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv(contractors.DAILY_ENV, raising=False)
    contractors.clear_cache()


def firm(
    url: str,
    *,
    text: str | None = None,
    **summary: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "is_contractor": True,
        "offers_service": True,
        "company_name": "Usługi Koparką Jan Nowak",
        "services": ["kopanie stawów", "roboty ziemne"],
        "area_served": "powiat kazimierski i okolice",
        "town": "Skalbmierz",
        "phone": "600 100 200",
        "email": "biuro@koparka.example",
        "nip": "",
        "quote": "Wykonujemy kopanie stawów i oczek wodnych na terenie powiatu.",
    }
    data.update(summary)
    page = text or (
        "Usługi Koparką. Wykonujemy kopanie stawów i oczek wodnych na terenie powiatu. "
        "Kontakt: tel. 600 100 200, biuro@koparka.example"
    )
    return {"url": url, "title": "Usługi", "summary": json.dumps(data), "text": page}


# --------------------------------------------------------------------------- text helpers


def test_strip_personal_names() -> None:
    assert contractors.strip_personal_names("Usługi Koparką Jan Nowak") == "Usługi Koparką"
    assert contractors.strip_personal_names("Kowalski Piotr - roboty ziemne") == "roboty ziemne"
    assert contractors.strip_personal_names("Szkółka BÓR") == "Szkółka BÓR"
    assert contractors.has_personal_name("kierownik: Mirosław Spochacz")


def test_contact_details_must_be_on_the_page() -> None:
    page = (
        "Zadzwoń: +48 600-100-200, napisz: biuro@firma.pl lub jan.nowak@firma.pl. NIP 526-000-12-46"
    )
    assert contractors.verified_phone("600 100 200", page) == "600 100 200"
    assert contractors.verified_phone("600 100 201", page) is None
    assert contractors.verified_phone("12345", page) is None
    assert contractors.verified_email("biuro@firma.pl", page) == "biuro@firma.pl"
    assert contractors.verified_email("jan.nowak@firma.pl", page) is None  # personal mailbox
    assert contractors.verified_email("inny@firma.pl", page) is None
    assert contractors.verified_nip("5260001246", page) == "5260001246"
    assert contractors.verified_nip("5260001247", page) is None  # checksum


# --------------------------------------------------------------------------- firms


def test_firm_kept_with_distance_and_without_owner_name() -> None:
    firms = contractors.select_firms([firm("https://koparka.example/oferta")], POND, PLACE, geocode)
    assert len(firms) == 1
    f = firms[0]
    assert f.name == "Usługi Koparką"
    assert f.town == "Skalbmierz" and f.distance_km is not None and f.distance_km < 2
    assert f.phone == "600 100 200" and f.email == "biuro@koparka.example"
    assert f.website == "https://koparka.example"
    assert "kopanie stawów" in f.quote


@pytest.mark.parametrize(
    "url",
    [
        "https://www.panoramafirm.pl/koparki/skalbmierz",
        "https://m.facebook.com/koparka",
        "https://oferteo.pl/kopanie-stawow",
        "https://skalbmierz.szamba.example/",  # one subdomain per town
        "https://koparka.example/uslugi/skalbmierz",  # one page per town
        "https://koparka.example/ranking/firmy",
    ],
)
def test_directories_and_doorways_dropped(url: str) -> None:
    tally = contractors.Tally()
    assert contractors.select_firms([firm(url)], POND, PLACE, geocode, tally) == []
    assert tally.directories == 1


def test_quote_must_be_on_the_page_and_name_the_service() -> None:
    altered = firm(
        "https://a.example/",
        quote="Kopiemy stawy najtaniej w Polsce.",
        text="Firma budowlana. Tel. 600 100 200. Remonty mieszkań.",
    )
    off_topic = firm(
        "https://b.example/",
        quote="Firma budowlana z tradycjami.",
        text="Firma budowlana z tradycjami. Remonty mieszkań i elewacje.",
    )
    tally = contractors.Tally()
    assert contractors.select_firms([altered, off_topic], POND, PLACE, geocode, tally) == []
    assert tally.unverified == 2


def test_page_sentence_stands_in_for_a_bad_quote() -> None:
    r = firm(
        "https://c.example/",
        quote="Zadzwoń po wycenę!",
        text="Zadzwoń po wycenę! Budujemy stawy rybne i zbiorniki retencyjne dla rolników.",
    )
    [f] = contractors.select_firms([r], POND, PLACE, geocode)
    assert f.quote == "Budujemy stawy rybne i zbiorniki retencyjne dla rolników."


def test_far_firms_and_other_regions_dropped_and_order_by_distance() -> None:
    results = [
        firm("https://far.example/", town="Kielce", area_served="Kielce"),
        firm("https://mazowsze.example/", town="", area_served="województwo mazowieckie"),
        firm("https://near2.example/", town="Łętkowice", area_served="cała Polska"),
        firm("https://near1.example/", town="Skalbmierz"),
        firm("https://notown.example/", town="", area_served="powiat kazimierski"),
        firm("https://nowhere.example/", town="", area_served="cała Polska"),
    ]
    tally = contractors.Tally()
    firms = contractors.select_firms(results, POND, PLACE, geocode, tally)
    assert [f.source_domain for f in firms] == ["near1.example", "near2.example", "notown.example"]
    assert firms[-1].distance_km is None
    assert tally.far == 3


def test_at_most_four_firms_one_per_site() -> None:
    results = [firm(f"https://f{i}.example/") for i in range(6)]
    results.append(firm("https://f0.example/kontakt"))
    firms = contractors.select_firms(results, POND, PLACE, geocode)
    assert len(firms) == contractors.MAX_FIRMS
    assert len({f.source_domain for f in firms}) == len(firms)


def test_model_saying_not_a_contractor_is_respected() -> None:
    r = firm("https://portal.example/", is_contractor=False)
    assert contractors.select_firms([r], POND, PLACE, geocode) == []


# --------------------------------------------------------------------------- advisors

ODR_PAGE = """# Powiatowe zespoły
## Powiatowy Zespół Doradztwa Rolniczego w Buskim Zdroju
28-100 Busko Zdrój, ul. Mickiewicza 15 tel.: 41 378 45 85 e-mail: pzd.busko@sodr.pl
## Powiatowy Zespół Doradztwa Rolniczego w Kazimierzy Wielkiej
28-500 Kazimierza Wielka, ul. Budzyńska 2 tel.: 41 352 22 07 e-mail:
"""
ODR_TABLE_PAGE = """KAZIMIERZA kierownik: mgr inż. Jan Nowak ul. Budzyńska 2, \
28-500 Kazimierza Wielka tel./fax 41 352 22 07 gminy: Skalbmierz, Bejsce
KIELCE kierownik: Anna Kowalska ul. Zagórska 1, 25-001 Kielce tel. 41 300 00 00"""
WODY_PAGE = """## Zarząd Zlewni w Kielcach
Nadzór Wodny w Busku Zdroju ul. Kopernika 6 28-100 Busko Zdrój tel.: +48 532 033 307
e-mail: nw-busko@wody.gov.pl
Nadzór Wodny w Kielcach ul. Witosa 86 25-561 Kielce tel.: +48 605 186 184"""


def page(url: str, text: str) -> dict[str, Any]:
    return {"url": url, "title": "Kontakt", "text": text}


def test_odr_team_of_the_powiat_is_picked() -> None:
    advisor = contractors.pick_office(
        [page("https://www.sodr.pl/kontakt", ODR_PAGE)], "odr", PLACE, geocode
    )
    assert advisor is not None
    assert advisor.name == "Powiatowy Zespół Doradztwa Rolniczego w Kazimierzy Wielkiej"
    assert advisor.phone == "41 352 22 07" and advisor.verified
    assert advisor.quote and "41 352 22 07" in advisor.quote


def test_odr_table_layout_without_names() -> None:
    advisor = contractors.pick_office(
        [page("https://sodr.pl/zespoly", ODR_TABLE_PAGE)], "odr", PLACE, geocode
    )
    assert advisor is not None and advisor.town == "Kazimierza Wielka"
    assert advisor.quote is not None and "Nowak" not in advisor.quote


def test_odr_only_from_the_voivodeship_odr_domain() -> None:
    assert (
        contractors.pick_office(
            [page("https://odr-fake.example/", ODR_PAGE)], "odr", PLACE, geocode
        )
        is None
    )


def test_nearest_water_unit_is_labelled_as_nearest() -> None:
    advisor = contractors.pick_office(
        [page("https://wodypolskie.bip.gov.pl/nadzory", WODY_PAGE)],
        "wody_polskie",
        PLACE,
        geocode,
    )
    assert advisor is not None and advisor.name == "Nadzór Wodny w Busku Zdroju"
    assert "najbliższa" in advisor.helps_with


def test_spolka_wodna_from_an_official_page_only() -> None:
    text = "Wykaz spółek: Gminna Spółka Wodna w Skalbmierzu, tel. 41 352 00 00. Inne gminy."
    office = contractors.ditch_office(page("https://bip.skalbmierz.pl/spolki", text), PLACE)
    assert office is not None and office.kind == "spolka_wodna"
    assert office.name == "Gminna Spółka Wodna w Skalbmierzu" and office.phone == "41 352 00 00"
    assert contractors.ditch_office(page("https://news.example/", text), PLACE) is None
    other = "Gminna Spółka Wodna w Kcyni, tel. 52 000 00 00"
    assert contractors.ditch_office(page("https://bip.kcynia.pl/", other), PLACE) is None


def test_static_advisors_fill_in() -> None:
    advisors = contractors.select_advisors({}, PLACE, geocode)
    assert [a.kind for a in advisors] == ["odr", "wody_polskie"]
    assert advisors[0].website == "https://sodr.pl/" and not advisors[0].verified
    with_ditch = contractors.select_advisors({"spolka": []}, PLACE, geocode)
    assert with_ditch[-1].kind == "gmina"


# --------------------------------------------------------------------------- service, cache, caps


def fake_searcher(calls: list[str]) -> contractors.Searcher:
    def search(spec: Spec) -> list[dict[str, Any]]:
        calls.append(spec.search.name)
        if spec.search.name == "odr":
            return [page("https://www.sodr.pl/kontakt", ODR_PAGE)]
        if spec.search.name == "wody":
            return [page("https://wodypolskie.bip.gov.pl/nadzory", WODY_PAGE)]
        return [firm("https://koparka.example/oferta")]

    return search


def test_disabled_without_key_makes_no_calls() -> None:
    out = contractors.nearby_contractors(PLACE, "pond", now=NOW, geocode=geocode)
    assert out.status == "disabled" and out.firms == []
    assert [a.kind for a in out.advisors] == ["odr", "wody_polskie"]


def test_results_are_cached_per_powiat_and_service() -> None:
    calls: list[str] = []
    search = fake_searcher(calls)
    first = contractors.nearby_contractors(PLACE, "pond", now=NOW, searcher=search, geocode=geocode)
    assert first.status == "ok" and len(first.firms) == 1
    assert first.advisors[0].phone == "41 352 22 07"
    assert first.disclaimer.startswith("Lista do porównania")
    assert sorted(calls) == ["firms_commune_stawy", "firms_county_stawy", "odr", "wody"]
    contractors._memory.clear()  # the disk cache answers too
    again = contractors.nearby_contractors(PLACE, "pond", now=NOW, searcher=search, geocode=geocode)
    assert len(calls) == 4 and again.firms == first.firms
    # Windbreak reuses the advisors of the powiat; only the firms are searched.
    contractors.nearby_contractors(PLACE, "windbreak", now=NOW, searcher=search, geocode=geocode)
    assert len(calls) == 6


def test_daily_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(contractors.DAILY_ENV, "1")
    calls: list[str] = []
    out = contractors.nearby_contractors(
        PLACE, "pond", now=NOW, searcher=fake_searcher(calls), geocode=geocode
    )
    assert out.status == "error" and out.note == contractors.NOTE_BUSY
    assert sorted(calls) == ["odr", "wody"]  # the advisors plan used the only slot
    assert out.advisors[0].verified


def test_failed_search_is_an_error_but_keeps_static_advisors() -> None:
    def broken(spec: Spec) -> list[dict[str, Any]]:
        raise funding_search.SearchError("down")

    out = contractors.nearby_contractors(
        PLACE, "drainage", now=NOW, searcher=broken, geocode=geocode
    )
    assert out.status == "error" and out.note == contractors.NOTE_ERROR
    assert [a.kind for a in out.advisors] == ["odr", "wody_polskie", "gmina"]


def test_partial_answer_says_so() -> None:
    def half(spec: Spec) -> list[dict[str, Any]]:
        if spec.search.name == "firms_commune_stawy":
            raise funding_search.SearchError("timeout")
        return fake_searcher([])(spec)

    out = contractors.nearby_contractors(PLACE, "pond", now=NOW, searcher=half, geocode=geocode)
    assert out.status == "ok" and out.note and contractors.NOTE_PARTIAL in out.note


def test_exa_request_shape() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"results": [{"url": "https://x.example/"}, "junk"]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    firm_spec = contractors.firm_specs(PLACE, POND, seat="Kazimierza Wielka")[1]
    assert contractors.exa_search(client, "k", firm_spec) == [{"url": "https://x.example/"}]
    office_spec = contractors.advisor_specs(PLACE, ditches=False)[0]
    contractors.exa_search(client, "k", office_spec)
    body, office = seen
    assert body["userLocation"] == "PL"
    assert "panoramafirm.pl" in body["excludeDomains"]
    assert "Kazimierza Wielka" in body["query"]
    assert body["contents"]["summary"]["schema"] == contractors.FIRM_SCHEMA
    assert office["includeDomains"] == ["sodr.pl"] and "summary" not in office["contents"]


def test_uug_geocoder_parses_and_survives_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "type": "city",
        "results": {
            "1": {
                "city": "Bogucice",
                "county": "pińczowski",
                "voivodeship": "x",
                "x": "20.6",
                "y": "50.5",
            },
            "2": {
                "city": "Bogucice",
                "county": "bocheński",
                "voivodeship": "y",
                "x": "20.5",
                "y": "50.0",
            },
        },
    }
    monkeypatch.setattr(
        httpx,
        "get",
        lambda *a, **k: httpx.Response(
            200, json=payload, request=httpx.Request("GET", "https://u")
        ),
    )
    towns = contractors.uug_geocode("Bogucice")
    assert [t.county for t in towns] == ["pińczowski", "bocheński"]
    near = contractors.nearest_town("Bogucice", PLACE, contractors.uug_geocode)
    assert near is not None and near.county == "pińczowski"

    def boom(*a: Any, **k: Any) -> httpx.Response:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "get", boom)
    assert contractors.uug_geocode("Inna") == []


# --------------------------------------------------------------------------- HTTP route


def parcel() -> uldk.Parcel:
    ring = [(20.39, 50.31), (20.40, 50.31), (20.40, 50.32), (20.39, 50.31)]
    return uldk.Parcel(
        PARCEL_ID, "271/2", "Zakrzów", "Skalbmierz", "kazimierski", "świętokrzyskie", [[ring]]
    )


def test_route_disabled_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_runner, "resolve_parcel", lambda pid: parcel())
    response = TestClient(app).get(
        "/api/contractors", params={"parcel_id": PARCEL_ID, "kind": "pond"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "disabled" and body["kind"] == "pond"
    assert body["advisors"][0]["kind"] == "odr" and body["firms"] == []


def test_route_passes_the_parcel_centroid(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_runner, "resolve_parcel", lambda pid: parcel())
    seen: list[Place] = []

    def fake(place: Place, kind: str) -> contractors.NearbyContractors:
        seen.append(place)
        return contractors.NearbyContractors(
            status="ok",
            kind="windbreak",
            service=contractors.SERVICES["windbreak"].label,
            commune=place.commune,
            county=place.county,
            voivodeship=place.voivodeship,
            advisors=[],
            firms=[],
            checked_at=NOW,
            note=None,
        )

    monkeypatch.setattr(contractors, "nearby_contractors", fake)
    response = TestClient(app).get(
        "/api/contractors", params={"parcel_id": PARCEL_ID, "kind": "windbreak"}
    )
    assert response.status_code == 200 and response.json()["status"] == "ok"
    assert seen[0].lon is not None and 20.3 < seen[0].lon < 20.5


def test_route_rejects_bad_parameters() -> None:
    client = TestClient(app)
    assert (
        client.get("/api/contractors", params={"parcel_id": PARCEL_ID, "kind": "soil"}).status_code
        == 422
    )
    assert (
        client.get("/api/contractors", params={"parcel_id": "abc", "kind": "pond"}).status_code
        == 422
    )


def test_route_survives_unexpected_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_runner, "resolve_parcel", lambda pid: parcel())

    def boom(place: Place, kind: str) -> contractors.NearbyContractors:
        raise RuntimeError("bug")

    monkeypatch.setattr(contractors, "nearby_contractors", boom)
    response = TestClient(app).get(
        "/api/contractors", params={"parcel_id": PARCEL_ID, "kind": "drainage"}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "error"
    assert response.json()["advisors"]


def test_daily_counter_survives_restart() -> None:
    today = date(2026, 11, 22)
    assert funding_search.take_daily("contractors", today, 1)
    funding_search.reset_daily("contractors")
    assert not funding_search.take_daily("contractors", today, 1)
