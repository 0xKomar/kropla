"""Subsidies that may pay for the recommended actions ('Dopłaty').

Every rate, cap, condition and URL here comes from the research note
`docs/knowledge-base/dotacje-woda.md` (checked on `AS_OF`). Facts marked there as unverified are
phrased as uncertain. The functions never promise money: a status is `likely` only when the parcel
data we have fits the known conditions, and things we cannot see (ownership, farm size, membership
in a water company) stay listed as conditions.
"""

from dataclasses import dataclass
from math import ceil
from typing import Any, Literal

from kowr_api.report_models import EstimatePeriod, Funding, FundingStatus

AS_OF = "2026-11-22"

# --------------------------------------------------------------------------- catalogue

# I.10.12 Zadrzewienia śródpolne (ARiMR)
WINDBREAK_RATE_PLN_HA = 10_892.0
WINDBREAK_RATE_STEEP_PLN_HA = 13_664.0
WINDBREAK_STEEP_SLOPE_DEG = 12.0
WINDBREAK_PREMIUM_PLN_HA_YEAR = 2_494.0
WINDBREAK_PREMIUM_YEARS = 5
WINDBREAK_MIN_AREA_HA = 0.1
WINDBREAK_MAX_WIDTH_M = 20.0  # applies when the planting is larger than WINDBREAK_WIDE_AREA_HA
WINDBREAK_WIDE_AREA_HA = 0.5
WINDBREAK_TREES_PER_HA = (1_500, 2_500)
# Our assumption, not a programme rule: 2-3 rows of trees and shrubs.
ASSUMED_STRIP_WIDTH_M = 10.0

# Ekoschemat "Rolnictwo węglowe": official 2026 advance rates (Dz.U. 2026 poz. 1173, 92,76 zł per
# point); the draft final 2026 rates are higher (484,30 and 290,58 zł/ha).
CATCH_CROP_PLN_HA = 463.80
REDUCED_TILLAGE_PLN_HA = 278.28


@dataclass(frozen=True)
class Instrument:
    program: str
    title: str
    rate: str | None
    cap: str | None
    applicant: str | None
    conditions: tuple[str, ...]
    source_url: str


WINDBREAK = Instrument(
    program="PS WPR I.10.12",
    title="Dopłata do zadrzewień śródpolnych (ARiMR)",
    rate=(
        "10 892 zł/ha za założenie (13 664 zł/ha przy nachyleniu ponad 12°) "
        "oraz 2 494 zł/ha rocznie przez 5 lat za pielęgnację"
    ),
    cap="najwyżej 40 ha zadrzewień rocznie",
    applicant="właściciel gruntu",
    conditions=(
        "Tylko na gruntach ornych.",
        "Zadrzewienie musi mieć co najmniej 0,1 ha.",
        "Gdy zadrzewienie ma ponad 0,5 ha, pas może mieć najwyżej 20 m szerokości.",
        "Co najmniej 3 gatunki drzew lub krzewów, w tym co najmniej 90% liściastych.",
        "Od 1 500 do 2 500 sadzonek na hektar.",
        "Wniosek składa tylko właściciel gruntu (nie dzierżawca).",
        "Ochrona sadzonek ma osobne stawki.",
    ),
    source_url="https://www.gov.pl/web/rolnictwo/tworzenie-zadrzewien-srodpolnych",
)

CLOSED_TANK = Instrument(
    program="PS WPR I.10.4",
    title="Otwarty zbiornik w polu – bez dopłaty",
    rate="tylko zbiornik zamknięty: 65% kosztów",
    cap="tylko zbiornik zamknięty: do 200 tys. zł na gospodarstwo",
    applicant="rolnik (gospodarstwo do 300 ha użytków rolnych)",
    conditions=(
        "Dotyczy zamkniętych zbiorników na deszczówkę (naziemnych lub podziemnych) oraz "
        "instalacji do obiegu i oszczędzania wody – nie otwartych stawów.",
        "Koszt inwestycji musi przekraczać 20 tys. zł.",
        "Gospodarstwo może mieć najwyżej 300 ha użytków rolnych.",
        "Stawka 80% dla grupy rolników dotyczy tylko maszyn i urządzeń, nie zbiorników.",
        "Jedyny nabór był w 2024 r. (23 października – 20 listopada); kolejnego nie ogłoszono.",
    ),
    source_url="https://www.gov.pl/web/arimr/i104-inwestycje-przyczyniajace-sie-do-ochrony-srodowiska-i-klimatu-",
)

