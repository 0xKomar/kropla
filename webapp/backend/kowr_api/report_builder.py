"""Turns the raw analysis numbers (`parcel_report.py`) into the farmer-facing `ParcelReport`.

Rules for every text a farmer sees (title, text, where, benefit, reason):
  * conclusion first: what it means and what to do;
  * numbers a farmer can feel: m³ as 10 m³ water tankers or as rain on hectares, areas in ha and
    in % of the parcel, distances in metres, wind directions in words;
  * no jargon: formulas, model names and raw numbers go only to `why` (Skąd to wiemy?).
"""

from datetime import date, datetime
from typing import Any, cast

from pydantic import ValidationError

from kowr_api import funding
from kowr_api.report_models import (
    Action,
    Backwater,
    BackwaterParcel,
    Crop,
    CropCode,
    CropOption,
    DeficitCause,
    Economics,
    Explanation,
    Fact,
    Feature,
    FeatureCollection,
    Finding,
    Geometry,
    LayerGroup,
    LayerStyle,
    Level,
    MapLayer,
    MeasureMoney,
    ParcelReport,
    ParcelSummary,
    Partner,
    PartnerKind,
    RegionalSwi,
    RegionalSwiAvailable,
    RegionalSwiUnavailable,
    Risk,
    RiskKind,
    SeasonMoney,
    SeasonRating,
    SeasonWater,
    SoilInfo,
    Source,
    Tone,
    WaterHistory,
    WaterNow,
)

Raw = dict[str, Any]

# --------------------------------------------------------------------------- vocabulary

CROPS: dict[CropCode, tuple[str, str]] = {
    # code: (label, genitive used in sentences)
    "winter_wheat": ("Pszenica ozima", "pszenicy ozimej"),
    "winter_rapeseed": ("Rzepak ozimy", "rzepaku ozimego"),
    "winter_rye": ("Żyto ozime", "żyta ozimego"),
    "winter_triticale": ("Pszenżyto ozime", "pszenżyta ozimego"),
    "spring_barley": ("Jęczmień jary", "jęczmienia jarego"),
    "oats": ("Owies", "owsa"),
    "maize": ("Kukurydza", "kukurydzy"),
    "potato": ("Ziemniaki", "ziemniaków"),
    "sugar_beet": ("Buraki cukrowe", "buraków cukrowych"),
    "grassland": ("Łąka lub pastwisko", "łąki"),
}

MONTHS_GEN = [
    "",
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
]
DIR_FROM = [
    "z północy",
    "z północnego wschodu",
    "ze wschodu",
    "z południowego wschodu",
    "z południa",
    "z południowego zachodu",
    "z zachodu",
    "z północnego zachodu",
]
DIR_SIDE = [
    "północnej",
    "północno-wschodniej",
    "wschodniej",
    "południowo-wschodniej",
    "południowej",
    "południowo-zachodniej",
    "zachodniej",
    "północno-zachodniej",
]
# common soil-map soil type codes (best effort; the map uses many sub-codes)
SOIL_TYPES = {
    "A": "gleba bielicowa lub płowa",
    "B": "gleba brunatna",
    "Bw": "gleba brunatna wyługowana",
    "Bk": "gleba brunatna kwaśna",
    "C": "czarnoziem",
    "Cz": "czarnoziem",
    "Cd": "czarnoziem zdegradowany",
    "Cw": "czarnoziem wyługowany",
    "D": "czarna ziemia",
    "Dz": "czarna ziemia zdegradowana",
    "F": "mada",
    "Fm": "mada",
    "G": "gleba glejowa",
    "M": "gleba murszowa",
    "E": "gleba murszowo-mineralna",
    "R": "rędzina",
    "T": "gleba torfowa",
}
RATING_PL: dict[str, str] = {
    "wet": "wilgotny",
    "normal": "przeciętny",
    "dry": "suchy",
    "very_dry": "bardzo suchy",
}
SOURCE_USE = {
    "parcel geometry": "granice i powierzchnia działki",
    "terrain": "spływ wody, zagłębienia, miejsca na zbiornik, erozja",
    "terrain_overview": "pogląd ukształtowania terenu w siatce 5 m",
    "roads, ditches, forest, buildings": "drogi, rowy, cieki, lasy, budynki i ich zarządcy",
    "water history": "opady i parowanie w ostatnich 10 sezonach",
    "wind": "kierunek i siła wiatru w okresie wegetacji",
    "soil complex": "rodzaj gleby (kompleks przydatności rolniczej)",
    "soil water capacity": "ile wody zatrzymuje gleba (kontrola)",
    "regional soil water capacity": "regionalny szacunek pojemności wodnej gleby",
}
TANKER_M3 = 10.0


def crop_list() -> list[Crop]:
    return [Crop(code=c, label=label) for c, (label, _) in CROPS.items()]


# --------------------------------------------------------------------------- formatting


def num(v: float, nd: int = 0) -> str:
    """Polish number: decimal comma, non-breaking space as thousands separator."""
    s = f"{v:,.{nd}f}"
    return s.replace(",", " ").replace(".", ",")


def nice(v: float) -> float:
    """Round to what a person would say: 7, 45, 520, 1 200."""
    a = abs(v)
    if a < 10:
        return round(v)
    if a < 100:
        return round(v / 5) * 5
    if a < 1000:
        return round(v / 10) * 10
    return round(v / 100) * 100


def m3(v: float) -> str:
    return f"ok. {num(nice(v))} m³"


def plural(n: int, one: str, few: str, many: str) -> str:
    if n == 1:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def tankers(v: float) -> str:
    n = max(1, round(v / TANKER_M3))
    return f"{num(n)} {plural(n, 'beczkowóz', 'beczkowozy', 'beczkowozów')} po 10 m³"


def rain_on(v: float) -> str:
    """m³ as 'tyle, ile spada na X ha przy deszczu 10 mm' (10 mm on 1 ha = 100 m³)."""
    ha_ = v / 100.0
    if ha_ < 1:
        return f"tyle, ile spada na {num(nice(ha_ * 1e4))} m² przy deszczu 10 mm"
    return f"tyle, ile spada na {num(ha_, 1 if ha_ < 10 else 0)} ha przy deszczu 10 mm"


def ha(v: float) -> str:
    if v < 0.1:
        return f"ok. {num(nice(v * 1e4))} m²"
    if v < 1:
        return f"{num(v, 2)} ha"
    if v < 20:
        return f"{num(v, 1)} ha"
    return f"{num(round(v))} ha"


def pct(v: float) -> str:
    return f"{num(v, 0 if v >= 1 or v == 0 else 1)}%"


def metres(v: float) -> str:
    return f"ok. {num(nice(v))} m"


def mm(v: float) -> str:
    return f"{num(v, 0)} mm"


def sector8(deg: float) -> int:
    return int((deg % 360) / 45 + 0.5) % 8


def date_pl(d: date) -> str:
    return f"{d.day} {MONTHS_GEN[d.month]} {d.year}"


def day_month(dd_mm: str) -> str:
    """'01-03' (day-month) -> '1 marca'."""
    try:
        d, m = (int(x) for x in dd_mm.split("-"))
        return f"{d} {MONTHS_GEN[m]}"
    except (ValueError, IndexError):
        return dd_mm


def years_pl(ys: list[int]) -> str:
    s = [str(y) for y in ys]
    return s[0] if len(s) == 1 else ", ".join(s[:-1]) + " i " + s[-1]


def fact(label: str, value: str) -> Fact:
    return Fact(label=label, value=value)


def explain(summary: str, facts: list[Fact], method: str, sources: list[str]) -> Explanation:
    return Explanation(summary=summary, facts=facts, method=method, source_ids=sources)


# --------------------------------------------------------------------------- raw access


def g(d: Any, *path: str | int, default: Any = None) -> Any:
    cur = d
    for k in path:
        if isinstance(cur, dict) and isinstance(k, str):
            cur = cur.get(k)
        elif isinstance(cur, list) and isinstance(k, int) and -len(cur) <= k < len(cur):
            cur = cur[k]
        else:
            return default
        if cur is None:
            return default
    return cur


def f(d: Any, *path: str | int, default: float = 0.0) -> float:
    v = g(d, *path)
    try:
        return float(v) if v is not None else default
    except (TypeError, ValueError):
        return default


ALLOWED_GEOMS = {"Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"}


def geometry(raw_geom: Any) -> list[Geometry]:
    """GeoJSON geometry dict -> contract geometries (GeometryCollections are split)."""
    if not isinstance(raw_geom, dict):
        return []
    t = raw_geom.get("type")
    if t == "GeometryCollection":
        out: list[Geometry] = []
        for part in raw_geom.get("geometries", []):
            out.extend(geometry(part))
        return out
    if t in ALLOWED_GEOMS and raw_geom.get("coordinates"):
        return [Geometry.model_validate({"type": t, "coordinates": raw_geom["coordinates"]})]
    return []


def point(lonlat: Any) -> Geometry | None:
    if isinstance(lonlat, list | tuple) and len(lonlat) == 2:
        return Geometry(type="Point", coordinates=[float(lonlat[0]), float(lonlat[1])])
    return None


Scalar = str | float | int | bool | None


def clean_props(p: Any) -> dict[str, Scalar]:
    if not isinstance(p, dict):
        return {}
    out: dict[str, Scalar] = {}
    for k, v in p.items():
        out[str(k)] = v if isinstance(v, str | int | float | bool) or v is None else str(v)
    return out


def collection(raw_fc: Any) -> FeatureCollection:
    feats: list[Feature] = []
    for feat in g(raw_fc, "features", default=[]):
        for geom in geometry(g(feat, "geometry")):
            feats.append(Feature(geometry=geom, properties=clean_props(g(feat, "properties"))))
    return FeatureCollection(features=feats)


# --------------------------------------------------------------------------- context


class Ctx:
    """Values derived once from the raw JSON and shared by all sections."""

    def __init__(self, raw: Raw) -> None:
        self.raw = raw
        self.overview = raw.get("terrain_mode") == "overview"
        self.crop = cast(CropCode, raw.get("crop", "winter_wheat"))
        self.crop_gen = CROPS[self.crop][1]
        self.analysis_date = date.fromisoformat(str(raw.get("analysis_date")))
        self.parcel = raw.get("parcel", {})
        self.area_ha = f(raw, "parcel", "area_ha")
        self.number = str(g(raw, "parcel", "number", default=""))
        self.terrain = raw.get("terrain", {})
        self.storm = g(raw, "terrain", "storm_runoff_mm_CN78", default={})
        self.runoff35_mm = f(self.storm, "35mm", default=4.6)
        self.water = raw.get("water", {})
        self.risk = raw.get("risk", {})
        self.soil = raw.get("soil", {})
        self.objects: list[Raw] = raw.get("bdot_objects", [])
        self.source_ids = {s.get("id") for s in raw.get("sources", [])}
        if g(raw, "economics", "status") == "available":
            self.source_ids.add("gus_bdl")
        self.nmt_ids = [
            str(s["id"]) for s in raw.get("sources", []) if str(s["id"]).startswith("nmt")
        ]
        self.seasons: list[Raw] = g(self.water, "seasons", default=[])
        self.dry = [s for s in self.seasons if s.get("rating") in ("dry", "very_dry")]
        self.partners: dict[str, Partner] = {}
        self.kept: dict[str, float] = {}  # action id -> m³ of water it holds

    def src(self, *ids: str) -> list[str]:
        out: list[str] = []
        for i in ids:
            if i == "nmt":
                out.extend(self.nmt_ids)
            elif i in self.source_ids:
                out.append(i)
        return out


# --------------------------------------------------------------------------- partners


