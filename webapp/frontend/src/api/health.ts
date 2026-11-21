import createClient from "openapi-fetch";
import type { paths } from "./schema";

export async function isApiHealthy(
  baseUrl: string,
  signal: AbortSignal,
  request: typeof fetch = fetch,
): Promise<boolean> {
  const client = createClient<paths>({ baseUrl, fetch: request });
  const { data } = await client.GET("/api/health", { signal });

  return data?.status === "ok";
}
