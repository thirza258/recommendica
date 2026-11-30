/**
 * Commands from Recommendica Desktop's native menus to the open editor.
 *
 * The desktop shell dispatches a `recommendica:desktop-command` event on the
 * window; whichever workspace is open handles it the same way as its own
 * buttons. On the website nothing dispatches the event, so this is inert.
 */

import { useEffect, useRef } from "react";
import type { DocumentKind } from "./documents.ts";

export const DESKTOP_COMMAND_EVENT = "recommendica:desktop-command";

export type ExportFormat = "pdf" | "html" | "tex" | "zip" | "bib";

export type DesktopCommand =
  | { type: "export"; format: ExportFormat }
  | { type: "switch-mode"; kind: DocumentKind }
  /** Save pending edits now; `done` runs once they are stored. */
  | { type: "flush"; done: () => void };

export interface DesktopCommandHandlers {
  exportAs: (format: ExportFormat) => Promise<void>;
  switchMode: (kind: DocumentKind) => Promise<void>;
  flush: () => Promise<void>;
}

export function dispatchDesktopCommand(command: DesktopCommand): boolean {
  const event = new CustomEvent<DesktopCommand>(DESKTOP_COMMAND_EVENT, { detail: command, cancelable: true });
  // A handled command is cancelled, so the sender knows an editor was open.
  return !window.dispatchEvent(event);
}

export function useDesktopCommands(handlers: DesktopCommandHandlers): void {
  const latest = useRef(handlers);
  useEffect(() => {
    latest.current = handlers;
  });
  useEffect(() => {
    const onCommand = (event: Event) => {
      const command = (event as CustomEvent<DesktopCommand>).detail;
      if (!command) return;
      event.preventDefault();
      const current = latest.current;
      if (command.type === "export") void current.exportAs(command.format).catch(() => undefined);
      else if (command.type === "switch-mode") void current.switchMode(command.kind).catch(() => undefined);
      else void current.flush().catch(() => undefined).finally(command.done);
    };
    window.addEventListener(DESKTOP_COMMAND_EVENT, onCommand);
    return () => window.removeEventListener(DESKTOP_COMMAND_EVENT, onCommand);
  }, []);
}