def neighbour_partner(ctx: Ctx, parcel_id: str, reason: str, action_id: str | None) -> str:
    pid = f"N-{parcel_id.rsplit('.', 1)[-1]}"
    geom = None
    for n in g(ctx.raw, "neighbours", default=[]):
        if n.get("id") == parcel_id:
            gs = geometry(n.get("geometry"))
            geom = gs[0] if gs else None
    old = ctx.partners.get(pid)
    actions = list(old.action_ids) if old else []
    if action_id and action_id not in actions:
        actions.append(action_id)
    ctx.partners[pid] = Partner(
        id=pid,
        kind="neighbour",
        name=f"Właściciel działki {parcel_id.rsplit('.', 1)[-1]}",
        parcel_id=parcel_id,
        reason=old.reason if old else reason,
        action_ids=actions,
        geometry=geom,
    )
    return pid


def add_partner(
    ctx: Ctx, pid: str, kind: PartnerKind, name: str, reason: str, action_ids: list[str]
) -> str:
    old = ctx.partners.get(pid)
    acts = sorted(set((list(old.action_ids) if old else []) + action_ids))
    ctx.partners[pid] = Partner(
        id=pid, kind=kind, name=name, reason=old.reason if old else reason, action_ids=acts
    )
    return pid


def water_partner(ctx: Ctx, kind: str, action_ids: list[str]) -> str:
    if kind == "ditch":
        return add_partner(
            ctx,
            "WP",
            "water_authority",
            "Spółka wodna lub Wody Polskie (zarządca rowów)",
            "Rowy melioracyjne mają zarządcę – spółkę wodną albo Wody Polskie. Każda zmiana "
            "na rowie (zastawka, odpływ sterowany) wymaga ich zgody, a ich konserwacja decyduje, "
            "jak szybko woda ucieka z okolicy.",
            action_ids,
        )
    return add_partner(
        ctx,
        "WP",
        "water_authority",
        "Wody Polskie – zarząd zlewni",
        "Ciekami naturalnymi (strumieniami, rzekami) zarządzają Wody Polskie. Piętrzenie wody "
        "na cieku wymaga pozwolenia wodnoprawnego.",
        action_ids,
    )


ROAD_MANAGERS: dict[str, tuple[str, str]] = {
    "gminna": ("R-G", "Zarząd drogi gminnej{commune}"),
    "powiatowa": ("R-P", "Zarząd dróg powiatowych{county}"),
    "wojewódzka": ("R-W", "Zarząd Dróg Wojewódzkich"),
    "krajowa": ("R-K", "GDDKiA – zarządca drogi krajowej"),
}


ROAD_ADJ = {
    "gminna": "gminną",
    "powiatowa": "powiatową",
    "wojewódzka": "wojewódzką",
    "krajowa": "krajową",
}


def road_partners(ctx: Ctx) -> None:
    for o in ctx.objects:
        if o.get("kind") != "road":
            continue
        manager = str(o.get("manager") or "")
        if manager not in ROAD_MANAGERS:
            continue
        crossings = int(f(o, "flow_crossings"))
        near = f(o, "distance_m") <= 30
        if crossings == 0 and not near:
            continue
        pid, name = ROAD_MANAGERS[manager]
        commune = g(ctx.parcel, "commune", default="")
        county = str(g(ctx.parcel, "county", default="")).replace("powiat ", "")
        name = name.format(
            commune=f" (urząd gminy {commune})" if commune else "",
            county=f" (powiat {county})" if county else "",
        )
        nr = o.get("road_number")
        adj = ROAD_ADJ.get(manager, manager)
        road = f"drogę {adj} nr {nr}" if nr else f"drogę {adj}"
        if crossings:
            reason = (
                f"Woda spływająca w okolicy działki przecina {road} w {crossings} "
                f"{plural(crossings, 'miejscu', 'miejscach', 'miejscach')}. Drożne przepusty "
                "i rowy przydrożne decydują, czy woda odpłynie, czy zaleje pole – a rów przy "
                "drodze można też wykorzystać do zatrzymania wody."
            )
        else:
            reason = (
                f"Działka graniczy z drogą ({road}). Rów i przepusty przy drodze wpływają na to, "
                "dokąd odpływa woda z pola."
            )
        add_partner(ctx, pid, "road_manager", name, reason, [])


def other_partners(ctx: Ctx, pond_ids_near_forest: list[str]) -> None:
    forest = [o for o in ctx.objects if o.get("kind") == "forest"]
    if forest and (min(f(o, "distance_m") for o in forest) <= 50 or pond_ids_near_forest):
        add_partner(
            ctx,
            "F",
            "forest",
            "Właściciel sąsiedniego lasu (często Lasy Państwowe – nadleśnictwo; "
            "własność niesprawdzona)",
            "Las przy działce osłania ją od wiatru i zatrzymuje wodę. Zbiornik lub pas zieleni na "
            "skraju lasu warto uzgodnić z jego właścicielem; może to być też las prywatny – "
            "sprawdź w ewidencji gruntów.",
            pond_ids_near_forest,
        )
    if any(o.get("kind") == "rail" for o in ctx.objects):
        add_partner(
            ctx,
            "K",
            "railway",
            "PKP Polskie Linie Kolejowe (jeśli to linia publiczna)",
            "W pobliżu biegnie linia kolejowa. Nasyp i rowy kolejowe zmieniają spływ wody; "
            "prace przy nich wymagają zgody zarządcy linii.",
            [],
        )


# --------------------------------------------------------------------------- actions

ActionDraft = tuple[float, dict[str, Any]]


def pond_actions(ctx: Ctx) -> list[ActionDraft]:
    out: list[ActionDraft] = []
    for p in ctx.raw.get("ponds", []):
        basin = {round(f(b, "dam_h_m"), 1): b for b in p.get("basin", [])}
        b15 = basin.get(1.5) or (p.get("basin") or [{}])[0]
        vol = f(b15, "volume_m3")
        area_m2 = f(b15, "area_m2")
        r35 = f(p, "storm_runoff_m3", "35mm")
        if vol < 20 and r35 < 20:
            continue
        kept = min(vol, r35) if vol > 0 else 0.0
        fill = 100 * r35 / vol if vol > 0 else 0.0
        own = bool(p.get("in_parcel"))
        into = bool(p.get("drains_into_parcel"))
        share_here = f(p, "parcel_share_draining_here_pct")
        on_parcel = str(p.get("on_parcel") or "")
        if not own and not on_parcel:
            continue
        on_number = str(p.get("on_parcel_number") or on_parcel.rsplit(".", 1)[-1])
        dist = f(p, "distance_to_parcel_m")
        near = [str(x) for x in p.get("near", [])]
        pid = str(p["id"])

        if own:
            where = "na twojej działce"
        else:
            where = f"na działce sąsiada {on_number}, {metres(dist)} od granicy twojej działki"
        if "droga" in near:
            where += ", przy drodze"
        if into:
            relation = ", zanim spłynie na twoje pole"
        elif share_here >= 5:
            relation = f"; trafia tu woda z {pct(share_here)} twojej działki"
        else:
            relation = ""
        benefit = f"może zatrzymać {m3(kept)} wody po ulewie 35 mm ({tankers(kept)}){relation}"
        if fill >= 100:
            fill_txt = (
                f"Po ulewie 35 mm dopłynie {m3(r35)}, więcej niż zmieści zbiornik – potrzebny "
                "przelew na nadmiar wody."
            )
        else:
            fill_txt = (
                f"Po ulewie 35 mm dopłynie {m3(r35)} – zbiornik wypełni się w ok. "
                f"{pct(nice(fill))}, przy większych ulewach bardziej."
            )
        permits = [
            "Zgłoszenie wodnoprawne do Wód Polskich (art. 394 Prawa wodnego) – staw do 5000 m² "
            "i do 3 m głębokości na własnym gruncie."
        ]
        if area_m2 > 5000:
            permits = ["Pozwolenie wodnoprawne (staw większy niż 5000 m²)."]
        if area_m2 > 1000:
            permits.append(
                "Przy powierzchni ponad 1000 m² także zgłoszenie budowlane w starostwie."
            )
        if not own:
            permits.append(f"Zgoda właściciela działki {on_number}.")
        permits.append("Wymagania potwierdź w Wodach Polskich i w starostwie przed pracami.")

        partner_ids: list[str] = []
        if not own and on_parcel:
            if into:
                reason = (
                    f"Na jego działce jest dobre miejsce na zbiornik {pid}: zbiera wodę z "
                    f"{ha(f(p, 'contributing_area_ha'))}, która dalej spływa na twoje pole. "
                    "Wspólny zbiornik zatrzyma wodę na suche dni i ograniczy zmywanie ziemi "
                    "u was obu."
                )
            elif share_here >= 5:
                reason = (
                    f"Woda z twojej działki spływa na jego grunt; zbiornik {pid} u niego zatrzyma "
                    "ją, zanim zaleje mu pole – to korzyść dla obu stron."
                )
            else:
                reason = (
                    f"Na jego działce jest dobre miejsce na zbiornik {pid} – zbiera wodę z "
                    f"{ha(f(p, 'contributing_area_ha'))} okolicznych pól. Wspólna inwestycja "
                    "z sąsiadem zatrzyma wodę w okolicy."
                )
            partner_ids.append(neighbour_partner(ctx, on_parcel, reason, pid))

        b_all = p.get("basin", [])
        facts = [
            fact(
                "Teren, z którego woda spływa w to miejsce",
                ha(f(p, "contributing_area_ha")),
            ),
            fact(
                "Pojemność przy grobli 1 / 1,5 / 2 m",
                " / ".join(num(nice(f(b, "volume_m3"))) for b in b_all) + " m³",
            ),
            fact("Powierzchnia wody przy grobli 1,5 m", f"{num(nice(area_m2))} m²"),
            fact(
                "Spływ po deszczu 20 / 35 / 50 mm",
                " / ".join(num(nice(f(p, "storm_runoff_m3", f"{s}mm"))) for s in (20, 35, 50))
                + " m³",
            ),
            fact("Wypełnienie po deszczu 35 mm (grobla 1,5 m)", pct(nice(fill))),
            fact("Spadek terenu w miejscu zbiornika", f"{num(f(p, 'local_slope_deg'), 1)}°"),
        ]
        if not own:
            facts.append(fact("Odległość od twojej działki", metres(dist)))
        draft = {
            "id": pid,
            "kind": "pond",
            "title": "Mały zbiornik na wodę z groblą 1,5 m",
            "where": where,
            "benefit": benefit,
            "effort": "high" if area_m2 > 1000 else "medium",
            "permits": permits,
            "funding": funding.pond_funding(
                own,
                None if own else on_number,
                str(g(ctx.raw, "parcel", "voivodeship", default="")),
                area_m2,
            ),
            "location": point(p.get("lonlat")),
            "in_own_parcel": own,
            "on_parcel_id": on_parcel or None,
            "partner_ids": partner_ids,
            "why": explain(
                f"W tym miejscu zbiega się woda z okolicy, teren jest łagodny i leży poza drogami, "
                f"budynkami, lasem i wodami. {fill_txt}",
                facts,
                "Model terenu NMT z wypełnieniem zagłębień (priority-flood) "
                "i kierunkami spływu D8; rowy i cieki z BDOT10k wpalone w teren. Spływ po deszczu: "
                f"metoda SCS-CN, CN {int(f(ctx.raw, 'scs_cn', default=78))} (uprawy rzędowe, gleby "
                "grupy B/C). Pojemność: komórki powyżej grobli niższe od jej korony, do 60 m od "
                "grobli, poza strefą wykluczoną.",
                ctx.src("nmt", "bdot10k", "uldk"),
            ),
            "layer_ids": ["ponds", "pond_basins", "flow"],
            "_near_forest": "las" in near,
        }
        # a pond that protects this parcel (upslope) or catches its runoff counts double
        score = kept * (2.0 if (own or into or share_here >= 5) else 1.0)
        ctx.kept[pid] = kept
        out.append((score, draft))
    return out


