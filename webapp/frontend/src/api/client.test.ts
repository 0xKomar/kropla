import { describe, expect, it, vi } from "vitest";
import { zakrzowParcel } from "../mocks/zakrzowReport";
import { ApiRequestError, createApiService } from "./client";

const baseUrl = "http://localhost";

describe("API service", () => {
  it("looks up a parcel by coordinates", async () => {
    const request = vi.fn<typeof fetch>(() =>
      Promise.resolve(Response.json(zakrzowParcel)),
    );
    const api = createApiService(baseUrl, request);

    await expect(api.parcelAt(20.387, 50.2997)).resolves.toMatchObject({
      number: "271/2",
    });
    const sent = request.mock.calls[0]?.[0] as Request;
    expect(sent.url).toBe(`${baseUrl}/api/parcels/at?lon=20.387&lat=50.2997`);
  });

  it("omits the date for today's report", async () => {
    const request = vi.fn<typeof fetch>(() =>
      Promise.resolve(Response.json({})),
    );
    const api = createApiService(baseUrl, request);

    await api.report({ parcelId: "260305_5.0022.271/2", crop: "maize" });
    const sent = request.mock.calls[0]?.[0] as Request;
    const url = new URL(sent.url);
    expect(url.pathname).toBe("/api/report");
    expect(url.searchParams.get("parcel_id")).toBe("260305_5.0022.271/2");
    expect(url.searchParams.get("crop")).toBe("maize");
    expect(url.searchParams.has("date")).toBe(false);
  });

  it("sends every selected parcel as one combined report request", async () => {
    const request = vi.fn<typeof fetch>(() =>
      Promise.resolve(Response.json({})),
    );
    const api = createApiService(baseUrl, request);
    const ids = ["260305_5.0022.271/2", "260305_5.0022.272"];
    await api.report({ parcelId: ids[0] ?? "", parcelIds: ids, crop: "maize" });
    const sent = request.mock.calls[0]?.[0] as Request;
    const params = new URL(sent.url).searchParams;
    expect(params.get("parcel_id")).toBe("combined");
    expect(params.getAll("parcel_ids")).toEqual(ids);
  });

  it("turns a 404 into a friendly not-found error", async () => {
    const request = vi.fn<typeof fetch>(() =>
      Promise.resolve(
        Response.json({ detail: "Nie ma takiej działki." }, { status: 404 }),
      ),
    );
    const api = createApiService(baseUrl, request);

    const error = await api.searchParcel("Nigdzie 1/1").catch((e) => e);
    expect(error).toBeInstanceOf(ApiRequestError);
    expect(error).toMatchObject({
      kind: "not_found",
      message: "Nie ma takiej działki.",
    });
  });

  it("hides technical details of an unavailable source", async () => {
    const request = vi.fn<typeof fetch>(() =>
      Promise.resolve(
        Response.json({ detail: "upstream 503" }, { status: 502 }),
      ),
    );
    const api = createApiService(baseUrl, request);

    const error = await api.crops().catch((e) => e);
    expect(error).toMatchObject({ kind: "unavailable" });
    expect(error.message).not.toContain("upstream");
  });

  it("shows the next step from the bounded parcel lookup", async () => {
    const message =
      "GUGiK zwrócił nieprawidłowe dane działki. Spróbuj ponownie.";
    const request = vi.fn<typeof fetch>(() =>
      Promise.resolve(Response.json({ detail: message }, { status: 502 })),
    );
    const api = createApiService(baseUrl, request);

    await expect(api.parcelAt(22, 53)).rejects.toMatchObject({ message });
    await expect(api.searchParcel("Czaplice 118")).rejects.toMatchObject({
      message,
    });
  });

  it("displays the terrain coverage reason returned by the report endpoint", async () => {
    const message = "Brakuje zgodnego NMT o rozdzielczości 1 m.";
    const api = createApiService(baseUrl, async () =>
      Response.json({ detail: message }, { status: 502 }),
    );
    await expect(
      api.report({ parcelId: "142308_2.0005.1459", crop: "winter_wheat" }),
    ).rejects.toMatchObject({ message });
  });

  it("reports a network failure", async () => {
    const request = vi.fn<typeof fetch>(() =>
      Promise.reject(new TypeError("Failed to fetch")),
    );
    const api = createApiService(baseUrl, request);

    await expect(api.crops()).rejects.toMatchObject({ kind: "network" });
  });
});
