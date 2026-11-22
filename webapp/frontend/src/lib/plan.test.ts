// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from "vitest";
import type { Action } from "../api/types";
import { zakrzowReport } from "../mocks/zakrzowReport";
import {
  loadPlan,
  planProgress,
  savePlan,
  stepsFor,
  togglePlanned,
  toggleStep,
} from "./plan";

const weir = zakrzowReport.actions.find((a) => a.id === "Z2") as Action;
const stream = zakrzowReport.actions.find((a) => a.id === "Z1") as Action;

beforeEach(() => window.localStorage.clear());

describe("plan", () => {
  it("lists the consent of every neighbour the backwater reaches", () => {
    const steps = stepsFor(weir).map((s) => s.label);
    expect(steps).toContain("Zgoda na piśmie: działka 273");
    expect(steps).toContain("Powiadomienie Wód Polskich");
    expect(stepsFor(stream).map((s) => s.id)).toContain("permit");
  });

  it("moves from choosing to formalities to work as steps are ticked", () => {
    let plan = togglePlanned({}, "Z2");
    expect(planProgress({}, zakrzowReport.actions).stage).toBe("choose");
    expect(planProgress(plan, zakrzowReport.actions).stage).toBe("formalities");
    const steps = stepsFor(weir);
    for (const step of steps.slice(0, -1))
      plan = toggleStep(plan, "Z2", step.id);
    expect(planProgress(plan, zakrzowReport.actions).stage).toBe("work");
    const last = steps.at(-1);
    if (last) plan = toggleStep(plan, "Z2", last.id);
    const done = planProgress(plan, zakrzowReport.actions);
    expect(done.stage).toBe("done");
    expect(done.done).toBe(done.total);
  });

  it("keeps the plan per parcel on this device", () => {
    savePlan("A", togglePlanned({}, "Z2"));
    expect(Object.keys(loadPlan("A"))).toEqual(["Z2"]);
    expect(loadPlan("B")).toEqual({});
    savePlan("A", {});
    expect(loadPlan("A")).toEqual({});
  });
});
