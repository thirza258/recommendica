/**
 * The connection to Recommendica Desktop's Python shell.
 *
 * The shell publishes one object, `desktop`, over Qt WebChannel. Its slots
 * return through a callback; these wrappers turn them into promises. The
 * channel script (/qwebchannel.js) is served by the shell itself.
 */

type Callback<T> = (value: T) => void;

/** The slots and signals of the Python `DesktopBridge` object. */
interface RawHost {
  listDocuments(callback: Callback<string>): void;
  getDocument(id: string, callback: Callback<string>): void;
  putDocument(json: string, callback: Callback<string>): void;
  removeDocument(id: string, callback: Callback<string>): void;
  deliver(requestId: string, payload: string): void;
  pageReady(): void;
  documentChanged: { connect(listener: (id: string) => void): void };
}

interface WebChannel {
  objects: { desktop?: RawHost };
}

declare global {
  interface Window {
    qt?: { webChannelTransport: unknown };
    QWebChannel?: new (transport: unknown, ready: (channel: WebChannel) => void) => unknown;
  }
}

export interface DesktopHost {
  listDocuments(): Promise<string>;
  getDocument(id: string): Promise<string>;
  /** Resolves with "" when saved, or with the reason it was not. */
  putDocument(json: string): Promise<string>;
  removeDocument(id: string): Promise<string>;
  /** Answers a request the shell made through `window.recommendicaDesktop`. */
  deliver(requestId: string, payload: string): void;
  pageReady(): void;
  onDocumentChanged(listener: (id: string) => void): void;
}

function call<T>(invoke: (callback: Callback<T>) => void): Promise<T> {
  return new Promise((resolve) => invoke(resolve));
}

export function connectDesktop(timeoutMs = 10_000): Promise<DesktopHost> {
  return new Promise((resolve, reject) => {
    const transport = window.qt?.webChannelTransport;
    const Channel = window.QWebChannel;
    if (!transport || !Channel) {
      reject(new Error("This page runs inside Recommendica Desktop. Open the app instead of this file."));
      return;
    }
    const timer = window.setTimeout(() => reject(new Error("The desktop shell did not answer.")), timeoutMs);
    new Channel(transport, (channel) => {
      window.clearTimeout(timer);
      const raw = channel.objects.desktop;
      if (!raw) {
        reject(new Error("The desktop shell did not publish its bridge."));
        return;
      }
      resolve({
        listDocuments: () => call<string>((done) => raw.listDocuments(done)),
        getDocument: (id) => call<string>((done) => raw.getDocument(id, done)),
        putDocument: (json) => call<string>((done) => raw.putDocument(json, done)),
        removeDocument: (id) => call<string>((done) => raw.removeDocument(id, done)),
        deliver: (requestId, payload) => raw.deliver(requestId, payload),
        pageReady: () => raw.pageReady(),
        onDocumentChanged: (listener) => raw.documentChanged.connect(listener),
      });
    });
  });
}
