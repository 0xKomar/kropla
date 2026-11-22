// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  renderHook,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiRequestError } from "../api/client";
import { createMockService } from "../api/mockService";
import type {
  EligibilityCheck,
  EligibilityRequest,
  EligibilityStart,
  LocalCall,
} from "../api/types";
import {
  mockEligibilityCheck,
  previewCriteria,
} from "../mocks/eligibilityChecks";
import { skalbmierzLocalFunding } from "../mocks/skalbmierzLocalFunding";
import { mockCrops, zakrzowReport } from "../mocks/zakrzowReport";
import {
  actionFacts,
  ELIGIBILITY_POLL_MS,
  ELIGIBILITY_TIMEOUT_MS,
  type EligibilityApi,
  EligibilityChecker,
  EligibilityContext,
  type EligibilityEnv,
  factNumber,
  naturaStatus,
  reportFacts,
  RUNNING_MESSAGE,
  useEligibilityCheck,
} from "./Eligibility";
import { LocalFunding, type LocalFundingState } from "./LocalFunding";
import { ReportPanel } from "./ReportPanel";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const RUN_ID = "0ca533ba4080088842031614";
const BUTTON = "Sprawdź, czy moja działka spełnia warunki";

const request: EligibilityRequest = {
  parcel_id: "260305_5.0022.271/2",
  date: "2026-11-22",
  target: {
    kind: "catalogue",
    title: "Dopłata do zadrzewień śródpolnych (ARiMR)",
    url: "https://www.gov.pl/web/rolnictwo/tworzenie-zadrzewien-srodpolnych",
    program: "PS WPR I.10.12",
  },
  facts: { action_kind: "windbreak", windbreak_length_m: 150 },
};

const done: EligibilityCheck = mockEligibilityCheck(
  request,
  RUN_ID,
  "2026-11-22",
);

const running = (): EligibilityCheck => ({
  ...done,
  status: "running",
  criteria: previewCriteria(request),
  summary: null,
});

const started = (
  status: EligibilityStart["status"] = "running",
  note: string | null = null,
): EligibilityStart => ({
  run_id: RUN_ID,
  status,
  criteria_preview: previewCriteria(request),
  note,
});

function fakeApi(
  start: EligibilityApi["start"],
  poll: EligibilityApi["poll"],
): EligibilityApi & {
  start: ReturnType<typeof vi.fn>;
  poll: ReturnType<typeof vi.fn>;
} {
  return { start: vi.fn(start), poll: vi.fn(poll) };
}

/** Lets pending promises settle under fake timers. */
async function flush(ms = 0) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("facts from the report", () => {
  it("reads numbers from fact values", () => {
    expect(factNumber("ok. 1 200 m²")).toBe(1200);
    expect(factNumber("150 m")).toBe(150);
    expect(factNumber("0,15 ha")).toBe(0.15);
    expect(factNumber("brak")).toBeNull();
  });

  it("takes the windbreak length and action kind from the action", () => {
    const windbreak = zakrzowReport.actions.find((a) => a.kind === "windbreak");
    expect(windbreak && actionFacts(windbreak)).toEqual({
      action_kind: "windbreak",
      windbreak_length_m: 150,
    });
    const pond = {
      ...zakrzowReport.actions[0],
      why: {
        ...zakrzowReport.actions[0]?.why,
        facts: [
          { label: "Powierzchnia wody przy grobli 1,5 m", value: "640 m²" },
        ],
      },
    } as (typeof zakrzowReport.actions)[number];
    expect(actionFacts(pond)).toEqual({
      action_kind: "pond",
      pond_area_m2: 640,
    });
  });

  it("words Natura 2000 the way the catalogue does, unknown when unchecked", () => {
    expect(naturaStatus(zakrzowReport)).toBeNull();
    const withReason = (reason: string) =>
      ({
        ...zakrzowReport,
        actions: [
          {
            ...zakrzowReport.actions[0],
            funding: [
              {
                ...zakrzowReport.actions[0]?.funding?.[0],
                reason,
                conditions: [],
              },
            ],
          },
        ],
      }) as typeof zakrzowReport;
    expect(
      naturaStatus(withReason("Działka leży poza obszarami Natura 2000.")),
    ).toBe(false);
    const inSite = {
      ...zakrzowReport,
      actions: [
        {
          ...zakrzowReport.actions[0],
          funding: [
            {
              ...zakrzowReport.actions[0]?.funding?.[0],
              reason: "Działka leży w obszarze Natura 2000 (Ostoja).",
              conditions: [],
            },
          ],
        },
      ],
    } as typeof zakrzowReport;
    expect(naturaStatus(inSite)).toBe(true);
    expect(naturaStatus({ ...zakrzowReport, actions: [] })).toBeNull();
    expect(reportFacts(zakrzowReport, "Pszenica ozima")).toEqual({
      area_ha: zakrzowReport.parcel.area_ha,
      crop: "Pszenica ozima",
      natura2000: null,
    });
  });
});

