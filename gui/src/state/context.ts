import { createContext, useContext, type Dispatch } from "react";
import type { Bridge } from "../bridge/types";
import type { Action, State } from "./store";

export type AppContext = { bridge: Bridge; state: State; dispatch: Dispatch<Action> };

export const Context = createContext<AppContext | null>(null);

export function useApp(): AppContext {
  const value = useContext(Context);
  if (!value) throw new Error("useApp outside the app");
  return value;
}
