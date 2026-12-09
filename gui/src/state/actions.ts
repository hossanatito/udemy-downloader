import type { Dispatch } from "react";
import type { Bridge, BridgeError } from "../bridge/types";
import type { Action } from "./store";

/** Run the last download again: saved files are skipped, so only what failed is fetched. */
export async function retry(bridge: Bridge, dispatch: Dispatch<Action>): Promise<BridgeError | null> {
  const result = await bridge.retry_failed();
  if (!result.ok) return result.error;
  dispatch({ type: "started", lectures: result.lectures, folder: result.folder, at: Date.now() });
  return null;
}
