import type { components } from "./schema";

type Schemas = components["schemas"];

export type Action = Schemas["Action"];
export type Crop = Schemas["Crop"];
export type CropCode = Crop["code"];
export type Explanation = Schemas["Explanation"];
export type Feature = Schemas["Feature"];
export type FeatureCollection = Schemas["FeatureCollection"];
export type Finding = Schemas["Finding"];
export type Funding = Schemas["Funding"];
export type FundingStatus = Funding["status"];
export type EstimatePeriod = NonNullable<Funding["estimate_period"]>;
export type Geometry = Schemas["Geometry"];
export type LayerGroup = MapLayer["group"];
export type LayerStyle = Schemas["LayerStyle"];
export type Level = Action["effort"];
export type MapLayer = Schemas["MapLayer"];
export type ParcelReport = Schemas["ParcelReport"];
export type ParcelSummary = Schemas["ParcelSummary"];
export type PolaChatRequest = Schemas["PolaChatRequest"];
export type PolaChatResponse = Schemas["PolaChatResponse"];
export type PolaCitation = Schemas["PolaCitation"];
export type PolaMessage = Schemas["PolaMessage"];
export type PolaReportContext = Schemas["PolaReportContext"];
export type ReportPending = Schemas["ReportPending"];
export type ReportResult = ParcelReport | ReportPending;
export type Partner = Schemas["Partner"];
export type Risk = Schemas["Risk"];
export type SeasonRating = SeasonWater["rating"];
export type SeasonWater = Schemas["SeasonWater"];
export type SoilInfo = Schemas["SoilInfo"];
export type Source = Schemas["Source"];
export type Tone = Finding["tone"];
export type WaterHistory = Schemas["WaterHistory"];

export type TerrainMode = NonNullable<ParcelReport["terrain_mode"]>;
