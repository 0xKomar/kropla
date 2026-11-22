import { describe, expect, it } from "vitest";
import type { Action } from "../api/types";
import { zakrzowParcel, zakrzowReport } from "../mocks/zakrzowReport";
import { neighbourConsent, weirNotification } from "./notices";

const weir = zakrzowReport.actions.find((a) => a.id === "Z2") as Action;

describe("weir documents", () => {
  it("fills every field art. 395a asks for", () => {
    const text = weirNotification(weir, zakrzowParcel);
    expect(text).toContain("art. 395 pkt 15 w związku z art. 395a");
    for (const field of ["1.", "2a.", "2b.", "2c.", "2d.", "2e."])
      expect(text).toContain(field);
    expect(text).toContain(`działka nr ${zakrzowParcel.number}`);
    expect(text).toContain("działka nr 273");
    expect(text).toContain("50,299380 N");
  });

  it("names the neighbour's parcel and the backwater on it", () => {
    const neighbour = weir.backwater?.neighbours?.[0];
    if (!neighbour) throw new Error("demo weir without neighbour");
    const text = neighbourConsent(weir, zakrzowParcel, neighbour);
    expect(text).toContain("art. 395 pkt 11");
    expect(text).toContain("działki ewidencyjnej nr 273");
    expect(text).toContain("ok. 6 m rowu");
  });
});
