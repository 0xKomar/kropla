import { useEffect, useRef, useState } from "react";
import { ApiRequestError, type ApiService } from "../api/client";
import type {
  Crop,
  CropCode,
  ParcelReport,
  ParcelSummary,
  PolaCitation,
  PolaMessage,
  PolaReportContext,
} from "../api/types";
import polaAvatar from "../assets/pola.png";
import { formatGain, formatPln } from "../lib/format";

type ChatEntry = PolaMessage & {
  id: number;
  citations?: PolaCitation[];
  checkedOn?: string;
};

const suggested = [
  "Jakie dofinansowanie pasuje do tego obszaru?",
  "Od czego zacząć, żeby zatrzymać wodę?",
  "Co mi się najbardziej opłaci na tym polu?",
];

function moneyLines(report: ParcelReport): string[] {
  const money = report.economics;
  if (money?.status !== "available") return [];
  const lines: string[] = [];
  if (money.margin_zl_ha_mean != null)
    lines.push(
      `Nadwyżka bezpośrednia z ha: średnio ${formatPln(money.margin_zl_ha_mean)}, najgorzej ${formatPln(money.margin_zl_ha_worst ?? 0)} (${money.worst_year ?? "–"}); strata plonu > 20% w ${money.loss_years} z ${money.n_years} sezonów.`,
    );
  if (money.dry_deficit_mm != null)
    lines.push(
      `Niedobór w suchym roku ${Math.round(money.dry_deficit_mm)} mm: ${(money.causes ?? []).map((c) => `${c.label} ${Math.round(c.mm)} mm`).join(", ")}.`,
    );
  for (const m of money.measures ?? [])
    lines.push(
      `${m.title}: ${formatGain(m.gain_zl_ha_year)}/ha rocznie (od ${formatGain(m.gain_low_zl_ha_year)} do ${formatGain(m.gain_high_zl_ha_year)}), na plus w ${m.years_positive} z ${m.n_years} sezonów.`,
    );
  const crops = (money.crop_options ?? []).slice(0, 5);
  if (crops.length)
    lines.push(
      `Uprawy na tym polu (nadwyżka z ha): ${crops.map((o) => `${o.label}${o.current ? " (obecna)" : ""} ${formatPln(o.margin_zl_ha_mean)}`).join(", ")}.`,
    );
  return lines.slice(0, 12);
}

function reportContext(
  report: ParcelReport,
  isDemo: boolean,
): PolaReportContext {
  const text = (value: string) => value.slice(0, 1200);
  return {
    area_ha: report.parcel.area_ha,
    commune: report.parcel.commune,
    county: report.parcel.county,
    voivodeship: report.parcel.voivodeship,
    parcel_count: Math.max(1, report.parcel.parcel_ids?.length ?? 0),
    crop: report.crop,
    analysis_date: report.analysis_date,
    terrain_mode: report.terrain_mode ?? "native",
    headline: text(report.headline),
    findings: report.findings
      .slice(0, 10)
      .map((item) => text(`${item.title}: ${item.text}`)),
    risks: report.risks
      .slice(0, 10)
      .map((item) => text(`${item.title}: ${item.text}`)),
    actions: report.actions
      .slice(0, 10)
      .map((item) => text(`${item.title}: ${item.benefit}`)),
    water_summary: text(report.water.summary),
    soil_summary: text(report.water.soil?.plain ?? ""),
    limitations: report.limitations.slice(0, 15).map(text),
    money: moneyLines(report).map(text),
    is_demo: isDemo,
  };
}

