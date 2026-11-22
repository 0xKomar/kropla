import type {
  Action,
  CropCode,
  EstimatePeriod,
  FundingStatus,
  LayerGroup,
  Level,
  LocalCall,
  LocalCallLevel,
  LocalCallTopic,
  Partner,
  Risk,
  SeasonRating,
  Source,
  Tone,
} from "../api/types";

const numberFormats = new Map<number, Intl.NumberFormat>();

/** Signed złoty amount per hectare and year, e.g. "+1 155 zł" or "−640 zł". */
export function formatGain(value: number): string {
  const sign = value > 0 ? "+" : value < 0 ? "\u2212" : "";
  return `${sign}${formatPln(Math.abs(value))}`;
}

/** Thousands of złoty with one decimal, e.g. "19,4 tys. zł". */
export function formatThousandsPln(value: number): string {
  if (Math.abs(value) < 1000) return formatPln(value);
  return `${formatNumber(value / 1000, 1)}\u00a0tys.\u00a0zł`;
}

/** Polish number with a fixed number of decimals, e.g. 0,99. */
export function formatNumber(value: number, decimals = 0): string {
  let format = numberFormats.get(decimals);
  if (!format) {
    format = new Intl.NumberFormat("pl-PL", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
    numberFormats.set(decimals, format);
  }
  return format.format(value);
}

/**
 * Rounded złoty amount with every thousand grouped, e.g. "3 500 zł". Unlike formatNumber,
 * four-digit sums are grouped too, matching the backend wording ("ok. 3 800 zł").
 */
export function formatPln(value: number): string {
  const grouped = groupDigits(String(Math.round(Math.abs(value))));
  return `${value < 0 ? "-" : ""}${grouped}\u00a0zł`;
}

/** "6000" -> "6 000" with non-breaking spaces. */
function groupDigits(digits: string): string {
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
}

/**
 * Złoty amounts inside free text from the web ("do 6000 zł", "6 000,00 PLN") written the
 * same way as formatPln: grouped thousands and no line break before the unit. Only numbers
 * right before a currency are touched, so years ("na 2027 r.") and percentages stay as they are.
 */
export function formatMoneyText(text: string): string {
  return text.replace(
    /(?<![\d.,])(\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)([.,]\d{1,2})?\s*(złotych|zł|PLN)(?![\p{L}])/gu,
    (_match, amount: string, fraction: string | undefined, unit: string) =>
      `${groupDigits(amount.replace(/\D/g, ""))}${fraction ?? ""}\u00a0${unit}`,
  );
}

export function formatHectares(areaHa: number): string {
  return `${formatNumber(areaHa, areaHa < 10 ? 2 : 1)} ha`;
}

/** "15 czerwca 2026" from an ISO date (YYYY-MM-DD) without timezone drift. */
export function formatDate(isoDate: string): string {
  const [year, month, day] = isoDate.slice(0, 10).split("-").map(Number);
  if (!year || !month || !day) return isoDate;
  return new Intl.DateTimeFormat("pl-PL", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(year, month - 1, day)));
}

/** "15.06.2026" (or "15.06" without the year) from an ISO date, without timezone drift. */
export function formatShortDate(isoDate: string, withYear = true): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoDate);
  if (!match) return isoDate;
  const [, year, month, day] = match;
  return withYear ? `${day}.${month}.${year}` : `${day}.${month}`;
}

/** "20.11.2026, 09:30" for a timestamp, in Polish time whatever the device zone. */
export function formatTimestamp(isoDateTime: string): string {
  const date = new Date(isoDateTime);
  if (Number.isNaN(date.getTime())) return isoDateTime;
  const parts = new Intl.DateTimeFormat("pl-PL", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Europe/Warsaw",
  }).formatToParts(date);
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === type)?.value ?? "";
  return `${part("day")}.${part("month")}.${part("year")}, ${part("hour")}:${part("minute")}`;
}

/**
 * Status chip text for a subsidy call found on the web. The status itself is computed by the
 * backend from the call dates; this only words it. `referenceYear` drops the year from an
 * upcoming start date when it falls in the same year.
 */
export function localCallStatusLabel(
  call: Pick<LocalCall, "status" | "open_from" | "open_to">,
  referenceYear?: number,
): string {
  switch (call.status) {
    case "open":
      return call.open_to
        ? `Otwarty do ${formatShortDate(call.open_to)}`
        : "Otwarty";
    case "upcoming": {
      if (!call.open_from) return "Wkrótce";
      const sameYear =
        referenceYear === undefined ||
        call.open_from.startsWith(String(referenceYear));
      return `Wkrótce od ${formatShortDate(call.open_from, !sameYear)}`;
    }
    case "closed":
      return call.open_to
        ? `Zakończony ${formatShortDate(call.open_to)}`
        : "Zakończony";
    default:
      return "Termin nieznany";
  }
}

/** Whole days from one ISO date to another (negative when `to` is earlier). */
export function daysBetween(fromIso: string, toIso: string): number | null {
  const day = (iso: string) => {
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
    return match
      ? Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
      : null;
  };
  const from = day(fromIso);
  const to = day(toIso);
  if (from === null || to === null) return null;
  return Math.round((to - from) / 86_400_000);
}

/**
 * Time left on an open call ("zostało 19 dni") or until an announced one starts ("za 51 dni"),
 * counted from the report's analysis date. Null when the date is missing or already past.
 */
