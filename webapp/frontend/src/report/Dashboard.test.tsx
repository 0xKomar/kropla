// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Economics, ParcelReport } from "../api/types";
import { zakrzowReport } from "../mocks/zakrzowReport";
import { Dashboard } from "./Dashboard";

const economics: Economics = {
  status: "available",
  price_zl_dt: 82.6,
  typical_yield_dt_ha: 55,
  seasons: [
    { year: 2023, yield_dt_ha: 60, margin_zl_ha: 1200, loss_pct: 4 },
    { year: 2024, yield_dt_ha: 41, margin_zl_ha: -400, loss_pct: 27 },
    { year: 2025, yield_dt_ha: 58, margin_zl_ha: 900, loss_pct: 8 },
  ],
  margin_zl_ha_mean: 567,
  margin_zl_ha_worst: -400,
  worst_year: 2024,
  yield_dt_ha_mean: 53,
  loss_years: 1,
  n_years: 3,
  dry_deficit_mm: 60,
  causes: [
    { factor: "weather", label: "Pogoda", mm: 40 },
    { factor: "soil", label: "Gleba", mm: 25 },
    { factor: "crop", label: "Uprawa", mm: -5 },
  ],
  measures: [
    {
      id: "organic_matter",
      title: "Międzyplon i obornik",
      gain_zl_ha_year: 90,
      gain_low_zl_ha_year: 60,
      gain_high_zl_ha_year: 120,
      years_positive: 3,
      n_years: 3,
      capex_zl_ha: 0,
      verdict: "pays",
    },
    {
      id: "irrigation",
      title: "Deszczownia",
      gain_zl_ha_year: -900,
      gain_low_zl_ha_year: -1500,
      gain_high_zl_ha_year: -100,
      years_positive: 0,
      n_years: 3,
      capex_zl_ha: 16000,
      verdict: "loses",
    },
  ],
  crop_options: [
    {
      crop: "winter_rye",
      label: "Żyto ozime",
      margin_zl_ha_mean: 700,
      margin_zl_ha_worst: 100,
      current: false,
    },
    {
      crop: "winter_wheat",
      label: "Pszenica ozima",
      margin_zl_ha_mean: 567,
      margin_zl_ha_worst: -400,
      current: true,
    },
  ],
};

function renderDashboard(report: Partial<ParcelReport> = {}) {
  const onChangeCrop = vi.fn();
  const onOpenMeasures = vi.fn();
  render(
    <Dashboard
      report={{ ...zakrzowReport, economics, ...report }}
      onChangeCrop={onChangeCrop}
      onOpenMeasures={onOpenMeasures}
    />,
  );
  return { onChangeCrop, onOpenMeasures };
}

afterEach(cleanup);

describe("Dashboard", () => {
  it("leads with the best paying option and lists money per option", () => {
    const { onOpenMeasures } = renderDashboard();
    expect(
      screen.getByText(/Międzyplon i obornik: \+90\s+zł\/ha rocznie/),
    ).toBeTruthy();
    fireEvent.click(
      screen.getByRole("button", { name: "Zobacz, co się opłaca" }),
    );
    expect(onOpenMeasures).toHaveBeenCalled();
    expect(screen.getByText(/−900\s+zł/)).toBeTruthy();
    expect(screen.getByLabelText("Na plus w 0 z 3 sezonów")).toBeTruthy();
  });

  it("shows the dry-year causes and lets the farmer re-run for another crop", () => {
    const { onChangeCrop } = renderDashboard();
    expect(screen.getByText("Niedobór w suchym roku")).toBeTruthy();
    expect(screen.getByText("1 z 3")).toBeTruthy();
    fireEvent.click(
      screen.getByRole("button", { name: "Przelicz dla: Żyto ozime" }),
    );
    expect(onChangeCrop).toHaveBeenCalledWith("winter_rye");
  });

  it("shows the uncertainty range next to the income and each option", () => {
    render(
      <Dashboard
        report={{
          ...(zakrzowReport as ParcelReport),
          economics: {
            ...economics,
            margin_zl_ha_low: 300,
            margin_zl_ha_high: 800,
          },
        }}
        onChangeCrop={vi.fn()}
        onOpenMeasures={vi.fn()}
      />,
    );
    expect(screen.getByText(/zależnie od plonu, ceny i gleby/)).toBeTruthy();
    expect(
      screen.getAllByText(/od \+60\s+zł do \+120\s+zł/).length,
    ).toBeGreaterThan(0);
  });

  it("renders nothing without money and without today's water", () => {
    const { container } = render(
      <Dashboard
        report={{
          ...zakrzowReport,
          economics: { status: "unavailable", reason: "x" } as Economics,
          water: { ...zakrzowReport.water, current: null },
        }}
        onChangeCrop={vi.fn()}
        onOpenMeasures={vi.fn()}
      />,
    );
    expect(container.innerHTML).toBe("");
  });
});
