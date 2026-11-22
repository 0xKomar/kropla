import { describe, expect, it } from "vitest";
import {
  formatDate,
  formatHectares,
  formatNumber,
  formatPln,
  isTerytId,
  minAnalysisDay,
  pluralize,
  sourceNames,
} from "./format";

describe("format helpers", () => {
  it("formats numbers the Polish way", () => {
    expect(formatNumber(0.992, 2)).toBe("0,99");
    // Polish groups thousands only from five digits on.
    expect(formatNumber(1045)).toBe("1045");
    expect(formatNumber(12045).replace(/\s/g, " ")).toBe("12 045");
    expect(formatHectares(0.992)).toBe("0,99 ha");
    expect(formatHectares(22.04)).toBe("22,0 ha");
  });

  it("formats złoty amounts with grouped thousands", () => {
    const plain = (text: string) => text.replace(/\u00a0/g, " ");
    expect(plain(formatPln(3500))).toBe("3 500 zł");
    expect(plain(formatPln(429.6))).toBe("430 zł");
    expect(plain(formatPln(1_000_000))).toBe("1 000 000 zł");
    expect(plain(formatPln(-1200))).toBe("-1 200 zł");
  });

  it("formats ISO dates without timezone drift", () => {
    expect(formatDate("2026-06-15")).toBe("15 czerwca 2026");
    expect(formatDate("nie-data")).toBe("nie-data");
  });

  it("limits the analysis date to the last 10 years", () => {
    expect(minAnalysisDay(new Date(2026, 10, 21))).toBe("2016-11-21");
  });

  it("chooses Polish plural forms", () => {
    const seasons = (n: number) => pluralize(n, "sezon", "sezony", "sezonów");
    expect(seasons(1)).toBe("sezon");
    expect(seasons(3)).toBe("sezony");
    expect(seasons(6)).toBe("sezonów");
    expect(seasons(13)).toBe("sezonów");
    expect(seasons(22)).toBe("sezony");
  });

  it("recognises full TERYT parcel ids", () => {
    expect(isTerytId("260305_5.0022.271/2")).toBe(true);
    expect(isTerytId("Zakrzów 271/2")).toBe(false);
  });

  it("resolves source names and skips unknown ids", () => {
    const sources = [
      {
        id: "nmt",
        name: "NMT",
        provider: "GUGiK",
        url: "https://example.org",
        data_date: "2023",
        used_for: "teren",
      },
    ];
    expect(sourceNames(["nmt", "missing"], sources)).toEqual(["NMT"]);
  });
});
