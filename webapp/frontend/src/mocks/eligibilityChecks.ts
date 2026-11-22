import type {
  EligibilityCheck,
  EligibilityCriterion,
  EligibilityRequest,
} from "../api/types";
import { isoDay } from "../lib/format";

/*
 * "Czy się kwalifikuję?" answers for `?mock=1` and tests. The windbreak check is the live
 * backend result for the Zakrzów demo parcel (PS WPR I.10.12, 22.11.2026): same criteria,
 * verified quotes and gov.pl sources. The well check has the shape of the live Żnin result,
 * moved onto the illustrative Skalbmierz call, so its quotes are marked as an example.
 */

const NOTE =
  "Sprawdzenie automatyczne. Każdy cytat porównaliśmy z treścią strony źródłowej. To nie jest decyzja o dotacji: rozstrzyga instytucja, która prowadzi nabór.";
const DEMO_NOTE =
  "Dane przykładowe – w trybie demonstracyjnym nie łączymy się z Exa.";

const WINDBREAK_PAGE =
  "https://www.gov.pl/web/rolnictwo/tworzenie-zadrzewien-srodpolnych";
const WINDBREAK_ATTACHMENT =
  "https://www.gov.pl/attachment/4fcc54a2-067e-465b-b84f-9358fe00ceec";

const criterion = (
  key: string,
  label: string,
  status: EligibilityCriterion["status"],
  extra: Partial<EligibilityCriterion> = {},
): EligibilityCriterion => ({
  key,
  label,
  status,
  evidence: null,
  source_url: null,
  verified: false,
  farmer_question: null,
  detail: null,
  ...extra,
});

const AREA_LABEL = "Działka leży na terenie objętym naborem";
const NATIONWIDE_DETAIL = "Program ogólnopolski – obejmuje całą Polskę.";

const polishDay = (iso: string) => iso.split("-").reverse().join(".");

/** Like the backend: the past analysis date in the label, else "now". */
function deadlineLabel(day: string | null | undefined, today: string): string {
  return day && day < today
    ? `Nabór otwarty w dniu ${polishDay(day)}`
    : "Nabór jest teraz otwarty";
}

/** Catalogue programmes are national: the backend decides the area row in code. */
function areaCriterion(
  request: EligibilityRequest,
  status: EligibilityCriterion["status"],
  extra: Partial<EligibilityCriterion> = {},
): EligibilityCriterion {
  return request.target.kind === "catalogue"
    ? criterion("area", AREA_LABEL, "met", { detail: NATIONWIDE_DETAIL })
    : criterion("area", AREA_LABEL, status, extra);
}

/** The criteria the backend lists before the agent answers (still unknown). */
export function previewCriteria(
  request: EligibilityRequest,
  today: string = isoDay(new Date()),
): EligibilityCriterion[] {
  const list = [
    areaCriterion(request, "unknown"),
    criterion("investment", "Rodzaj inwestycji pasuje do naboru", "unknown"),
    criterion("size", "Wielkość inwestycji mieści się w limitach", "unknown"),
    criterion("deadline", deadlineLabel(request.date, today), "unknown"),
    criterion("applicant", "Kto może złożyć wniosek", "unknown"),
  ];
  if (request.facts?.natura2000)
    list.push(criterion("natura", "Działka w obszarze Natura 2000", "unknown"));
  return list;
}

