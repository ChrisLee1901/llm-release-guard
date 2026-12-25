import { useEffect, useState } from "react";

export const asset = (path: string) => import.meta.env.BASE_URL + path;

export type Load<T> = { data?: T; failed: boolean; retry: () => void };

/** Fetches a JSON file of this site and checks its shape. */
export function useJson<T>(path: string, valid: (v: unknown) => v is T): Load<T> {
  const [state, setState] = useState<{ path: string; data?: T; failed: boolean }>({ path, failed: false });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setState({ path, failed: false });
    fetch(asset(path), { signal: abort.signal, cache: attempt ? "reload" : "default" })
      .then(async (r) => {
        const data: unknown = r.ok ? await r.json() : null;
        if (!valid(data)) throw new Error(`bad data in ${path}`);
        if (!abort.signal.aborted) setState({ path, data, failed: false });
      })
      .catch(() => {
        if (!abort.signal.aborted) setState({ path, failed: true });
      });
    return () => abort.abort();
  }, [path, attempt, valid]);
  // between a path change and the effect, the old data must not show under the new name
  const now = state.path === path ? state : { failed: false };
  return { ...now, retry: () => setAttempt((n) => n + 1) };
}