export function localCallTimeLeft(
  call: Pick<LocalCall, "status" | "open_from" | "open_to">,
  analysisDate: string,
): string | null {
  if (call.status === "open" && call.open_to) {
    const days = daysBetween(analysisDate, call.open_to);
    if (days === null || days < 0) return null;
    if (days === 0) return "ostatni dzień";
    if (days === 1) return "został 1 dzień";
    return `${pluralize(days, "został", "zostały", "zostało")} ${days} dni`;
  }
  if (call.status === "upcoming" && call.open_from) {
    const days = daysBetween(analysisDate, call.open_from);
    if (days === null || days <= 0) return null;
    if (days === 1) return "od jutra";
    return `za ${days} dni`;
  }
  return null;
}

/** Status chip text with the time left when the analysis date is known. */
export function localCallDeadlineLabel(
  call: Pick<LocalCall, "status" | "open_from" | "open_to">,
  analysisDate?: string,
  referenceYear?: number,
): string {
  const year =
    referenceYear ??
    (analysisDate ? Number(analysisDate.slice(0, 4)) || undefined : undefined);
  const status = localCallStatusLabel(call, year);
  const left = analysisDate ? localCallTimeLeft(call, analysisDate) : null;
  return left ? `${status} · ${left}` : status;
}

export const localCallLevelLabels: Record<LocalCallLevel, string> = {
  gmina: "Gmina",
  powiat: "Powiat",
  wojewodztwo: "Województwo",
  kraj: "Kraj",
};

export const localCallTopicLabels: Record<LocalCallTopic, string> = {
  studnia: "Studnia",
  retencja: "Mała retencja",
  deszczowka: "Deszczówka",
  spolka_wodna: "Spółki wodne",
  melioracja: "Melioracja",
  zadrzewienia: "Zadrzewienia",
  nawadnianie: "Nawadnianie",
  inne: "Inne",
};

export function formatSeconds(seconds: number): string {
  return `${formatNumber(seconds, seconds < 10 ? 1 : 0)} s`;
}

/** Local date as YYYY-MM-DD. */
export function isoDay(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** Earliest analysis date allowed: the same day 10 years ago. */
export function minAnalysisDay(today: Date): string {
  const earliest = new Date(today);
  earliest.setFullYear(today.getFullYear() - 10);
  return isoDay(earliest);
}

export const cropFallbackLabels: Record<CropCode, string> = {
  winter_wheat: "Pszenica ozima",
  winter_rapeseed: "Rzepak ozimy",
  winter_rye: "Żyto ozime",
  winter_triticale: "Pszenżyto ozime",
  spring_barley: "Jęczmień jary",
  oats: "Owies",
  maize: "Kukurydza",
  potato: "Ziemniaki",
  sugar_beet: "Burak cukrowy",
  grassland: "Łąka lub pastwisko",
};

export const levelLabels: Record<Level, string> = {
  low: "niskie",
  medium: "średnie",
  high: "wysokie",
};

export const effortLabels: Record<Level, string> = {
  low: "Mały wysiłek",
  medium: "Średni wysiłek",
  high: "Duży wysiłek",
};

export const fundingStatusLabels: Record<FundingStatus, string> = {
  likely: "Prawdopodobnie kwalifikuje się",
  check: "Do sprawdzenia",
  unavailable: "Brak dofinansowania",
};

/** What an estimate covers, shown right after the amount. */
export const estimatePeriodLabels: Record<EstimatePeriod, string> = {
  total: "łącznie",
  per_year: "rocznie",
};

export const effortDots: Record<Level, number> = { low: 1, medium: 2, high: 3 };

export const toneLabels: Record<Tone, string> = {
  good: "Dobra wiadomość",
  info: "Dla informacji",
  warning: "Uwaga",
  alert: "Ważne",
};

export const ratingLabels: Record<SeasonRating, string> = {
  wet: "Mokry",
  normal: "Normalny",
  dry: "Suchy",
  very_dry: "Bardzo suchy",
};

export const layerGroupLabels: Record<LayerGroup, string> = {
  water: "Woda",
  retention: "Retencja",
  risk: "Zagrożenia",
  context: "Otoczenie",
};

export const actionKindLabels: Record<Action["kind"], string> = {
  pond: "Zbiornik",
  weir: "Zastawka",
  windbreak: "Pas drzew",
  depression: "Zagłębienie",
  soil: "Uprawa",
  drainage: "Odwodnienie",
};

export const partnerKindLabels: Record<Partner["kind"], string> = {
  neighbour: "Sąsiad",
  road_manager: "Zarządca drogi",
  forest: "Lasy Państwowe",
  railway: "Zarządca kolei",
  water_authority: "Wody Polskie",
  kowr: "KOWR",
};

export const riskKindLabels: Record<Risk["kind"], string> = {
  erosion: "Erozja",
  waterlogging: "Stojąca woda",
  drying: "Przesychanie",
  wind: "Wiatr",
  inflow: "Napływ wody",
  drought: "Susza",
};

/** Resolves source ids to their names, skipping unknown ids. */
export function sourceNames(ids: string[], sources: Source[]): string[] {
  return ids.flatMap((id) => {
    const source = sources.find((s) => s.id === id);
    return source ? [source.name] : [];
  });
}

/** "6 z 10 sezonów" with the right Polish plural of the noun. */
export function pluralize(
  count: number,
  one: string,
  few: string,
  many: string,
): string {
  if (count === 1) return one;
  const lastTwo = count % 100;
  const last = count % 10;
  if (last >= 2 && last <= 4 && (lastTwo < 12 || lastTwo > 14)) return few;
  return many;
}

const TERYT_ID = /^\d{6}_\d\.\d{4}\.\S+$/;

/** True when the query already is a full TERYT parcel id. */
export function isTerytId(query: string): boolean {
  return TERYT_ID.test(query.trim());
}