function windbreakCriteria(
  request: EligibilityRequest,
  today: string,
): EligibilityCriterion[] {
  const owners =
    "Wsparcie skierowane jest do rolników (osób fizycznych lub prawnych), którzy są właścicielami lub współwłaścicielami gruntów, na których zakładane będzie zadrzewienie śródpolne lub grunty te stanowią własność małżonka";
  return [
    areaCriterion(request, "unknown"),
    criterion("investment", "Rodzaj inwestycji pasuje do naboru", "met", {
      evidence:
        "Pomoc udzielana jest na założenie zadrzewienia: - na gruntach ornych",
      source_url: WINDBREAK_PAGE,
      verified: true,
    }),
    criterion("size", "Wielkość inwestycji mieści się w limitach", "met", {
      evidence:
        "Powierzchnia kwalifikowana do zadrzewienia wynosi co najmniej 0,1 ha.",
      source_url: WINDBREAK_ATTACHMENT,
      verified: true,
    }),
    criterion("deadline", deadlineLabel(request.date, today), "unknown", {
      detail:
        "Nie znaleźliśmy w źródle potwierdzonego terminu składania wniosków.",
    }),
    criterion("applicant", "Kto może złożyć wniosek", "needs_farmer", {
      evidence: owners,
      source_url: WINDBREAK_PAGE,
      verified: true,
      farmer_question:
        "Czy jesteś właścicielem tej działki (a nie tylko dzierżawcą)? Czy masz numer identyfikacyjny producenta rolnego w ARiMR?",
    }),
    criterion("extra_1", "Gatunki i liczba sadzonek", "needs_farmer", {
      evidence:
        "co najmniej 3 różnymi gatunkami lub rodzajami drzew lub krzewów, wśród których gatunki liściaste powinny stanowić, co najmniej 90%, - poprzez posadzenie od 1 500 do 2 500 szt. drzew lub krzewów na 1 ha",
      source_url: WINDBREAK_PAGE,
      verified: true,
      farmer_question:
        "Czy planujesz posadzić co najmniej 3 różne gatunki lub rodzaje drzew lub krzewów, w tym co najmniej 90% gatunków liściastych, w liczbie 1 500–2 500 sztuk na hektar?",
    }),
    criterion("extra_2", "Zabezpieczenie nasadzeń", "needs_farmer", {
      evidence:
        "ogrodzonego lub zabezpieczonego przed zniszczeniem osłonkami lub 3 palikami lub wełną owczą lub repelentami.",
      source_url: WINDBREAK_PAGE,
      verified: true,
      farmer_question:
        "Czy zapewnisz ogrodzenie albo zabezpieczenie sadzonek osłonkami, 3 palikami, wełną owczą lub repelentami?",
    }),
  ];
}

/** Window of the illustrative Skalbmierz well call (`skalbmierzLocalFunding`). */
const WELL_OPEN_FROM = "2026-11-02";
const WELL_OPEN_TO = "2026-12-11";

function wellDeadline(day: string, today: string): EligibilityCriterion {
  const base = {
    evidence:
      "Przykład: wnioski można składać od 2 listopada do 11 grudnia 2026 r.",
    verified: true,
  };
  const label = deadlineLabel(day, today);
  if (day < WELL_OPEN_FROM)
    return criterion("deadline", label, "not_met", {
      ...base,
      detail: "Nabór zaczyna się 02.11.2026, po dniu analizy.",
    });
  if (day > WELL_OPEN_TO)
    return criterion("deadline", label, "not_met", {
      ...base,
      detail: `Nabór zakończył się 11.12.2026, przed dniem ${day.split("-").reverse().join(".")}.`,
    });
  return criterion("deadline", label, "met", {
    ...base,
    detail: "Wnioski można składać do 11.12.2026.",
  });
}

