import re

import pytest

from kowr_api import funding
from kowr_api.report_builder import build_report
from tests.synthetic import raw_report

DOC_URLS = {
    "https://dziennikustaw.gov.pl/D2026000117301.pdf",
    "https://www.umww.pl/umowy-o-wartosci-12-mln-zl-na-18-zbiornikow-malej-retencji",
    "https://wodnesprawy.pl/mala-retencja-dla-rolnikow-dotacje-2026/",
    "https://www.gov.pl/web/rolnictwo/tworzenie-zadrzewien-srodpolnych",
    "https://www.gov.pl/web/arimr/i104-inwestycje-przyczyniajace-sie-do-ochrony-srodowiska-i-klimatu-",
    "https://www.gov.pl/attachment/8ced8e54-3811-43a6-9751-dcf82c3a4361",
    "https://www.gov.pl/web/rolnictwo/dotacje-dla-spolek-wodnych",
    "https://www.gov.pl/web/wody-polskie/retencja-dla-rolnictwa",
    "https://agronews.com.pl/artykul/wyzsze-doplaty-w-ekoschematach-mrirw-wprowadza-korekty-stawek-na-2025-rok/",
    "https://www.gov.pl/web/arimr/retencjonowanie-wody-na-trwalych-uzytkach-zielonych-2025",
}
PROMISE = re.compile(r"\b(dostaniesz|otrzymasz|gwarant)", re.IGNORECASE)


def test_catalogue_uses_only_sources_from_research_note() -> None:
    assert {i.source_url for i in funding.CATALOGUE.values()} <= DOC_URLS


def test_windbreak_estimate_uses_assumed_width_and_premium() -> None:
    [item] = funding.windbreak_funding(145, 5.0, "winter_wheat")
    area = 145 * 10 / 10_000  # 0.145 ha
    expected = area * 10_892 + area * 2_494 * 5
    assert item.status == "likely"
    assert item.program == "PS WPR I.10.12"
    assert item.estimate_pln == pytest.approx(expected, abs=5)
    assert item.estimate_note is not None and "10 m szerokości" in item.estimate_note
    assert item.applicant == "właściciel gruntu"
    assert item.as_of == funding.AS_OF
    assert "Prawdopodobnie kwalifikuje się" not in item.reason  # the chip already says it
    assert "musisz być właścicielem" in item.reason
    assert "0,14 ha" in item.reason  # 2 decimals above the 0.1 ha threshold
    assert item.estimate_period == "total"


def test_windbreak_steep_parcel_uses_higher_rate() -> None:
    [flat] = funding.windbreak_funding(200, 5.0, "maize")
    [steep] = funding.windbreak_funding(200, 12.5, "maize")
    area = 0.2
    assert steep.estimate_pln == pytest.approx(area * 13_664 + area * 2_494 * 5, abs=5)
    assert flat.estimate_pln is not None and steep.estimate_pln is not None
    assert steep.estimate_pln > flat.estimate_pln
    [unknown] = funding.windbreak_funding(200, None, "maize")
    assert unknown.estimate_pln == flat.estimate_pln
    assert unknown.estimate_note is not None and "nie znamy" in unknown.estimate_note


def test_windbreak_below_minimum_area_needs_checking() -> None:
    [item] = funding.windbreak_funding(80, 3.0, "winter_wheat")  # 0.08 ha
    assert item.status == "check"
    assert item.estimate_pln is None
    assert "0,1 ha" in item.reason and "13 m" in item.reason


def test_windbreak_on_grassland_or_foreign_land_needs_checking() -> None:
    [grass] = funding.windbreak_funding(300, 3.0, "grassland")
    assert grass.status == "check" and "grunty orne" in grass.reason
    [foreign] = funding.windbreak_funding(300, 3.0, "maize", in_own_parcel=False)
    assert foreign.status == "check" and "właściciel" in foreign.reason
    assert funding.windbreak_funding(0, 3.0, "maize") == []


def test_open_pond_is_honestly_unfunded_and_group_rate_never_applies() -> None:
    [own] = funding.pond_funding(True)
    assert own.status == "unavailable"
    assert "zamkniętych zbiorników" in own.reason
    assert own.rate == "tylko zbiornik zamknięty: 65% kosztów"
    assert own.cap is not None and own.cap.startswith("tylko zbiornik zamknięty")
    assert "grup" not in (own.applicant or "")
    assert any("tylko maszyn i urządzeń" in c for c in own.conditions)
    [shared] = funding.pond_funding(False, "220/2")
    assert "220/2" in shared.reason
    assert "nie podnosi stawki" in shared.reason


def test_regional_pond_grant_depends_on_voivodeship_and_size() -> None:
    tank, wlkp = funding.pond_funding(True, None, "wielkopolskie", 5_000)
    assert "urząd marszałkowski" in tank.reason
    assert wlkp.status == "check" and wlkp.program.endswith("wielkopolskiego")
    assert "75 tys. zł/ha" in (wlkp.rate or "")
    assert "m²" not in wlkp.reason  # 5 000 m² fits 0,3–2 ha

    _, small = funding.pond_funding(True, None, "Województwo Kujawsko-Pomorskie", 400)
    assert "400 m²" in small.reason and "1 000" in small.reason

    _, mp = funding.pond_funding(False, "17/3", "małopolskie", 800)
    assert "sąsiad z działki 17/3" in mp.reason

    [only_tank] = funding.pond_funding(True, None, "świętokrzyskie", 800)
    assert "nie znaleźliśmy" in only_tank.reason


