import copy from "virtual:copy";
import type { BridgeError, Reason } from "../bridge/types";
import { fill } from "./parse";

export { copy };

/** The text for a key of copy.md, with its {placeholders} filled in. */
export function t(key: string, params: Record<string, string | number> = {}): string {
  const text = copy.text[key];
  if (text === undefined) {
    if (import.meta.env.DEV) console.warn(`no copy for ${key}`);
    return key;
  }
  return fill(text, params);
}

/** An error that stops a step: what happened, what to do next, and its button (errors.md, first table). */
export function errorText(error: BridgeError) {
  const entry = copy.errors[error.id] ?? copy.errors.unexpected;
  return {
    what: fill(entry.what, error.params),
    next: fill(entry.next, error.params),
    button: entry.button,
  };
}

/** Why one lecture didn't save (errors.md, second table). */
export function reasonText(reason: Reason): string {
  return fill(copy.reasons[reason.id] ?? copy.reasons.lecture_unexpected, reason.params);
}
