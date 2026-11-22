import type { Page } from "@playwright/test";

/** Map-focused tests enter the map from the mobile Pola home screen. */
export async function openMap(page: Page): Promise<void> {
  const chat = page.getByRole("dialog", { name: "Pola" });
  if (await chat.isVisible()) {
    await chat.getByRole("button", { name: "Mapa", exact: true }).click();
  }
}

export async function openWorkspaceView(page: Page, view: "actions" | "map") {
  await page.locator(".ws").waitFor();
  const desktop = page.getByRole("navigation", { name: "Widoki", exact: true });
  if (await desktop.isVisible())
    await desktop
      .getByRole("button", {
        name: view === "map" ? "Mapa" : "Działania i wnioski",
        exact: true,
      })
      .click();
  else
    await page
      .getByRole("navigation", { name: "Widoki raportu" })
      .getByRole("button", {
        name: view === "map" ? "Mapa" : "Działania",
        exact: true,
      })
      .click();
}
