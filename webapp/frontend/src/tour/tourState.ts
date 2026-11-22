/**
 * Pure logic of the guided tour: which steps apply right now, where "Dalej" and "Wstecz" lead,
 * whether to offer the tour on this visit, and the remembered choice. No React, no DOM.
 */

/** What the app currently shows; steps that need a parcel or a report are skipped without one. */
export interface TourContext {
  mobile: boolean;
  hasParcel: boolean;
  loading: boolean;
  hasReport: boolean;
  hasActions: boolean;
  hasLocalFunding: boolean;
}

export interface StepAvailability {
  id: string;
  when?: (ctx: TourContext) => boolean;
  /** The step can load this itself (example parcel, analysis), so later steps count as planned. */
  provides?: "hasParcel" | "hasReport";
}

export function isAvailable(step: StepAvailability, ctx: TourContext): boolean {
  return step.when ? step.when(ctx) : true;
}

export function visibleSteps<S extends StepAvailability>(
  steps: readonly S[],
  ctx: TourContext,
): S[] {
  return steps.filter((step) => isAvailable(step, ctx));
}

/**
 * The step to show for `id`: the step itself while it applies, otherwise the next one that does
 * (e.g. "Uruchom analizę" disappears once the analysis is running). `null` means the tour is over.
 */
export function resolveStep<S extends StepAvailability>(
  steps: readonly S[],
  ctx: TourContext,
  id: string,
): S | null {
  const start = steps.findIndex((step) => step.id === id);
  if (start < 0) return visibleSteps(steps, ctx)[0] ?? null;
  return steps.slice(start).find((step) => isAvailable(step, ctx)) ?? null;
}

/** Next applicable step after `id`, or `null` when `id` is the last one (finish). */
export function nextStepId(
  steps: readonly StepAvailability[],
  ctx: TourContext,
  id: string,
): string | null {
  const index = steps.findIndex((step) => step.id === id);
  return (
    steps.slice(index + 1).find((step) => isAvailable(step, ctx))?.id ?? null
  );
}

/** Previous applicable step before `id`, or `null` on the first one. */
export function previousStepId(
  steps: readonly StepAvailability[],
  ctx: TourContext,
  id: string,
): string | null {
  const index = steps.findIndex((step) => step.id === id);
  if (index <= 0) return null;
  return (
    steps
      .slice(0, index)
      .reverse()
      .find((step) => isAvailable(step, ctx))?.id ?? null
  );
}

/** "3/9": 1-based position among the steps that apply now. */
export function stepPosition(
  steps: readonly StepAvailability[],
  ctx: TourContext,
  id: string,
): { index: number; total: number } {
  const visible = visibleSteps(steps, ctx);
  return {
    index:
      Math.max(
        0,
        visible.findIndex((step) => step.id === id),
      ) + 1,
    total: visible.length,
  };
}

/**
 * The context the tour is heading for, used only for the "3/9" counter so the total does not grow
 * as the example parcel and its report arrive. A step that can still load something counts it as
 * present; once the farmer has passed that step without it, the later steps drop out.
 */
export function plannedContext(
  steps: readonly StepAvailability[],
  ctx: TourContext,
  id: string,
): TourContext {
  const current = steps.findIndex((step) => step.id === id);
  const planned = { ...ctx };
  steps.forEach((step, index) => {
    if (step.provides && index >= current) planned[step.provides] = true;
  });
  if (ctx.loading) planned.hasReport = true;
  if (planned.hasReport && !planned.hasParcel) planned.hasReport = false;
  if (!ctx.hasReport) {
    planned.hasActions = planned.hasReport;
    planned.hasLocalFunding = planned.hasReport;
  }
  planned.loading = false;
  return planned;
}

export const TOUR_STORAGE_KEY = "kowr-tour-seen";

type StorageLike = Pick<Storage, "getItem" | "setItem">;

/** `window.localStorage` may throw (blocked cookies, private mode); the tour then just forgets. */
function defaultStorage(): StorageLike | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export function readTourSeen(
  storage: () => StorageLike | null = defaultStorage,
): boolean {
  try {
    return storage()?.getItem(TOUR_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

export function markTourSeen(
  storage: () => StorageLike | null = defaultStorage,
): void {
  try {
    storage()?.setItem(TOUR_STORAGE_KEY, "1");
  } catch {
    // Nothing to do: the offer may simply come back on the next visit.
  }
}

/**
 * `?tour=1` starts the tour, `?tour=0` keeps it away. Automated browsers (`navigator.webdriver`)
 * never get the offer, so end-to-end tests see the app exactly as before.
 */
export function initialTourMode({
  search,
  webdriver,
  seen,
}: {
  search: string;
  webdriver: boolean;
  seen: boolean;
}): "start" | "offer" | "none" {
  const param = new URLSearchParams(search).get("tour");
  if (param === "1") return "start";
  if (param === "0" || webdriver || seen) return "none";
  return "offer";
}
