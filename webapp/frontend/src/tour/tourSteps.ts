import type { StepAvailability, TourContext } from "./tourState";

/** What the tour may ask the app to do so each step has something real to point at. */
export interface TourControls {
  /** Open or close the Pola chat (the phone start screen). */
  showPola: (open: boolean) => void;
  /** Show the parcel card (crop, date, "Sprawdź wodę") in an open panel. */
  showParcelForm: () => void;
  /** Show the finished report in an open panel (full height on a phone). */
  showReport: () => void;
  /** Show a view once a report exists: the Pulpit, the actions page or the full map. */
  showPage: (page: "pulpit" | "dzialania" | "mapa") => void;
  /** Search the bundled example parcel, the same way as typing it into the search box. */
  loadExample: () => void;
  /** Press "Sprawdź wodę" for the selected parcel, crop and date. */
  runAnalysis: () => void;
}

export interface TourStep extends StepAvailability {
  title: string;
  body: string | ((ctx: TourContext) => string);
  /** CSS selectors; the first visible match of each is spotlighted together. None: centred card. */
  targets?: (ctx: TourContext) => string[];
  /** Runs once when the step opens. */
  before?: () => void;
  /** Runs while the step is open, until its target exists (open a collapsed section…). */
  ensure?: () => void;
  /** Preferred side of the card on wide screens. */
  placement?: "right" | "below";
  /** Optional button that drives the demo; the tour moves on once `done` holds. */
  action?: {
    label: string;
    pendingLabel: string;
    show: (ctx: TourContext) => boolean;
    run: () => void;
    done: (ctx: TourContext) => boolean;
    /** Go to the next step when done (otherwise stay and show the result). */
    advance: boolean;
  };
  /** Text instead of the body while the step's target cannot exist yet. */
  waiting?: (ctx: TourContext) => string | null;
}

/** Bundled public demo parcel (Zakrzów 271/2, gm. Skalbmierz); the full id is unambiguous. */
export const EXAMPLE_PARCEL_QUERY = "260305_5.0022.271/2";

/** Click a collapsed report section open; no-op when it is open or not rendered. */
function openSection(id: string): void {
  document
    .querySelector<HTMLButtonElement>(
      `#${id} .section-button[aria-expanded="false"]`,
    )
    ?.click();
}

