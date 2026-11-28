import { useCallback, useEffect, useRef, useState } from "react";
import { get } from "./api";
import { useLive } from "./live";

// Fetch JSON and refetch whenever the server says something changed.
export function useApi<T = any>(path: string | null, opts: { live?: boolean } = {}) {
  const { version } = useLive();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  const live = opts.live ?? true;

  const load = useCallback(async () => {
    if (!path) return;
    const my = ++seq.current;
    try {
      const d = await get<T>(path);
      if (my === seq.current) {
        setData(d);
        setError(null);
      }
    } catch (e: any) {
      if (my === seq.current) setError(e?.message ?? String(e));
    } finally {
      if (my === seq.current) setLoading(false);
    }
  }, [path]);

  useEffect(() => {
    setLoading(true);
    load();
  }, [load]);

  useEffect(() => {
    if (live && version > 0) load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version]);

  return { data, error, loading, reload: load };
}