@pytest.mark.parametrize(
    ("natura", "status", "phrase"),
    [
        (None, "check", "Nie sprawdziliśmy"),
        ({"checked": False, "in_site": False, "sites": [], "error": "timeout"}, "check", "Nie"),
        ({"checked": True, "in_site": True, "sites": [], "error": "x"}, "check", "Nie"),
        ({"checked": True, "in_site": False, "sites": [], "error": None}, "check", "poza"),
        (
            {
                "checked": True,
                "in_site": True,
                "sites": [{"code": "PLH260001", "name": "Ostoja", "kind": "SOO"}],
                "error": None,
            },
            "check",
            "prawdopodobnie się nie kwalifikuje",
        ),
    ],
)
def test_weir_pilot_uses_natura_only_as_exclusion(
    natura: dict[str, object] | None, status: str, phrase: str
) -> None:
    [item] = funding.weir_funding(False, natura)
    assert item.program == "PS WPR I.10.16 C"
    assert item.status == status
    assert phrase in item.reason
    assert item.applicant is not None and "spółka wodna" in item.applicant
    assert any("2027" in c and "nie jest potwierdzony" in c for c in item.conditions)


def test_natural_stream_weir_points_to_water_authority() -> None:
    [item] = funding.weir_funding(True)
    assert item.status == "check"
    assert "Wody Polskie" in item.reason


def test_weir_pilot_names_natura_sites_and_never_confirms_whole_object() -> None:
    inside = {
        "checked": True,
        "in_site": True,
        "sites": [{"code": "PLH260001", "name": "Ostoja", "kind": "SOO"}],
        "error": None,
    }
    [item] = funding.weir_funding(False, inside)
    assert "Ostoja (PLH260001)" in item.reason and "spółce wodnej" in item.reason
    outside = {"checked": True, "in_site": False, "sites": [], "error": None}
    [item] = funding.weir_funding(False, outside)
    assert "pasuje" not in item.reason and "całego obiektu" in item.reason


def test_natural_stream_weir_has_no_applicant() -> None:
    [item] = funding.weir_funding(True)
    assert item.applicant is None


def test_drainage_lists_pilot_and_water_company_grant() -> None:
    items = funding.drainage_funding()
    assert [i.program for i in items] == [
        "PS WPR I.10.16 C",
        "Dotacja dla spółek wodnych (budżet państwa)",
    ]
    assert any("art. 205" in c for c in items[1].conditions)
    assert items[1].cap is None  # national budget is not a per-applicant limit
    assert any("80 mln zł" in c for c in items[1].conditions)


def test_soil_and_depression_funding_follow_land_use() -> None:
    [catch] = funding.soil_funding("S1", "winter_wheat", 2.0)
    assert catch.estimate_pln == pytest.approx(2.0 * 463.80, abs=5)
    assert catch.status == "check" and catch.estimate_period == "per_year"
    assert funding.soil_funding("S2", "winter_wheat", 2.0) == []
    assert funding.soil_funding("S1", "grassland", 2.0) == []
    assert funding.depression_funding("winter_wheat") == []
    [meadow] = funding.depression_funding("grassland")
    assert meadow.status == "check"
    assert meadow.cap is None


def test_total_estimate_skips_yearly_and_unsure_amounts() -> None:
    [wb] = funding.windbreak_funding(145, 5.0, "winter_wheat")
    [catch] = funding.soil_funding("S1", "winter_wheat", 2.0)
    yearly_likely = catch.model_copy(update={"status": "likely"})
    assert funding.total_estimate([wb, catch, yearly_likely]) == wb.estimate_pln


def test_report_actions_carry_funding_with_windbreak_estimate() -> None:
    report = build_report(raw_report(), 1.0)
    by_id = {a.id: a for a in report.actions}

    windbreak = by_id["W"]
    assert not any("dofinansowanie" in p.lower() for p in windbreak.permits)
    [wb] = windbreak.funding
    assert wb.status == "likely" and wb.estimate_pln is not None and wb.estimate_pln > 3000

    assert by_id["P1"].funding[0].status == "unavailable"
    assert by_id["Z1"].funding[0].status == "check"
    assert "Natura 2000" in by_id["Z1"].funding[0].reason
    assert len(by_id["R"].funding) == 2

    for action in report.actions:
        for item in action.funding:
            assert item.source_url in DOC_URLS
            assert item.as_of == funding.AS_OF
            assert not PROMISE.search(item.reason + item.title), item.reason
    money = next(line for line in report.limitations if "nie obietnica" in line)
    total = funding.total_estimate([i for a in report.actions for i in a.funding])
    assert f"ok. {total:,.0f} zł".replace(",", "\u00a0") in money


def test_report_weir_flagged_inside_natura_site() -> None:
    natura = {
        "checked": True,
        "in_site": True,
        "sites": [{"code": "PLB260001", "name": "Dolina", "kind": "OSO"}],
        "source": "GDOŚ WFS sdi.gdos.gov.pl",
        "error": None,
    }
    report = build_report(raw_report(natura2000=natura), 1.0)
    weir = next(a for a in report.actions if a.id == "Z1")
    assert weir.funding[0].status == "check"
    assert "Dolina" in weir.funding[0].reason
    assert "prawdopodobnie się nie kwalifikuje" in weir.funding[0].reason