export function buildTourSteps(controls: TourControls): TourStep[] {
  return [
    {
      id: "pola-home",
      when: (ctx) => ctx.mobile,
      title: "Cześć, jestem Pola",
      body: "Tu możesz napisać do mnie numer działki. Przycisk „Mapa” otwiera mapę, a ja pokażę Ci, co na niej jest.",
      targets: () => [".pola-map-button"],
      before: () => controls.showPola(true),
    },
    {
      id: "search",
      title: "Znajdź swoją działkę",
      body: "Wpisz numer działki, np. „Zakrzów 271/2”, albo po prostu kliknij ją na mapie.",
      targets: () => [".topbar .search-field"],
      before: () => controls.showPola(false),
      placement: "below",
    },
    {
      id: "map",
      title: "Działka na mapie",
      body: (ctx) =>
        ctx.hasParcel
          ? "Wybraną działkę obrysowuję na czerwono. Możesz dodać kolejne działki i sprawdzić je razem."
          : "Kliknij działkę na mapie, a obrysuję ją na czerwono. Mogę też pokazać wszystko na przykładowej działce w Zakrzowie.",
      targets: (ctx) => (ctx.hasParcel ? [".leaflet-parcel-pane path"] : []),
      provides: "hasParcel",
      before: () => controls.showPola(false),
      action: {
        label: "Pokaż na przykładowej działce",
        pendingLabel: "Szukam działki…",
        show: (ctx) => !ctx.hasParcel,
        run: controls.loadExample,
        done: (ctx) => ctx.hasParcel,
        advance: false,
      },
    },
    {
      id: "crop",
      when: (ctx) => ctx.hasParcel && !ctx.loading,
      title: "Uprawa i data",
      body: "Wybierz, co rośnie na polu. W „Więcej opcji” możesz sprawdzić inny dzień, do 10 lat wstecz.",
      targets: () => [".parcel-card .field", ".parcel-card .options"],
      before: controls.showParcelForm,
      placement: "right",
    },
    {
      id: "run",
      when: (ctx) => ctx.hasParcel && !ctx.loading,
      title: "Sprawdź wodę",
      body: "Ten przycisk uruchamia analizę: spływ wody, zastoiska, susza i gleba na Twojej działce.",
      targets: () => ['.parcel-card button[type="submit"]'],
      provides: "hasReport",
      before: controls.showParcelForm,
      placement: "right",
      action: {
        label: "Uruchom analizę",
        pendingLabel: "Analizuję działkę…",
        show: (ctx) => !ctx.hasReport,
        run: controls.runAnalysis,
        done: (ctx) => ctx.hasReport || ctx.loading,
        advance: true,
      },
    },
    {
      id: "pulpit",
      when: (ctx) => ctx.hasReport,
      title: "Twój pulpit",
      body: "Tu masz w skrócie: wodę w glebie, najlepszy krok w złotówkach, przyczyny niedoboru i dochód z hektara w kolejnych latach.",
      targets: () => [".ws-side"],
      before: () => controls.showPage("pulpit"),
      waiting: (ctx) =>
        ctx.loading && !ctx.hasReport
          ? "Analizuję działkę. Pulpit pojawi się za chwilę."
          : null,
    },
    {
      id: "plan",
      when: (ctx) => ctx.hasReport,
      title: "Działania i wnioski",
      body: "Tu wybierasz działania do planu i odhaczasz kroki. Przy zastawkach widać, czyja zgoda jest potrzebna, i można pobrać gotowe pismo do Wód Polskich.",
      targets: () => [".ws-plan"],
      before: () => controls.showPage("dzialania"),
    },
    {
      id: "headline",
      when: (ctx) => ctx.hasReport || ctx.loading,
      title: "Najważniejsze na początek",
      body: "Na górze raportu jest główny wniosek i jedno działanie, od którego warto zacząć.",
      targets: () => [".report .headline", ".report .farm-decision"],
      before: controls.showReport,
      placement: "right",
      waiting: (ctx) =>
        ctx.loading && !ctx.hasReport
          ? "Analizuję działkę. Raport pojawi się tutaj za chwilę."
          : null,
    },
    {
      id: "actions",
      when: (ctx) => ctx.hasReport && ctx.hasActions,
      title: "Co warto zrobić",
      body: "Tu są proponowane działania z kosztem i formalnościami. Blok „Dofinansowanie” podpowiada, z jakiego programu można pokryć część wydatków.",
      targets: () => ["#actions .funding"],
      before: controls.showReport,
      ensure: () => {
        openSection("actions");
        const actions = document.querySelector("#actions");
        if (actions && !actions.querySelector(".action-body:not([hidden])"))
          actions.querySelector<HTMLButtonElement>(".action-head")?.click();
      },
      placement: "right",
    },
    {
      id: "local",
      when: (ctx) => ctx.hasReport && ctx.hasLocalFunding,
      title: "Nabory w twojej okolicy",
      body: "Tu są nabory dotacji z gminy, województwa i ARiMR znalezione w internecie. Przed wnioskiem sprawdź warunki w podanym źródle.",
      targets: () => ["#local-title", "#local .local-call"],
      before: controls.showReport,
      ensure: () => openSection("local"),
      placement: "right",
    },
    {
      id: "layers",
      title: "Warstwy i znaczniki",
      body: (ctx) =>
        ctx.hasReport
          ? "Tym przyciskiem włączasz warstwy, np. spływ wody i gleby. Znaczniki z literami na mapie to miejsca proponowanych działań."
          : "Tym przyciskiem włączasz warstwy, np. granice działek, gleby i ukształtowanie terenu.",
      targets: () => [".tool-rail .layers-button"],
      before: () => {
        controls.showPola(false);
        controls.showPage("mapa");
      },
      placement: "right",
    },
    {
      id: "pola",
      title: "Zapytaj mnie",
      body: "Masz pytanie o wodę albo dotacje? Kliknij tutaj i napisz do mnie. Odpowiadam na podstawie raportu i stron urzędowych.",
      targets: () => [".pola-launcher"],
      before: () => {
        controls.showPola(false);
        controls.showPage("mapa");
      },
    },
    {
      id: "print",
      when: (ctx) => ctx.hasReport,
      title: "Wydruk i PDF",
      body: "Raport możesz wydrukować albo zapisać jako PDF, np. dla doradcy rolnego albo do wniosku.",
      targets: () => [".report-actions .button"],
      before: controls.showReport,
      placement: "right",
    },
  ];
}
