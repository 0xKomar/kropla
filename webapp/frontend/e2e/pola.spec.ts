import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import type { ParcelReport, PolaChatRequest } from "../src/api/types";

for (const viewport of [
  { width: 1186, height: 796 },
  { width: 390, height: 844 },
]) {
  test.describe(`standalone Pola at ${viewport.width}px`, () => {
    const mobile = viewport.width < 500;
    test.use({ viewport, isMobile: mobile, hasTouch: mobile });

    test("starts with the parcel question and can chat before a report exists", async ({
      page,
    }) => {
      let sent: PolaChatRequest | undefined;
      await page.route("**/api/pola/chat", async (route) => {
        sent = route.request().postDataJSON() as PolaChatRequest;
        await route.fulfill({
          json: {
            answer: "Podaj numer działki albo wybierz ją na mapie.",
            citations: [],
            checked_on: "2026-11-22",
          },
        });
      });
      await page.goto("/?mock=1&delay=1");
      if (!mobile) {
        await page.getByRole("button", { name: "Otwórz czat z Polą" }).click();
      }
      await expect(page.getByText(/jaka jest Twoja działka/)).toBeVisible();
      await page
        .getByRole("textbox", { name: "Twoja wiadomość" })
        .fill("Cześć, jak zacząć?");
      await page.getByRole("button", { name: "Wyślij" }).click();
      await expect(
        page.getByText("Podaj numer działki albo wybierz ją na mapie."),
      ).toBeVisible();
      expect(sent?.report).toBeNull();
      expect(sent?.messages.at(-1)?.content).toBe("Cześć, jak zacząć?");
    });

    test("finds a typed parcel, analyzes it and uses the report in chat", async ({
      page,
    }) => {
      let sent: PolaChatRequest | undefined;
      const answer = "Sprawdź nabory ARiMR.";
      await page.route("**/api/pola/chat", async (route) => {
        sent = route.request().postDataJSON() as PolaChatRequest;
        await route.fulfill({
          json: {
            answer,
            checked_on: "2026-11-22",
            citations: [
              {
                start_index: 8,
                end_index: answer.length - 1,
                title: "Nabory ARiMR",
                url: "https://www.gov.pl/web/arimr/nabory",
              },
            ],
          },
        });
      });
      await page.goto("/?mock=1&delay=1");
      if (!mobile)
        await page.getByRole("button", { name: "Otwórz czat z Polą" }).click();
      await page
        .getByRole("textbox", { name: "Twoja wiadomość" })
        .fill("260305_5.0022.271/2");
      await page.getByRole("button", { name: "Wyślij" }).click();
      await expect(page.getByText(/Znalazłam działkę 271\/2/)).toBeVisible();
      await expect(page.getByLabel("Co rośnie na tej działce?")).toBeVisible();
      await page
        .getByRole("textbox", { name: "Twoja wiadomość" })
        .fill("Co wiesz o mojej działce?");
      await page.getByRole("button", { name: "Wyślij" }).click();
      await expect(page.getByText(/Sprawdź nabory ARiMR/)).toBeVisible();
      expect(sent?.report).toBeNull();
      expect(sent?.parcel).toMatchObject({
        number: "271/2",
        crop: "winter_wheat",
      });
      await page.getByRole("button", { name: "Przeanalizuj działkę" }).click();
      await expect(
        page.getByRole("status", { name: "Podsumowanie analizy" }),
      ).toContainText("Pierwszy krok.");
      await page
        .getByRole("textbox", { name: "Twoja wiadomość" })
        .fill("Od czego zacząć, żeby zatrzymać wodę?");
      await page.getByRole("button", { name: "Wyślij" }).click();
      await expect(
        page
          .getByRole("log", { name: "Wiadomości z Polą" })
          .getByText(/Z raportu przykładowego/),
      ).toBeVisible();
      expect(sent?.report).toBeNull();
      await page
        .getByRole("textbox", { name: "Twoja wiadomość" })
        .fill("Jakie dofinansowanie pasuje?");
      await page.getByRole("button", { name: "Wyślij" }).click();
      // the Pulpit's agent card repeats Pola's latest answer: count inside the chat only
      await expect(
        page
          .getByRole("dialog", { name: "Pola" })
          .getByText(/Sprawdź nabory ARiMR/),
      ).toHaveCount(2);
      await expect(
        page.getByRole("link", { name: /Nabory ARiMR/ }).last(),
      ).toHaveAttribute("href", "https://www.gov.pl/web/arimr/nabory");
      expect(sent?.messages.at(-1)?.content).toBe(
        "Jakie dofinansowanie pasuje?",
      );
      expect(sent?.report).toMatchObject({
        crop: "winter_wheat",
        is_demo: true,
      });
      expect(sent?.report?.actions?.join(" ")).toMatch(/szacunek .*zł/);
      expect(sent?.report?.actions?.join(" ")).toContain("stan na ");
      expect(sent?.report?.findings?.length).toBeGreaterThan(0);
      expect(sent?.report).not.toHaveProperty("geometry");
    });

    test("returns to the conversation after selecting a parcel on the map", async ({
      page,
    }) => {
      await page.goto("/?mock=1&delay=1");
      if (!mobile)
        await page.getByRole("button", { name: "Otwórz czat z Polą" }).click();
      await page
        .getByRole("button", { name: /Wybierz działkę na mapie/ })
        .click();
      await page
        .getByRole("searchbox", { name: "Numer działki" })
        .fill("Zakrzów 271/2");
      await page.getByRole("button", { name: "Szukaj działki" }).click();
      await expect(page.getByRole("dialog", { name: "Pola" })).toBeVisible();
      await expect(page.getByLabel("Co rośnie na tej działce?")).toBeVisible();
    });
  });
}

