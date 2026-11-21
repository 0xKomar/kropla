import { useEffect, useState } from "react";
import { isApiHealthy } from "./api/health";

const healthLabels = {
  checking: "Sprawdzanie połączenia z API…",
  healthy: "API działa",
  unavailable: "API jest niedostępne",
} as const;

export function App() {
  const [health, setHealth] = useState<keyof typeof healthLabels>("checking");

  useEffect(() => {
    const controller = new AbortController();

    isApiHealthy(window.location.origin, controller.signal)
      .then((healthy) => {
        if (!controller.signal.aborted) {
          setHealth(healthy ? "healthy" : "unavailable");
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setHealth("unavailable");
        }
      });

    return () => controller.abort();
  }, []);

  return (
    <main>
      <h1>KOWR</h1>
      <p role="status">{healthLabels[health]}</p>
    </main>
  );
}
