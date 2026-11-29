import { useEffect, useRef, useState } from "react";

// Free hosting puts the server to sleep when nobody uses it; waking takes about a minute.
// While the server does not answer, show a friendly "please wait" screen instead of a broken page,
// and reload by itself once the server is back.
export default function ServerWaking() {
  const [waking, setWaking] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const wasDown = useRef(false);

  useEffect(() => {
    let alive = true;
    let timer: number | undefined;
    const check = async () => {
      const ctl = new AbortController();
      const slow = window.setTimeout(() => alive && setWaking(true), 2500); // answer slower than 2.5 s: show the screen
      const cut = window.setTimeout(() => ctl.abort(), 8000);
      let ok = false;
      try {
        const r = await fetch("/api/health", { cache: "no-store", signal: ctl.signal });
        ok = r.ok && (r.headers.get("content-type") || "").includes("json");
      } catch {
        ok = false;
      } finally {
        window.clearTimeout(slow);
        window.clearTimeout(cut);
      }
      if (!alive) return;
      if (ok) {
        setWaking(false);
        if (wasDown.current) {
          wasDown.current = false;
          window.location.reload(); // fresh data once the server is awake
          return;
        }
        timer = window.setTimeout(check, 30000); // quiet background check
      } else {
        wasDown.current = true;
        setWaking(true);
        timer = window.setTimeout(check, 3000);
      }
    };
    check();
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, []);

  useEffect(() => {
    if (!waking) {
      setSeconds(0);
      return;
    }
    const t = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(t);
  }, [waking]);

  if (!waking) return null;
  const pct = Math.min(95, Math.round((seconds / 60) * 100));
  return (
    <div role="alertdialog" aria-live="polite" aria-labelledby="waking-title"
      className="fixed inset-0 z-[70] flex items-center justify-center bg-blush/95 p-4 backdrop-blur">
      <div className="card pop w-full max-w-md p-6 text-center">
        <div className="mx-auto h-14 w-14 animate-spin rounded-full border-4 border-pink-200 border-t-pink-600" />
        <h2 id="waking-title" className="hi mt-4 text-xl font-bold text-pink-700">सर्वर जाग रहा है, कृपया 1 मिनट रुकें</h2>
        <p className="mt-1 text-sm font-semibold text-mauve">The server is waking up. Please wait about a minute.</p>
        <p className="mt-3 text-sm text-rose-ink">
          This free demo server sleeps when nobody is using it. It starts again by itself, and this page opens as soon as it is ready.
        </p>
        <div className="mt-4 h-2 w-full overflow-hidden rounded-full bg-pink-100">
          <div className="h-full rounded-full bg-pink-600 transition-all duration-1000" style={{ width: `${pct}%` }} />
        </div>
        <p className="mt-2 text-xs text-mauve">{seconds} s</p>
      </div>
    </div>
  );
}
