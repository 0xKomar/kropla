// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Action, Funding } from "../api/types";
import { formatPln } from "../lib/format";
import { zakrzowReport } from "../mocks/zakrzowReport";
import { CallLinksContext } from "./callLinks";
import {
  FundingList,
  FundingSummary,
  fundingTotal,
  sourceHost,
} from "./FundingList";

afterEach(cleanup);

const plain = (text: string | null) => (text ?? "").replace(/ /g, " ");

function fundingOf(actionId: string): Funding[] {
  const action = zakrzowReport.actions.find((a) => a.id === actionId);
  if (!action?.funding) throw new Error(`no funding for ${actionId}`);
  return action.funding;
}

describe("FundingList", () => {
  it("says plainly when no funding was found", () => {
    render(<FundingList funding={[]} actionId="X" />);
    const block = screen.getByRole("region", { name: "Dofinansowanie" });
    expect(
      within(block).getByText(/nie znaleźliśmy dofinansowania/),
    ).toBeTruthy();
    expect(within(block).queryAllByRole("listitem")).toHaveLength(0);
  });

  it("shows a likely subsidy with its estimate, terms, source and date", () => {
    render(<FundingList funding={fundingOf("W")} actionId="W" />);

    const block = screen.getByRole("region", { name: "Dofinansowanie" });
    const items = within(block).getAllByRole("listitem");
    expect(items).toHaveLength(1);
    const item = items[0] as HTMLElement;

    expect(
      within(item).getByText("Prawdopodobnie kwalifikuje się"),
    ).toBeTruthy();
    expect(within(item).getByText("PS WPR I.10.12")).toBeTruthy();
    expect(
      within(item).getByText("Dopłata do zadrzewień śródpolnych (ARiMR)"),
    ).toBeTruthy();
    const amount = item.querySelector(".funding-amount");
    expect(plain(amount?.textContent ?? null)).toBe(
      "ok. 3 500 zł łącznie – nasz szacunek",
    );
    expect(
      within(item).getByText(/szerokość pasa to nasze przyjęcie/),
    ).toBeTruthy();
    expect(within(item).getByText("Kto składa")).toBeTruthy();
    expect(within(item).getByText("właściciel gruntu")).toBeTruthy();
    expect(within(item).getByText("Limit")).toBeTruthy();

    const link = within(item).getByRole("link", { name: /Źródło: gov\.pl/ });
    expect(link.getAttribute("href")).toBe(
      "https://www.gov.pl/web/rolnictwo/tworzenie-zadrzewien-srodpolnych",
    );
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(link.textContent).toContain("otwiera się w nowej karcie");
    expect(within(item).getByText("stan na 22 listopada 2026")).toBeTruthy();
  });

  it("keeps conditions collapsed until asked", () => {
    render(<FundingList funding={fundingOf("W")} actionId="W" />);
    const toggle = screen.getByRole("button", { name: "Warunki (7)" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    const condition = screen.getByText("Tylko na gruntach ornych.");
    expect(condition.closest("[hidden]")).toBeTruthy();

    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(condition.closest("[hidden]")).toBeNull();
  });

  it("says honestly when there is no subsidy and shows no amount", () => {
    render(<FundingList funding={fundingOf("P1")} actionId="P1" />);
    expect(screen.getByText("Brak dofinansowania")).toBeTruthy();
    expect(screen.getByText(/stawka 80% dla grupy/)).toBeTruthy();
    expect(document.querySelector(".funding-amount")).toBeNull();
    // closed-tank terms would read as money for this pond
    expect(screen.queryByText("Stawka")).toBeNull();
    expect(screen.queryByText("Limit")).toBeNull();
    expect(screen.queryByText("Kto składa")).toBeNull();
    expect(document.querySelector(".funding-unavailable")).toBeTruthy();
  });

  it("marks uncertain items as to check and skips missing terms", () => {
    render(<FundingList funding={fundingOf("Z1")} actionId="Z1" />);
    expect(screen.getByText("Do sprawdzenia")).toBeTruthy();
    expect(screen.queryByText("Stawka")).toBeNull();
    expect(screen.queryByText("Limit")).toBeNull();
    expect(screen.queryByText("Kto składa")).toBeNull();
  });

  it("labels a yearly estimate as yearly", () => {
    render(<FundingList funding={fundingOf("U")} actionId="U" />);
    const amount = document.querySelector(".funding-amount");
    expect(plain(amount?.textContent ?? null)).toBe(
      "ok. 460 zł rocznie – nasz szacunek",
    );
    expect(screen.getByText("Do sprawdzenia")).toBeTruthy();
  });
});

describe("FundingSummary", () => {
  it("names actions with likely funding and sums their estimates", () => {
    render(<FundingSummary actions={zakrzowReport.actions} />);
    const summary = document.querySelector(".funding-summary");
    expect(plain(summary?.textContent ?? null)).toBe(
      "1 działanie prawdopodobnie z dofinansowaniem: Pas drzew i krzewów od zachodu (W) · razem ok. 3 500 zł łącznie (orientacyjnie, nie obietnica)",
    );
  });

  it("matches the backend total in the limitations", () => {
    const total = fundingTotal(zakrzowReport.actions);
    const line = zakrzowReport.limitations.find((l) =>
      l.includes("nie obietnica"),
    );
    expect(plain(line ?? null)).toContain(`ok. ${plain(formatPln(total))}`);
  });

  it("keeps yearly amounts out of the total and shows only the count without estimates", () => {
    const base = fundingOf("W")[0] as Funding;
    const actions = [
      {
        ...(zakrzowReport.actions[0] as Action),
        id: "A",
        title: "Bez kwoty",
        funding: [{ ...base, estimate_pln: null }],
      },
      {
        ...(zakrzowReport.actions[0] as Action),
        id: "B",
        title: "Rocznie",
        funding: [
          {
            ...base,
            estimate_pln: 400,
            estimate_period: "per_year" as const,
          },
        ],
      },
    ];
    render(<FundingSummary actions={actions} />);
    const summary = document.querySelector(".funding-summary");
    expect(plain(summary?.textContent ?? null)).toBe(
      "2 działania prawdopodobnie z dofinansowaniem: Bez kwoty (A), Rocznie (B)",
    );
  });

  it("stays hidden when nothing is likely", () => {
    const actions = zakrzowReport.actions.map((action) => ({
      ...action,
      funding: (action.funding ?? []).filter((f) => f.status !== "likely"),
    }));
    const { container } = render(<FundingSummary actions={actions} />);
    expect(container.innerHTML).toBe("");
  });
});

describe("sourceHost", () => {
  it("shortens source URLs to the host", () => {
    expect(sourceHost("https://www.gov.pl/web/arimr/x")).toBe("gov.pl");
    expect(sourceHost("https://agronews.com.pl/artykul/x")).toBe(
      "agronews.com.pl",
    );
    expect(sourceHost("nie-url")).toBe("nie-url");
  });
});

describe("FundingList with local calls", () => {
  it("points at the most urgent matching call and scrolls to it", () => {
    const onGoToCall = vi.fn();
    const byAction = new Map([
      [
        "P1",
        [
          {
            domId: "local-call-a",
            title: "Dotacja do studni",
            label: "Otwarty do 11.12.2026 · zostało 19 dni",
          },
          { domId: "local-call-b", title: "Inny nabór", label: "Wkrótce" },
        ],
      ],
    ]);
    render(
      <CallLinksContext.Provider value={{ byAction, onGoToCall }}>
        <FundingList funding={fundingOf("P1")} actionId="P1" />
        <FundingList funding={fundingOf("W")} actionId="W" />
      </CallLinksContext.Provider>,
    );
    const [pond, windbreak] = screen.getAllByRole("region", {
      name: "Dofinansowanie",
    }) as [HTMLElement, HTMLElement];
    const line = pond.querySelector(".funding-local-call");
    expect(line?.textContent).toBe(
      "Aktualny nabór w okolicy: Dotacja do studni (Otwarty do 11.12.2026 · zostało 19 dni)",
    );
    expect(within(pond).queryByText("Inny nabór")).toBeNull();
    fireEvent.click(
      within(pond).getByRole("button", { name: "Dotacja do studni" }),
    );
    expect(onGoToCall).toHaveBeenCalledWith("local-call-a");
    expect(windbreak.querySelector(".funding-local-call")).toBeNull();
  });

  it("shows nothing without local calls", () => {
    render(<FundingList funding={fundingOf("P1")} actionId="P1" />);
    expect(screen.queryByText(/Aktualny nabór w okolicy/)).toBeNull();
  });
});