WEIR_PILOT = Instrument(
    program="PS WPR I.10.16 C",
    title="Pilotaż zastawek dla spółek wodnych",
    rate="80% kosztów",
    cap="do 1 mln zł",
    applicant="spółka wodna (ponad połowa członków to rolnicy)",
    conditions=(
        "Wniosek składa spółka wodna, nie pojedynczy rolnik.",
        "Obszar odwadniany wspólnymi rowami (obiekt melioracyjny) ma od 100 do 500 ha.",
        "Co najmniej 80% obiektu to użytki rolne, a co najmniej 50% to grunty orne.",
        "Cały obiekt leży poza obszarem Natura 2000.",
        "System odwadniający działa.",
        "Inwestycja nie może wymagać pozwolenia wodnoprawnego.",
        "Przyjęto ok. 1 urządzenie na 10 ha.",
        "Nabór jest zapowiadany na 2027 r., ale ten termin nie jest potwierdzony.",
        "Według planu w całym kraju sfinansuje ok. 44 takie inwestycje, z wypłatami w latach "
        "2028–2029.",
    ),
    source_url="https://www.gov.pl/attachment/8ced8e54-3811-43a6-9751-dcf82c3a4361",
)

WATER_COMPANY_GRANT = Instrument(
    program="Dotacja dla spółek wodnych (budżet państwa)",
    title="Dotacja na utrzymanie rowów dla spółki wodnej",
    rate=None,
    cap=None,
    applicant="spółka wodna, przez wojewodę",
    conditions=(
        "Na cały kraj w 2026 r. jest 80 mln zł; dzielą je wojewodowie.",
        "Rów utrzymuje właściciel gruntu, który ma z niego korzyść, albo spółka wodna "
        "(art. 205 Prawa wodnego).",
        "Za rów na granicy działek odpowiada się według korzyści, nie według położenia.",
        "Wody Polskie mogą nakazać utrzymanie rowu decyzją (art. 206 Prawa wodnego).",
        "Pieniądze dzieli wojewoda; każdy wojewoda ustala własne zasady.",
        "Spółki wodne mogą też dostać dotacje z budżetu województwa lub gminy.",
    ),
    source_url="https://www.gov.pl/web/rolnictwo/dotacje-dla-spolek-wodnych",
)

STATE_WEIRS = Instrument(
    program="Wody Polskie – retencja dla rolnictwa",
    title="Zastawki budowane przez Wody Polskie",
    rate=None,
    cap=None,
    applicant=None,
    conditions=(
        "To nie dopłata dla rolnika: Wody Polskie (zarząd zlewni) same budują zastawki.",
        "W latach 2020–2025 wykonały ok. 500 takich zadań.",
    ),
    source_url="https://www.gov.pl/web/wody-polskie/retencja-dla-rolnictwa",
)

CARBON_FARMING = Instrument(
    program="Ekoschemat „Rolnictwo węglowe”",
    title="Ekoschemat za międzyplony i uprawę uproszczoną",
    rate=(
        "międzyplony 463,80 zł/ha, uprawa uproszczona 278,28 zł/ha (stawki zaliczkowe na "
        "2026 r.; projekt stawek końcowych: 484,30 i 290,58 zł/ha)"
    ),
    cap=None,
    applicant="rolnik, we wniosku obszarowym",
    conditions=(
        "Zgłaszasz praktykę we wniosku o dopłaty bezpośrednie (wniosek obszarowy).",
        "Stawki zaliczkowe na 2026 r. podaje rozporządzenie (Dz.U. 2026 poz. 1173); stawki "
        "końcowe ogłasza ministerstwo i mogą być wyższe.",
        "Jeśli już zgłaszasz międzyplon, to nie jest dodatkowa dopłata.",
    ),
    source_url="https://dziennikustaw.gov.pl/D2026000117301.pdf",
)

