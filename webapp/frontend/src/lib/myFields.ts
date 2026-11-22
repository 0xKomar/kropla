import type { CropCode, ParcelSummary } from "../api/types";

/** A field the farmer saved on this device, with what grows on it now. */
export interface SavedField {
  id: string;
  name: string;
  crop: CropCode;
  parcel: ParcelSummary;
  savedAt: string;
}

const KEY = "kropla.my-fields.v1";
const MAX_FIELDS = 30;

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export function loadFields(): SavedField[] {
  try {
    const raw = storage()?.getItem(KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is SavedField =>
        typeof item === "object" &&
        item !== null &&
        typeof (item as SavedField).id === "string" &&
        typeof (item as SavedField).crop === "string" &&
        typeof (item as SavedField).parcel === "object",
    );
  } catch {
    return [];
  }
}

function persist(fields: SavedField[]): SavedField[] {
  try {
    storage()?.setItem(KEY, JSON.stringify(fields.slice(0, MAX_FIELDS)));
  } catch {
    // private mode or full storage: the list still works for this visit
  }
  return fields;
}

/** Adds or updates a field, most recent first. */
export function saveField(
  fields: SavedField[],
  parcel: ParcelSummary,
  crop: CropCode,
  name?: string,
): SavedField[] {
  const existing = fields.find((f) => f.id === parcel.id);
  const next: SavedField = {
    id: parcel.id,
    name: name?.trim() || existing?.name || `Działka ${parcel.number}`,
    crop,
    parcel,
    savedAt: new Date().toISOString(),
  };
  return persist([next, ...fields.filter((f) => f.id !== parcel.id)]);
}

export function removeField(fields: SavedField[], id: string): SavedField[] {
  return persist(fields.filter((f) => f.id !== id));
}

/** The crop the farmer last set for this parcel, if it is saved. */
export function savedCrop(
  fields: SavedField[],
  parcelId: string,
): CropCode | null {
  return fields.find((f) => f.id === parcelId)?.crop ?? null;
}
