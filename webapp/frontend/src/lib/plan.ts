import type { Action } from "../api/types";

/** One step the farmer ticks off on the way from a recommendation to a finished measure. */
export interface PlanStep {
  id: string;
  label: string;
}

export interface PlanEntry {
  actionId: string;
  done: string[];
  addedAt: string;
}

/** The plan of one parcel: actions the farmer decided to carry out, with ticked steps. */
export type ParcelPlan = Record<string, PlanEntry>;

const KEY = "kropla.plan.v1";

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function loadAll(): Record<string, ParcelPlan> {
  try {
    const raw = storage()?.getItem(KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" && !Array.isArray(parsed)
      ? (parsed as Record<string, ParcelPlan>)
      : {};
  } catch {
    return {};
  }
}

function saveAll(all: Record<string, ParcelPlan>): void {
  try {
    storage()?.setItem(KEY, JSON.stringify(all));
  } catch {
    // private mode or full storage: the plan still works for this visit
  }
}

export function loadPlan(parcelId: string): ParcelPlan {
  return loadAll()[parcelId] ?? {};
}

export function savePlan(parcelId: string, plan: ParcelPlan): ParcelPlan {
  const all = loadAll();
  if (Object.keys(plan).length) all[parcelId] = plan;
  else delete all[parcelId];
  saveAll(all);
  return plan;
}

export function togglePlanned(plan: ParcelPlan, actionId: string): ParcelPlan {
  if (plan[actionId]) {
    const { [actionId]: _removed, ...rest } = plan;
    return rest;
  }
  return {
    ...plan,
    [actionId]: { actionId, done: [], addedAt: new Date().toISOString() },
  };
}

export function toggleStep(
  plan: ParcelPlan,
  actionId: string,
  stepId: string,
): ParcelPlan {
  const entry = plan[actionId];
  if (!entry) return plan;
  const done = entry.done.includes(stepId)
    ? entry.done.filter((id) => id !== stepId)
    : [...entry.done, stepId];
  return { ...plan, [actionId]: { ...entry, done } };
}

/** The steps of an action, from what the report knows about it. */
export function stepsFor(action: Action): PlanStep[] {
  const steps: PlanStep[] = [];
  const b = action.backwater;
  if (action.kind === "weir") {
    steps.push(
      b?.natural_watercourse
        ? {
            id: "check-ditch",
            label: "Ustal z Wodami Polskimi warunki piętrzenia",
          }
        : {
            id: "check-ditch",
            label: "Sprawdź, czy w rowie latem płynie woda",
          },
    );
    if (b?.procedure === "permit") {
      steps.push({
        id: "permit",
        label: "Złóż wniosek o pozwolenie wodnoprawne",
      });
    } else {
      for (const n of b?.neighbours ?? [])
        steps.push({
          id: `consent-${n.parcel_id}`,
          label: `Zgoda na piśmie: działka ${n.number}`,
        });
      steps.push({ id: "notify", label: "Powiadomienie Wód Polskich" });
    }
    steps.push({ id: "build", label: "Postaw zastawkę" });
    return steps;
  }
  if (action.on_parcel_id && !action.in_own_parcel)
    steps.push({
      id: "neighbour",
      label: "Porozmawiaj z właścicielem działki",
    });
  if ((action.permits ?? []).length)
    steps.push({ id: "permits", label: "Załatw formalności" });
  if ((action.funding ?? []).some((f) => f.status !== "unavailable"))
    steps.push({ id: "funding", label: "Złóż wniosek o dofinansowanie" });
  steps.push({ id: "do", label: "Wykonaj" });
  return steps;
}

export type PlanStage = "analysis" | "choose" | "formalities" | "work" | "done";

export const stageLabels: Record<PlanStage, string> = {
  analysis: "Analiza działki",
  choose: "Wybór działań",
  formalities: "Formalności",
  work: "Wykonanie",
  done: "Gotowe",
};

export const stageOrder: PlanStage[] = [
  "analysis",
  "choose",
  "formalities",
  "work",
  "done",
];

/** Where the farmer is now, from the planned actions and their ticked steps. */
export function planProgress(
  plan: ParcelPlan,
  actions: Action[],
): {
  stage: PlanStage;
  done: number;
  total: number;
  next: { action: Action; step: PlanStep } | null;
} {
  const planned = actions.filter((a) => plan[a.id]);
  if (!planned.length)
    return { stage: "choose", done: 0, total: 0, next: null };
  let done = 0;
  let total = 0;
  let next: { action: Action; step: PlanStep } | null = null;
  let onlyLastLeft = true;
  for (const action of planned) {
    const steps = stepsFor(action);
    const ticked = plan[action.id]?.done ?? [];
    total += steps.length;
    done += steps.filter((s) => ticked.includes(s.id)).length;
    const open = steps.filter((s) => !ticked.includes(s.id));
    if (open.length > 1) onlyLastLeft = false;
    const first = open[0];
    if (!next && first) next = { action, step: first };
  }
  const stage: PlanStage =
    done === total ? "done" : onlyLastLeft ? "work" : "formalities";
  return { stage, done, total, next };
}