GRASSLAND_RETENTION = Instrument(
    program="Ekoschemat „Retencjonowanie wody na TUZ” (łąki i pastwiska)",
    title="Ekoschemat za zatrzymanie wody na łące",
    rate="245,98 zł/ha (stawka z 2025 r.; zaliczka na 2026 r.: 260,69 zł/ha)",
    cap=None,
    applicant="rolnik z łąką lub pastwiskiem, we wniosku obszarowym",
    conditions=(
        "Trzeba już mieć pakiet przyrodniczy na tej łące.",
        "Woda musi utrzymywać się co najmniej 12 dni między 1 maja a 30 września "
        "(wysycenie gleby co najmniej 80%).",
        "Zalanie potwierdza IUNG (Instytut Uprawy Nawożenia i Gleboznawstwa).",
        "Według ARiMR na cały kraj przeznaczono ok. 85 mln zł (kwoty nie potwierdziliśmy).",
    ),
    source_url="https://www.gov.pl/web/arimr/retencjonowanie-wody-na-trwalych-uzytkach-zielonych-2025",
)

# Regional (urząd marszałkowski) grants for open ponds on farmland, by voivodeship.
# Area limits in m²; see docs/knowledge-base/nabory-dotacji.md.
REGIONAL_PONDS: dict[str, tuple[Instrument, int, int]] = {
    "wielkopolskie": (
        Instrument(
            program="Samorząd województwa wielkopolskiego",
            title="Dotacja województwa do stawu małej retencji",
            rate="75 tys. zł/ha za budowę (30 tys. zł/ha za renowację)",
            cap=None,
            applicant="właściciel gruntu rolnego w województwie wielkopolskim",
            conditions=(
                "Staw od 0,3 do 2 ha.",
                "Wniosek do 30 listopada roku przed budową (na budowę w 2027 r. – do "
                "30.11.2026; termin podaje prasa branżowa, potwierdź w urzędzie marszałkowskim).",
            ),
            source_url="https://www.umww.pl/umowy-o-wartosci-12-mln-zl-na-18-zbiornikow-malej-retencji",
        ),
        3_000,
        20_000,
    ),
    "kujawsko-pomorskie": (
        Instrument(
            program="Samorząd województwa kujawsko-pomorskiego",
            title="Dotacja województwa do stawu na gruncie rolnym",
            rate="75% kosztów (wkład własny 25%)",
            cap="do 100 tys. zł",
            applicant="właściciel gruntu rolnego w województwie kujawsko-pomorskim",
            conditions=(
                "Staw od 0,1 do 1 ha, do 3 m głębokości.",
                "Wniosek do 31 marca roku, w którym staw powstaje.",
            ),
            source_url="https://wodnesprawy.pl/mala-retencja-dla-rolnikow-dotacje-2026/",
        ),
        1_000,
        10_000,
    ),
    "małopolskie": (
        Instrument(
            program="Samorząd województwa małopolskiego",
            title="Dotacja województwa do stawu na gruncie rolnym",
            rate="80% kosztów",
            cap="do 50 tys. zł",
            applicant="właściciel gruntu rolnego w województwie małopolskim",
            conditions=(
                "Staw od 100 do 10 000 m², do celów rolniczych (nie staw rybny).",
                "W 2026 r. nabór trwał od 2 do 30 stycznia; kolejny prawdopodobnie w styczniu "
                "2027 r. (termin niepotwierdzony).",
            ),
            source_url="https://wodnesprawy.pl/mala-retencja-dla-rolnikow-dotacje-2026/",
        ),
        100,
        10_000,
    ),
}

CATALOGUE: dict[str, Instrument] = {
    "windbreak": WINDBREAK,
    "closed_tank": CLOSED_TANK,
    "weir_pilot": WEIR_PILOT,
    "water_company_grant": WATER_COMPANY_GRANT,
    "state_weirs": STATE_WEIRS,
    "carbon_farming": CARBON_FARMING,
    "grassland_retention": GRASSLAND_RETENTION,
    **{f"regional_pond_{k}": v[0] for k, v in REGIONAL_PONDS.items()},
}


# --------------------------------------------------------------------------- helpers


def _num(v: float, nd: int = 0) -> str:
    """Polish number: decimal comma, non-breaking space as thousands separator."""
    return f"{v:,.{nd}f}".replace(",", " ").replace(".", ",")


