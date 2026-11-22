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
  const digits = String(Math.round(Math.abs(value)));
  const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
  return `${value < 0 ? "-" : ""}${grouped}\u00a0zł`;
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
