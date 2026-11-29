import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { setTourDone, TOUR_STEPS, tourDone } from "../lib/tourSteps";
import Icon from "./Icon";

interface TourCtx {
  start: (at?: number) => void;
}

const Ctx = createContext<TourCtx>({ start: () => {} });

export function useTour() {
  return useContext(Ctx);
}

// First-visit guided tour: a card with Back / Next / Skip that walks through the demo and highlights each part.
export function TourProvider({ children }: { children: ReactNode }) {
  const [step, setStep] = useState<number | null>(null);
  const nav = useNavigate();

  useEffect(() => {
    if (!tourDone()) setStep(0);
  }, []);

  const start = useCallback((at = 0) => setStep(at), []);
  const finish = useCallback(() => {
    setTourDone(true);
    setStep(null);
    document.querySelectorAll(".tour-highlight").forEach((el) => el.classList.remove("tour-highlight"));
  }, []);

  const s = step == null ? null : TOUR_STEPS[step];

  // go to the step's page, then highlight its element once the page has rendered it
  useEffect(() => {
    if (!s) return;
    if (window.location.pathname !== s.route) nav(s.route);
    let tries = 0;
    let timer: number | undefined;
    const mark = () => {
      document.querySelectorAll(".tour-highlight").forEach((el) => el.classList.remove("tour-highlight"));
      if (!s.target) return;
      const el = document.querySelector(`[data-tour="${s.target}"]`);
      if (el) {
        el.classList.add("tour-highlight");
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      } else if (tries++ < 20) {
        timer = window.setTimeout(mark, 150);
      }
    };
    timer = window.setTimeout(mark, 120);
    return () => window.clearTimeout(timer);
  }, [s, nav]);

  useEffect(() => {
    if (step == null) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") finish();
      if (e.key === "ArrowRight") setStep((v) => (v == null ? v : Math.min(TOUR_STEPS.length - 1, v + 1)));
      if (e.key === "ArrowLeft") setStep((v) => (v == null ? v : Math.max(0, v - 1)));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step, finish]);

  return (
    <Ctx.Provider value={{ start }}>
      {children}
      {s && step != null ? (
        <div role="dialog" aria-modal="false" aria-labelledby="tour-title"
          className="pop fixed bottom-4 left-1/2 z-[60] w-[min(440px,calc(100%-32px))] -translate-x-1/2 rounded-3xl bg-white p-5 shadow-2xl ring-2 ring-pink-300 sm:left-auto sm:right-6 sm:translate-x-0">
          <div className="flex items-center justify-between text-xs font-semibold text-mauve">
            <span className="inline-flex items-center gap-1.5"><Icon name="compass" size={14} /> टूर · Tour · {step + 1} / {TOUR_STEPS.length}</span>
            <button className="rounded-full px-2 py-0.5 hover:bg-pink-50" onClick={finish} aria-label="Skip the tour">छोड़ें · Skip ✕</button>
          </div>
          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-pink-100">
            <div className="h-full rounded-full bg-pink-600 transition-all" style={{ width: `${((step + 1) / TOUR_STEPS.length) * 100}%` }} />
          </div>
          <h2 id="tour-title" className="hi mt-3 text-lg font-bold text-pink-700">{s.hi}</h2>
          <p className="text-xs font-semibold text-mauve">{s.en}</p>
          <p className="mt-2 text-sm leading-relaxed text-rose-ink">{s.body}</p>
          {s.say ? (
            <p className="hi mt-2 rounded-2xl bg-pink-50 px-3 py-2 text-sm font-semibold text-pink-800 ring-1 ring-pink-200">“{s.say}”</p>
          ) : null}
          <div className="mt-4 flex items-center justify-between gap-2">
            <button className="btn-soft !py-1.5" disabled={step === 0} onClick={() => setStep(step - 1)}>← पीछे · Back</button>
            {step < TOUR_STEPS.length - 1 ? (
              <button className="btn-primary !py-1.5" onClick={() => setStep(step + 1)}>आगे · Next →</button>
            ) : (
              <button className="btn-primary !py-1.5" onClick={finish}>शुरू करें · Finish ✓</button>
            )}
          </div>
        </div>
      ) : null}
    </Ctx.Provider>
  );
}