def _pln(v: float) -> str:
    return f"{_num(v)} zł"


def _round_pln(v: float) -> float:
    return float(round(v / 10) * 10)


def _item(
    ins: Instrument,
    status: FundingStatus,
    reason: str,
    *,
    title: str | None = None,
    estimate_pln: float | None = None,
    estimate_note: str | None = None,
    estimate_period: EstimatePeriod | None = None,
    extra_conditions: tuple[str, ...] = (),
) -> Funding:
    return Funding(
        program=ins.program,
        title=title or ins.title,
        status=status,
        reason=reason,
        rate=ins.rate,
        cap=ins.cap,
        estimate_pln=estimate_pln,
        estimate_note=estimate_note,
        estimate_period=estimate_period,
        applicant=ins.applicant,
        conditions=[*extra_conditions, *ins.conditions],
        source_url=ins.source_url,
        as_of=AS_OF,
    )


NaturaState = Literal["in_site", "outside", "unknown"]


def natura_state(raw: Any) -> tuple[NaturaState, str]:
    """Reads the `natura2000` raw block; anything missing or unchecked counts as unknown."""
    if not isinstance(raw, dict) or not raw.get("checked") or raw.get("error"):
        return "unknown", ""
    if not raw.get("in_site"):
        return "outside", ""
    names = [
        f"{s.get('name')} ({s.get('code')})"
        for s in raw.get("sites") or []
        if isinstance(s, dict) and s.get("name")
    ]
    return "in_site", ", ".join(names)


# --------------------------------------------------------------------------- per action kind


def windbreak_funding(
    length_m: float, mean_slope_deg: float | None, crop: str, in_own_parcel: bool = True
) -> list[Funding]:
    """I.10.12 for a strip of `length_m` metres, assuming ASSUMED_STRIP_WIDTH_M width."""
    if length_m <= 0:
        return []
    ins = WINDBREAK
    width = ASSUMED_STRIP_WIDTH_M
    area_ha = length_m * width / 10_000
    steep = mean_slope_deg is not None and mean_slope_deg > WINDBREAK_STEEP_SLOPE_DEG
    rate = WINDBREAK_RATE_STEEP_PLN_HA if steep else WINDBREAK_RATE_PLN_HA
    area_nd = 3 if area_ha < WINDBREAK_MIN_AREA_HA else 2
    area_txt = f"{_num(area_ha, area_nd)} ha"
    strip = f"pas ok. {_num(length_m)} m długości i {_num(width)} m szerokości"

    if crop == "grassland":
        return [
            _item(
                ins,
                "check",
                "Dopłata obejmuje tylko grunty orne, a dla tej działki wybrano łąkę lub "
                "pastwisko. Sprawdź, czy pas stanie na gruncie ornym.",
            )
        ]
    if not in_own_parcel:
        return [
            _item(
                ins,
                "check",
                "Pas leży poza twoją działką. Wniosek może złożyć tylko właściciel gruntu, "
                "na którym rosną drzewa.",
            )
        ]
    if area_ha < WINDBREAK_MIN_AREA_HA:
        need_m = ceil(WINDBREAK_MIN_AREA_HA * 10_000 / length_m)
        return [
            _item(
                ins,
                "check",
                f"Zakładamy {strip}. Taki pas ma tylko {area_txt}, a dopłata wymaga co "
                f"najmniej {_num(WINDBREAK_MIN_AREA_HA, 1)} ha. Pas musiałby mieć ok. "
                f"{_num(need_m)} m szerokości albo być dłuższy.",
            )
        ]

    setup = area_ha * rate
    premium = area_ha * WINDBREAK_PREMIUM_PLN_HA_YEAR * WINDBREAK_PREMIUM_YEARS
    lo, hi = (round(area_ha * n) for n in WINDBREAK_TREES_PER_HA)
    slope_txt = (
        f"Średni spadek działki to {_num(mean_slope_deg or 0, 1)}°, więc liczymy wyższą stawkę "
        "za założenie."
        if steep
        else ""
    )
    reason = (
        f"Zakładamy {strip}. To ok. {area_txt} gruntu ornego, więcej niż wymagane "
        f"{_num(WINDBREAK_MIN_AREA_HA, 1)} ha. Warunek: musisz być właścicielem gruntu "
        "(dzierżawca nie złoży wniosku). "
        f"{slope_txt}"
    ).strip()
    if mean_slope_deg is None:
        slope_note = " Spadku działki nie znamy, więc liczymy stawkę podstawową."
    else:
        slope_note = ""
    note = (
        f"Razem za założenie i 5 lat pielęgnacji. Założenie: {strip} ({area_txt}); "
        "szerokość pasa to nasze przyjęcie. "
        f"Założenie zadrzewienia: {area_txt} × {_pln(rate)}/ha = {_pln(setup)}. "
        f"Premia: {area_txt} × {_pln(WINDBREAK_PREMIUM_PLN_HA_YEAR)}/ha × "
        f"{WINDBREAK_PREMIUM_YEARS} lat = {_pln(premium)}. Bez stawek za ochronę sadzonek. "
        f"Potrzeba ok. {_num(lo)}–{_num(hi)} sadzonek.{slope_note}"
    )
    return [
        _item(
            ins,
            "likely",
            reason,
            estimate_pln=_round_pln(setup + premium),
            estimate_note=note,
            estimate_period="total",
        )
    ]


