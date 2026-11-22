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
    expandedActionId: "P1",
    scrollRequest: 0,
    onExpandAction: vi.fn(),
    onShowAction: vi.fn(),
    onShowPartner: vi.fn(),
    ...overrides,
  };
  render(<ReportPanel {...props} />);
  return props;
}

afterEach(cleanup);

describe("ReportPanel", () => {
  it("keeps actions out of the investment list when the assessment is missing", () => {
    renderReport({
      report: {
        ...zakrzowReport,
        water: {
          ...zakrzowReport.water,
          assessment_unavailable_reason: "Brak danych",
        },
      },
    });
    expect(
      screen.queryByRole("button", { name: /Co warto zrobić/ }),
    ).toBeNull();
  });

  it("lists actions by priority and reports pin clicks on the map link", () => {
    const props = renderReport();
    fireEvent.click(screen.getByRole("button", { name: /Co warto zrobić/ }));
    const heads = screen
      .getAllByRole("button", { expanded: true })
      .concat(screen.getAllByRole("button", { expanded: false }));
    const order = [...document.querySelectorAll(".action-head .pin")].map(
      (pin) => pin.textContent,
    );
    expect(order).toEqual(["P1", "U", "W", "P2", "P3", "Z1", "Z2"]);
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
    fireEvent.click(screen.getByRole("button", { name: /Co warto zrobić/ }));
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
});