def weir_backwater(w: Raw, natural: bool, height_m: float) -> Backwater | None:
    b = w.get("backwater")
    if not isinstance(b, dict):
        return None
    neighbours = [
        BackwaterParcel(
            parcel_id=str(n["id"]),
            number=str(n.get("number") or n["id"]),
            length_m=f(n, "length_m"),
        )
        for n in b.get("neighbours", [])
        if n.get("id")
    ]
    unattributed = f(b, "unattributed_m")
    procedure = "permit" if natural else "consent" if neighbours or unattributed >= 5 else "none"
    lines = geometry({"type": "LineString", "coordinates": b.get("line") or []})
    return Backwater(
        height_m=height_m,
        length_m=f(b, "length_m"),
        own_m=f(b, "own_m"),
        neighbours=neighbours,
        unattributed_m=unattributed,
        procedure=procedure,
        natural_watercourse=natural,
        watercourse_name=str(w["name"]) if w.get("name") else None,
        line=lines[0] if lines else None,
    )


def weir_actions(ctx: Ctx) -> list[ActionDraft]:
    out: list[ActionDraft] = []
    weir_h = f(ctx.raw, "weir_height_m", default=0.6)
    for w in ctx.raw.get("weirs", []):
        storage = f(w, "storage_m3")
        if storage < 20:
            continue
        natural = w.get("watercourse") != "rów melioracyjny"
        wid = str(w["id"])
        name = f" „{w['name']}”" if w.get("name") else ""
        if bool(w.get("in_parcel")):
            where = f"na {'cieku' if natural else 'rowie'}{name} na twojej działce"
        else:
            where = (
                f"na {'cieku' if natural else 'rowie melioracyjnym'}{name}, "
                f"{metres(f(w, 'distance_to_parcel_m'))} od twojej działki"
            )
        permits = (
            [
                "Pozwolenie wodnoprawne (Wody Polskie) – piętrzenie wody na cieku naturalnym.",
                "Wymagania potwierdź w Wodach Polskich przed pracami.",
            ]
            if natural
            else [
                "Bez pozwolenia i zgłoszenia, jeśli spiętrzona woda zostaje na Twoim gruncie albo "
                "masz pisemną zgodę właścicieli gruntów, do których sięga (Prawo wodne, art. 395 "
                "pkt 11).",
                "Przebudowa rowu pod zastawkę: powiadomienie Wód Polskich przed robotami "
                "(art. 395a).",
                "Rów w systemie spółki wodnej: uzgodnij zastawkę ze spółką wodną.",
                "Rów, w którym woda płynie także w suszy, może być ciekiem naturalnym – wtedy "
                "potrzebne jest pozwolenie wodnoprawne.",
            ]
        )
        partner = water_partner(ctx, "stream" if natural else "ditch", [wid])
        backwater = weir_backwater(w, natural, weir_h)
        partner_ids = [partner]
        if backwater is not None and backwater.procedure == "consent":
            names = ", ".join(n.number for n in backwater.neighbours) or "sąsiednich"
            permits = [
                f"Spiętrzona woda sięga działek {names}: przed pracami potrzebna jest pisemna "
                "zgoda ich właścicieli (Prawo wodne, art. 395 pkt 11). Bez zgody – pozwolenie "
                "wodnoprawne.",
                *permits[1:],
            ]
            for n in backwater.neighbours:
                partner_ids.append(
                    neighbour_partner(
                        ctx,
                        n.parcel_id,
                        f"Zastawka {wid} spiętrzy wodę w rowie na ok. {metres(n.length_m)} na jego "
                        "działce – potrzebna jest jego pisemna zgoda.",
                        wid,
                    )
                )
        elif backwater is not None and backwater.procedure == "none":
            permits = [
                "Spiętrzona woda zostaje na Twoim gruncie: bez pozwolenia i bez zgłoszenia "
                "(Prawo wodne, art. 395 pkt 11).",
                *permits[1:],
            ]
        draft = {
            "id": wid,
            "kind": "weir",
            "backwater": backwater,
            "title": "Piętrzenie wody na cieku" if natural else "Zastawka na rowie",
            "where": where,
            "benefit": (
                f"zatrzyma {m3(storage)} wody w {'korycie' if natural else 'rowie'} zamiast "
                f"odpływu ({tankers(storage)}) i podniesie wodę w glebie przy brzegu"
            ),
            "effort": "medium" if natural else "low",
            "permits": permits,
            "funding": funding.weir_funding(natural, ctx.raw.get("natura2000")),
            "location": point(w.get("lonlat")),
            "in_own_parcel": bool(w.get("in_parcel")),
            "on_parcel_id": None,
            "partner_ids": list(dict.fromkeys(partner_ids)),
            "why": explain(
                f"Zastawka o wysokości {num(weir_h, 1)} m cofa wodę w górę "
                f"{'cieku' if natural else 'rowu'} na ok. {num(nice(f(w, 'backwater_m')))} m.",
                [
                    fact(
                        "Teren, z którego woda spływa do tego miejsca",
                        ha(f(w, "contributing_area_ha")),
                    ),
                    fact("Spadek dna", f"{num(f(w, 'bed_slope_pct'), 2)}%"),
                    fact("Długość cofki", metres(f(w, "backwater_m"))),
                    fact("Zatrzymana woda", m3(storage)),
                ],
                "Rowy i cieki z BDOT10k; spadek dna z modelu terenu (minimum w oknie 3 m, "
                "odcinek ±50 m). Pojemność cofki: przekrój trapezowy (dno 0,6 m, skarpy 1:1,5) "
                f"× połowa długości cofki przy piętrzeniu {num(weir_h, 1)} m.",
                ctx.src("bdot10k", "nmt"),
            ),
            "layer_ids": ["weirs", "weir_backwater", "watercourses"],
        }
        out.append((storage, draft))
    best = sorted(out, key=lambda t: -t[0])[:2]
    for storage, draft in best:
        ctx.kept[str(draft["id"])] = storage
    return best


def wind_words(deg: float) -> str:
    return DIR_FROM[sector8(deg)]


def windbreak_action(ctx: Ctx) -> ActionDraft | None:
    wb = ctx.raw.get("windbreak") or {}
    wind = ctx.raw.get("wind") or {}
    line = wb.get("line")
    if not line or not wind.get("stations"):
        return None
    deg = f(wind, "prevailing_from_deg")
    share = f(wb, "shelter_share_of_parcel_pct")
    stations = ", ".join(str(s) for s in wind.get("stations", [])) or "brak"
    years = wind.get("years") or []
    period = f"{years[0]}–{years[-1]}" if years else ""
    draft = {
        "id": "W",
        "kind": "windbreak",
        "title": "Pas drzew i krzewów od wiatru",
        "where": f"wzdłuż {DIR_SIDE[sector8(deg)]} granicy działki (od strony wiatru)",
        "benefit": (
            f"osłoni {'całą działkę' if share >= 95 else f'ok. {pct(nice(share))} działki'} "
            "przed wysuszającym wiatrem "
            f"{wind_words(deg)}; za pasem drzew gleba i rośliny tracą mniej wody"
        ),
        "effort": "medium",
        "permits": ["Na własnym gruncie bez pozwolenia."],
        "funding": funding.windbreak_funding(
            f(wb, "length_m"),
            g(ctx.risk, "slope_parcel_deg", "mean"),
            ctx.crop,
        ),
        "location": Geometry(type="LineString", coordinates=line),
        "in_own_parcel": True,
        "on_parcel_id": None,
        "partner_ids": [],
        "why": explain(
            "Pas drzew zmniejsza prędkość wiatru na odległość ok. 15 razy większą niż ich "
            "wysokość; tam wolniej wysycha gleba i mniej wody paruje z liści.",
            [
                fact(
                    "Wiatr, który najbardziej wysusza (kwiecień–lipiec)",
                    f"{wind_words(deg)} ({num(deg, 1)}°)",
                ),
                fact("Średnia prędkość wiatru", f"{num(f(wind, 'mean_speed_ms'), 1)} m/s"),
                fact("Przyjęta wysokość drzew", f"{num(f(wb, 'tree_height_m', default=10))} m"),
                fact("Zasięg osłony", metres(f(wb, "shelter_reach_m", default=150))),
                fact("Długość pasa", metres(f(wb, "length_m"))),
                fact("Stacje IMGW", f"{stations} ({period})"),
            ],
            "Róża wiatrów z pomiarów godzinowych IMGW (kwiecień–lipiec, 16 kierunków). Kierunek "
            "o największej energii wysuszającej (częstość × prędkość³). Pas po stronie "
            "nawietrznej, prostopadle do tego kierunku; strefa osłony 15 × wysokość drzew.",
            ctx.src("imgw_hourly"),
        ),
        "layer_ids": ["windbreak", "shelter"],
    }
    return (120.0 + 30.0 * len(ctx.dry), draft)


def depression_action(ctx: Ctx) -> ActionDraft | None:
    dep = g(ctx.terrain, "closed_depressions_in_parcel", default={})
    vol = f(dep, "volume_m3")
    if vol < 5:
        return None
    draft = {
        "id": "D",
        "kind": "depression",
        "title": "Zostaw wodzie naturalne obniżenia",
        "where": "w obniżeniach na twojej działce (mapa: „Gdzie stoi woda po deszczu”)",
        "benefit": (
            f"obniżenia mieszczą {m3(vol)} wody, która powoli wsiąka w glebę zamiast spływać; "
            "nie zasypuj ich i nie drenuj – można je obsiać trawą"
        ),
        "effort": "low",
        "permits": [],
        "funding": funding.depression_funding(ctx.crop),
        "location": None,
        "in_own_parcel": True,
        "on_parcel_id": None,
        "partner_ids": [],
        "why": explain(
            "W tych miejscach teren nie ma odpływu – woda zbiera się po deszczu.",
            [
                fact("Powierzchnia obniżeń", f"{num(nice(f(dep, 'cells_m2')))} m²"),
                fact("Pojemność", m3(vol)),
                fact("Największa głębokość", f"{num(f(dep, 'max_depth_m'), 2)} m"),
            ],
            "Zagłębienia bezodpływowe: różnica między modelem terenu po wypełnieniu zagłębień "
            "(priority-flood) a terenem rzeczywistym, z pominięciem wartości poniżej 2 cm.",
            ctx.src("nmt"),
        ),
        "layer_ids": ["risk_waterlogging", "depressions"],
    }
    return (vol * 0.5, draft)  # keeps what is already there: worth less than new storage