function AnswerText({
  text,
  citations,
}: {
  text: string;
  citations: PolaCitation[];
}) {
  const chars = Array.from(text);
  const ordered = [...citations].sort((a, b) => a.start_index - b.start_index);
  const sourceUrls = [...new Set(citations.map((citation) => citation.url))];
  const pieces: React.ReactNode[] = [];
  let cursor = 0;
  const clean = (value: string) =>
    value
      .replace(/\*\*(.*?)\*\*/gs, "$1")
      .replace(/^#{1,6}\s+/gm, "")
      .replace(/^\|?[ \t:|-]+\|?[ \t]*$/gm, "")
      .replace(/[ \t]*\|[ \t]*/g, " · ");
  for (const citation of ordered) {
    if (citation.start_index < cursor || citation.end_index > chars.length)
      continue;
    pieces.push(clean(chars.slice(cursor, citation.start_index).join("")));
    const original = chars
      .slice(citation.start_index, citation.end_index)
      .join("");
    const label = /\]\(https?:\/\//.test(original)
      ? ` [Źródło ${sourceUrls.indexOf(citation.url) + 1} ↗]`
      : `${clean(original)} [Źródło ${sourceUrls.indexOf(citation.url) + 1} ↗]`;
    pieces.push(
      <a
        key={`${citation.start_index}-${citation.url}`}
        href={citation.url}
        target="_blank"
        rel="noreferrer noopener"
        title={citation.title}
      >
        {label}
      </a>,
    );
    cursor = citation.end_index;
  }
  pieces.push(clean(chars.slice(cursor).join("")));
  return <p className="pola-message-text">{pieces}</p>;
}

export function PolaChat({
  open,
  mobile,
  report,
  parcel,
  crops,
  crop,
  analysisStatus,
  analysisError,
  isDemo,
  onOpen,
  onClose,
  onPickOnMap,
  onFindParcel,
  onCropChange,
  onAnalyze,
  onChat,
}: {
  open: boolean;
  mobile: boolean;
  report: ParcelReport | null;
  parcel: ParcelSummary | null;
  crops: Crop[];
  crop: CropCode;
  analysisStatus: "idle" | "running" | "complete" | "error";
  analysisError: string | null;
  isDemo: boolean;
  onOpen: () => void;
  onClose: () => void;
  onPickOnMap: () => void;
  onFindParcel: (query: string, signal: AbortSignal) => Promise<ParcelSummary>;
  onCropChange: (crop: CropCode) => void;
  onAnalyze: () => void;
  onChat: ApiService["chat"];
}) {
  const [draft, setDraft] = useState("");
  const [messages, setMessages] = useState<ChatEntry[]>([]);
  const [pending, setPending] = useState<"parcel" | "chat" | null>(null);
  const [error, setError] = useState("");
  const controller = useRef<AbortController | null>(null);
  const nextId = useRef(0);
  const scrollArea = useRef<HTMLDivElement>(null);
  const title = useRef<HTMLHeadingElement>(null);

  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => {
    if (open) title.current?.focus({ preventScroll: true });
  }, [open]);
  useEffect(() => {
    const area = scrollArea.current;
    if (area && open && (messages.length > 0 || analysisStatus === "running")) {
      area.scrollTo({ top: area.scrollHeight, behavior: "smooth" });
    }
  }, [messages.length, analysisStatus, open]);

  const send = async (question: string) => {
    const content = question.trim();
    if (!content || pending) return;
    const userMessage: ChatEntry = {
      id: nextId.current++,
      role: "user",
      content,
    };
    const next = [...messages, userMessage];
    setMessages(next);
    setDraft("");
    setError("");
    const current = new AbortController();
    controller.current = current;

    const identifier = content.match(/\b\d{6}_\d\.\d{4}\.[a-zA-Z0-9/-]+/u)?.[0];
    const namedParcel =
      !parcel &&
      /^[\p{L}][\p{L}\p{M} .'-]{1,60}\s+\d+[a-zA-Z]?(?:\/\d+)?$/u.test(content);
    const query = identifier ?? (namedParcel ? content : null);
    setPending(query ? "parcel" : "chat");
    let timedOut = false;
    const deadline = query
      ? window.setTimeout(() => {
          timedOut = true;
          current.abort();
        }, 12_000)
      : undefined;
    try {
      if (query) {
        const found = await onFindParcel(query, current.signal);
        if (current.signal.aborted) return;
        setMessages([
          ...next,
          {
            id: nextId.current++,
            role: "assistant",
            content:
              report?.parcel.id === found.id &&
              (report.parcel.parcel_ids?.length ?? 0) < 2
                ? `Ta działka ${found.number} jest już wybrana i mam jej raport. Możesz zapytać mnie o wyniki.`
                : `Znalazłam działkę ${found.number}${found.precinct ? ` w obrębie ${found.precinct}` : ""}. Co na niej rośnie? Wybierz uprawę poniżej, a przygotuję analizę.`,
          },
        ]);
      } else {
        const response = await onChat(
          {
            report: report ? reportContext(report, isDemo) : null,
            parcel: parcel
              ? {
                  number: parcel.number.slice(0, 100),
                  precinct: parcel.precinct.slice(0, 150),
                  commune: parcel.commune.slice(0, 150),
                  county: parcel.county.slice(0, 150),
                  voivodeship: parcel.voivodeship.slice(0, 150),
                  area_ha: parcel.area_ha,
                  crop,
                }
              : null,
            messages: next.slice(-16).map((message) => ({
              role: message.role,
              content: message.content.slice(0, 6000),
            })),
          },
          current.signal,
        );
        if (current.signal.aborted) return;
        setMessages([
          ...next,
          {
            id: nextId.current++,
            role: "assistant",
            content: response.answer,
            citations: response.citations,
            checkedOn: response.checked_on,
          },
        ]);
      }
    } catch (cause) {
      if (current.signal.aborted && !timedOut) return;
      setMessages(messages);
      setDraft(content);
      setError(
        timedOut
          ? "Źródło danych o działkach długo nie odpowiada. Spróbuj ponownie."
          : cause instanceof ApiRequestError
            ? cause.message
            : "Nie udało się odpowiedzieć. Spróbuj ponownie.",
      );
    } finally {
      window.clearTimeout(deadline);
      if (!current.signal.aborted || timedOut) setPending(null);
    }
  };

  return (
    <div className="pola-shell no-print">
      {!open ? (
        <button
          type="button"
          className="pola-launcher"
          onClick={onOpen}
          aria-label="Otwórz czat z Polą"
        >
          <img className="pola-launcher-avatar" src={polaAvatar} alt="" />
          <span>Zapytaj Polę</span>
        </button>
      ) : (
        <section
          className="pola-widget"
          role="dialog"
          aria-modal={mobile || undefined}
          aria-labelledby="pola-title"
        >
          <header className="pola-header">
            <img className="pola-avatar" src={polaAvatar} alt="" />
            <div className="pola-header-copy">
              <h2 id="pola-title" ref={title} tabIndex={-1}>
                Pola
              </h2>
              <p>Twoja asystentka od wody i wsparcia</p>
            </div>
            <button type="button" className="pola-map-button" onClick={onClose}>
              Mapa
            </button>
            <button
              type="button"
              className="pola-close"
              aria-label="Zamknij czat Poli"
              onClick={onClose}
            >
              ×
            </button>
          </header>

          <div className="pola-scroll" ref={scrollArea}>
            <div className="pola-intro">
              <img className="pola-intro-avatar" src={polaAvatar} alt="" />
              <div>
                <span className="pola-speaker">Pola</span>
                <p>
                  Cześć! Pomogę Ci zadbać o wodę na polu i znaleźć pasujące
                  wsparcie.
                </p>
                {!parcel ? (
                  <p>
                    Na początek: jaka jest Twoja działka? Wpisz jej pełny
                    identyfikator albo nazwę obrębu i numer.
                  </p>
                ) : null}
              </div>
            </div>

            {!parcel ? (
              <button
                type="button"
                className="pola-map-pick"
                onClick={onPickOnMap}
              >
                Wybierz działkę na mapie ↗
              </button>
            ) : null}

            <div
              className="pola-messages"
              role="log"
              aria-live="polite"
              aria-label="Wiadomości z Polą"
            >
              {messages.map((message) => {
                const citations = message.citations ?? [];
                const sources = [
                  ...new Map(
                    citations.map((source) => [source.url, source]),
                  ).values(),
                ];
                return (
                  <div
                    key={message.id}
                    className={`pola-message pola-message-${message.role}`}
                  >
                    <span className="pola-speaker">
                      {message.role === "user" ? "Ty" : "Pola"}
                    </span>
                    <AnswerText text={message.content} citations={citations} />
                    {message.role === "assistant" && sources.length > 0 ? (
                      <div className="pola-sources">
                        <span>Źródła · sprawdzone {message.checkedOn}</span>
                        {sources.map((source) => (
                          <a
                            key={source.url}
                            href={source.url}
                            target="_blank"
                            rel="noreferrer noopener"
                          >
                            {source.title} ↗
                          </a>
                        ))}
                      </div>
                    ) : null}
                    {message.role === "assistant" &&
                    message.checkedOn &&
                    sources.length === 0 &&
                    /dofinans|dotac|dopłat|nab[oó]r|ekoschemat/i.test(
                      message.content,
                    ) ? (
                      <p className="pola-unverified">
                        Nie udało się potwierdzić tej odpowiedzi w źródłach
                        urzędowych. Sprawdź warunki programu przed złożeniem
                        wniosku.
                      </p>
                    ) : null}
                  </div>
                );
              })}
              {pending ? (
                <p className="pola-pending" role="status">
                  {pending === "parcel"
                    ? "Szukam działki…"
                    : "Pola sprawdza odpowiedź…"}
                </p>
              ) : null}
            </div>

            {parcel ? (
              <div className="pola-parcel">
                <span className="pola-parcel-label">WYBRANA DZIAŁKA</span>
                <strong>
                  {report?.parcel.parcel_ids &&
                  report.parcel.parcel_ids.length > 1
                    ? `Wspólny obszar · ${report.parcel.parcel_ids.length} działek`
                    : `Działka ${parcel.number}`}
                </strong>
                {parcel.precinct ? (
                  <span>
                    {parcel.precinct}
                    {parcel.commune ? ` · gm. ${parcel.commune}` : ""}
                  </span>
                ) : null}
                {analysisStatus === "running" ? (
                  <p role="status">
                    Przygotowuję analizę działki. To może chwilę potrwać…
                  </p>
                ) : null}
                {analysisStatus === "error" ? (
                  <p className="pola-error" role="alert">
                    {analysisError ?? "Nie udało się przygotować analizy."}
                  </p>
                ) : null}
                {analysisStatus === "idle" || analysisStatus === "error" ? (
                  <div className="pola-analysis-controls">
                    <label htmlFor="pola-crop">Co rośnie na tej działce?</label>
                    <select
                      id="pola-crop"
                      value={crop}
                      onChange={(event) =>
                        onCropChange(event.target.value as CropCode)
                      }
                    >
                      {crops.map((item) => (
                        <option key={item.code} value={item.code}>
                          {item.label}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      className="button button-primary"
                      onClick={onAnalyze}
                    >
                      Przeanalizuj działkę
                    </button>
                  </div>
                ) : null}
                {analysisStatus === "complete" ? (
                  <p>
                    Analiza jest gotowa. Możesz zapytać mnie o wyniki i
                    dofinansowania.
                  </p>
                ) : null}
              </div>
            ) : null}

            {report && !messages.some((message) => message.checkedOn) ? (
              <div className="pola-suggestions">
                {suggested.map((question) => (
                  <button
                    key={question}
                    type="button"
                    onClick={() => void send(question)}
                    disabled={pending !== null}
                  >
                    {question}
                  </button>
                ))}
              </div>
            ) : null}
            {error ? (
              <p className="pola-error" role="alert">
                {error}
              </p>
            ) : null}
          </div>

          <div className="pola-composer">
            <form
              className="pola-form"
              onSubmit={(event) => {
                event.preventDefault();
                void send(draft);
              }}
            >
              <label htmlFor="pola-question" className="visually-hidden">
                Twoja wiadomość
              </label>
              <textarea
                id="pola-question"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (
                    event.key === "Enter" &&
                    !event.shiftKey &&
                    !event.nativeEvent.isComposing
                  ) {
                    event.preventDefault();
                    void send(draft);
                  }
                }}
                placeholder={
                  parcel ? "Napisz do Poli…" : "Np. 260305_5.0022.271/2"
                }
                rows={2}
                maxLength={6000}
                disabled={pending !== null}
              />
              <button
                type="submit"
                className="button button-primary"
                disabled={pending !== null || !draft.trim()}
              >
                Wyślij
              </button>
            </form>
            <p className="pola-privacy">
              Wiadomości i dane wybranej działki oraz analizy wysyłamy do
              OpenAI.
            </p>
          </div>
        </section>
      )}
    </div>
  );
}
