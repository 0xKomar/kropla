import { describe, expect, it } from "vitest";
import { niceTicks } from "./WaterChart";

describe("water chart axis", () => {
  it("uses at most four friendly steps from zero", () => {
    expect(niceTicks(112)).toEqual([0, 50, 100, 150]);
    expect(niceTicks(18)).toEqual([0, 5, 10, 15, 20]);
    expect(niceTicks(0)).toEqual([0, 5]);
  });
});
