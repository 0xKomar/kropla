import type { Page } from "@playwright/test";

/** Map-focused tests enter the map from the mobile Pola home screen. */
export async function openMap(page: Page): Promise<void> {
  const chat = page.getByRole("dialog", { name: "Pola" });
  if (await chat.isVisible()) {
    await chat.getByRole("button", { name: "Mapa", exact: true }).click();
  }
}

/**
 * A finished report opens the farmer's Pulpit; tests of the map report switch to the
 * "Mapa i raport" view (the "Mapa" tab on a phone).
 */
export async function openFullReport(page: Page): Promise<void> {
  const workspace = page.locator(".ws");
  await workspace.waitFor({ state: "visible" });
  const desktop = page
    .getByRole("navigation", { name: "Widoki" })
    .getByRole("button", { name: "Mapa i raport" });
  if (await desktop.isVisible()) await desktop.click();
  else
    await page
      .getByRole("navigation", { name: "Widoki raportu" })
      .getByRole("button", { name: "Mapa", exact: true })
      .click();
  await workspace.waitFor({ state: "detached" });
}