function wellCriteria(
  request: EligibilityRequest,
  day: string,
  today: string,
): EligibilityCriterion[] {
  const url = request.target.url;
  const at = { source_url: url, verified: true };
  return [
    areaCriterion(request, "met", {
      ...at,
      evidence:
        "Przykład: o dotację może ubiegać się wnioskodawca posiadający nieruchomość zlokalizowaną w granicach administracyjnych Gminy Skalbmierz.",
    }),
    criterion("investment", "Rodzaj inwestycji pasuje do naboru", "met", {
      ...at,
      evidence:
        "Przykład: dotacja celowa może zostać udzielona wyłącznie na dofinansowanie kosztów budowy studni wierconej głębinowej.",
    }),
    criterion("size", "Wielkość inwestycji mieści się w limitach", "unknown"),
    { ...wellDeadline(day, today), source_url: url },
    criterion("applicant", "Kto może złożyć wniosek", "needs_farmer", {
      ...at,
      evidence:
        "Przykład: wnioskodawca – osoba fizyczna legitymująca się tytułem prawnym do nieruchomości.",
      farmer_question:
        "Czy nieruchomość, na której ma powstać inwestycja, jest twoja i leży na terenie naboru?",
    }),
    criterion("extra_1", "Brak sieci wodociągowej", "needs_farmer", {
      ...at,
      evidence:
        "Przykład: brak istniejącej, projektowanej lub planowanej sieci wodociągowej na terenie, na którym planowana jest inwestycja.",
      farmer_question:
        "Czy na terenie planowanej inwestycji nie ma istniejącej, projektowanej ani planowanej sieci wodociągowej?",
    }),
  ];
}

function plural(n: number, one: string, few: string, many: string): string {
  if (n === 1) return one;
  return [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100)
    ? few
    : many;
}

/** Code-written summary, worded like the backend's `summarize`. */
export function summarize(criteria: EligibilityCriterion[]): string {
  const count = (status: EligibilityCriterion["status"]) =>
    criteria.filter((item) => item.status === status).length;
  const met = count("met");
  const notMet = count("not_met");
  const questions = count("needs_farmer");
  const unknown = count("unknown");
  const parts = [
    met && `${met} ${plural(met, "spełniony", "spełnione", "spełnionych")}`,
    notMet &&
      `${notMet} ${plural(notMet, "niespełniony", "niespełnione", "niespełnionych")}`,
    questions &&
      `${questions} ${plural(questions, "pytanie", "pytania", "pytań")} do ciebie`,
    unknown && `${unknown} nie wiadomo`,
  ].filter(Boolean);
  const total = criteria.length;
  let text = `Z ${total} ${plural(total, "warunku", "warunków", "warunków")}: ${parts.join(", ")}.`;
  const deadline = criteria.find((item) => item.key === "deadline");
  if (
    criteria.some(
      (item) => item.status === "not_met" && item.key !== "deadline",
    )
  )
    text += " Ten nabór prawdopodobnie nie pasuje do tej działki.";
  if (deadline?.status === "not_met" && deadline.detail)
    text += ` ${deadline.detail}`;
  else if (questions > 0 && notMet === 0)
    text += " Odpowiedz na pytania poniżej i sprawdź warunki u instytucji.";
  return text;
}

/** Example finished check for a request (illustrative unless it is the Zakrzów windbreak). */
export function mockEligibilityCheck(
  request: EligibilityRequest,
  runId: string,
  today: string,
): EligibilityCheck {
  const { target, facts } = request;
  const day = request.date ?? today;
  const windbreak =
    facts?.action_kind === "windbreak" ||
    target.topic === "zadrzewienia" ||
    /zadrzewie/i.test(target.title);
  const well = target.topic === "studnia" || /studni/i.test(target.title);
  let criteria: EligibilityCriterion[];
  let window: [string | null, string | null] = [null, null];
  if (windbreak) criteria = windbreakCriteria(request, today);
  else if (well) {
    criteria = wellCriteria(request, day, today);
    window = [WELL_OPEN_FROM, WELL_OPEN_TO];
  } else
    criteria = previewCriteria(request, today).map((item) =>
      item.key === "deadline"
        ? {
            ...item,
            detail:
              "Nie znaleźliśmy w źródle potwierdzonego terminu składania wniosków.",
          }
        : item,
    );
  return {
    run_id: runId,
    status: "completed",
    target_title: target.title,
    target_url: target.url,
    analysis_date: day,
    criteria,
    open_from: window[0],
    open_to: window[1],
    summary: summarize(criteria),
    dropped: 0,
    cost_usd: null,
    checked_at: new Date().toISOString(),
    note: `${DEMO_NOTE} ${NOTE}`,
    historical: day < today,
  };
}