describe("useEligibilityCheck", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  it("starts, polls every 3 s and stops when the check completes", async () => {
    let polls = 0;
    const api = fakeApi(
      () => Promise.resolve(started()),
      () => Promise.resolve(++polls < 2 ? running() : done),
    );
    const { result } = renderHook(() => useEligibilityCheck(api, request));
    expect(result.current).toEqual({ phase: "running", criteria: [] });
    await flush();
    expect(api.start).toHaveBeenCalledWith(request, expect.any(AbortSignal));
    expect(result.current.phase).toBe("running");
    expect(
      result.current.phase === "running" && result.current.criteria,
    ).toHaveLength(5);
    expect(api.poll).not.toHaveBeenCalled();

    await flush(ELIGIBILITY_POLL_MS);
    expect(api.poll).toHaveBeenCalledTimes(1);
    expect(result.current.phase).toBe("running");
    await flush(ELIGIBILITY_POLL_MS);
    expect(api.poll).toHaveBeenCalledTimes(2);
    expect(result.current).toEqual({ phase: "done", check: done });
    await flush(ELIGIBILITY_POLL_MS * 3);
    expect(api.poll).toHaveBeenCalledTimes(2);
  });

  it("stays idle without a request and fetches a cached answer at once", async () => {
    const api = fakeApi(
      () => Promise.resolve(started("completed")),
      () => Promise.resolve(done),
    );
    const idle = renderHook(() => useEligibilityCheck(api, null));
    expect(idle.result.current).toEqual({ phase: "idle" });
    const { result } = renderHook(() => useEligibilityCheck(api, request));
    await flush();
    expect(api.start).toHaveBeenCalledTimes(1);
    expect(api.poll).toHaveBeenCalledWith(RUN_ID, expect.any(AbortSignal));
    expect(result.current.phase).toBe("done");
  });

  it("aborts the request and stops polling on unmount", async () => {
    const signals: AbortSignal[] = [];
    const api = fakeApi(
      (_body, signal) => {
        if (signal) signals.push(signal);
        return Promise.resolve(started());
      },
      () => Promise.resolve(running()),
    );
    const { unmount } = renderHook(() => useEligibilityCheck(api, request));
    await flush();
    unmount();
    expect(signals[0]?.aborted).toBe(true);
    await flush(ELIGIBILITY_POLL_MS * 2);
    expect(api.poll).not.toHaveBeenCalled();
  });

  it("drops a late answer when the parcel changes", async () => {
    const signals: AbortSignal[] = [];
    let resolveFirst: (value: EligibilityStart) => void = () => {};
    const api = fakeApi(
      (body, signal) => {
        if (signal) signals.push(signal);
        if (body.parcel_id === request.parcel_id)
          return new Promise((resolve) => {
            resolveFirst = resolve;
          });
        return Promise.resolve(started("failed", "Nie znaleźliśmy działki."));
      },
      () => Promise.resolve(done),
    );
    const { result, rerender } = renderHook(
      ({ body }: { body: EligibilityRequest }) =>
        useEligibilityCheck(api, body),
      { initialProps: { body: request } },
    );
    rerender({ body: { ...request, parcel_id: "020101_1.0001.1" } });
    expect(signals[0]?.aborted).toBe(true);
    await flush();
    resolveFirst(started());
    await flush(ELIGIBILITY_POLL_MS);
    expect(api.poll).not.toHaveBeenCalled();
    expect(result.current).toEqual({
      phase: "failed",
      message: "Nie znaleźliśmy działki.",
      retry: true,
    });
  });

  it("reports a disabled server once", async () => {
    const onDisabled = vi.fn();
    const api = fakeApi(
      () => Promise.resolve(started("disabled")),
      () => Promise.resolve(done),
    );
    const { result } = renderHook(() =>
      useEligibilityCheck(api, request, 0, onDisabled),
    );
    await flush();
    expect(result.current.phase).toBe("disabled");
    expect(onDisabled).toHaveBeenCalledTimes(1);
  });

  it("rides out a network blip but fails on repeated errors and on timeout", async () => {
    let polls = 0;
    const flaky = fakeApi(
      () => Promise.resolve(started()),
      () =>
        ++polls === 1
          ? Promise.reject(new ApiRequestError("network"))
          : Promise.resolve(done),
    );
    const recovered = renderHook(() => useEligibilityCheck(flaky, request));
    await flush(ELIGIBILITY_POLL_MS * 2);
    expect(recovered.result.current.phase).toBe("done");

    const broken = fakeApi(
      () => Promise.resolve(started()),
      () => Promise.reject(new ApiRequestError("unavailable")),
    );
    const failed = renderHook(() => useEligibilityCheck(broken, request));
    await flush(ELIGIBILITY_POLL_MS * 3);
    expect(broken.poll).toHaveBeenCalledTimes(3);
    expect(failed.result.current.phase).toBe("failed");

    const stuck = fakeApi(
      () => Promise.resolve(started()),
      () => Promise.resolve(running()),
    );
    const slow = renderHook(() => useEligibilityCheck(stuck, request));
    await flush(ELIGIBILITY_TIMEOUT_MS + ELIGIBILITY_POLL_MS * 2);
    expect(slow.result.current).toEqual({
      phase: "failed",
      message: expect.stringContaining("zbyt długo"),
      retry: true,
    });
  });
});

