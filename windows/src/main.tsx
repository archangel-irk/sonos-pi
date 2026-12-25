import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./base.css";
import "./row.css";
import { start } from "./controller";
import { hideTheBrowser } from "./hideTheBrowser";

// While we develop, the menu of the browser is useful: it opens the developer tools.
if (import.meta.env.PROD) hideTheBrowser();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

start().catch(console.error);
