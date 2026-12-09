import { createMockBridge } from "./mock";
import type { Bridge, BridgeEvent } from "./types";

declare global {
  interface Window {
    pywebview?: { api: Bridge };
    __youdemall?: { receive(events: BridgeEvent[]): void; confirmClose(): void };
  }
}

/**
 * The Python bridge inside the app, or the mock one with ?mock in the address. In development (npm run dev) a
 * plain browser also gets the mock after a moment. A built page never does: in the app a slow start must show
 * "Starting", never a made-up course.
 */
export function connect(): Promise<Bridge> {
  const wantMock = new URLSearchParams(location.search).has("mock");
  if (wantMock) return Promise.resolve(createMockBridge());
  if (window.pywebview?.api) return Promise.resolve(window.pywebview.api);
  return new Promise((resolve) => {
    const ready = () => resolve(window.pywebview!.api);
    window.addEventListener("pywebviewready", ready, { once: true });
    if (import.meta.env.DEV) {
      // a plain browser never gets pywebviewready
      setTimeout(() => {
        if (!window.pywebview?.api) {
          window.removeEventListener("pywebviewready", ready);
          resolve(createMockBridge());
        }
      }, 1500);
    }
  });
}

export type { Bridge, BridgeEvent } from "./types";