def soil_actions(ctx: Ctx) -> list[ActionDraft]:
    out: list[ActionDraft] = []
    ero = {} if ctx.overview else ctx.risk.get("erosion") or {}
    ero_share = f(ero, "share_pct")
    dry_share = 0.0 if ctx.overview else f(ctx.risk, "drying", "share_pct")
    gully = f(ero, "gully_length_m")
    if ero_share >= 5 or dry_share >= 5 or len(ctx.dry) >= 3:
        erosive = ero_share >= 5
        out.append(
            (
                350.0 if ero_share >= 20 else 200.0 if erosive else 100.0,
                {
                    "id": "S1",
                    "kind": "soil",
                    "title": (
                        "Uprawa w poprzek stoku, bez głębokiej orki, z międzyplonem"
                        if erosive
                        else "Więcej próchnicy w glebie: międzyplony i resztki pożniwne"
                    ),
                    "where": (
                        "na całej działce, szczególnie na stoku (mapa: „Ryzyko erozji”)"
                        if erosive
                        else "na całej działce"
                        if ctx.overview
                        else "na całej działce, szczególnie na wzniesieniach"
                    ),
                    "benefit": (
                        "gleba przyjmie więcej deszczu, a mniej wody i ziemi spłynie ze stoku"
                        if erosive
                        else "gleba zatrzyma więcej wody na suche tygodnie"
                    ),
                    "effort": "low",
                    "permits": [],
                    "funding": funding.soil_funding("S1", ctx.crop, ctx.area_ha),
                    "location": None,
                    "in_own_parcel": True,
                    "on_parcel_id": None,
                    "partner_ids": [],
                    "why": explain(
                        "Okryta i bogata w próchnicę gleba lepiej wchłania deszcz.",
                        [fact("Sezony z niedoborem wody (z 10)", str(len(ctx.dry)))],
                        "Bilans wody uprawy z ostatnich sezonów.",
                        ctx.src("imgw_daily"),
                    )
                    if ctx.overview
                    else explain(
                        "Okryta i bogata w próchnicę gleba lepiej wchłania deszcz; orka i rzędy "
                        "w poprzek stoku spowalniają spływ.",
                        [
                            fact("Część działki narażona na erozję", pct(ero_share)),
                            fact("Część działki, która najszybciej przesycha", pct(dry_share)),
                            fact("Sezony z niedoborem wody (z 10)", str(len(ctx.dry))),
                        ],
                        "Strefy z modelu terenu 1 m (spadek, powierzchnia spływu, wskaźnik "
                        "wilgotności TWI) i bilans wody z 10 sezonów.",
                        ctx.src("nmt", "imgw_daily"),
                    ),
                    "layer_ids": [] if ctx.overview else ["risk_erosion", "risk_drying"],
                },
            )
        )
    if gully >= 30:
        out.append(
            (
                260.0 if gully >= 80 else 160.0,
                {
                    "id": "S2",
                    "kind": "soil",
                    "title": "Pas trawy tam, gdzie spływa woda",
                    "where": f"wzdłuż linii spływu wody przez działkę ({metres(gully)})",
                    "benefit": (
                        "trawa zatrzyma ziemię wymywaną w ulewę i spowolni wodę, zanim wyżłobi "
                        "rynnę w polu"
                    ),
                    "effort": "low",
                    "permits": [],
                    "location": None,
                    "in_own_parcel": True,
                    "on_parcel_id": None,
                    "partner_ids": [],
                    "why": explain(
                        "Tędy po ulewie płynie skupiony strumień wody po spadku ponad 3°.",
                        [
                            fact("Długość linii spływu na działce", metres(gully)),
                            fact(
                                "Największy teren spływu nad linią",
                                ha(f(ero, "max_area_on_gully_ha")),
                            ),
                        ],
                        "Komórki modelu terenu, przez które spływa woda z co najmniej 0,3 ha, "
                        "na spadku co najmniej 3° (próg powstawania żłobin na glebach lessowych).",
                        ctx.src("nmt"),
                    ),
                    "layer_ids": ["risk_erosion", "flow"],
                },
            )
        )
    return out


def drainage_action(ctx: Ctx, have_weir: bool) -> ActionDraft | None:
    ditches = [o for o in ctx.objects if o.get("kind") == "ditch"]
    if not ditches:
        return None
    nearest = min(f(o, "distance_m") for o in ditches)
    partner = water_partner(ctx, "ditch", ["R"])
    return (
        60.0 if have_weir else 90.0,
        {
            "id": "R",
            "kind": "drainage",
            "title": "Odpływ sterowany z rowów i drenów",
            "where": f"na rowach melioracyjnych przy działce (najbliższy {metres(nearest)})",
            "benefit": (
                "wiosną woda zostaje w polu zamiast odpływać rowem; "
                "nie pogłębiaj rowów bez potrzeby"
            ),
            "effort": "medium",
            "permits": [
                "Hamowanie odpływu z rowów i drenów bez pozwolenia, jeśli woda zostaje na Twoim "
                "gruncie albo masz pisemną zgodę sąsiadów (Prawo wodne, art. 395 pkt 11–12).",
                "Przebudowa rowu lub drenów: powiadomienie Wód Polskich przed robotami "
                "(art. 395a).",
                "Rów w systemie spółki wodnej: uzgodnij zmiany ze spółką wodną.",
            ],
            "funding": funding.drainage_funding(ctx.raw.get("natura2000")),
            "location": None,
            "in_own_parcel": False,
            "on_parcel_id": None,
            "partner_ids": [partner],
            "why": explain(
                "Rowy szybko odprowadzają wodę z wiosennych roztopów; zamknięcie odpływu zastawką "
                "lub studzienką z regulacją zatrzymuje ją w glebie.",
                [
                    fact("Rowy w promieniu analizy", str(len(ditches))),
                    fact("Najbliższy rów", metres(nearest)),
                ],
                "Rowy melioracyjne z BDOT10k w promieniu 150 m od działki.",
                ctx.src("bdot10k"),
            ),
            "layer_ids": ["watercourses"],
        },
    )


def assessment_unavailable_reason(ctx: Ctx) -> str | None:
    water = ctx.water
    if water.get("reason") == "processing":
        return "Bilans wody jeszcze się liczy. Pokazujemy dostępne dane o terenie."
    if water.get("status") != "available" or not ctx.seasons:
        return "Brakuje danych pogodowych potrzebnych do oceny niedoboru wody."
    if water.get("omitted_season_years"):
        return "Brakuje danych pogodowych do obliczenia części sezonów."
    # The ten whole seasons carry the assessment. A missing or older state on the analysis date
    # (IMGW publishes with a delay; the winter balance restarts on 1 November) only removes the
    # 'now' conclusion and is named in the limitations.
    return None


def water_now_limitation(ctx: Ctx) -> str | None:
    current = g(ctx.water, "current", default=None) or {}
    until = ctx.water.get("data_until")
    if current.get("date") == ctx.analysis_date.isoformat():
        return None
    if current.get("date"):
        day = date_pl(date.fromisoformat(str(current["date"])))
        return (
            f"Stan wody w glebie podajemy na {day}: dane pogodowe IMGW nie obejmują jeszcze "
            "wybranego dnia."
        )
    if until:
        day = date_pl(date.fromisoformat(str(until)))
        return (
            f"Dane pogodowe IMGW kończą się {day}, więc nie oceniamy wody w glebie na wybrany "
            "dzień. Ocena i zalecenia opierają się na 10 pełnych sezonach."
        )
    return None


def build_actions(ctx: Ctx) -> list[Action]:
    if assessment_unavailable_reason(ctx) is not None:
        return []
    drafts: list[ActionDraft] = []
    if not ctx.overview:
        drafts += pond_actions(ctx)
        weirs = weir_actions(ctx)
        drafts += weirs
        for opt in (
            windbreak_action(ctx),
            depression_action(ctx),
            drainage_action(ctx, bool(weirs)),
        ):
            if opt:
                drafts.append(opt)
    drafts += soil_actions(ctx)
    drafts.sort(key=lambda t: -t[0])
    near_forest = [str(d["id"]) for _, d in drafts if d.get("_near_forest")]
    if not ctx.overview:
        road_partners(ctx)
        other_partners(ctx, near_forest)
    actions: list[Action] = []
    for k, (_, draft) in enumerate(drafts, 1):
        fields = {key: v for key, v in draft.items() if not key.startswith("_")}
        actions.append(Action(priority=k, **fields))
    return actions


# --------------------------------------------------------------------------- risks


def lvl(v: float, medium: float, high: float) -> Level:
    return "high" if v >= high else "medium" if v >= medium else "low"


def terrain_risks(ctx: Ctx) -> list[Risk]:
    risks: list[Risk] = []
    r = ctx.risk
    ero = r.get("erosion") or {}
    s = f(ero, "share_pct")
    level = lvl(s, 5, 20)
    risks.append(
        Risk(
            id="erosion",
            kind="erosion",
            level=level,
            title={
                "high": "Duże ryzyko zmywania gleby",
                "medium": "Miejscami gleba może być zmywana",
                "low": "Małe ryzyko zmywania gleby",
            }[level],
            text=(
                f"Na {pct(s)} działki ({ha(f(ero, 'area_ha'))}) ulewa może wymywać ziemię: woda "
                "spływa tam skupionym strumieniem albo stok jest stromy."
                if s >= 1
                else "Działka jest na tyle płaska, że woda nie wymywa ziemi w skupionych strugach."
            ),
            share_of_parcel_pct=min(100.0, s),
            why=explain(
                "Ryzyko erozji wodnej z ukształtowania terenu.",
                [
                    fact("Udział działki", pct(s)),
                    fact("Linie skupionego spływu na działce", metres(f(ero, "gully_length_m"))),
                    fact("Stromy stok (≥ 6°)", pct(f(ero, "steep_share_pct"))),
                    fact("Średni spadek działki", f"{num(f(r, 'slope_parcel_deg', 'mean'), 1)}°"),
                ],
                "Erozja skupiona: komórki NMT 1 m z powierzchnią spływu ≥ 0,3 ha na spadku ≥ 3° "
                "(progi powstawania żłobin na glebach lessowych, Poesen i in. 2003), poszerzone "
                "o 2 m; erozja powierzchniowa: spadek ≥ 6° (klasa IUNG). Spadek uśredniony z 5 m.",
                ctx.src("nmt"),
            ),
            layer_ids=["risk_erosion", "flow"],
        )
    )
    wet = r.get("waterlogging") or {}
    s = f(wet, "share_pct")
    level = lvl(s, 3, 10)
    risks.append(
        Risk(
            id="waterlogging",
            kind="waterlogging",
            level=level,
            title={
                "high": "Na sporej części działki stoi woda po deszczu",
                "medium": "Są miejsca, gdzie po deszczu stoi woda",
                "low": "Woda po deszczu prawie nigdzie nie stoi",
            }[level],
            text=(
                f"Ok. {pct(s)} działki ({ha(f(wet, 'area_ha'))}) to obniżenia i płaskie miejsca, "
                "do których zbiega się woda – tam rośliny mogą wymakać, a wiosną trudniej wjechać."
                if s >= 0.5
                else "Teren odprowadza wodę – nie ma wyraźnych miejsc, gdzie by stała."
            ),
            share_of_parcel_pct=min(100.0, s),
            why=explain(
                "Miejsca podmokłe z ukształtowania terenu.",
                [
                    fact("Udział działki", pct(s)),
                    fact("Zagłębienia bez odpływu", pct(f(wet, "depression_share_pct"))),
                    fact(
                        "Próg wskaźnika wilgotności (TWI)",
                        num(f(wet, "thresholds", "twi_value"), 1),
                    ),
                ],
                "Zagłębienia bezodpływowe głębsze niż 5 cm oraz płaskie (< 2°) komórki z 10% "
                "najwyższych wartości TWI = ln(a / tg β) w oknie analizy (a – powierzchnia spływu "
                "na metr szerokości).",
                ctx.src("nmt"),
            ),
            layer_ids=["risk_waterlogging", "depressions"],
        )
    )
    dry = r.get("drying") or {}
    s = f(dry, "share_pct")
    level = lvl(s, 5, 15)
    risks.append(
        Risk(
            id="drying",
            kind="drying",
            level=level,
            title={
                "high": "Duża część działki szybko przesycha",
                "medium": "Wzniesienia na działce przesychają pierwsze",
                "low": "Mało miejsc, które szybko przesychają",
            }[level],
            text=(
                f"Ok. {pct(s)} działki ({ha(f(dry, 'area_ha'))}) to wzniesienia i grzbiety, "
                "z których "
                "woda szybko spływa – w suszy rośliny słabną tam najwcześniej."
                if s >= 0.5
                else "Na działce nie ma wyraźnych garbów, z których woda szybko ucieka."
            ),
            share_of_parcel_pct=min(100.0, s),
            why=explain(
                "Miejsca najsuchsze z ukształtowania terenu.",
                [
                    fact("Udział działki", pct(s)),
                    fact(
                        "Próg wskaźnika wilgotności (TWI)",
                        num(f(dry, "thresholds", "twi_value"), 1),
                    ),
                ],
                "Komórki z 15% najniższych wartości TWI w oknie analizy, położone ponad 0,15 m "
                "wyżej niż średnia otoczenia 25 m (garby, grzbiety, wypukłe stoki).",
                ctx.src("nmt"),
            ),
            layer_ids=["risk_drying"],
        )
    )
    return risks


