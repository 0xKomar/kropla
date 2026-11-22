// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mockCrops, zakrzowReport } from "../mocks/zakrzowReport";
import { ReportPanel, type ReportPanelProps } from "./ReportPanel";

function renderReport(overrides: Partial<ReportPanelProps> = {}) {
  const props: ReportPanelProps = {
    report: zakrzowReport,
    crops: mockCrops,
    visibleLayers: Object.fromEntries(
      zakrzowReport.layers.map((layer) => [layer.id, layer.visible]),
    ),
    expandedActionId: "P1",
    scrollRequest: 0,
    isDemo: false,
    onExpandAction: vi.fn(),
    onShowAction: vi.fn(),
    onShowFinding: vi.fn(),
    onShowPartner: vi.fn(),
    onToggleRisk: vi.fn(),
    onNewParcel: vi.fn(),
    ...overrides,
  };
  render(<ReportPanel {...props} />);
  return props;
}

afterEach(cleanup);

describe("ReportPanel", () => {
  it("leads with the parcel and the headline conclusion", () => {
    renderReport();

    expect(
      screen.getByRole("heading", {
        level: 2,
        name: "Działka 271/2 · Zakrzów",
      }),
    ).toBeTruthy();
    expect(
      screen.getByText(/Pszenica ozima · stan na 15 czerwca 2026/),
    ).toBeTruthy();
    expect(screen.getByText(zakrzowReport.headline)).toBeTruthy();
  });

  it("opens the main sections and keeps the rest collapsed", () => {
    renderReport();

    const expanded = (name: string) =>
      screen
        .getByRole("button", { name: new RegExp(name) })
        .getAttribute("aria-expanded");
    expect(expanded("Najważniejsze")).toBe("true");
    expect(expanded("Co warto zrobić")).toBe("true");
    expect(expanded("Historia wody na działce")).toBe("false");
    expect(expanded("Z kim się dogadać")).toBe("false");
    expect(expanded("Skąd są dane")).toBe("false");
  });

  it("lists actions by priority and reports pin clicks on the map link", () => {
    const props = renderReport();
    const heads = screen
      .getAllByRole("button", { expanded: true })
      .concat(screen.getAllByRole("button", { expanded: false }));
    const order = [...document.querySelectorAll(".action-head .pin")].map(
      (pin) => pin.textContent,
    );
    expect(order).toEqual(["P1", "U", "W", "P2", "P3", "Z1"]);
    expect(
      heads.some((button) => button.textContent?.startsWith("P1Mały zbiornik")),
    ).toBe(true);

    const p1 = document.getElementById("action-P1");
    if (!p1) throw new Error("P1 is missing");
    expect(within(p1).getByText("Duży wysiłek")).toBeTruthy();
    expect(within(p1).getByText("Zgłoszenie wodnoprawne")).toBeTruthy();
    fireEvent.click(within(p1).getByRole("button", { name: /Pokaż na mapie/ }));
    expect(props.onShowAction).toHaveBeenCalledWith(
      expect.objectContaining({ id: "P1" }),
    );
  });

  it("calculates the break-even yield only from farm inputs", () => {
    renderReport();
    const card = document.getElementById("action-P1");
    if (!card) throw new Error("Missing action P1");
    const cost = within(card).getByLabelText(/Twój koszt/);
    const margin = within(card).getByLabelText(/Kwota ze sprzedaży/);
    fireEvent.change(cost, { target: { value: "1500" } });
    fireEvent.change(margin, { target: { value: "500,00" } });
    expect(within(card).getByText(/ok. 3 t plonu/)).toBeTruthy();
    fireEvent.change(margin, { target: { value: "0" } });
    expect(within(card).queryByText(/3 t plonu/)).toBeNull();
  });

  it("shows funding inside the expanded action and a summary above the list", () => {
    renderReport({ expandedActionId: "W" });
    const w = document.getElementById("action-W");
    if (!w) throw new Error("W is missing");
    const funding = within(w).getByRole("region", { name: "Dofinansowanie" });
    expect(
      within(funding).getByText("Prawdopodobnie kwalifikuje się"),
    ).toBeTruthy();
    expect(document.querySelector(".funding-summary")?.textContent).toMatch(
      /^1 działanie prawdopodobnie z dofinansowaniem/,
    );
  });

  it("explains a finding on demand with facts and resolved source names", () => {
    renderReport();
    const finding = screen
      .getByRole("heading", {
        name: "Jest dobre miejsce na zbiornik – u sąsiada",
      })
      .closest("li");
    if (!finding) throw new Error("finding is missing");

    const why = within(finding).getByRole("button", { name: "Skąd to wiemy?" });
    expect(why.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(why);
    expect(why.getAttribute("aria-expanded")).toBe("true");
    expect(within(finding).getByText("520 m³")).toBeTruthy();
    expect(
      within(finding).getByText(/Numeryczny model terenu 1 m \(LiDAR\)/),
    ).toBeTruthy();
  });

  it("offers an accessible table behind the water chart", () => {
    renderReport();
    const table = screen.getByRole("table", { hidden: true });
    expect(within(table).getAllByRole("row", { hidden: true })).toHaveLength(
      11,
    );
    expect(within(table).getByText("2026 (w toku)")).toBeTruthy();
    expect(screen.getByText("Sezon w toku")).toBeTruthy();
  });

  it("toggles a risk layer on the map", () => {
    const props = renderReport();
    fireEvent.click(screen.getByRole("button", { name: /Miejsca narażone/ }));
    const risk = screen
      .getByRole("heading", { name: "Wysuszający wiatr" })
      .closest("li");
    if (!risk) throw new Error("risk is missing");
    const toggle = within(risk).getByRole("button", { name: "Pokaż na mapie" });
    expect(toggle.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(toggle);
    expect(props.onToggleRisk).toHaveBeenCalledWith(
      expect.objectContaining({ id: "wind" }),
      true,
    );
  });
});
