import { describe, expect, it, vi } from "vitest";
import {
  initialTourMode,
  markTourSeen,
  nextStepId,
  plannedContext,
  previousStepId,
  readTourSeen,
  resolveStep,
  type StepAvailability,
  stepPosition,
  TOUR_STORAGE_KEY,
  type TourContext,
  visibleSteps,
} from "./tourState";
import { buildTourSteps } from "./tourSteps";

const empty: TourContext = {
  mobile: false,
  hasParcel: false,
  loading: false,
  hasReport: false,
  hasActions: false,
  hasLocalFunding: false,
};
const withReport: TourContext = {
  ...empty,
  hasParcel: true,
  hasReport: true,
  hasActions: true,
  hasLocalFunding: true,
};

const steps: StepAvailability[] = [
  { id: "phone", when: (ctx) => ctx.mobile },
  { id: "search" },
  { id: "map", provides: "hasParcel" },
  { id: "crop", when: (ctx) => ctx.hasParcel && !ctx.loading },
  {
    id: "run",
    when: (ctx) => ctx.hasParcel && !ctx.loading,
    provides: "hasReport",
  },
  { id: "report", when: (ctx) => ctx.hasReport || ctx.loading },
  { id: "local", when: (ctx) => ctx.hasReport && ctx.hasLocalFunding },
  { id: "chat" },
];

describe("tour step machine", () => {
  it("skips steps that need a parcel or a report", () => {
    expect(visibleSteps(steps, empty).map((step) => step.id)).toEqual([
      "search",
      "map",
      "chat",
    ]);
    expect(nextStepId(steps, empty, "map")).toBe("chat");
    expect(previousStepId(steps, empty, "chat")).toBe("map");
  });

  it("walks every step once a report is there and finishes after the last", () => {
    const ids: string[] = [];
    let id: string | null = "search";
    while (id) {
      ids.push(id);
      id = nextStepId(steps, withReport, id);
    }
    expect(ids).toEqual([
      "search",
      "map",
      "crop",
      "run",
      "report",
      "local",
      "chat",
    ]);
    expect(previousStepId(steps, withReport, "search")).toBeNull();
  });

  it("adds the phone start step only on a phone", () => {
    const phone = { ...withReport, mobile: true };
    expect(resolveStep(steps, phone, "phone")?.id).toBe("phone");
    expect(resolveStep(steps, withReport, "phone")?.id).toBe("search");
    expect(previousStepId(steps, phone, "search")).toBe("phone");
  });

  it("moves past a step that stopped applying, e.g. while the analysis runs", () => {
    const running = { ...empty, hasParcel: true, loading: true };
    expect(resolveStep(steps, running, "run")?.id).toBe("report");
    expect(nextStepId(steps, running, "map")).toBe("report");
    expect(previousStepId(steps, running, "report")).toBe("map");
  });

  it("returns null when nothing applies after the current step", () => {
    expect(resolveStep(steps, empty, "missing")?.id).toBe("search");
    expect(nextStepId(steps, empty, "chat")).toBeNull();
  });

  it("counts the steps the tour can still reach, so the total stays put", () => {
    const atStart = plannedContext(steps, empty, "search");
    expect(stepPosition(steps, atStart, "search")).toEqual({
      index: 1,
      total: 7,
    });
    const reportReady = plannedContext(steps, withReport, "report");
    expect(stepPosition(steps, reportReady, "report")).toEqual({
      index: 5,
      total: 7,
    });
    // Declined the example parcel: what needs a parcel drops out of the count.
    const declined = plannedContext(steps, empty, "chat");
    expect(stepPosition(steps, declined, "chat")).toEqual({
      index: 3,
      total: 3,
    });
    // No local calls in the finished report: one step fewer.
    const noLocal = { ...withReport, hasLocalFunding: false };
    expect(
      stepPosition(steps, plannedContext(steps, noLocal, "chat"), "chat"),
    ).toEqual({ index: 6, total: 6 });
  });

  it("defines the app tour with unique ids and Polish copy", () => {
    const noop = () => undefined;
    const tour = buildTourSteps({
      showPola: noop,
      showParcelForm: noop,
      showReport: noop,
      showPage: noop,
      loadExample: noop,
      runAnalysis: noop,
    });
    const ids = tour.map((step) => step.id);
    expect(new Set(ids).size).toBe(ids.length);
    // + Pulpit and "Działania i wnioski" of the farmer workspace
    expect(visibleSteps(tour, withReport)).toHaveLength(12);
    expect(visibleSteps(tour, { ...withReport, mobile: true })).toHaveLength(
      13,
    );
    expect(
      visibleSteps(tour, { ...withReport, hasLocalFunding: false }),
    ).toHaveLength(11);
  });
});

describe("tour storage and start", () => {
  it("remembers the choice", () => {
    const store = new Map<string, string>();
    const storage = () => ({
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => void store.set(key, value),
    });
    expect(readTourSeen(storage)).toBe(false);
    markTourSeen(storage);
    expect(store.get(TOUR_STORAGE_KEY)).toBe("1");
    expect(readTourSeen(storage)).toBe(true);
  });

  it("keeps working when storage throws", () => {
    const broken = () => ({
      getItem: vi.fn(() => {
        throw new DOMException("blocked", "SecurityError");
      }),
      setItem: vi.fn(() => {
        throw new DOMException("full", "QuotaExceededError");
      }),
    });
    expect(readTourSeen(broken)).toBe(false);
    expect(() => markTourSeen(broken)).not.toThrow();
    const inaccessible = () => {
      throw new DOMException("denied", "SecurityError");
    };
    expect(readTourSeen(inaccessible)).toBe(false);
    expect(() => markTourSeen(inaccessible)).not.toThrow();
    expect(readTourSeen(() => null)).toBe(false);
  });

  it("offers the tour only to first-time visitors in a normal browser", () => {
    const base = { search: "", webdriver: false, seen: false };
    expect(initialTourMode(base)).toBe("offer");
    expect(initialTourMode({ ...base, seen: true })).toBe("none");
    expect(initialTourMode({ ...base, webdriver: true })).toBe("none");
    expect(initialTourMode({ ...base, search: "?mock=1&tour=0" })).toBe("none");
    expect(
      initialTourMode({ search: "?tour=1", webdriver: true, seen: true }),
    ).toBe("start");
  });
});
