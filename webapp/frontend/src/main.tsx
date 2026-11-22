import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./palette.css";
import "./styles.css";
import "./kropla.css";
import "./workspace/workspace.css";

const palette = new URLSearchParams(window.location.search).get("paleta");
if (palette === "grafit" || palette === "jasna") {
  document.documentElement.dataset.palette = palette;
}

const root = document.getElementById("root");

if (!root) throw new Error("Brak elementu głównego aplikacji.");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