def _voivodeship_key(name: str | None) -> str:
    return (name or "").strip().lower().removeprefix("województwo ").strip()


def pond_funding(
    in_own_parcel: bool,
    on_parcel_number: str | None = None,
    voivodeship: str | None = None,
    area_m2: float | None = None,
) -> list[Funding]:
    """I.10.4 does not fund open ponds; some voivodeships do (urząd marszałkowski)."""
    regional = REGIONAL_PONDS.get(_voivodeship_key(voivodeship))
    reason = (
        "W programie I.10.4 (ARiMR) otwarte zbiorniki w polu nie są wymienione. Dopłata dotyczy "
        "tylko zamkniętych zbiorników na deszczówkę, np. przy budynkach, gdzie wodę zbiera dach."
    )
    if regional:
        reason += " Dotację do stawu daje jednak twój urząd marszałkowski – patrz niżej."
    else:
        reason += (
            " Dotacje do stawów na polu dają niektóre urzędy marszałkowskie (np. wielkopolski, "
            "kujawsko-pomorski, małopolski); w twoim województwie takiej nie znaleźliśmy – "
            "zapytaj w urzędzie marszałkowskim lub ośrodku doradztwa rolniczego."
        )
    if not in_own_parcel:
        where = f" {on_parcel_number}" if on_parcel_number else ""
        reason += (
            f" To miejsce leży na działce sąsiada{where}. Wspólna inwestycja nie podnosi stawki: "
            "w I.10.4 stawka 80% dla grupy rolników dotyczy tylko maszyn i urządzeń."
        )
    items = [_item(CLOSED_TANK, "unavailable", reason)]
    if regional:
        ins, min_m2, max_m2 = regional
        owner = (
            "Wniosek składa właściciel gruntu"
            + ("" if in_own_parcel else f" – tu sąsiad z działki {on_parcel_number or ''}".rstrip())
            + "."
        )
        if area_m2 is not None and not (min_m2 <= area_m2 <= max_m2):
            size = (
                f" Ten zbiornik ma ok. {_num(area_m2)} m², a program wymaga od "
                f"{_num(min_m2)} do {_num(max_m2)} m² – trzeba by go powiększyć lub zmniejszyć."
            )
        else:
            size = ""
        items.append(
            _item(
                ins,
                "check",
                "Samorząd twojego województwa dopłaca do stawów małej retencji na gruntach "
                f"rolnych. {owner}{size} Nabory i zasady zmieniają się co roku – sprawdź "
                "aktualne ogłoszenie urzędu marszałkowskiego.",
            )
        )
    return items


