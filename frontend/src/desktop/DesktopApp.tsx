/**
 * The page Recommendica Desktop shows: the Write editor, routed by the URL
 * hash like the website, with a plain message when the shell is unreachable.
 */

import { lazy, Suspense, useEffect, useState } from "react";
import { WRITE_HOME_HREF } from "../write/routes.ts";

const WriteApp = lazy(() => import("../write/WriteApp"));

function currentRoute(): string {
  const hash = window.location.hash;
  return hash && hash !== "#" ? hash : WRITE_HOME_HREF;
}

export default function DesktopApp() {
  const [route, setRoute] = useState(currentRoute);

  useEffect(() => {
    const onHashChange = () => setRoute(currentRoute());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  return (
    <Suspense fallback={<p className="desktop-status">Opening the editor…</p>}>
      <WriteApp
        route={route}
        onHome={() => {
          window.location.hash = WRITE_HOME_HREF.replace(/^#/, "");
        }}
      />
    </Suspense>
  );
}

export function StartupProblem({ message }: { message: string }) {
  return (
    <main className="desktop-status" role="alert">
      <h1>Recommendica Desktop could not start</h1>
      <p>{message}</p>
    </main>
  );
}
