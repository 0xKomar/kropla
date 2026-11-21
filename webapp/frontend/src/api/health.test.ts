import { describe, expect, it, vi } from "vitest";
import { isApiHealthy } from "./health";

const baseUrl = "http://localhost";
const { signal } = new AbortController();

describe("API health", () => {
  it("reads the API health response", async () => {
    const request = vi.fn<typeof fetch>(() =>
      Promise.resolve(Response.json({ status: "ok" })),
    );

    await expect(isApiHealthy(baseUrl, signal, request)).resolves.toBe(true);
    expect(request.mock.calls[0]?.[0]).toMatchObject({
      method: "GET",
      url: `${baseUrl}/api/health`,
    });
  });

  it("reports an unsuccessful response as unhealthy", async () => {
    const request = vi.fn(() =>
      Promise.resolve(Response.json({}, { status: 503 })),
    );

    await expect(isApiHealthy(baseUrl, signal, request)).resolves.toBe(false);
  });
});
