import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";

type Listener = (ev: any) => void;

interface LiveCtx {
  version: number;
  connected: boolean;
  subscribe: (fn: Listener) => () => void;
}

const Ctx = createContext<LiveCtx>({ version: 0, connected: false, subscribe: () => () => {} });

// One EventSource for the whole app. Every server change bumps `version`; pages refetch.
export function LiveProvider({ children }: { children: ReactNode }) {
  const [version, setVersion] = useState(0);
  const [connected, setConnected] = useState(false);
  const listeners = useRef(new Set<Listener>());
  const pending = useRef<number | null>(null);

  useEffect(() => {
    let es: EventSource | null = null;
    let retry: number | undefined;
    const bump = () => {
      if (pending.current != null) return;
      pending.current = window.setTimeout(() => {
        pending.current = null;
        setVersion((v) => v + 1);
      }, 350);
    };
    const open = () => {
      es = new EventSource("/api/stream");
      es.onopen = () => setConnected(true);
      es.onerror = () => {
        setConnected(false);
        es?.close();
        retry = window.setTimeout(open, 2500);
      };
      es.onmessage = (e) => {
        let data: any;
        try {
          data = JSON.parse(e.data);
        } catch {
          return;
        }
        listeners.current.forEach((fn) => fn(data));
        if (["changed", "trace", "sim_message", "reset"].includes(data.type)) bump();
      };
    };
    // Open the stream just after the first page data has loaded, so it never competes for a connection.
    retry = window.setTimeout(open, 800);
    return () => {
      es?.close();
      if (retry) clearTimeout(retry);
    };
  }, []);

  const subscribe = (fn: Listener) => {
    listeners.current.add(fn);
    return () => listeners.current.delete(fn);
  };

  return <Ctx.Provider value={{ version, connected, subscribe }}>{children}</Ctx.Provider>;
}

export function useLive() {
  return useContext(Ctx);
}