def build_risks(ctx: Ctx) -> list[Risk]:
    risks = [] if ctx.overview else terrain_risks(ctx)
    if ctx.seasons and not ctx.water.get("omitted_season_years"):
        n_dry = len(ctx.dry)
        very = sum(1 for x in ctx.seasons if x.get("rating") == "very_dry")
        level = "high" if n_dry >= 5 or very >= 3 else "medium" if n_dry >= 2 else "low"
        risks.append(
            Risk(
                id="drought",
                kind="drought",
                level=level,
                title={
                    "high": "Susza to tu częsty problem",
                    "medium": "Susza zdarza się co kilka lat",
                    "low": "Susza zdarza się rzadko",
                }[level],
                text=water_summary(ctx),
                why=explain(
                    "Bilans wody uprawy z ostatnich 10 sezonów.",
                    [
                        fact("Sezony suche lub bardzo suche", f"{n_dry} z {len(ctx.seasons)}"),
                        fact("Sezony bardzo suche", str(very)),
                    ],
                    "Model FAO-56 (patrz „Historia wody”).",
                    ctx.src("imgw_daily"),
                ),
                layer_ids=[],
            )
        )
    wind = ctx.raw.get("wind") or {}
    if wind.get("stations"):
        u = f(wind, "mean_speed_ms")
        level = lvl(u, 2.5, 4.0)
        deg = f(wind, "prevailing_from_deg")
        risks.append(
            Risk(
                id="wind",
                kind="wind",
                level=level,
                title=f"Wysuszający wiatr wieje najczęściej {wind_words(deg)}",
                text=(
                    f"Od kwietnia do lipca najwięcej wody wywiewa wiatr {wind_words(deg)} "
                    f"(średnio {num(u, 1)} m/s)."
                ),
                why=explain(
                    "Wiatr z pomiarów godzinowych IMGW.",
                    [
                        fact("Kierunek", f"{num(deg, 1)}°"),
                        fact("Średnia prędkość", f"{num(u, 1)} m/s"),
                        fact("Stacje", ", ".join(str(x) for x in wind.get("stations", []))),
                    ],
                    "Energia wysuszająca w 16 kierunkach: częstość × prędkość³.",
                    ctx.src("imgw_hourly"),
                ),
                layer_ids=[] if ctx.overview else ["windbreak", "shelter"],
            )
        )
    if ctx.overview:
        return risks
    surface = f(
        ctx.raw, "inflow_split_ha", "surface", default=f(ctx.terrain, "inflow_from_upslope_ha")
    )
    ratio = surface / max(ctx.area_ha, 0.01)
    level = (
        "high" if surface >= 10 or ratio >= 5 else "medium" if surface >= 1 or ratio >= 1 else "low"
    )
    vol = ctx.runoff35_mm * surface * 10
    risks.append(
        Risk(
            id="inflow",
            kind="inflow",
            level=level,
            title={
                "high": "Na działkę spływa dużo wody z pól powyżej",
                "medium": "Na działkę spływa woda z sąsiednich pól",
                "low": "Z sąsiednich pól spływa niewiele wody",
            }[level],
            text=(
                f"Z {ha(surface)} wyżej położonego terenu po ulewie 35 mm spływa na działkę "
                f"{m3(vol)} wody ({tankers(vol)})."
                if surface >= 0.1
                else "Działka leży wyżej niż otoczenie – woda z sąsiadów na nią nie spływa."
            ),
            why=explain(
                "Teren, z którego woda spływa na działkę.",
                [
                    fact("Spływ powierzchniowy z pól powyżej", ha(surface)),
                    fact(
                        "Woda doprowadzana rowami i ciekami",
                        ha(f(ctx.raw, "inflow_split_ha", "watercourse")),
                    ),
                    fact("Odpływ po deszczu 35 mm", f"{num(ctx.runoff35_mm, 1)} mm"),
                ],
                "Suma powierzchni spływu komórek, których kierunek spływu D8 prowadzi do działki; "
                "odpływ metodą SCS-CN.",
                ctx.src("nmt", "bdot10k"),
            ),
            layer_ids=["flow", "inflow_points"],
        )
    )
    return risks


# --------------------------------------------------------------------------- water history


def water_summary(ctx: Ctx) -> str:
    n = len(ctx.seasons)
    if not n:
        if ctx.water.get("reason") == "processing":
            return "Obliczamy historię wody."
        return "Brak danych pogodowych – historii wody nie policzono."
    if ctx.water.get("omitted_season_years"):
        return f"Wynik obejmuje {n} z {n + len(ctx.water['omitted_season_years'])} sezonów."
    worst = sorted(ctx.dry, key=lambda s: -f(s, "crop_deficit_mm"))[:2]
    if not ctx.dry:
        return f"W żadnym z ostatnich {n} sezonów {ctx.crop_gen} nie brakowało wyraźnie wody."
    worst_txt = f" (najgorzej {years_pl(sorted(int(s['year']) for s in worst))})"
    return f"W {len(ctx.dry)} z ostatnich {n} sezonów {ctx.crop_gen} brakowało wody{worst_txt}."


def soil_info(ctx: Ctx) -> SoilInfo | None:
    s = ctx.soil
    if not s:
        return None
    code = s.get("complex")
    name = s.get("complex_name")
    awc = s.get("awc_mm")
    cls = cast(Level | None, s.get("awc_class"))
    typ = s.get("soil_type")
    typ_name = SOIL_TYPES.get(str(typ), None) if typ else None
    hold = {
        "high": "zatrzymuje dużo wody",
        "medium": "zatrzymuje średnio dużo wody",
        "low": "zatrzymuje mało wody – szybko przesycha",
    }.get(str(cls), "")
    if name:
        plain = f"Gleba: kompleks {name}"
        if typ_name:
            plain += f", {typ_name}"
        plain += f". {hold.capitalize()}" if hold else "."
    elif g(s, "soilgrids", "prepared"):
        plain = "Pojemność wodną gleby oszacowano z regionalnego modelu SoilGrids 250 m."
        if hold:
            plain += f" Model wskazuje, że gleba {hold}"
    else:
        plain = "Brak danych mapy glebowej dla tej działki."
        if hold:
            plain += f" Gleba prawdopodobnie {hold}."
    if awc:
        a = float(awc)
        plain += (
            f" – ok. {num(nice(a))} mm wody w 1 m gleby, czyli ok. {num(nice(a * 10))} m³ "
            "na hektar."
        )
    return SoilInfo(
        complex_code=str(code) if code else None,
        complex_name=str(name) if name else None,
        soil_type=f"{typ} ({typ_name})" if typ and typ_name else (str(typ) if typ else None),
        water_capacity=cls,
        awc_mm=float(awc) if awc is not None else None,
        plain=plain,
    )


def water_now(ctx: Ctx) -> WaterNow | None:
    cur = g(ctx.water, "current", default=None)
    if not cur or cur.get("soil_water_pct") is None or not cur.get("date"):
        return None
    depletion = f(ctx.water, "p", default=0.5)
    return WaterNow(
        date=date.fromisoformat(str(cur["date"])),
        in_season=bool(cur.get("in_season")),
        soil_water_pct=max(0.0, min(100.0, f(cur, "soil_water_pct"))),
        stress_threshold_pct=round(100 * (1 - depletion)),
        stress_now=bool(cur.get("stress_now")),
        rain_30d_mm=round(f(cur, "rain_30d_mm"), 1),
        balance_30d_mm=round(f(cur, "balance_30d_mm"), 1),
        balance_30d_normal_mm=(
            round(float(cur["balance_30d_normal_mm"]), 1)
            if cur.get("balance_30d_normal_mm") is not None
            else None
        ),
    )


def build_water(ctx: Ctx) -> WaterHistory:
    w = ctx.water
    stations = [f"{s['name']} ({num(f(s, 'distance_km'))} km)" for s in w.get("stations", [])]
    seasons = [
        SeasonWater(
            year=int(s["year"]),
            partial=bool(s.get("partial")),
            rain_mm=round(f(s, "rain_mm"), 1),
            et0_mm=round(f(s, "et0_mm"), 1),
            balance_mm=round(f(s, "balance_mm"), 1),
            crop_deficit_mm=round(f(s, "crop_deficit_mm"), 1),
            stress_days=int(f(s, "stress_days")),
            rating=cast(SeasonRating, s.get("rating", "normal")),
        )
        for s in ctx.seasons
    ]
    available = w.get("status") == "available" and bool(seasons)
    summary = water_summary(ctx)
    if available and ctx.dry:
        mean_def = sum(f(s, "crop_deficit_mm") for s in ctx.dry) / len(ctx.dry)
        summary += (
            f" W suchym sezonie brakowało średnio {mm(mean_def)} wody, czyli ok. "
            f"{num(nice(mean_def * 10))} m³ na każdy hektar."
        )
        ranges = [s.get("crop_deficit_range_mm") for s in ctx.dry]
        if ranges and all(r and len(r) == 2 for r in ranges):
            lo = sum(float(r[0]) for r in ranges) / len(ranges)
            hi = sum(float(r[1]) for r in ranges) / len(ranges)
            if hi - lo >= 5:
                summary += (
                    f" Zależnie od tego, ile wody naprawdę mieści gleba, może to być od {mm(lo)} "
                    f"do {mm(hi)}."
                )
    stages = w.get("season_stages") or []
    kc = w.get("kc") or []
    facts = [fact("Uprawa", CROPS[ctx.crop][0])]
    if stages:
        facts.append(
            fact("Sezon (początek – zbiór)", f"{day_month(stages[0])} – {day_month(stages[-1])}")
        )
    if kc:
        facts.append(
            fact(
                "Współczynniki Kc (początek / pełnia / koniec)",
                " / ".join(num(float(k), 2) for k in kc),
            )
        )
    if w.get("root_depth_m") is not None:
        facts.append(fact("Głębokość korzeni (przyjęta)", f"{num(f(w, 'root_depth_m'), 1)} m"))
    if w.get("taw_mm") is not None:
        facts.append(fact("Woda dostępna w strefie korzeni", mm(f(w, "taw_mm"))))
    if stations:
        facts.append(fact("Stacje IMGW", ", ".join(stations)))
    if w.get("data_until"):
        facts.append(fact("Dane pogodowe do", date_pl(date.fromisoformat(str(w["data_until"])))))
    if seasons:
        full = [s for s in seasons if not s.partial] or seasons
        facts.append(fact("Średni opad sezonu", mm(sum(s.rain_mm for s in full) / len(full))))
        facts.append(
            fact("Średnie parowanie wzorcowe ET0", mm(sum(s.et0_mm for s in full) / len(full)))
        )
    return WaterHistory(
        current=water_now(ctx),
        status="available" if available else "unavailable",
        crop=ctx.crop,
        summary=summary,
        seasons=seasons,
        dry_seasons=len(ctx.dry),
        soil=soil_info(ctx),
        stations=stations,
        omitted_season_years=ctx.water.get("omitted_season_years", []),
        assessment_unavailable_reason=assessment_unavailable_reason(ctx),
        why=explain(
            "Dzień po dniu liczymy, ile wody spadło, ile potrzebowała uprawa i ile mogła wziąć z "
            "gleby.",
            facts,
            "Pogoda: dobowe dane synoptyczne IMGW z 3 najbliższych stacji, ważone odwrotnością "
            "kwadratu odległości. ET0: FAO-56 Penman-Monteith (promieniowanie z usłonecznienia; "
            "wiatr i para wodna z pomiarów, a gdy ich brak – zastępniki FAO-56 skalowane "
            "lokalnie). "
            "Potrzeby uprawy ETc = Kc × ET0 (FAO-56, tab. 12), bilans wody w strefie korzeni od "
            "1 listopada poprzedniego roku (FAO-56, rozdz. 8). Ocena sezonu: bardzo suchy, gdy "
            "uprawie zabrakło ≥ 15% wody i to jeden z 20% najgorszych sezonów (lub ≥ 40%); suchy, "
            "gdy zabrakło ≥ 10% i sezon jest w gorszej połowie; wilgotny, gdy opad minus ET0 "
            "jest w "
            "górnych 30% i niedobór < 10%; pozostałe – przeciętne.",
            ctx.src("imgw_daily", "soil_map", "soilgrids"),
        ),
    )


