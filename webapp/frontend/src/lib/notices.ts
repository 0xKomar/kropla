import type { Action, BackwaterParcel, ParcelSummary } from "../api/types";
import { formatNumber } from "./format";

const BLANK = "……………………………………";

function coordinates(action: Action): string {
  const loc = action.location;
  if (loc?.type !== "Point") return BLANK;
  const [lon, lat] = loc.coordinates as [number, number];
  return `${formatNumber(lat, 6)} N, ${formatNumber(lon, 6)} E (WGS84)`;
}

function ditch(action: Action): string {
  const name = action.backwater?.watercourse_name;
  return name ? `rowie melioracyjnym „${name}”` : "rowie melioracyjnym";
}

/**
 * Draft notification to Wody Polskie before rebuilding a ditch to hold water
 * (Prawo wodne art. 395 pkt 15 and art. 395a ust. 2): every field the law lists, filled
 * from the report where we know it and left blank where only the farmer does.
 */
export function weirNotification(
  action: Action,
  parcel: ParcelSummary,
): string {
  const b = action.backwater;
  const consents = (b?.neighbours ?? [])
    .map((n) => `działka nr ${n.number} (${n.parcel_id})`)
    .join("; ");
  return [
    "………………………, dnia ……………………",
    "",
    "Państwowe Gospodarstwo Wodne Wody Polskie",
    `Nadzór Wodny właściwy dla gminy ${parcel.commune || BLANK}`,
    "",
    "POWIADOMIENIE",
    "o planowanym wykonaniu robót w celu zatrzymywania wody w rowie",
    "(art. 395 pkt 15 w związku z art. 395a ustawy z dnia 20 lipca 2017 r. – Prawo wodne)",
    "",
    "1. Zakład dokonujący powiadomienia (imię i nazwisko lub nazwa, siedziba i adres):",
    `   ${BLANK}`,
    "",
    "2a. Cel robót:",
    `   Zatrzymanie wody w ${ditch(action)} w celu zwiększenia zasobów wody w glebie`,
    "   na gruntach rolnych (mała retencja).",
    "",
    "2b. Stan prawny nieruchomości:",
    `   Działka ewidencyjna nr ${parcel.number}, obręb ${parcel.precinct}, gmina ${parcel.commune} – ${BLANK}`,
    consents
      ? `   Zasięg oddziaływania obejmuje także: ${consents}. Pisemne zgody właścicieli w załączeniu.`
      : "   Zasięg oddziaływania nie wykracza poza grunt zakładu.",
    "",
    "2c. Zakres robót i podstawowe parametry:",
    `   Zastawka (przegroda piętrząca) w ${ditch(action)}, wysokość piętrzenia ok. ${formatNumber(b?.height_m ?? 0.6, 1)} m,`,
    `   zasięg cofki ok. ${formatNumber(b?.length_m ?? 0)} m. Warunki wykonania: ${BLANK}`,
    "",
    "2d. Lokalizacja:",
    `   Obręb ewidencyjny ${parcel.precinct}, działka nr ${parcel.number} (${parcel.id}).`,
    `   Miejsce zastawki: ${coordinates(action)}.`,
    "",
    "2e. Planowany termin rozpoczęcia robót:",
    `   ${BLANK}`,
    "",
    "Załączniki: mapa z lokalizacją zastawki; zgody właścicieli gruntów objętych oddziaływaniem.",
    "",
    "………………………………………",
    "(podpis)",
    "",
    "Projekt przygotowany automatycznie na podstawie analizy działki. Przed wysłaniem",
    "uzupełnij puste pola i potwierdź wymagania w Nadzorze Wodnym.",
  ].join("\n");
}

/** Written consent of a neighbour whose parcel the backwater reaches (art. 395 pkt 11). */
export function neighbourConsent(
  action: Action,
  parcel: ParcelSummary,
  neighbour: BackwaterParcel,
): string {
  return [
    "………………………, dnia ……………………",
    "",
    "ZGODA WŁAŚCICIELA GRUNTU",
    "na zatrzymywanie wody w rowie (art. 395 pkt 11 ustawy – Prawo wodne)",
    "",
    `Ja, niżej podpisany/a ${BLANK},`,
    `właściciel/ka działki ewidencyjnej nr ${neighbour.number} (${neighbour.parcel_id}),`,
    `wyrażam zgodę na zatrzymywanie wody w ${ditch(action)} przez zastawkę`,
    `o wysokości piętrzenia ok. ${formatNumber(action.backwater?.height_m ?? 0.6, 1)} m,`,
    `której cofka obejmie ok. ${formatNumber(neighbour.length_m)} m rowu na mojej działce.`,
    "",
    `Zastawkę planuje właściciel działki nr ${parcel.number}, obręb ${parcel.precinct},`,
    `gmina ${parcel.commune}: ${BLANK}.`,
    "",
    "………………………………………",
    "(podpis właściciela gruntu)",
  ].join("\n");
}

/** Saves a text file in the browser. */
export function downloadText(filename: string, text: string): void {
  const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
