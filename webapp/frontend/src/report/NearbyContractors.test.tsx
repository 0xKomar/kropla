// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ContractorKind, NearbyContractors as Data } from "../api/types";
import { mockContractors } from "../mocks/contractors";
import {
  ContractorsContext,
  contractorKind,
  DISCLAIMER,
  NearbyContractors,
} from "./NearbyContractors";

afterEach(cleanup);

type Load = (
  parcelId: string,
  kind: ContractorKind,
  signal?: AbortSignal,
) => Promise<Data>;

function renderBlock(load: Load, kind: Parameters<typeof contractorKind>[0]) {
  return render(
    <ContractorsContext.Provider
      value={{ load, parcelId: "260305_5.0022.271/2" }}
    >
      <NearbyContractors kind={kind} />
    </ContractorsContext.Provider>,
  );
}

const toggle = () =>
  screen.getByRole("button", { name: "Kto to zrobi w okolicy?" });

describe("NearbyContractors", () => {
  it("maps only actions a firm can do", () => {
    expect(contractorKind("pond")).toBe("pond");
    expect(contractorKind("drainage")).toBe("drainage");
    expect(contractorKind("soil")).toBeNull();
    expect(contractorKind("depression")).toBeNull();
  });

  it("renders nothing for soil care or without a context", () => {
    const load = vi.fn<Load>();
    const { container } = renderBlock(load, "soil");
    expect(container.innerHTML).toBe("");
    cleanup();
    const bare = render(<NearbyContractors kind="pond" />);
    expect(bare.container.innerHTML).toBe("");
  });

  it("loads lazily and shows advisors before firms", async () => {
    const load = vi.fn<Load>(async (_id, kind) => mockContractors(kind));
    renderBlock(load, "pond");
    expect(load).not.toHaveBeenCalled();
    fireEvent.click(toggle());
    expect(toggle().getAttribute("aria-expanded")).toBe("true");
    expect(load).toHaveBeenCalledWith(
      "260305_5.0022.271/2",
      "pond",
      expect.any(AbortSignal),
    );
    const advisors = await screen.findByRole("list", {
      name: "Bezpłatni doradcy",
    });
    const firms = screen.getByRole("list", { name: "Firmy w okolicy" });
    expect(
      advisors.compareDocumentPosition(firms) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(within(advisors).getAllByRole("listitem")).toHaveLength(2);
    expect(
      within(advisors).getByText(
        "Przykład: Powiatowy Zespół Doradztwa Rolniczego w Kazimierzy Wielkiej",
      ),
    ).toBeTruthy();
    expect(screen.getByText(DISCLAIMER)).toBeTruthy();
    const first = within(firms).getAllByRole("listitem")[0] as HTMLElement;
    expect(within(first).getByText("Przykładowa firma 1")).toBeTruthy();
    expect(within(first).getByText("Skalbmierz · ok. 2 km")).toBeTruthy();
    const site = within(first).getByRole("link", { name: /example\.com/ });
    expect(site.getAttribute("rel")).toBe("noopener noreferrer");
    expect(site.getAttribute("target")).toBe("_blank");
    const phone = within(first).getByRole("link", {
      name: /tel\. 600 000 000/,
    });
    expect(phone.getAttribute("href")).toBe("tel:600000000");
    // The verified quote sits behind a disclosure.
    const quote = within(first).getByRole("button", {
      name: "Cytat ze strony firmy",
    });
    expect(quote.getAttribute("aria-expanded")).toBe("false");
    // Closing and opening again does not reload.
    fireEvent.click(toggle());
    fireEvent.click(toggle());
    expect(load).toHaveBeenCalledTimes(1);
  });

  it("shows the empty note when no firm qualifies", async () => {
    const data: Data = {
      ...mockContractors("drainage"),
      firms: [],
      note: "Nie znaleźliśmy firm z tej okolicy.",
    };
    renderBlock(async () => data, "drainage");
    fireEvent.click(toggle());
    expect(
      await screen.findByText("Nie znaleźliśmy firm z tej okolicy."),
    ).toBeTruthy();
    expect(screen.queryByRole("list", { name: "Firmy w okolicy" })).toBeNull();
    expect(
      screen.getByText("Przykład: Gminna Spółka Wodna w Skalbmierzu"),
    ).toBeTruthy();
  });

  it("offers a retry after an error", async () => {
    const load = vi
      .fn<Load>()
      .mockRejectedValueOnce(new Error("offline"))
      .mockImplementation(async (_id, kind) => mockContractors(kind));
    renderBlock(load, "windbreak");
    fireEvent.click(toggle());
    const retry = await screen.findByRole("button", {
      name: "Spróbuj ponownie",
    });
    fireEvent.click(retry);
    expect(
      await screen.findByRole("list", { name: "Firmy w okolicy" }),
    ).toBeTruthy();
    expect(load).toHaveBeenCalledTimes(2);
  });

  it("shows only the free advisors when the search is disabled", async () => {
    const data: Data = {
      ...mockContractors("pond"),
      status: "disabled",
      firms: [],
      note: "Wyszukiwanie firm jest wyłączone na tym serwerze.",
    };
    renderBlock(async () => data, "pond");
    fireEvent.click(toggle());
    await screen.findByRole("list", { name: "Bezpłatni doradcy" });
    expect(screen.queryByText(DISCLAIMER)).toBeNull();
    expect(
      screen.queryByRole("heading", { name: "Firmy w okolicy" }),
    ).toBeNull();
  });

  it("disappears when disabled without any advisor", async () => {
    const data: Data = {
      ...mockContractors("pond"),
      status: "disabled",
      advisors: [],
      firms: [],
    };
    const { container } = renderBlock(async () => data, "pond");
    fireEvent.click(toggle());
    await waitFor(() => expect(container.innerHTML).toBe(""));
  });
});