function renderChecker(env: Partial<EligibilityEnv> & { api: EligibilityApi }) {
  const value: EligibilityEnv = {
    parcelId: request.parcel_id,
    analysisDate: "2026-11-22",
    facts: { area_ha: 0.99, crop: "Pszenica ozima", natura2000: false },
    disabled: false,
    onDisabled: vi.fn(),
    ...env,
  };
  return render(
    <EligibilityContext.Provider value={value}>
      <EligibilityChecker target={request.target} facts={request.facts ?? {}} />
    </EligibilityContext.Provider>,
  );
}

describe("EligibilityChecker", () => {
  it("shows progress, then the checklist with quotes, questions and the disclaimer", async () => {
    vi.useFakeTimers();
    const api = fakeApi(
      () => Promise.resolve(started()),
      () => Promise.resolve(done),
    );
    renderChecker({ api });
    fireEvent.click(screen.getByRole("button", { name: BUTTON }));
    expect(api.start).toHaveBeenCalledWith(
      {
        parcel_id: request.parcel_id,
        date: "2026-11-22",
        target: request.target,
        facts: {
          area_ha: 0.99,
          crop: "Pszenica ozima",
          natura2000: false,
          action_kind: "windbreak",
          windbreak_length_m: 150,
        },
      },
      expect.any(AbortSignal),
    );
    await flush();
    expect(screen.getByRole("status").textContent).toBe(RUNNING_MESSAGE);
    expect(
      within(
        screen.getByRole("list", { name: "Sprawdzane warunki" }),
      ).getAllByRole("listitem"),
    ).toHaveLength(5);

    await flush(ELIGIBILITY_POLL_MS);
    const list = screen.getByRole("list", { name: "Warunki naboru" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(7);
    const statuses = items.map(
      (item) => item.querySelector(".criterion-status")?.textContent,
    );
    expect(statuses.slice(0, 5)).toEqual([
      "Spełnione",
      "Spełnione",
      "Spełnione",
      "Nie wiadomo",
      "Pytanie do ciebie",
    ]);
    // The area of a national catalogue programme is decided in code, without a quote.
    const area = items[0] as HTMLElement;
    expect(within(area).queryByRole("button")).toBeNull();
    expect(within(area).getByText(/Program ogólnopolski/)).toBeTruthy();
    // The quote under a question to the farmer is open from the start.
    expect(
      within(items[4] as HTMLElement)
        .getByRole("button", { name: "Cytat ze źródła" })
        .getAttribute("aria-expanded"),
    ).toBe("true");
    // A verified quote sits behind a disclosure with its http(s) source.
    const size = items[2] as HTMLElement;
    fireEvent.click(
      within(size).getByRole("button", { name: "Cytat ze źródła" }),
    );
    expect(
      within(size).getByText(
        "„Powierzchnia kwalifikowana do zadrzewienia wynosi co najmniej 0,1 ha.”",
      ),
    ).toBeTruthy();
    const link = within(size).getByRole("link", { name: /Źródło: gov\.pl/ });
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
    expect(link.getAttribute("target")).toBe("_blank");
    // The unknown deadline shows the code's explanation and no quote.
    const deadline = items[3] as HTMLElement;
    expect(within(deadline).queryByRole("button")).toBeNull();
    expect(
      within(deadline).getByText(
        /Nie znaleźliśmy w źródle potwierdzonego terminu/,
      ),
    ).toBeTruthy();
    expect(
      within(items[4] as HTMLElement).getByText(
        /Czy jesteś właścicielem tej działki/,
      ).className,
    ).toBe("criterion-question");
    expect(
      screen.getByText(
        "Z 7 warunków: 3 spełnione, 3 pytania do ciebie, 1 nie wiadomo. Odpowiedz na pytania poniżej i sprawdź warunki u instytucji.",
      ),
    ).toBeTruthy();
    expect(
      screen.getByText(
        /^Sprawdzone automatycznie \d\d\.\d\d\.\d{4}\. To nie jest decyzja o dotacji\.$/,
      ),
    ).toBeTruthy();
    // The backend's own disclaimer sentence is not repeated.
    expect(screen.getAllByText(/nie jest decyzj/)).toHaveLength(1);
    expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
  });

  it("renders web text as plain text, hides unverified quotes and unsafe links", async () => {
    const hostile: EligibilityCheck = {
      ...done,
      criteria: [
        {
          key: "area",
          label: '<img src=x onerror="alert(1)">',
          status: "met",
          evidence: "<b>cytat</b>",
          source_url: "javascript:alert(1)",
          verified: true,
          farmer_question: null,
          detail: null,
        },
        {
          key: "size",
          label: "Rozmiar",
          status: "unknown",
          evidence: "Niezweryfikowany cytat",
          source_url: "https://example.org/",
          verified: false,
          farmer_question: null,
          detail: null,
        },
      ],
    };
    const api = fakeApi(
      () => Promise.resolve(started("completed")),
      () => Promise.resolve(hostile),
    );
    renderChecker({ api });
    fireEvent.click(screen.getByRole("button", { name: BUTTON }));
    await screen.findByRole("list", { name: "Warunki naboru" });
    expect(screen.getByText('<img src=x onerror="alert(1)">')).toBeTruthy();
    expect(document.querySelector("img, b")).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.queryByText(/Niezweryfikowany cytat/)).toBeNull();
    expect(
      screen.getAllByRole("button", { name: "Cytat ze źródła" }),
    ).toHaveLength(1);
  });

  it("offers a retry after a failure", async () => {
    let attempts = 0;
    const api = fakeApi(
      () =>
        ++attempts === 1
          ? Promise.reject(new ApiRequestError("network"))
          : Promise.resolve(started("completed")),
      () => Promise.resolve(done),
    );
    renderChecker({ api });
    fireEvent.click(screen.getByRole("button", { name: BUTTON }));
    fireEvent.click(
      await screen.findByRole("button", { name: "Spróbuj ponownie" }),
    );
    await screen.findByRole("list", { name: "Warunki naboru" });
    expect(api.start).toHaveBeenCalledTimes(2);
  });

  it("shows no retry button when the daily limit is used up", async () => {
    const api = fakeApi(
      () =>
        Promise.resolve({
          ...started("failed"),
          note: "Dzienny limit sprawdzeń został wyczerpany. Spróbuj ponownie jutro.",
        }),
      () => Promise.resolve(done),
    );
    renderChecker({ api });
    fireEvent.click(screen.getByRole("button", { name: BUTTON }));
    await screen.findByText(/Dzienny limit/);
    expect(
      screen.queryByRole("button", { name: "Spróbuj ponownie" }),
    ).toBeNull();
  });

  it("keeps the running panel off paper", async () => {
    const api = fakeApi(
      () => Promise.resolve(started()),
      () => new Promise<EligibilityCheck>(() => {}),
    );
    renderChecker({ api });
    fireEvent.click(screen.getByRole("button", { name: BUTTON }));
    const status = await screen.findByText(RUNNING_MESSAGE);
    expect(status.closest("section")?.classList.contains("no-print")).toBe(
      true,
    );
  });

  it("hides the button when checks are off, without a report or for a non-http link", () => {
    const api = fakeApi(
      () => Promise.resolve(started()),
      () => Promise.resolve(done),
    );
    renderChecker({ api, disabled: true });
    expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
    cleanup();
    render(<EligibilityChecker target={request.target} />);
    expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
    cleanup();
    render(
      <EligibilityContext.Provider
        value={{
          api,
          parcelId: "a",
          analysisDate: "2026-11-22",
          facts: {},
          disabled: false,
          onDisabled: vi.fn(),
        }}
      >
        <EligibilityChecker
          target={{ ...request.target, url: "javascript:x" }}
        />
      </EligibilityContext.Provider>,
    );
    expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
  });
});

describe("local call deadline evidence", () => {
  const loaded = (items: LocalCall[]): LocalFundingState => ({
    phase: "loaded",
    data: { ...skalbmierzLocalFunding, items },
  });
  const well = skalbmierzLocalFunding.items.find(
    (call) => call.topic === "studnia",
  ) as LocalCall;

  it("marks a verified deadline and keeps its quote collapsed", () => {
    const quote =
      "WNIOSKI MOŻNA SKŁADAĆ W TERMINIE OD 2 LISTOPADA DO 11 GRUDNIA 2026 r.";
    render(
      <LocalFunding
        state={loaded([{ ...well, verified: true, evidence: quote }])}
        commune="Skalbmierz"
      />,
    );
    expect(
      screen.getByText("Termin potwierdzony w treści ogłoszenia"),
    ).toBeTruthy();
    const toggle = screen.getByRole("button", { name: "Cytat z ogłoszenia" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(toggle);
    expect(screen.getByText(`„${quote}”`)).toBeTruthy();
    expect(screen.queryByText("Termin do sprawdzenia w źródle")).toBeNull();
  });

  it("never shows dates that were not found on the page", () => {
    render(
      <LocalFunding
        state={loaded([{ ...well, verified: false, evidence: null }])}
        commune="Skalbmierz"
      />,
    );
    expect(screen.getByText("Termin do sprawdzenia w źródle")).toBeTruthy();
    expect(screen.queryByText(/Otwarty/)).toBeNull();
    expect(screen.getByText("Termin nieznany")).toBeTruthy();
    expect(
      screen.queryByText("Termin potwierdzony w treści ogłoszenia"),
    ).toBeNull();
  });
});

describe("ReportPanel eligibility buttons", () => {
  function renderPanel(
    eligibility: EligibilityApi | null,
    localFunding?: LocalFundingState,
  ) {
    render(
      <ReportPanel
        report={zakrzowReport}
        crops={mockCrops}
        visibleLayers={{}}
        expandedActionId="W"
        scrollRequest={0}
        isDemo
        eligibility={eligibility}
        {...(localFunding ? { localFunding } : {})}
        onExpandAction={vi.fn()}
        onShowAction={vi.fn()}
        onShowFinding={vi.fn()}
        onShowPartner={vi.fn()}
        onToggleRisk={vi.fn()}
        onNewParcel={vi.fn()}
      />,
    );
  }

  it("offers a check on likely/check catalogue items and on every local call", () => {
    const api = fakeApi(
      () => new Promise<EligibilityStart>(() => {}),
      () => Promise.resolve(done),
    );
    renderPanel(api, { phase: "loaded", data: skalbmierzLocalFunding });
    const catalogue = zakrzowReport.actions
      .flatMap((action) => action.funding ?? [])
      .filter((item) => item.status !== "unavailable");
    const buttons = screen.getAllByRole("button", {
      name: BUTTON,
      hidden: true,
    });
    expect(buttons).toHaveLength(
      catalogue.length + skalbmierzLocalFunding.items.length,
    );
    const windbreak = document.querySelector("#action-W .funding-item");
    fireEvent.click(
      within(windbreak as HTMLElement).getByRole("button", {
        name: BUTTON,
        hidden: true,
      }),
    );
    expect(api.start).toHaveBeenCalledWith(
      expect.objectContaining({
        parcel_id: zakrzowReport.parcel.id,
        date: zakrzowReport.analysis_date,
        target: expect.objectContaining({ kind: "catalogue" }),
        facts: expect.objectContaining({
          area_ha: zakrzowReport.parcel.area_ha,
          action_kind: "windbreak",
          windbreak_length_m: 150,
          natura2000: null,
        }),
      }),
      expect.any(AbortSignal),
    );
  });

  it("hides the buttons when the local search says Exa is off", () => {
    const api = fakeApi(
      () => Promise.resolve(started()),
      () => Promise.resolve(done),
    );
    renderPanel(api, {
      phase: "loaded",
      data: { ...skalbmierzLocalFunding, status: "disabled" },
    });
    expect(
      screen.queryAllByRole("button", { name: BUTTON, hidden: true }),
    ).toHaveLength(0);
    cleanup();
    renderPanel(null);
    expect(
      screen.queryAllByRole("button", { name: BUTTON, hidden: true }),
    ).toHaveLength(0);
  });
});

describe("mock service", () => {
  it("answers the Zakrzów windbreak and the example well without network", async () => {
    const api = createMockService(0);
    const start = await api.startEligibility(request);
    expect(start.status).toBe("running");
    const check = await api.eligibility(start.run_id);
    expect(check.status).toBe("completed");
    expect(check.criteria.find((c) => c.key === "size")?.evidence).toContain(
      "co najmniej 0,1 ha",
    );
    const well = skalbmierzLocalFunding.items.find(
      (call) => call.topic === "studnia",
    ) as LocalCall;
    const wellStart = await api.startEligibility({
      parcel_id: request.parcel_id,
      date: "2026-11-22",
      target: {
        kind: "local_call",
        title: well.title,
        url: well.url,
        topic: well.topic,
      },
    });
    const wellCheck = await api.eligibility(wellStart.run_id);
    expect(wellCheck.criteria.find((c) => c.key === "deadline")?.status).toBe(
      "met",
    );
    expect(wellCheck.note).toContain("Dane przykładowe");
    await expect(api.eligibility("f".repeat(24))).rejects.toThrow();
  });
});