# --------------------------------------------------------------------------- findings

TONE_W = {"alert": 4, "warning": 3, "info": 2, "good": 1}


def build_findings(ctx: Ctx, actions: list[Action], risks: list[Risk]) -> list[Finding]:
    cands: list[tuple[float, Finding]] = []
    risk_by = {r.kind: r for r in risks}

    # 1. water history
    if ctx.seasons and not ctx.water.get("omitted_season_years"):
        n_dry = len(ctx.dry)
        tone: Tone = (
            "alert" if n_dry >= 5 else "warning" if n_dry >= 3 else "info" if n_dry else "good"
        )
        cands.append(
            (
                TONE_W[tone] + 0.5,
                Finding(
                    id="drought",
                    tone=tone,
                    title=water_summary(ctx).rstrip("."),
                    text=(
                        "Model wskazuje niedobory wody w co najmniej trzech sezonach."
                        if n_dry >= 3
                        else "Model wskazuje niedobory wody w mniej niż trzech sezonach."
                    ),
                    why=risk_by["drought"].why if "drought" in risk_by else build_water(ctx).why,
                    layer_ids=[],
                ),
            )
        )
    # 2. state at the analysis date
    cur = g(ctx.water, "current", default=None)
    if cur and cur.get("in_season") and cur.get("soil_water_pct") is not None:
        sw = f(cur, "soil_water_pct")
        tone = "alert" if sw < 30 else "warning" if sw < 50 else "good"
        bal, normal = f(cur, "balance_30d_mm"), g(cur, "balance_30d_normal_mm")
        d = date.fromisoformat(str(cur["date"]))
        text = (
            f"W ostatnich 30 dniach spadło {mm(f(cur, 'rain_30d_mm'))} deszczu, a pole i rośliny "
            f"mogły odparować ok. {mm(f(cur, 'et0_30d_mm'))}."
        )
        if normal is not None:
            text += (
                " To mniej wody niż zwykle o tej porze."
                if bal < float(normal) - 15
                else " To więcej wody niż zwykle o tej porze."
                if bal > float(normal) + 15
                else " To podobnie jak zwykle o tej porze."
            )
        if sw < 50:
            text += " Rośliny zaczynają odczuwać brak wody."
        cands.append(
            (
                TONE_W[tone] + 0.6,
                Finding(
                    id="now",
                    tone=tone,
                    title=(
                        f"Na {date_pl(d)} w glebie jest ok. {pct(nice(sw))} wody dostępnej "
                        "dla roślin"
                    ),
                    text=text,
                    why=explain(
                        "Stan wody w strefie korzeni z bilansu dobowego do dnia analizy.",
                        [
                            fact("Woda dostępna w glebie", pct(sw)),
                            fact("Opad – 30 dni", mm(f(cur, "rain_30d_mm"))),
                            fact("Parowanie wzorcowe ET0 – 30 dni", mm(f(cur, "et0_30d_mm"))),
                            fact("Bilans 30 dni (opad − ET0)", mm(bal)),
                            fact(
                                "Zwykle w tym okresie (średnia z 10 lat)",
                                mm(float(normal)) if normal is not None else "–",
                            ),
                        ],
                        "Model FAO-56 jak w historii wody, liczony do dnia analizy.",
                        ctx.src("imgw_daily"),
                    ),
                    layer_ids=[],
                ),
            )
        )
    # 3. inflow
    inflow = risk_by.get("inflow")
    if inflow and inflow.level != "low":
        tone = "warning" if inflow.level == "high" else "info"
        cands.append(
            (
                TONE_W[tone] + 0.3,
                Finding(
                    id="inflow",
                    tone=tone,
                    title=inflow.title,
                    text=inflow.text,
                    why=inflow.why,
                    layer_ids=inflow.layer_ids,
                ),
            )
        )
    # 4. erosion / waterlogging / drying when they matter
    for kind, fid in (("erosion", "erosion"), ("waterlogging", "wet"), ("drying", "dry_spots")):
        rk = risk_by.get(cast(RiskKind, kind))
        if rk and rk.level != "low":
            tone = "warning" if rk.level == "high" else "info"
            cands.append(
                (
                    TONE_W[tone] + 0.2,
                    Finding(
                        id=fid,
                        tone=tone,
                        title=rk.title,
                        text=rk.text,
                        why=rk.why,
                        layer_ids=rk.layer_ids,
                    ),
                )
            )
    # 5. best retention action
    best = next((a for a in actions if a.kind in ("pond", "weir")), None)
    if best:
        cands.append(
            (
                TONE_W["info"] + 0.7,
                Finding(
                    id="best_action",
                    tone="good" if best.in_own_parcel else "info",
                    title=f"Najlepsze miejsce na zatrzymanie wody: {best.where}",
                    text=f"{best.title} {best.benefit}.",
                    why=best.why,
                    layer_ids=best.layer_ids,
                ),
            )
        )
    cands.sort(key=lambda t: -t[0])
    findings = [fnd for _, fnd in cands[:5]]
    if not findings:
        findings.append(
            Finding(
                id="ok",
                tone="info",
                title="Ocena wody na działce"
                if ctx.overview
                else "Obserwacje ukształtowania terenu",
                text=(
                    "Brakuje danych do obliczenia aktualnego bilansu wody."
                    if ctx.overview
                    else "Model nie wskazał wyraźnych miejsc narażonych na erozję i zastoiska wody."
                ),
                why=explain(
                    "Zakres dostępnych danych."
                    if ctx.overview
                    else "Brak wyraźnych sygnałów w danych.",
                    [],
                    "–",
                    ctx.src("nmt"),
                ),
            )
        )
    return findings


def build_headline(ctx: Ctx, findings: list[Finding]) -> str:
    """State the diagnosis before the report presents ranked actions."""
    if ctx.seasons and not ctx.water.get("omitted_season_years") and len(ctx.dry) >= 3:
        lead = (
            f"W {len(ctx.dry)} z {len(ctx.seasons)} ostatnich sezonów {ctx.crop_gen} brakowało wody"
        )
    else:
        lead = findings[0].title if findings else "Analiza działki"
    return lead.rstrip(".") + "."


# --------------------------------------------------------------------------- layers

LayerDef = tuple[str, str, LayerGroup, bool, LayerStyle]
LAYERS: dict[str, LayerDef] = {
    "parcel": (
        "Twoja działka",
        "Granica działki z ewidencji gruntów.",
        "context",
        True,
        LayerStyle(kind="line", color="#d62728", weight=3),
    ),
    "flow": (
        "Którędy spływa woda",
        "Linie spływu po deszczu; im grubsza, tym więcej wody zbiera.",
        "water",
        True,
        LayerStyle(kind="line", color="#1565c0", weight=2),
    ),
    "ponds": (
        "Miejsca na zbiornik",
        "Proponowane miejsca na mały zbiornik z groblą.",
        "retention",
        True,
        LayerStyle(kind="point", color="#e0a800"),
    ),
    "weirs": (
        "Zastawki na rowach",
        "Miejsca, w których zastawka zatrzyma wodę w rowie lub cieku.",
        "retention",
        True,
        LayerStyle(kind="point", color="#00838f"),
    ),
    "weir_backwater": (
        "Zasięg spiętrzenia",
        "Odcinek rowu, w którym zastawka zatrzyma wodę. Decyduje, czyja zgoda jest potrzebna.",
        "retention",
        True,
        LayerStyle(kind="line", color="#0a84ff", weight=6.0),
    ),
    "risk_erosion": (
        "Ryzyko erozji",
        "Tu ulewa może wymywać ziemię z pola.",
        "risk",
        True,
        LayerStyle(kind="fill", color="#d84315", fill_opacity=0.45),
    ),
    "risk_waterlogging": (
        "Gdzie stoi woda po deszczu",
        "Obniżenia i płaskie miejsca, do których zbiega się woda.",
        "risk",
        True,
        LayerStyle(kind="fill", color="#0097a7", fill_opacity=0.5),
    ),
    "risk_drying": (
        "Miejsca, które najszybciej przesychają",
        "Wzniesienia i grzbiety, z których woda szybko spływa.",
        "risk",
        True,
        LayerStyle(kind="fill", color="#f9a825", fill_opacity=0.5),
    ),
    "pond_basins": (
        "Zasięg wody w zbiorniku",
        "Jak daleko sięgnie woda przy grobli wysokości 1,5 m.",
        "retention",
        False,
        LayerStyle(kind="fill", color="#ffb300", fill_opacity=0.4),
    ),
    "windbreak": (
        "Pas drzew od wiatru",
        "Proponowany pas drzew i krzewów po stronie wysuszającego wiatru.",
        "retention",
        False,
        LayerStyle(kind="line", color="#2e7d32", weight=6),
    ),
    "shelter": (
        "Pole osłonięte od wiatru",
        "Obszar, na którym pas drzew osłabi wiatr.",
        "retention",
        False,
        LayerStyle(kind="fill", color="#66bb6a", fill_opacity=0.15),
    ),
    "inflow_points": (
        "Gdzie woda wpływa na działkę",
        "Miejsca, w których woda z sąsiednich pól wpływa na działkę.",
        "water",
        False,
        LayerStyle(kind="point", color="#0d47a1"),
    ),
    "depressions": (
        "Zagłębienia bez odpływu",
        "Dołki w terenie, w których zbiera się woda (także poza działką).",
        "water",
        False,
        LayerStyle(kind="fill", color="#00e5ff", fill_opacity=0.5),
    ),
    "watercourses": (
        "Rowy i cieki",
        "Rowy melioracyjne, strumienie i kanały.",
        "water",
        False,
        LayerStyle(kind="line", color="#0277bd", weight=2.5),
    ),
    "water": (
        "Stawy i inne wody",
        "Wody powierzchniowe z mapy topograficznej.",
        "water",
        False,
        LayerStyle(kind="fill", color="#64b5f6", fill_opacity=0.7),
    ),
    "neighbours": (
        "Działki sąsiadów",
        "Działki, na których leży proponowany zbiornik lub z których spływa woda.",
        "context",
        False,
        LayerStyle(kind="line", color="#ff9800", weight=2, dash="4 4"),
    ),
    "exclusion": (
        "Gdzie nie można budować",
        "Drogi, budynki, lasy i wody wraz z pasami ochronnymi.",
        "context",
        False,
        LayerStyle(kind="fill", color="#616161", fill_opacity=0.28),
    ),
    "search_radius": (
        "Obszar poszukiwań",
        "Miejsca na zbiornik i zastawki szukamy do 150 m od działki.",
        "context",
        False,
        LayerStyle(kind="line", color="#d62728", weight=1.5, dash="6 6"),
    ),
    "roads": (
        "Drogi",
        "Drogi z mapy topograficznej, z kategorią zarządcy.",
        "context",
        False,
        LayerStyle(kind="line", color="#424242", weight=3),
    ),
    "railways": (
        "Kolej",
        "Linie kolejowe.",
        "context",
        False,
        LayerStyle(kind="line", color="#000000", weight=3, dash="8 4"),
    ),
    "forest": (
        "Lasy i zadrzewienia",
        "Lasy, zagajniki i zadrzewienia.",
        "context",
        False,
        LayerStyle(kind="fill", color="#43a047", fill_opacity=0.35),
    ),
    "buildings": (
        "Budynki",
        "Budynki z mapy topograficznej.",
        "context",
        False,
        LayerStyle(kind="fill", color="#8d1c1c", fill_opacity=0.7),
    ),
}


