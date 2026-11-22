import { describe, expect, it } from "vitest";
import type { Economics, ParcelReport } from "../api/types";
import { zakrzowReport } from "../mocks/zakrzowReport";
import { moneyLines } from "./PolaChat";

const economics: Economics = {
  status: "available",
  price_zl_dt: 82.6,
  price_low_zl_dt: 66,
  price_high_zl_dt: 99,
  typical_yield_dt_ha: 55,
  seasons: [],
  margin_zl_ha_mean: 567,
  margin_zl_ha_low: 300,
  margin_zl_ha_high: 800,
  margin_zl_ha_worst: -400,
  worst_year: 2024,
  loss_years: 1,
  n_years: 3,
  causes: [],
  measures: [
    {
      id: "irrigation",
      title: "Deszczownia",
      gain_zl_ha_year: -900,
      gain_low_zl_ha_year: -1500,
      gain_high_zl_ha_year: -100,
      years_positive: 0,
      n_years: 3,
      capex_zl_ha: 16000,
      water_m3_ha_year: 800,
      water_m3_ha_year_low: 600,
      water_m3_ha_year_high: 1100,
      verdict: "loses",
    },
  ],
  crop_options: [
    {
      crop: "winter_rye",
      label: "Żyto ozime",
      margin_zl_ha_mean: 700,
      margin_zl_ha_low: 400,
      margin_zl_ha_high: 950,
      margin_zl_ha_worst: 100,
      current: false,
    },
  ],
};

describe("moneyLines for Pola", () => {
  it("passes every money figure with its range", () => {
    const text = moneyLines({
      ...(zakrzowReport as ParcelReport),
      economics,
    }).join("\n");
    expect(text).toMatch(/średnio .*567.* \(od .*300.* do .*800.*\)/);
    expect(text).toMatch(/od 66 do 99 zł\/dt/);
    expect(text).toMatch(/od 600 do 1100\)/);
    expect(text).toMatch(/Żyto ozime .*700.* \(od .*400.* do .*950.*\)/);
  });
});
