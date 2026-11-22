// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { LocalCall } from "../api/types";
import { skalbmierzLocalFunding } from "../mocks/skalbmierzLocalFunding";
import { mockCrops, zakrzowReport } from "../mocks/zakrzowReport";
import { actionsForCall, callLinksByAction, localCallDomId } from "./callLinks";
import { FundingHint } from "./FundingHint";
import type { LocalFundingState } from "./LocalFunding";
import { ReportPanel } from "./ReportPanel";

afterEach(cleanup);

const calls = skalbmierzLocalFunding.items;
const byTopic = (topic: LocalCall["topic"]) =>
  calls.find((call) => call.topic === topic) as LocalCall;
const ids = (call: LocalCall) =>
  actionsForCall(call, zakrzowReport.actions).map((action) => action.id);

describe("calls linked to actions by topic", () => {
  it("matches topics to action kinds", () => {
    expect(ids(byTopic("zadrzewienia"))).toEqual(["W"]);
    expect(ids(byTopic("studnia"))).toEqual([]);
    expect(ids(byTopic("retencja"))).toEqual(["P1", "P2", "P3"]);
    expect(ids(byTopic("spolka_wodna"))).toEqual(["Z1", "Z2"]);
    expect(ids({ ...byTopic("studnia"), topic: "deszczowka" })).toEqual([
      "P1",
      "P2",
      "P3",
    ]);
    expect(ids({ ...byTopic("studnia"), topic: "melioracja" })).toEqual([
      "Z1",
      "Z2",
    ]);
    expect(ids({ ...byTopic("studnia"), topic: "nawadnianie" })).toEqual([]);
  });

  it("links only current calls with a confirmed date to the actions", () => {
    const links = callLinksByAction(calls, zakrzowReport.actions, "2026-11-22");
    // The open well call is not linked: a well grant does not pay for a pond.
    expect(links.has("P1")).toBe(false);
    expect(links.get("Z1")?.[0]?.domId).toBe(
      localCallDomId(byTopic("spolka_wodna")),
    );
    expect(links.get("Z1")?.[0]?.label).toBe(
      "Wkrótce od 12.01.2027 · za 51 dni",
    );
    // The windbreak call is over, the retention one has no confirmed date.
    expect(links.has("W")).toBe(false);
    const unverified = { ...byTopic("spolka_wodna"), verified: false };
    expect(callLinksByAction([unverified], zakrzowReport.actions).size).toBe(0);
  });

  it("gives every call a distinct, valid element id", () => {
    const domIds = calls.map(localCallDomId);
    expect(new Set(domIds).size).toBe(calls.length);
    for (const id of domIds) expect(id).toMatch(/^local-call-[a-z0-9]+$/);
  });
});

describe("FundingHint", () => {
  const plain = (text: string | null | undefined) =>
    (text ?? "").replace(/\u00a0/g, " ");

  it("joins the total and the open calls, each a jump to its section", () => {
    const onTotal = vi.fn();
    const onCalls = vi.fn();
    const { container } = render(
      <FundingHint
        total={3500}
        openCalls={1}
        upcomingCalls={1}
        onTotal={onTotal}
        onCalls={onCalls}
      />,
    );
    expect(plain(container.textContent)).toBe(
      "Możliwe dofinansowanie: ok. 3 500 zł · 1 otwarty nabór w okolicy",
    );
    fireEvent.click(screen.getByRole("button", { name: /ok\. 3/ }));
    expect(onTotal).toHaveBeenCalledOnce();
    fireEvent.click(
      screen.getByRole("button", { name: "1 otwarty nabór w okolicy" }),
    );
    expect(onCalls).toHaveBeenCalledOnce();
  });

  it("leaves out parts that are zero and hides when nothing is left", () => {
    const noop = () => {};
    const { container, rerender } = render(
      <FundingHint
        total={0}
        openCalls={0}
        upcomingCalls={2}
        onTotal={noop}
        onCalls={noop}
      />,
    );
    expect(container.textContent).toBe(
      "Możliwe dofinansowanie: 2 zapowiedziane nabory w okolicy",
    );
    rerender(
      <FundingHint
        total={0}
        openCalls={5}
        upcomingCalls={0}
        onTotal={noop}
        onCalls={noop}
      />,
    );
    expect(container.textContent).toBe(
      "Możliwe dofinansowanie: 5 otwartych naborów w okolicy",
    );
    rerender(
      <FundingHint
        total={0}
        openCalls={0}
        upcomingCalls={0}
        onTotal={noop}
        onCalls={noop}
      />,
    );
    expect(container.textContent).toBe("");
  });
});

describe("ReportPanel funding links", () => {
  const loaded: LocalFundingState = {
    phase: "loaded",
    data: skalbmierzLocalFunding,
  };

  function renderPanel() {
    const onExpandAction = vi.fn();
    const onShowAction = vi.fn();
    render(
      <ReportPanel
        report={{ ...zakrzowReport, analysis_date: "2026-11-22" }}
        crops={mockCrops}
        visibleLayers={{}}
        expandedActionId={null}
        scrollRequest={0}
        isDemo
        localFunding={loaded}
        onExpandAction={onExpandAction}
        onShowAction={onShowAction}
        onShowFinding={vi.fn()}
        onShowPartner={vi.fn()}
        onToggleRisk={vi.fn()}
        onNewParcel={vi.fn()}
      />,
    );
    return { onExpandAction, onShowAction };
  }

  it("shows the funding hint under the decision and opens the sections it names", () => {
    renderPanel();
    const hint = document.querySelector(".funding-hint");
    expect(plain(hint?.textContent)).toBe(
      "Możliwe dofinansowanie: ok. 3 500 zł · 1 otwarty nabór w okolicy",
    );
    const decision = document.querySelector(".farm-decision") as Node;
    expect(
      decision.compareDocumentPosition(hint as Node) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    const actions = screen.getByRole("button", { name: /Co warto zrobić/ });
    expect(actions.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(screen.getByRole("button", { name: /ok\. 3/ }));
    expect(actions.getAttribute("aria-expanded")).toBe("true");
  });

  it("opens and shows the action a call is about", () => {
    const { onExpandAction, onShowAction } = renderPanel();
    fireEvent.click(screen.getByRole("button", { name: /Z1 – Zastawka/ }));
    const z1 = zakrzowReport.actions.find((action) => action.id === "Z1");
    expect(onExpandAction).toHaveBeenCalledWith("Z1");
    expect(onShowAction).toHaveBeenCalledWith(z1);
    expect(
      screen
        .getByRole("button", { name: /Co warto zrobić/ })
        .getAttribute("aria-expanded"),
    ).toBe("true");
  });

  function plain(text: string | null | undefined) {
    return (text ?? "").replace(/\u00a0/g, " ");
  }
});
