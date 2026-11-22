import type { Page } from "@playwright/test";

/** Map-focused tests enter the map from the mobile Pola home screen. */
export async function openMap(page: Page): Promise<void> {
  const chat = page.getByRole("dialog", { name: "Pola" });
  if (await chat.isVisible()) {
    await chat.getByRole("button", { name: "Mapa", exact: true }).click();
  }
}