def build_layers(ctx: Ctx) -> list[MapLayer]:
    raw_layers = ctx.raw.get("layers", {})
    out: list[MapLayer] = []
    can_recommend = assessment_unavailable_reason(ctx) is None
    measured_wind = bool(g(ctx.raw, "wind", "stations"))
    for lid, (title, desc, group, visible, style) in LAYERS.items():
        if ctx.overview and lid not in (
            "watercourses",
            "water",
            "roads",
            "railways",
            "forest",
            "buildings",
        ):
            continue
        if lid in ("windbreak", "shelter") and (not measured_wind or not can_recommend):
            continue
        data = collection(raw_layers.get(lid))
        if lid in ("ponds", "weirs", "weir_backwater"):  # only the sites the report recommends
            data = FeatureCollection(
                features=[ft for ft in data.features if ft.properties.get("id") in ctx.kept]
            )
        if not data.features:
            continue
        if lid == "search_radius":
            radius = f(ctx.terrain, "search_radius_m", default=150)
            desc = f"Miejsca na zbiornik i zastawki szukamy do {num(radius)} m od działki."
        out.append(
            MapLayer(
                id=lid,
                title=title,
                description=desc,
                group=group,
                visible=visible,
                style=style,
                data=data,
            )
        )
    return out


# --------------------------------------------------------------------------- sources / limits


GUS_SOURCE = Source(
    id="gus_bdl",
    name="Bank Danych Lokalnych GUS: ceny skupu i plony",
    provider="Główny Urząd Statystyczny",
    url="https://bdl.stat.gov.pl/",
    data_date="2005–2025",
    used_for="ceny, typowe plony i dochód z hektara",
)


def build_sources(ctx: Ctx) -> list[Source]:
    out: list[Source] = []
    if g(ctx.raw, "economics", "status") == "available":
        out.append(GUS_SOURCE)
    for s in ctx.raw.get("sources", []):
        source_id = str(s.get("id"))
        name = str(s.get("name", ""))
        use = str(s.get("used_for", ""))
        if ctx.overview and source_id.startswith("nmt"):
            use = "terrain_overview"
        extra = []
        if s.get("stations"):
            extra.append("stacje: " + ", ".join(str(x) for x in s["stations"]))
        if s.get("source") and s.get("resolution"):
            extra.append(f"{str(s['source']).lower()}, {s['resolution']}")
        if source_id.startswith("nmt_") and s.get("vertical_error_m"):
            error = str(s["vertical_error_m"]).replace(".", ",")
            extra.append(f"średni błąd wysokości wg GUGiK {error} m")
        out.append(
            Source(
                id=source_id,
                name=name + (f" ({'; '.join(extra)})" if extra else ""),
                provider=str(s.get("provider", "")),
                url=str(s.get("url", "")),
                data_date=str(s.get("data_date") or "brak daty"),
                used_for=SOURCE_USE.get(use, use),
            )
        )
    return out


def funding_limitation(actions: list[Action]) -> str | None:
    items = [item for a in actions for item in a.funding]
    if not items:
        return None
    total = funding.total_estimate(items)
    # Same sum as the frontend summary (estimates are already rounded to 10 zł): no nice().
    lead = (
        f"Szacunek możliwego dofinansowania zaleceń: ok. {num(total)} zł łącznie (tylko pozycje "
        "„prawdopodobnie kwalifikuje się”, bez kwot rocznych). "
        if total > 0
        else ""
    )
    return (
        f"{lead}Dofinansowanie podajemy według stanu na "
        f"{date_pl(date.fromisoformat(funding.AS_OF))}: to orientacja, nie obietnica. "
        "Zasady i terminy naborów się zmieniają, a o przyznaniu pieniędzy decyduje ARiMR "
        "lub inna instytucja po ocenie wniosku."
    )


def build_limitations(ctx: Ctx, actions: list[Action] | None = None) -> list[str]:
    out = [
        "To wstępna ocena z modelu, nie projekt: przed budową zbiornika lub zastawki potrzebne są "
        "oględziny w terenie i projekt wykonany przez specjalistę.",
        "Własność działek sąsiednich, dróg i lasów nie była sprawdzana – zarządców podajemy "
        "orientacyjnie na podstawie mapy topograficznej BDOT10k.",
        "Przepisy (Prawo wodne, Prawo budowlane) podajemy orientacyjnie; wymagania potwierdź "
        "w Wodach Polskich i w starostwie.",
    ]
    money = funding_limitation(actions or [])
    if money:
        out.append(money)
    lag = water_now_limitation(ctx) if ctx.water.get("status") == "available" else None
    if lag:
        out.append(lag)
    if ctx.overview:
        out[0] = (
            "Podgląd terenu ma siatkę 5 m. Źródło nie podaje daty pomiaru ani natywnej "
            "rozdzielczości. "
            "Raport nie wskazuje lokalizacji zbiorników, zastawek ani pasów drzew."
        )
    if any(source.get("id") == "lpis" for source in ctx.raw.get("sources", [])):
        out.append(
            "Obrys pochodzi z działek referencyjnych ARiMR (LPIS). Granica może różnić się "
            "od ewidencji gruntów i budynków. Przed wyborem miejsca na zbiornik sprawdź granice "
            "działki w EGiB."
        )
    if len(ctx.parcel.get("parcel_ids", [])) > 1:
        out.append(
            "Analiza obejmuje połączony obszar wskazanych działek i jedną wybraną uprawę. "
            "Wspólna ocena pogody i gleby może nie pokazywać różnic między działkami."
        )
        if not ctx.overview and g(ctx.parcel, "geometry", "type") == "MultiPolygon":
            out.append("Dla oddzielonych działek nie wyznaczono jednego pasa zadrzewień.")
    if ctx.raw.get("neighbour_cadastre_incomplete") and not ctx.overview:
        out.append(
            "Nie udało się ustalić wszystkich działek sąsiednich przy punktach analizy. "
            "Mapa pokazuje modelowany spływ wody. "
            "Raport pomija zalecenia budowy zbiornika tam, gdzie numer działki jest nieustalony."
        )
    st = g(ctx.water, "stations", default=[])
    if st:
        d = [f(s, "distance_km") for s in st]
        out.append(
            f"Pogoda pochodzi ze stacji IMGW oddalonych o {num(min(d))}–{num(max(d))} km; lokalne "
            "opady, zwłaszcza burzowe, mogą być inne."
        )
    if ctx.water.get("reason") != "processing":
        if ctx.water.get("omitted_season_years"):
            out.append("Nie policzono sezonów z brakującymi danymi opadu lub parowania wzorcowego.")
        if not g(ctx.raw, "wind", "stations"):
            out.append("Brakuje danych wiatrowych IMGW dla miejsca i okresu analizy.")
    root = ctx.water.get("root_depth_m")
    root_txt = f"; korzenie sięgają w modelu do {num(float(root), 1)} m" if root else ""
    out.append(
        "Bilans wody liczymy dla typowych terminów siewu i zbioru, bez nawadniania, bez spływu "
        f"powierzchniowego i bez podsiąku wód gruntowych{root_txt}."
    )
    out.append(
        "Glebę liczymy jako dwie warstwy (wierzchnia do 30 cm i głębsza) w sposób ciągły przez "
        "wszystkie sezony, więc sucha jesień i zima przechodzą na wiosnę. W porównaniu z sondami "
        "wilgotności IUNG model wciąż za słabo pokazuje przesychanie wierzchniej warstwy, więc w "
        "okresach suszy niedobór dla młodych i płytko ukorzenionych roślin może być większy, "
        "zwłaszcza na glebach, które mieszczą dużo wody."
    )
    first = next((s for s in ctx.seasons if s.get("initial_condition_range_mm")), None)
    if first:
        lo, hi = (float(x) for x in first["initial_condition_range_mm"])
        if abs(hi - lo) >= 5:
            out.append(
                f"Wynik najstarszego sezonu ({first['year']}) zależy od nieznanej wilgotności "
                f"gleby na początku obliczeń: od {mm(min(lo, hi))} do {mm(max(lo, hi))} niedoboru."
            )
    src = ctx.soil.get("awc_source")
    rng = ctx.water.get("taw_range_mm")
    if rng and len(rng) == 2:
        out.append(
            f"Zapas wody w strefie korzeni jest szacunkiem: od ok. {num(nice(float(rng[0])))} do "
            f"{num(nice(float(rng[1])))} mm. Przy mniejszym zapasie niedobory w sezonach "
            "są większe."
        )
    if src == "soil_map_texture":
        out.append(
            "Ilość wody, którą zatrzymuje gleba, policzono z uziarnienia warstw mapy "
            "glebowo-rolniczej 1:5000 (do 1,5 m), a nie z pomiaru na działce."
        )
    elif src == "soilgrids":
        out.append(
            "Brak uziarnienia na mapie glebowej – ilość wody w glebie oszacowano z globalnej mapy "
            "SoilGrids (rozdzielczość ok. 250 m) dla 1 m gleby i przyjęto tę samą wartość na "
            "metr głębiej, więc niepewność jest większa."
        )
    elif src == "soil_map_complex":
        out.append(
            "Brak uziarnienia na mapie glebowej – ilość wody w glebie przyjęto jako wartość typową "
            "dla kompleksu przydatności rolniczej (na 1 m, tak samo głębiej); to przybliżenie, "
            "nie pomiar na działce."
        )
    elif g(ctx.soil, "soilgrids", "prepared"):
        out.append("Pojemność wodna gleby pochodzi z regionalnego modelu SoilGrids 250 m.")
    elif src == "default":
        out.append("Brak danych glebowych – przyjęto typową ilość wody w glebie (140 mm na 1 m).")
    until = ctx.water.get("data_until")
    cur = g(ctx.water, "current", default={})
    cut_by_data = any(s.get("partial") and s.get("end") == until for s in ctx.seasons)
    if (
        until
        and str(until) < ctx.analysis_date.isoformat()
        and (cut_by_data or cur.get("in_season"))
    ):
        out.append(
            f"Dane IMGW z bieżącego roku publikowane są z opóźnieniem – ostatni dzień w danych: "
            f"{date_pl(date.fromisoformat(str(until)))}."
        )
    for source in ctx.raw.get("sources", []):
        failure = source.get("archive_fallback") or {}
        if failure.get("reason") == "corrupt_native_archive":
            out.append(
                f"{source['name']} z {failure['rejected_year']} r. miał uszkodzony plik. "
                f"Analiza korzysta z wcześniejszego zgodnego arkusza z {source['data_date']} r."
            )
        if failure.get("reason") == "native_archive_nodata":
            out.append(
                f"Luki w arkuszu z {failure['rejected_year']} r. uzupełniono "
                f"zgodnymi komórkami z {source['data_date']} r."
            )
    years = [
        str(s.get("data_date"))
        for s in ctx.raw.get("sources", [])
        if str(s.get("id")).startswith("nmt")
    ]
    if years and not ctx.overview:
        if any(year.isdigit() and int(year) > ctx.analysis_date.year for year in years):
            out.append(
                "Część modelu terenu pochodzi z okresu po dacie analizy. "
                "Warstwy terenu nie odtwarzają jego stanu w wybranym dniu."
            )
        out.append(
            f"Model terenu pochodzi z {', '.join(sorted(set(years)))} r.; późniejsze zmiany "
            "(nowe rowy, drogi, nasypy) nie są w nim widoczne."
        )
    return out


