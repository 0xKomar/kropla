import { describe, expect, it } from "vitest";
import {
  formatDate,
  formatHectares,
  formatNumber,
  formatMoneyText,
  formatPln,
  isTerytId,
  localCallDeadlineLabel,
  localCallTimeLeft,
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

  it("groups złoty amounts inside text from the web, leaving other numbers alone", () => {
    const plain = (text: string) => text.replace(/\u00a0/g, " ");
    expect(plain(formatMoneyText("do 6000 zł"))).toBe("do 6 000 zł");
    expect(plain(formatMoneyText("max 25 000 PLN"))).toBe("max 25 000 PLN");
    expect(plain(formatMoneyText("1250000,50 złotych"))).toBe(
      "1 250 000,50 złotych",
    );
    expect(plain(formatMoneyText("500 zł/ha"))).toBe("500 zł/ha");
    expect(formatMoneyText("dotacja na 2027 r., 50% kosztów")).toBe(
      "dotacja na 2027 r., 50% kosztów",
    );
    expect(formatMoneyText("10 892 zł/ha")).toBe("10\u00a0892\u00a0zł/ha");
  });

  it("counts days left on a call from the analysis date", () => {
    const open = (openTo: string) =>
      localCallTimeLeft(
        { status: "open", open_from: null, open_to: openTo },
        "2026-11-22",
      );
    expect(open("2026-12-11")).toBe("zostało 19 dni");
    expect(open("2026-11-24")).toBe("zostały 2 dni");
    expect(open("2026-12-14")).toBe("zostały 22 dni");
    expect(open("2026-12-04")).toBe("zostało 12 dni");
    expect(open("2026-11-23")).toBe("został 1 dzień");
    expect(open("2026-11-22")).toBe("ostatni dzień");
    expect(open("2026-11-21")).toBeNull();

    const upcoming = (openFrom: string) =>
      localCallTimeLeft(
        { status: "upcoming", open_from: openFrom, open_to: null },
        "2026-11-22",
      );
    expect(upcoming("2027-01-12")).toBe("za 51 dni");
    expect(upcoming("2026-11-23")).toBe("od jutra");
    expect(upcoming("2026-11-22")).toBeNull();
    expect(
      localCallTimeLeft(
        { status: "closed", open_from: null, open_to: "2026-11-30" },
        "2026-11-22",
      ),
    ).toBeNull();

    expect(
      localCallDeadlineLabel(
        { status: "open", open_from: null, open_to: "2026-12-11" },
        "2026-11-22",
      ),
    ).toBe("Otwarty do 11.12.2026 · zostało 19 dni");
    expect(
      localCallDeadlineLabel(
        { status: "upcoming", open_from: "2027-01-12", open_to: null },
        "2026-11-22",
        2026,
      ),
    ).toBe("Wkrótce od 12.01.2027 · za 51 dni");
    // Without a date only the status is shown.
    expect(
      localCallDeadlineLabel({
        status: "open",
        open_from: null,
        open_to: "2026-12-11",
      }),
    ).toBe("Otwarty do 11.12.2026");
  });
});
