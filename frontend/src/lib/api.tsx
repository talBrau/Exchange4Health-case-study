import { createContext, useContext, useState, type ReactNode } from "react";
import type { Api } from "../api/client";

// Screens get the API from context, so they never know which implementation it is.
// `version` goes up after every change; lists that depend on it reload.
interface ApiContextValue {
  api: Api;
  version: number;
  refresh: () => void;
}

const ApiContext = createContext<ApiContextValue | null>(null);

export function ApiProvider({ api, children }: { api: Api; children: ReactNode }) {
  const [version, setVersion] = useState(0);
  const refresh = () => setVersion((v) => v + 1);
  return <ApiContext.Provider value={{ api, version, refresh }}>{children}</ApiContext.Provider>;
}

export function useApi(): ApiContextValue {
  const value = useContext(ApiContext);
  if (!value) throw new Error("useApi needs an ApiProvider");
  return value;
}