def _pilot_status(natura: Any, *, what: str) -> tuple[FundingStatus, str]:
    state, sites = natura_state(natura)
    base = (
        f"{what} może sfinansować spółka wodna w pilotażu I.10.16 C. Nie wiemy, czy działa tu "
        "spółka wodna ani jak duży jest obszar odwadniany wspólnymi rowami (obiekt "
        "melioracyjny), dlatego to do sprawdzenia."
    )
    if state == "in_site":
        return (
            "check",
            "Działka leży w obszarze Natura 2000"
            + (f" ({sites})" if sites else "")
            + ". Pilotaż I.10.16 C obejmuje tylko obiekty melioracyjne poza Natura 2000, więc "
            "ten rów prawdopodobnie się nie kwalifikuje. Potwierdź w spółce wodnej, czy cały "
            "obiekt melioracyjny leży w tym obszarze.",
        )
    if state == "outside":
        return "check", base + (
            " Działka leży poza obszarami Natura 2000. Obiekt melioracyjny jest jednak większy "
            "niż działka, więc spółka wodna musi to potwierdzić dla całego obiektu."
        )
    return "check", base + " Nie sprawdziliśmy, czy działka leży w obszarze Natura 2000."


def weir_funding(natural: bool, natura: Any = None) -> list[Funding]:
    if natural:
        return [
            _item(
                STATE_WEIRS,
                "check",
                "Pilotaż zastawek I.10.16 C dotyczy tylko rowów i drenów, nie cieków naturalnych. "
                "Ciekiem zarządzają Wody Polskie i to one budują na nich zastawki – zapytaj "
                "w zarządzie zlewni, czy mogą tu ją zaplanować.",
            )
        ]
    status, reason = _pilot_status(natura, what="Zastawkę na rowie")
    return [_item(WEIR_PILOT, status, reason)]


def drainage_funding(natura: Any = None) -> list[Funding]:
    status, reason = _pilot_status(natura, what="Regulatory odpływu na rowach i drenach")
    return [
        _item(WEIR_PILOT, status, reason, title="Pilotaż odpływu sterowanego dla spółek wodnych"),
        _item(
            WATER_COMPANY_GRANT,
            "check",
            "Rów utrzymuje właściciel gruntu, który ma z niego korzyść, albo spółka wodna. "
            "Spółka wodna może dostać na to dotację z budżetu państwa przez wojewodę. Zapytaj, "
            "czy przy twoich rowach działa spółka wodna.",
        ),
    ]


def soil_funding(action_id: str, crop: str, area_ha: float) -> list[Funding]:
    """Carbon-farming eco-scheme for catch crops on arable land (action S1 only).

    Status stays `check`: only the 2026 advance rate is official (final rates may differ), and
    we cannot see whether the farmer already declares catch crops.
    """
    if action_id != "S1" or crop == "grassland" or area_ha <= 0:
        return []
    estimate = _round_pln(area_ha * CATCH_CROP_PLN_HA)
    return [
        _item(
            CARBON_FARMING,
            "check",
            "Międzyplon na gruncie ornym to jedna z praktyk ekoschematu „Rolnictwo węglowe”. "
            "Stawkę zaliczkową na 2026 r. podaje rozporządzenie, a warunki sprawdź we wniosku o "
            "dopłaty bezpośrednie. Jeśli już zgłaszasz międzyplon, to nie jest dodatkowa dopłata.",
            estimate_pln=estimate,
            estimate_note=(
                f"Międzyplon na całej działce: {_num(area_ha, 2)} ha × "
                f"{_num(CATCH_CROP_PLN_HA, 2)} zł/ha (stawka zaliczkowa na 2026 r.) = "
                f"{_pln(estimate)} "
                "za rok. Nie dodajemy stawki za uprawę uproszczoną."
            ),
            estimate_period="per_year",
        )
    ]


def depression_funding(crop: str) -> list[Funding]:
    """Grassland water-retention eco-scheme; arable land has no matching instrument."""
    if crop != "grassland":
        return []
    return [
        _item(
            GRASSLAND_RETENTION,
            "check",
            "Na łące zatrzymanie wody w obniżeniach może dać dopłatę z ekoschematu. Warunek: "
            "masz już pakiet przyrodniczy na tej łące, a woda stoi wystarczająco długo. Tego "
            "nie widzimy w danych.",
        )
    ]


def total_estimate(items: list[Funding]) -> float:
    """Sum of `likely` estimates that cover the whole programme period.

    Yearly amounts are left out so the headline never mixes one-off and per-year money.
    """
    return sum(
        i.estimate_pln or 0.0
        for i in items
        if i.status == "likely" and i.estimate_period != "per_year"
    )
