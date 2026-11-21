import { describe, expect, it } from "vitest";
import { activeStepAt, progressSteps } from "../panel/ProgressSteps";
import { niceTicks } from "./WaterChart";

describe("water chart axis", () => {
  it("uses at most four friendly steps from zero", () => {
    expect(niceTicks(112)).toEqual([0, 50, 100, 150]);
    expect(niceTicks(18)).toEqual([0, 5, 10, 15, 20]);
    expect(niceTicks(0)).toEqual([0, 5]);
  });
});

describe("progress steps", () => {
  it("advances with elapsed time and stays on the last step", () => {
    expect(activeStepAt(0)).toBe(0);
    expect(activeStepAt(3)).toBe(1);
    expect(activeStepAt(120)).toBe(progressSteps.length - 1);
  });
});
