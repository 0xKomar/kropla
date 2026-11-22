// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { mockCrops, zakrzowReport } from "../mocks/zakrzowReport";
import { Workspace, type WorkspaceProps } from "./Workspace";

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
});
afterEach(cleanup);

function renderWorkspace(overrides: Partial<WorkspaceProps> = {}) {
  const props: WorkspaceProps = {
    report: zakrzowReport,
    crops: mockCrops,
    page: "pulpit",
    isMobile: false,
    polaOpen: false,
    polaAnswer: null,
    plan: {},
    localFunding: null,
    visibleLayers: {},
    onPage: vi.fn(),
    onCropChange: vi.fn(),
    onDateChange: vi.fn(),
    onPlanChange: vi.fn(),
    onTogglePola: vi.fn(),
    onNewParcel: vi.fn(),
    onAddParcel: vi.fn(),
    onPrint: vi.fn(),
    onShowAction: vi.fn(),
    onShowPartner: vi.fn(),
    onLayerToggle: vi.fn(),
    onMapSlot: vi.fn(),
    ...overrides,
  };
  render(<Workspace {...props} />);
  return props;
}

describe("Workspace", () => {
  it("Pulpit keeps a short summary and leads to the actions page", () => {
    const props = renderWorkspace();
    expect(screen.getByRole("main", { name: "Pulpit" })).toBeTruthy();
    expect(
      screen.getByText(
        `Raport gotowy: ${zakrzowReport.actions.length} działań do wyboru.`,
      ),
    ).toBeTruthy();
    expect(
      screen.queryByRole("heading", { name: "Zastawki na rowach" }),
    ).toBeNull();
    fireEvent.click(
      screen.getByRole("button", { name: "Wszystkie działania i wnioski" }),
    );
    expect(props.onPage).toHaveBeenCalledWith("dzialania");
    expect(props.onMapSlot).toHaveBeenCalled();
  });

  it("the actions page shows the weir procedure and adds steps to the plan", () => {
    const props = renderWorkspace({ page: "dzialania" });
    const z2 = screen
      .getByRole("heading", { name: "Zastawka Z2" })
      .closest("section") as HTMLElement;
    expect(within(z2).getByText("Zgoda sąsiada")).toBeTruthy();
    expect(
      within(z2).getByRole("button", { name: "Zgoda: dz. 273" }),
    ).toBeTruthy();
    const z1 = screen
      .getByRole("heading", { name: "Zastawka Z1" })
      .closest("section") as HTMLElement;
    expect(within(z1).getByText("Pozwolenie")).toBeTruthy();
    expect(within(z1).queryByRole("button", { name: /Zgoda:/ })).toBeNull();
    fireEvent.click(within(z2).getByRole("button", { name: "Dodaj do planu" }));
    expect(props.onPlanChange).toHaveBeenCalledWith(
      expect.objectContaining({
        Z2: expect.objectContaining({ actionId: "Z2" }),
      }),
    );
  });

  it("re-runs for another crop and adds parcels from the header", () => {
    const props = renderWorkspace();
    fireEvent.change(screen.getByRole("combobox", { name: "Uprawa" }), {
      target: { value: "maize" },
    });
    expect(props.onCropChange).toHaveBeenCalledWith("maize");
    fireEvent.click(screen.getByRole("button", { name: "Dodaj działkę" }));
    expect(props.onAddParcel).toHaveBeenCalled();
  });
});
