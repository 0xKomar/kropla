import {
  type CSSProperties,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import polaAvatar from "../assets/pola.png";
import type { TourStep } from "./tourSteps";
import {
  nextStepId,
  plannedContext,
  previousStepId,
  resolveStep,
  stepPosition,
  type TourContext,
} from "./tourState";

/**
 * Pola's guided tour: dims the app, spotlights one element at a time and explains it in a card
 * beside it (a bottom or top sheet on phones, never over the spotlight). Keyboard: → next,
 * ← back, Esc closes. Focus stays in the card while it is open.
 */

type Rect = { top: number; left: number; width: number; height: number };

const PAD = 6;
const GAP = 12;
const MOBILE_QUERY = "(max-width: 720px)";
/** Show a centred card when a step's element has not appeared by then. */
const TARGET_WAIT_MS = 1500;

function isVisible(element: Element): boolean {
  return element.getClientRects().length > 0;
}

function firstVisible(selector: string): HTMLElement | SVGElement | null {
  for (const element of document.querySelectorAll<HTMLElement | SVGElement>(
    selector,
  ))
    if (isVisible(element) && !element.closest(".tour")) return element;
  return null;
}

function scrollParent(element: Element): HTMLElement | null {
  for (
    let node = element.parentElement;
    node && node !== document.body;
    node = node.parentElement
  ) {
    const { overflowY } = getComputedStyle(node);
    if (
      (overflowY === "auto" || overflowY === "scroll") &&
      node.scrollHeight > node.clientHeight
    )
      return node;
  }
  return null;
}

/**
 * Scroll only the panel that holds the element so it sits near the panel's top. The jump is
 * instant: the spotlight itself glides to the new place (unless reduced motion is preferred).
 */
function bringIntoView(element: Element): void {
  const parent = scrollParent(element);
  if (!parent) return;
  const box = element.getBoundingClientRect();
  const frame = parent.getBoundingClientRect();
  if (box.top >= frame.top && box.bottom <= frame.bottom - 120) return;
  // Leave room for the floating badges over the panel's top edge.
  const top = parent.scrollTop + box.top - frame.top - 40;
  // Near the start of the panel: show it from the top, header included.
  parent.scrollTo({ top: top < frame.height * 0.4 ? 0 : top });
}

function measure(elements: Element[]): Rect | null {
  if (!elements.length) return null;
  let top = Number.POSITIVE_INFINITY;
  let left = Number.POSITIVE_INFINITY;
  let bottom = Number.NEGATIVE_INFINITY;
  let right = Number.NEGATIVE_INFINITY;
  for (const element of elements) {
    const box = element.getBoundingClientRect();
    top = Math.min(top, box.top);
    left = Math.min(left, box.left);
    bottom = Math.max(bottom, box.bottom);
    right = Math.max(right, box.right);
  }
  // Keep the spotlight inside the scrolling panel and the window.
  const parent = elements[0] ? scrollParent(elements[0]) : null;
  const frame = parent?.getBoundingClientRect();
  const minTop = Math.max(4, frame?.top ?? 0);
  const minLeft = Math.max(4, frame?.left ?? 0);
  const maxBottom = Math.min(window.innerHeight - 4, frame?.bottom ?? Infinity);
  const maxRight = Math.min(window.innerWidth - 4, frame?.right ?? Infinity);
  top = Math.max(minTop, top - PAD);
  left = Math.max(minLeft, left - PAD);
  bottom = Math.min(maxBottom, bottom + PAD);
  right = Math.min(maxRight, right + PAD);
  if (bottom - top < 8 || right - left < 8) return null;
  return { top, left, width: right - left, height: bottom - top };
}

function sameRect(a: Rect | null, b: Rect | null): boolean {
  if (!a || !b) return a === b;
  return (
    Math.abs(a.top - b.top) < 1 &&
    Math.abs(a.left - b.left) < 1 &&
    Math.abs(a.width - b.width) < 1 &&
    Math.abs(a.height - b.height) < 1
  );
}

type CardPosition =
  | { dock: "top" | "bottom" }
  | { dock: "float"; top: number; left: number };

function placeCard(
  rect: Rect | null,
  width: number,
  height: number,
  preferred: TourStep["placement"],
  mobile: boolean,
): CardPosition {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  if (mobile) {
    // Bottom sheet unless it would cover the spotlight; then dock it to the top.
    if (!rect || rect.top + rect.height <= vh - height - 8)
      return { dock: "bottom" };
    if (rect.top >= height + 8) return { dock: "top" };
    const coveredAtBottom = rect.top + rect.height - (vh - height);
    const coveredAtTop = height - rect.top;
    return { dock: coveredAtBottom <= coveredAtTop ? "bottom" : "top" };
  }
  const clampX = (x: number) => Math.min(Math.max(GAP, x), vw - width - GAP);
  const clampY = (y: number) => Math.min(Math.max(GAP, y), vh - height - GAP);
  if (!rect)
    return { dock: "float", top: (vh - height) / 2, left: (vw - width) / 2 };
  const below = rect.top + rect.height + GAP;
  const above = rect.top - GAP - height;
  const right = rect.left + rect.width + GAP;
  const left = rect.left - GAP - width;
  const fits = {
    below: below + height + GAP <= vh,
    above: above >= GAP,
    right: right + width + GAP <= vw,
    left: left >= GAP,
  };
  const order = [
    preferred,
    "below",
    "above",
    "right",
    "left",
  ] as const satisfies readonly (keyof typeof fits | undefined)[];
  for (const side of order) {
    if (!side || !fits[side]) continue;
    if (side === "below")
      return { dock: "float", top: below, left: clampX(rect.left) };
    if (side === "above")
      return { dock: "float", top: above, left: clampX(rect.left) };
    if (side === "right")
      return { dock: "float", top: clampY(rect.top), left: right };
    return { dock: "float", top: clampY(rect.top), left };
  }
  return {
    dock: "float",
    top: vh - height - GAP,
    left: clampX(vw - width - GAP),
  };
}

export function Tour({
  steps,
  context,
  problem,
  onClose,
}: {
  steps: TourStep[];
  context: TourContext;
  /** A failed search or analysis started by the tour, shown in the card. */
  problem: string | null;
  onClose: () => void;
}) {
  const [currentId, setCurrentId] = useState(
    () => resolveStep(steps, context, steps[0]?.id ?? "")?.id ?? "",
  );
  const step = resolveStep(steps, context, currentId);
  const stepId = step?.id ?? "";
  const [rect, setRect] = useState<Rect | null>(null);
  const [ready, setReady] = useState(false);
  const [awaiting, setAwaiting] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [mobile, setMobile] = useState(
    () => window.matchMedia(MOBILE_QUERY).matches,
  );
  const [position, setPosition] = useState<CardPosition>({ dock: "bottom" });
  const card = useRef<HTMLDivElement>(null);
  const primary = useRef<HTMLButtonElement>(null);
  const returnFocus = useRef<Element | null>(document.activeElement);
  const titleId = useId();
  const bodyId = useId();

  const contextRef = useRef(context);
  contextRef.current = context;
  const stepRef = useRef(step);
  stepRef.current = step;

  const finish = useCallback(() => {
    onClose();
    const previous = returnFocus.current;
    window.requestAnimationFrame(() => {
      if (previous instanceof HTMLElement && previous.isConnected)
        previous.focus({ preventScroll: true });
    });
  }, [onClose]);

  const goNext = useCallback(() => {
    const next = nextStepId(steps, contextRef.current, stepId);
    setAwaiting(false);
    setFailed(null);
    if (next) setCurrentId(next);
    else finish();
  }, [finish, stepId, steps]);

  const goBack = useCallback(() => {
    const previous = previousStepId(steps, contextRef.current, stepId);
    setAwaiting(false);
    setFailed(null);
    if (previous) setCurrentId(previous);
  }, [stepId, steps]);

  useEffect(() => {
    const query = window.matchMedia(MOBILE_QUERY);
    const update = () => setMobile(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  // Open the step: let the app show the right panel, then follow the element while it moves.
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs per step; the step is read from a ref.
  useEffect(() => {
    const current = stepRef.current;
    if (!current) return;
    setReady(false);
    setRect(null);
    current.before?.();
    const startedAt = Date.now();
    let scrolled = false;
    let last: Rect | null = null;
    const tick = () => {
      const active = stepRef.current;
      if (!active || active.id !== current.id) return;
      active.ensure?.();
      const selectors = active.targets?.(contextRef.current) ?? [];
      const elements = selectors
        .map(firstVisible)
        .filter((element): element is HTMLElement | SVGElement =>
          Boolean(element),
        );
      const found = selectors.length > 0 && elements.length > 0;
      if (found && !scrolled && elements[0]) {
        scrolled = true;
        bringIntoView(elements[0]);
      }
      // Follow the element only once it holds still for a tick (map fly-to, panel scrolling).
      const next = found ? measure(elements) : null;
      const settled = sameRect(last, next);
      const timedOut = Date.now() - startedAt > TARGET_WAIT_MS;
      last = next;
      if (settled || timedOut)
        setRect((previous) => (sameRect(previous, next) ? previous : next));
      if ((found && settled && next) || selectors.length === 0 || timedOut)
        setReady(true);
    };
    const first = window.setTimeout(tick, 50);
    const timer = window.setInterval(tick, 150);
    window.addEventListener("resize", tick);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(timer);
      window.removeEventListener("resize", tick);
    };
  }, [stepId]);

  // A demo action (example parcel, analysis) finished: stay or move on.
  useEffect(() => {
    if (!awaiting || !step?.action) return;
    if (step.action.done(context)) {
      setAwaiting(false);
      if (step.action.advance) goNext();
    } else if (problem) {
      setAwaiting(false);
      setFailed(problem);
    }
  }, [awaiting, context, goNext, problem, step]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: these change the card's size.
  useLayoutEffect(() => {
    const element = card.current;
    if (!element) return;
    setPosition(
      placeCard(
        rect,
        element.offsetWidth,
        element.offsetHeight,
        step?.placement,
        mobile,
      ),
    );
  }, [rect, mobile, step, ready, awaiting, failed]);

  // Focus the card once the step is shown; keep it there while the app re-renders behind it.
  useEffect(() => {
    if (ready && !awaiting) primary.current?.focus({ preventScroll: true });
  }, [ready, awaiting]);

  useEffect(() => {
    const keepFocus = (event: FocusEvent) => {
      const target = event.target as Node | null;
      if (card.current && target && !card.current.contains(target))
        primary.current?.focus({ preventScroll: true });
    };
    document.addEventListener("focusin", keepFocus);
    return () => document.removeEventListener("focusin", keepFocus);
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        finish();
      } else if (event.key === "ArrowRight" && !awaiting) {
        event.preventDefault();
        event.stopPropagation();
        goNext();
      } else if (event.key === "ArrowLeft" && !awaiting) {
        event.preventDefault();
        event.stopPropagation();
        goBack();
      } else if (event.key === "Tab" && card.current) {
        const focusable = [
          ...card.current.querySelectorAll<HTMLElement>(
            "button:not(:disabled)",
          ),
        ];
        const first = focusable[0];
        const last = focusable.at(-1);
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last?.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [awaiting, finish, goBack, goNext]);

  if (!step) return null;
  const { index, total } = stepPosition(
    steps,
    plannedContext(steps, context, step.id),
    step.id,
  );
  const last = nextStepId(steps, context, step.id) === null;
  const first = previousStepId(steps, context, step.id) === null;
  const waiting = step.waiting?.(context) ?? null;
  const body =
    waiting ??
    (typeof step.body === "function" ? step.body(context) : step.body);
  const action = step.action?.show(context) ? step.action : null;
  const cardStyle: CSSProperties =
    position.dock === "float" ? { top: position.top, left: position.left } : {};

  return (
    <div className="tour no-print">
      <div className="tour-blocker" aria-hidden="true" />
      {rect && ready ? (
        <div className="tour-spotlight" style={rect} aria-hidden="true" />
      ) : (
        <div className="tour-dim" aria-hidden="true" />
      )}
      <div
        ref={card}
        className="tour-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={bodyId}
        data-dock={position.dock}
        data-ready={ready}
        style={cardStyle}
      >
        <div className="tour-top">
          <img className="tour-avatar" src={polaAvatar} alt="" />
          <span className="tour-guide">
            <b>Pola</b>
            <span aria-hidden="true">
              {" "}
              · {index}/{total}
            </span>
            <span className="visually-hidden">
              , krok {index} z {total}
            </span>
          </span>
          <button type="button" className="text-button" onClick={finish}>
            Pomiń
          </button>
        </div>
        <h2 id={titleId} className="tour-title">
          {step.title}
        </h2>
        <p id={bodyId} className="tour-body">
          {body}
        </p>
        {failed ? (
          <p className="tour-problem" role="alert">
            {failed}
          </p>
        ) : null}
        {action ? (
          <button
            type="button"
            className="button button-secondary tour-action"
            disabled={awaiting}
            onClick={() => {
              setFailed(null);
              setAwaiting(true);
              action.run();
            }}
          >
            {awaiting ? action.pendingLabel : action.label}
          </button>
        ) : null}
        <div className="tour-nav">
          <button
            type="button"
            className="button button-secondary"
            onClick={goBack}
            disabled={first || awaiting}
          >
            Wstecz
          </button>
          <button
            ref={primary}
            type="button"
            className="button button-primary"
            onClick={goNext}
            disabled={awaiting}
          >
            {last ? "Zakończ" : "Dalej"}
          </button>
        </div>
      </div>
      <p className="visually-hidden" aria-live="polite">
        {ready ? `Krok ${index} z ${total}: ${step.title}` : ""}
      </p>
    </div>
  );
}

/** First-visit invitation, shown until the farmer picks either button. */
export function TourOffer({
  onAccept,
  onDismiss,
}: {
  onAccept: () => void;
  onDismiss: () => void;
}) {
  const titleId = useId();
  return (
    <section className="tour-offer no-print" aria-labelledby={titleId}>
      <img className="tour-avatar" src={polaAvatar} alt="" />
      <div className="tour-offer-copy">
        <h2 id={titleId} className="tour-offer-title">
          Pierwszy raz?
        </h2>
        <p>Pola pokaże Ci, jak to działa (1 min).</p>
        <div className="tour-offer-actions">
          <button
            type="button"
            className="button button-primary"
            onClick={onAccept}
          >
            Pokaż
          </button>
          <button
            type="button"
            className="button button-secondary"
            onClick={onDismiss}
          >
            Nie teraz
          </button>
        </div>
      </div>
    </section>
  );
}