test("Pola keeps checking until a delayed parcel analysis is ready", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const report = JSON.parse(
    readFileSync(
      new URL(
        "../../backend/kowr_api/demo_data/report_example.json",
        import.meta.url,
      ),
      "utf8",
    ),
  ) as ParcelReport;
  const reason = "Brakuje pogody na wybrany dzień.";
  report.water.assessment_unavailable_reason = reason;
  await page.route("**/api/pola/chat", (route) =>
    route.fulfill({
      json: {
        answer: "Sprawdź datę pogody.",
        citations: [],
        checked_on: "2026-11-22",
      },
    }),
  );
  let polls = 0;
  await page.route("**/api/parcels/search?*", (route) =>
    route.fulfill({ json: report.parcel }),
  );
  await page.route("**/api/report?*", (route) => {
    polls += 1;
    return polls === 1
      ? route.fulfill({
          status: 202,
          json: {
            status: "processing",
            message: "Analiza trwa",
            retry_after_seconds: 1,
            partial_report: null,
          },
        })
      : route.fulfill({ json: report });
  });
  await page.goto("/");
  await page
    .getByRole("textbox", { name: "Twoja wiadomość" })
    .fill(report.parcel.id);
  await page.getByRole("button", { name: "Wyślij" }).click();
  await page.getByRole("button", { name: "Przeanalizuj działkę" }).click();
  await expect(page.getByText(/Przygotowuję analizę działki/)).toBeVisible();
  const summary = page.getByRole("status", { name: "Podsumowanie analizy" });
  await expect(summary).toContainText(report.headline);
  await expect(summary).toContainText(reason);
  expect(polls).toBe(2);
  await page
    .getByRole("button", { name: "Od czego zacząć, żeby zatrzymać wodę?" })
    .click();
  await expect(
    page
      .getByRole("log", { name: "Wiadomości z Polą" })
      .getByText(/Z raportu dla wybranego obszaru/),
  ).toContainText(reason);
  const request = page.waitForRequest("**/api/pola/chat");
  await page
    .getByRole("textbox", { name: "Twoja wiadomość" })
    .fill("Czy dziś brakuje wody?");
  await page.getByRole("button", { name: "Wyślij" }).click();
  expect((await request).postDataJSON().report.water_summary).toContain(reason);
});
