import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "./services/api";
import type { WhoAmI } from "./types/api";

interface Session {
  me: WhoAmI | null;
  loading: boolean;
  error: Error | null;
  refresh: () => void;
}

const SessionContext = createContext<Session>({ me: null, loading: true, error: null, refresh: () => {} });

export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<WhoAmI | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .whoami()
      .then((value) => active && (setMe(value), setError(null)))
      .catch((err: unknown) => active && setError(err instanceof Error ? err : new Error(String(err))))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [nonce]);

  const refresh = useCallback(() => setNonce((n) => n + 1), []);
  return <SessionContext.Provider value={{ me, loading, error, refresh }}>{children}</SessionContext.Provider>;
}

export function useSession(): Session {
  return useContext(SessionContext);
}
