import { createContext } from "react";
import type { Action, LocalCall, LocalCallTopic } from "../api/types";
import { localCallDeadlineLabel } from "../lib/format";

/** Which actions of the report a local call may pay for, by its topic. */
export const topicActionKinds: Record<LocalCallTopic, Action["kind"][]> = {
  zadrzewienia: ["windbreak"],
  // Gmina well grants pay for household or farm wells, not for a pond: no action to link.
  studnia: [],
  retencja: ["pond"],
  deszczowka: ["pond"],
  spolka_wodna: ["weir", "drainage"],
  melioracja: ["weir", "drainage"],
  nawadnianie: [],
  inne: [],
};

/**
 * The call as the farmer sees it: dates the code could not find on the page are never shown
 * (the backend already drops them; this keeps an old or odd answer from reading "Otwarty do …").
 */
export function shownCall(call: LocalCall): LocalCall {
  return call.verified
    ? call
    : { ...call, status: "unknown", open_from: null, open_to: null };
}

/** Open or announced, with a confirmed date: worth acting on now. */
export function isCurrentCall(call: LocalCall): boolean {
  const { status } = shownCall(call);
  return status === "open" || status === "upcoming";
}

/** Actions of the report that match the call's topic, grouped by kind, most important first. */
export function actionsForCall(call: LocalCall, actions: Action[]): Action[] {
  const kinds = topicActionKinds[call.topic];
  return actions
    .filter((action) => kinds.includes(action.kind))
    .sort(
      (a, b) =>
        kinds.indexOf(a.kind) - kinds.indexOf(b.kind) ||
        a.priority - b.priority,
    );
}

/** Stable element id of a call card, so actions can scroll to it. */
export function localCallDomId(call: LocalCall): string {
  let hash = 5381;
  for (const char of call.url + call.title)
    hash = ((hash * 33) ^ char.charCodeAt(0)) >>> 0;
  return `local-call-${hash.toString(36)}`;
}

export interface CallLink {
  domId: string;
  title: string;
  /** "Otwarty do 11.12.2026 · zostało 19 dni". */
  label: string;
}

/**
 * Current calls per action id, in the order given (callers pass sorted calls, so the
 * nearest deadline comes first).
 */
export function callLinksByAction(
  calls: LocalCall[],
  actions: Action[],
  analysisDate?: string,
): Map<string, CallLink[]> {
  const links = new Map<string, CallLink[]>();
  for (const call of calls) {
    if (!isCurrentCall(call)) continue;
    const link: CallLink = {
      domId: localCallDomId(call),
      title: call.title,
      label: localCallDeadlineLabel(call, analysisDate),
    };
    for (const action of actionsForCall(call, actions))
      links.set(action.id, [...(links.get(action.id) ?? []), link]);
  }
  return links;
}

export interface CallLinks {
  byAction: Map<string, CallLink[]>;
  onGoToCall: (domId: string) => void;
}

/** Lets the "Dofinansowanie" block of an action point at a matching local call. */
export const CallLinksContext = createContext<CallLinks | null>(null);
