// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  renderHook,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiRequestError } from "../api/client";
import type { LocalCall, LocalFunding as LocalFundingData } from "../api/types";
import {
  formatShortDate,
  formatTimestamp,
  localCallStatusLabel,
} from "../lib/format";
import { skalbmierzLocalFunding } from "../mocks/skalbmierzLocalFunding";
import { mockCrops, zakrzowReport } from "../mocks/zakrzowReport";
import {
  hasLocalFundingSection,
  LOCAL_FUNDING_REVEAL_MS,
  LocalFunding,
  type LocalFundingState,
  safeHttpUrl,
  sortLocalCalls,
  useLocalFunding,
} from "./LocalFunding";
import { ReportPanel } from "./ReportPanel";

afterEach(cleanup);

const loaded = (data: LocalFundingData): LocalFundingState => ({
  phase: "loaded",
  data,
});

const baseCall = skalbmierzLocalFunding.items[0] as LocalCall;

describe("status chip wording", () => {
  it("words each status with its date", () => {
    expect(
      localCallStatusLabel({
        status: "open",
        open_from: "2026-11-02",
        open_to: "2026-12-11",
      }),
    ).toBe("Otwarty do 11.12.2026");
    expect(
      localCallStatusLabel(
        { status: "upcoming", open_from: "2026-12-01", open_to: null },
        2026,
      ),
    ).toBe("Wkrótce od 01.12");
    expect(
      localCallStatusLabel(
        { status: "upcoming", open_from: "2027-01-12", open_to: null },
        2026,
      ),
    ).toBe("Wkrótce od 12.01.2027");
    expect(
      localCallStatusLabel({
        status: "closed",
        open_from: "2026-04-01",
        open_to: "2026-04-15",
      }),
    ).toBe("Zakończony 15.04.2026");
    expect(
      localCallStatusLabel({
        status: "unknown",
        open_from: null,
        open_to: null,
      }),
    ).toBe("Termin nieznany");
  });

  it("falls back to a bare status when a date is missing", () => {
    expect(
      localCallStatusLabel({ status: "open", open_from: null, open_to: null }),
    ).toBe("Otwarty");
    expect(
      localCallStatusLabel({
        status: "upcoming",
        open_from: null,
        open_to: null,
      }),
    ).toBe("Wkrótce");
    expect(
      localCallStatusLabel({
        status: "closed",
        open_from: null,
        open_to: null,
      }),
    ).toBe("Zakończony");
  });

  it("formats short dates and timestamps in Polish time", () => {
    expect(formatShortDate("2026-04-05")).toBe("05.04.2026");
    expect(formatShortDate("2026-04-05", false)).toBe("05.04");
    expect(formatShortDate("nie-data")).toBe("nie-data");
    expect(formatTimestamp("2026-11-20T08:30:00Z")).toBe("20.11.2026, 09:30");
  });
});

describe("sortLocalCalls", () => {
  it("puts open calls first, nearest deadline first, then upcoming, closed, unknown", () => {
    const call = (
      title: string,
      status: LocalCall["status"],
      open_from: string | null,
      open_to: string | null,
    ): LocalCall => ({ ...baseCall, title, status, open_from, open_to });
    const sorted = sortLocalCalls([
      call("unknown", "unknown", null, null),
      call("closed-old", "closed", null, "2026-03-01"),
      call("open-late", "open", null, "2026-12-20"),
      call("upcoming", "upcoming", "2027-01-10", null),
      call("closed-new", "closed", null, "2026-07-31"),
      call("open-soon", "open", null, "2026-11-30"),
      call("open-undated", "open", null, null),
    ]);
    expect(sorted.map((c) => c.title)).toEqual([
      "open-soon",
      "open-late",
      "open-undated",
      "upcoming",
      "closed-new",
      "closed-old",
      "unknown",
    ]);
  });
});

describe("safeHttpUrl", () => {
  it("accepts only http(s) links", () => {
    expect(safeHttpUrl("https://bip.gminaznin.pl/a")).toBe(
      "https://bip.gminaznin.pl/a",
    );
    expect(safeHttpUrl("http://example.org/")).toBe("http://example.org/");
    expect(safeHttpUrl("javascript:alert(1)")).toBeNull();
    expect(safeHttpUrl("data:text/html,x")).toBeNull();
    expect(safeHttpUrl("nie-url")).toBeNull();
  });
});

