/**
 * Entry point of the page Recommendica Desktop shows: the Write editor, with
 * papers stored on disk by the Python shell instead of in IndexedDB.
 */

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../index.css";
import "./desktop.css";
import { initTheme } from "../theme.ts";
import { provideDocumentStore } from "../write/storage.ts";
import { installDesktopApi } from "./api.ts";
import { connectDesktop } from "./bridge.ts";
import DesktopApp, { StartupProblem } from "./DesktopApp.tsx";
import { DesktopStore } from "./desktopStore.ts";

initTheme();
const root = createRoot(document.getElementById("root")!);

connectDesktop()
  .then((host) => {
    const store = new DesktopStore(host);
    provideDocumentStore(store);
    installDesktopApi(host, store);
    root.render(
      <StrictMode>
        <DesktopApp />
      </StrictMode>,
    );
    host.pageReady();
  })
  .catch((error: unknown) => {
    root.render(<StartupProblem message={error instanceof Error ? error.message : String(error)} />);
  });