# --------------------------------------------------------------------------- report


def build_regional_swi(raw: object, analysis_date: date) -> RegionalSwi | None:
    if raw is None:
        return None
    if isinstance(raw, dict):
        try:
            if raw.get("status") == "available":
                available = RegionalSwiAvailable.model_validate(raw)
                if available.requested_date == analysis_date:
                    return available
            elif raw.get("status") == "unavailable":
                unavailable = RegionalSwiUnavailable.model_validate(
                    {key: raw.get(key) for key in ("status", "requested_date", "reason")}
                )
                if unavailable.requested_date == analysis_date:
                    return unavailable
        except ValidationError:
            pass
    return RegionalSwiUnavailable(
        status="unavailable", requested_date=analysis_date, reason="cache_unavailable"
    )


CAUSE_LABELS = {"weather": "Pogoda", "soil": "Gleba", "crop": "Uprawa"}
ECONOMICS_REASONS = {
    "crop_without_market": "Dla tej uprawy nie ma cen skupu w GUS, więc nie liczymy dochodu.",
    "no_water_history": "Brakuje bilansu wody, więc nie liczymy dochodu.",
    "too_few_seasons": "Za mało pełnych sezonów, żeby policzyć dochód.",
    "no_market_data": "Brakuje cen i plonów GUS dla tej uprawy.",
}


def zl(v: float) -> str:
    return f"{'−' if v < 0 else ''}{num(abs(v))} zł"


def opt(d: dict, key: str) -> float | None:
    v = d.get(key)
    return float(v) if isinstance(v, int | float) else None


def opt_range(r: object, i: int) -> float | None:
    if isinstance(r, list | tuple) and len(r) == 2 and isinstance(r[i], int | float):
        return float(r[i])
    return None


def build_economics(ctx: Ctx) -> Economics | None:
    e = ctx.raw.get("economics")
    if not isinstance(e, dict):
        return None
    if e.get("status") != "available":
        reason = str(e.get("reason") or "")
        return Economics(
            status="unavailable",
            reason=ECONOMICS_REASONS.get(reason, "Nie udało się policzyć dochodu."),
        )
    causes_raw = e.get("causes") or {}
    causes = [
        DeficitCause(factor=k, label=CAUSE_LABELS[k], mm=round(f(causes_raw, f"{k}_mm"), 1))
        for k in ("crop", "soil", "weather")
        if causes_raw.get(f"{k}_mm") is not None
    ]
    causes.sort(key=lambda c: -abs(c.mm))
    measures = [
        MeasureMoney(
            id=m["id"],
            title=str(m["title"]),
            gain_zl_ha_year=f(m, "gain_zl_ha_year"),
            gain_low_zl_ha_year=f(m, "gain_low_zl_ha_year"),
            gain_high_zl_ha_year=f(m, "gain_high_zl_ha_year"),
            years_positive=int(f(m, "years_positive")),
            n_years=max(1, int(f(m, "n_years", default=1))),
            capex_zl_ha=max(0.0, f(m, "capex_zl_ha")),
            water_m3_ha_year=(
                f(m, "water_m3_ha_year") if m.get("water_m3_ha_year") is not None else None
            ),
            water_m3_ha_year_low=opt_range(m.get("water_m3_ha_year_range"), 0),
            water_m3_ha_year_high=opt_range(m.get("water_m3_ha_year_range"), 1),
            verdict=m.get("verdict", "uncertain"),
        )
        for m in e.get("measures", [])
        if m.get("id") in ("organic_matter", "shelterbelt", "irrigation")
    ]
    measures.sort(key=lambda m: -m.gain_zl_ha_year)
    options = [
        CropOption(
            crop=o["crop"],
            label=CROPS[o["crop"]][0],
            margin_zl_ha_mean=f(o, "margin_zl_ha_mean"),
            margin_zl_ha_low=opt(o, "margin_zl_ha_low"),
            margin_zl_ha_high=opt(o, "margin_zl_ha_high"),
            margin_zl_ha_worst=f(o, "margin_zl_ha_worst"),
            current=bool(o.get("current")),
        )
        for o in e.get("crop_options", [])
        if o.get("crop") in CROPS
    ]
    seasons = [
        SeasonMoney(
            year=int(s["year"]),
            yield_dt_ha=f(s, "yield_dt_ha"),
            margin_zl_ha=f(s, "margin_zl_ha"),
            loss_pct=f(s, "loss_pct"),
        )
        for s in e.get("seasons", [])
    ]
    price_range = e.get("price_range_zl_dt") or [0, 0]
    ky = e.get("ky_range") or [0, 0, 0]
    facts = [
        fact(
            "Cena skupu GUS (ostrożna: niższa z ostatniej i mediany 10 lat)",
            f"{num(f(e, 'price_zl_dt'), 1)} zł/dt ({e.get('price_years', '')})",
        ),
        fact(
            "Ceny od 2015 r. (10–90%)",
            f"{num(float(price_range[0]), 1)}–{num(float(price_range[1]), 1)} zł/dt",
        ),
        fact(
            "Typowy plon w województwie (trend GUS)", f"{num(f(e, 'typical_yield_dt_ha'), 1)} dt/ha"
        ),
        fact(
            "Koszty uprawy (pełne, przy typowym plonie)",
            zl(f(e, "crop_costs_zl_ha"))
            + "/ha"
            + (f" + {num(f(e, 'crop_costs_zl_dt'), 1)} zł/dt" if f(e, "crop_costs_zl_dt") else ""),
        ),
        fact("Dopłaty obszarowe", zl(f(e, "area_payments_zl_ha")) + "/ha"),
        fact(
            "Reakcja plonu na brak wody Ky (GUS / środek / FAO-33)",
            " / ".join(num(float(v), 2) for v in ky),
        ),
    ]
    if causes_raw.get("dry_years"):
        facts.append(fact("Suche sezony w podziale przyczyn", years_pl(causes_raw["dry_years"])))
    return Economics(
        status="available",
        price_zl_dt=f(e, "price_zl_dt"),
        typical_yield_dt_ha=f(e, "typical_yield_dt_ha"),
        seasons=seasons,
        margin_zl_ha_mean=f(e, "margin_zl_ha_mean"),
        margin_zl_ha_low=opt(e, "margin_zl_ha_low"),
        margin_zl_ha_high=opt(e, "margin_zl_ha_high"),
        price_low_zl_dt=opt_range(e.get("price_range_zl_dt"), 0),
        price_high_zl_dt=opt_range(e.get("price_range_zl_dt"), 1),
        margin_zl_ha_worst=f(e, "margin_zl_ha_worst"),
        worst_year=int(e["worst_year"]) if e.get("worst_year") else None,
        yield_dt_ha_mean=f(e, "yield_dt_ha_mean"),
        loss_years=int(f(e, "loss_years")),
        n_years=int(f(e, "n_years")),
        dry_deficit_mm=(
            round(f(causes_raw, "deficit_mm"), 1) if causes_raw.get("deficit_mm") else None
        ),
        causes=causes,
        measures=measures,
        crop_options=options,
        why=explain(
            "Plon w każdym sezonie liczymy z niedoboru wody na tej działce, a dochód z cen skupu "
            "i kosztów uprawy. Działania porównujemy na tej samej pogodzie, po ich kosztach.",
            facts,
            "Plon Y = Ym·(1 − Ky·x), x = 1 − ETa/ETc z dobowego bilansu wody; Ky dopasowane do "
            "plonów GUS 2005–2025 w 7 województwach (środek między tym dopasowaniem a FAO-33, "
            "przedział pokazuje oba końce). Widełki „od … do …” łączą trzy niepewności: "
            "reakcję plonu (Ky), cenę skupu (10–90% cen od 2015 r., zawsze z ceną ostrożną "
            "w środku) i to, ile wody mieści gleba; najgorszy rok pokazuje osobno zmienność "
            "pogody. Dochód z ha: plon × cena − pełne koszty uprawy + dopłaty. Pełne koszty "
            "(kalkulacje PODR Lubań 2025): nasiona lub sadzeniaki, nawozy, ochrona, każdy zabieg "
            "wyceniony jak usługa z maszyną i operatorem (orka, siew lub sadzenie, opryski, "
            "zbiór), "
            "transport, sortowanie, podatek i koszty ogólne; bez czynszu za ziemię. Działania: "
            "międzyplon i obornik +10 mm zapasu wody w glebie; pas drzew −5% parowania, koszt: "
            "ziemia pod drzewami; deszczownia szpulowa: woda, energia, praca i rata sprzętu "
            "(6% rocznie). Przyczyny: podział Shapleya względem głębokiej gliny i pszenicy "
            "ozimej w najsuchszej 1/3 sezonów. Porównanie upraw nie uwzględnia przechowalni, "
            "kontraktu i rynku zbytu ani płodozmianu (np. ziemniaki co 4 lata). "
            f"{e.get('budget_source', '')}.",
            ctx.src("imgw_daily", "soil_map", "gus_bdl"),
        ),
    )


def build_report(raw: Raw, compute_seconds: float) -> ParcelReport:
    ctx = Ctx(raw)
    p = ctx.parcel
    geoms = geometry(p.get("geometry"))
    if not geoms:
        raise ValueError("raw report without parcel geometry")
    centroid = p.get("centroid") or [0.0, 0.0]
    parcel = ParcelSummary(
        id=str(p.get("id")),
        parcel_ids=[str(item) for item in p.get("parcel_ids", [])],
        number=str(p.get("number", "")),
        precinct=str(p.get("precinct", "")),
        commune=str(p.get("commune", "")),
        county=str(p.get("county", "")),
        voivodeship=str(p.get("voivodeship", "")),
        area_ha=round(ctx.area_ha, 4),
        geometry=geoms[0],
        centroid=(float(centroid[0]), float(centroid[1])),
    )
    actions = build_actions(ctx)
    risks = build_risks(ctx)
    water = build_water(ctx)
    findings = build_findings(ctx, actions, risks)
    generated = raw.get("generated_at")
    return ParcelReport(
        parcel=parcel,
        analysis_date=ctx.analysis_date,
        crop=ctx.crop,
        generated_at=datetime.fromisoformat(str(generated)) if generated else datetime.now(),
        headline=build_headline(ctx, findings),
        findings=findings,
        water=water,
        actions=actions,
        partners=list(ctx.partners.values()),
        risks=risks,
        layers=build_layers(ctx),
        sources=build_sources(ctx),
        limitations=build_limitations(ctx, actions),
        compute_seconds=round(compute_seconds, 1),
        regional_swi=build_regional_swi(raw.get("regional_swi"), ctx.analysis_date),
        terrain_mode="overview" if ctx.overview else "native",
        economics=build_economics(ctx),
    )