describe("LocalFunding section body", () => {
  it("shows a short searching message while loading", () => {
    render(
      <LocalFunding
        state={{ phase: "loading", slow: true }}
        commune="Skalbmierz"
      />,
    );
    expect(screen.getByRole("status").textContent).toBe(
      "Szukamy aktualnych naborów w gminie Skalbmierz…",
    );
  });

  it("lists calls open first with chips, terms, source and disclaimer", () => {
    render(
      <LocalFunding
        state={loaded(skalbmierzLocalFunding)}
        commune="Skalbmierz"
      />,
    );
    const list = screen.getByRole("list", { name: "Znalezione nabory" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(4);
    const chips = items.map(
      (item) => item.querySelector(".local-chip")?.textContent,
    );
    expect(chips).toEqual([
      "Otwarty do 11.12.2026",
      "Wkrótce od 12.01.2027",
      "Zakończony 31.07.2026",
      "Termin nieznany",
    ]);

    const first = items[0] as HTMLElement;
    expect(within(first).getByText("Gmina")).toBeTruthy();
    expect(within(first).getByText("Studnia")).toBeTruthy();
    expect(
      within(first).getByText(
        "Przykład: dotacja do budowy studni głębinowej w gospodarstwie",
      ),
    ).toBeTruthy();
    expect(
      within(first).getByText("Urząd Miasta i Gminy Skalbmierz"),
    ).toBeTruthy();
    expect(within(first).getByText("Stawka")).toBeTruthy();
    expect(within(first).getByText("50% kosztów")).toBeTruthy();
    expect(within(first).getByText("Limit")).toBeTruthy();
    expect(within(first).getByText("do 6000 zł")).toBeTruthy();
    expect(within(first).getByText("Kto składa")).toBeTruthy();
    expect(
      within(first).getByText("właściciele gospodarstw rolnych z terenu gminy"),
    ).toBeTruthy();
    expect(within(first).getByText("opublikowano 28.10.2026")).toBeTruthy();
    const link = within(first).getByRole("link", {
      name: /Źródło: skalbmierz\.pl/,
    });
    expect(link.getAttribute("href")).toBe("https://www.skalbmierz.pl/");
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");

    const last = items[3] as HTMLElement;
    expect(within(last).getByText("Województwo")).toBeTruthy();
    expect(within(last).queryByText("Stawka")).toBeNull();
    expect(within(last).queryByText("Kto składa")).toBeNull();

    // The disclaimer leads the list, so it is read before the cards on a phone.
    const lead = screen.getByText(/znalezione automatycznie w internecie/);
    expect(lead.textContent).toContain("to nie jest obietnica dotacji");
    expect(
      lead.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(screen.getByText("Sprawdzono 20.11.2026, 09:30.")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe(
      "Znalezione nabory: 4.",
    );
    expect(screen.getByText(/Dane przykładowe/)).toBeTruthy();
  });

  it("renders web text as plain text and drops unsafe links", () => {
    const hostile: LocalCall = {
      ...baseCall,
      title: '<img src=x onerror="alert(1)">',
      url: "javascript:alert(1)",
      source_domain: "zle.pl",
    };
    render(
      <LocalFunding
        state={loaded({ ...skalbmierzLocalFunding, items: [hostile] })}
        commune="Skalbmierz"
      />,
    );
    expect(screen.getByText('<img src=x onerror="alert(1)">')).toBeTruthy();
    expect(document.querySelector("img")).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText("Źródło: zle.pl")).toBeTruthy();
  });

  it("says plainly when nothing was found", () => {
    render(
      <LocalFunding
        state={loaded({ ...skalbmierzLocalFunding, items: [], note: null })}
        commune="Skalbmierz"
      />,
    );
    expect(
      screen.getByText(
        "Nie znaleźliśmy ogłoszonych naborów w gminie Skalbmierz i województwie świętokrzyskim w ostatnich miesiącach.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("list")).toBeNull();
    expect(screen.getByText(/to nie jest obietnica dotacji/)).toBeTruthy();
  });

  it("shows the backend note on a search error and a fallback on a failed request", () => {
    const { unmount } = render(
      <LocalFunding
        state={loaded({
          ...skalbmierzLocalFunding,
          status: "error",
          items: [],
          note: "Wyszukiwarka naborów chwilowo nie odpowiada.",
        })}
        commune="Skalbmierz"
      />,
    );
    expect(
      screen.getByText("Wyszukiwarka naborów chwilowo nie odpowiada."),
    ).toBeTruthy();
    expect(screen.queryByText(/Sprawdzono/)).toBeNull();
    unmount();

    render(
      <LocalFunding state={{ phase: "failed", quiet: false }} commune="X" />,
    );
    expect(screen.getByText(/Nie udało się teraz sprawdzić/)).toBeTruthy();
  });

  it("hides the section when search is off or the parcel is unknown", () => {
    const disabled = { ...skalbmierzLocalFunding, status: "disabled" as const };
    expect(hasLocalFundingSection(loaded(disabled))).toBe(false);
    expect(hasLocalFundingSection({ phase: "failed", quiet: true })).toBe(
      false,
    );
    expect(hasLocalFundingSection(null)).toBe(false);
    // A fast "disabled" or cached answer never flashes the section in and out.
    expect(hasLocalFundingSection({ phase: "loading", slow: false })).toBe(
      false,
    );
    expect(hasLocalFundingSection({ phase: "loading", slow: true })).toBe(true);
    expect(hasLocalFundingSection({ phase: "failed", quiet: false })).toBe(
      true,
    );
  });
});

describe("ReportPanel with local funding", () => {
  function renderPanel(localFunding?: LocalFundingState | null) {
    render(
      <ReportPanel
        report={zakrzowReport}
        crops={mockCrops}
        visibleLayers={{}}
        expandedActionId={null}
        scrollRequest={0}
        isDemo
        {...(localFunding !== undefined ? { localFunding } : {})}
        onExpandAction={vi.fn()}
        onShowAction={vi.fn()}
        onShowFinding={vi.fn()}
        onShowPartner={vi.fn()}
        onToggleRisk={vi.fn()}
        onNewParcel={vi.fn()}
      />,
    );
  }

  it("places the section right after the actions, counting calls still open or announced", () => {
    renderPanel(loaded(skalbmierzLocalFunding));
    const ids = [...document.querySelectorAll("section.section")].map(
      (section) => section.id,
    );
    expect(ids.indexOf("local")).toBe(ids.indexOf("actions") + 1);
    const heading = screen.getByRole("heading", {
      level: 3,
      name: /Nabory w twojej okolicy/,
    });
    // Four calls in the example, two of them still open or announced.
    expect(heading.textContent).toContain("2");
    expect(heading.textContent).not.toContain("4");
    expect(
      screen.getByRole("region", { name: /Nabory w twojej okolicy/ }),
    ).toBeTruthy();
  });

  it("starts collapsed, without a count, when every call is already over", () => {
    const past = skalbmierzLocalFunding.items.filter(
      (call) => call.status === "closed" || call.status === "unknown",
    );
    renderPanel(loaded({ ...skalbmierzLocalFunding, items: past }));
    const button = screen.getByRole("button", {
      name: /Nabory w twojej okolicy/,
    });
    expect(button.getAttribute("aria-expanded")).toBe("false");
    expect(button.querySelector(".section-count")).toBeNull();
    fireEvent.click(button);
    expect(button.getAttribute("aria-expanded")).toBe("true");
  });

  it("leaves the section out when search is disabled", () => {
    renderPanel(loaded({ ...skalbmierzLocalFunding, status: "disabled" }));
    expect(screen.queryByText(/Nabory w twojej okolicy/)).toBeNull();
    cleanup();
    renderPanel();
    expect(screen.queryByText(/Nabory w twojej okolicy/)).toBeNull();
  });
});

describe("useLocalFunding", () => {
  it("loads for the parcel and aborts the previous request on a new parcel", async () => {
    const signals: AbortSignal[] = [];
    const load = vi.fn((parcelId: string, signal?: AbortSignal) => {
      if (signal) signals.push(signal);
      if (parcelId === "slow") return new Promise<LocalFundingData>(() => {});
      return Promise.resolve(skalbmierzLocalFunding);
    });
    const { result, rerender } = renderHook(
      ({ id }: { id: string | null }) => useLocalFunding(load, id),
      { initialProps: { id: "slow" as string | null } },
    );
    expect(result.current).toEqual({ phase: "loading", slow: false });

    rerender({ id: "260305_5.0022.271/2" });
    expect(signals[0]?.aborted).toBe(true);
    await waitFor(() => expect(result.current?.phase).toBe("loaded"));

    rerender({ id: null });
    expect(result.current).toBeNull();
    expect(signals[1]?.aborted).toBe(true);
  });

  it("stays quiet for an unknown parcel but reports other failures", async () => {
    const notFound = vi.fn(() =>
      Promise.reject(new ApiRequestError("not_found")),
    );
    const quiet = renderHook(() => useLocalFunding(notFound, "a"));
    await waitFor(() =>
      expect(quiet.result.current).toEqual({ phase: "failed", quiet: true }),
    );

    const offline = vi.fn(() => Promise.reject(new ApiRequestError("network")));
    const loud = renderHook(() => useLocalFunding(offline, "b"));
    await waitFor(() =>
      expect(loud.result.current).toEqual({ phase: "failed", quiet: false }),
    );
  });

  it("reveals the loading placeholder only when the search is slow", async () => {
    vi.useFakeTimers();
    try {
      const load = vi.fn(() => new Promise<LocalFundingData>(() => {}));
      const { result } = renderHook(() => useLocalFunding(load, "a"));
      expect(result.current).toEqual({ phase: "loading", slow: false });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(LOCAL_FUNDING_REVEAL_MS);
      });
      expect(result.current).toEqual({ phase: "loading", slow: true });
    } finally {
      vi.useRealTimers();
    }
  });

  it("gives up after a timeout", async () => {
    vi.useFakeTimers();
    try {
      const load = vi.fn(
        (_id: string, signal?: AbortSignal) =>
          new Promise<LocalFundingData>((_resolve, reject) => {
            signal?.addEventListener("abort", () =>
              reject(new ApiRequestError("aborted")),
            );
          }),
      );
      const { result } = renderHook(() => useLocalFunding(load, "a"));
      await act(async () => {
        await vi.advanceTimersByTimeAsync(40_000);
      });
      expect(result.current).toEqual({ phase: "failed", quiet: false });
    } finally {
      vi.useRealTimers();
    }
  });
});
