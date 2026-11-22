// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from "vitest";
import { zakrzowParcel } from "../mocks/zakrzowReport";
import { loadFields, removeField, saveField, savedCrop } from "./myFields";

beforeEach(() => window.localStorage.clear());

describe("my fields", () => {
  it("keeps the crop per field across visits, newest first", () => {
    let fields = saveField([], zakrzowParcel, "potato", "Za stodołą");
    fields = saveField(
      fields,
      { ...zakrzowParcel, id: "x", number: "9" },
      "oats",
    );
    fields = saveField(fields, zakrzowParcel, "winter_rye");
    const again = loadFields();
    expect(again.map((f) => f.id)).toEqual([zakrzowParcel.id, "x"]);
    expect(again[0]?.name).toBe("Za stodołą");
    expect(savedCrop(again, zakrzowParcel.id)).toBe("winter_rye");
    expect(again[1]?.name).toBe("Działka 9");
    expect(removeField(again, "x").map((f) => f.id)).toEqual([
      zakrzowParcel.id,
    ]);
  });

  it("survives broken storage", () => {
    window.localStorage.setItem("kropla.my-fields.v1", "{not json");
    expect(loadFields()).toEqual([]);
  });
});

describe("analysing several fields together", () => {
  it("offers a joint analysis once two fields are ticked", async () => {
    const { render, screen, fireEvent, cleanup } = await import(
      "@testing-library/react"
    );
    const { createElement } = await import("react");
    const { MyFields } = await import("../panel/MyFields");
    let fields = saveField([], zakrzowParcel, "potato", "Pole A");
    fields = saveField(
      fields,
      { ...zakrzowParcel, id: "y", number: "8" },
      "oats",
      "Pole B",
    );
    const opened: string[][] = [];
    render(
      createElement(MyFields, {
        fields,
        crops: [],
        onOpen: () => undefined,
        onOpenMany: (chosen) => opened.push(chosen.map((f) => f.id)),
        onRemove: () => undefined,
      }),
    );
    const together = screen.getByRole("button", { name: /razem/ });
    expect((together as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("checkbox", { name: /Pole A/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: /Pole B/ }));
    fireEvent.click(
      screen.getByRole("button", { name: "Przeanalizuj razem (2)" }),
    );
    expect(opened).toEqual([["y", zakrzowParcel.id]]);
    cleanup();
  });
});
