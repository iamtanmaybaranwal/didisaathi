import { useState, type ReactNode } from "react";
import { STAGES, RISK, stageLabel } from "../lib/format";
import Icon from "./Icon";

export function Bi({ hi, en, className = "" }: { hi: ReactNode; en?: ReactNode; className?: string }) {
  return (
    <span className={className}>
      <span className="hi">{hi}</span>
      {en ? <span className="en">{en}</span> : null}
    </span>
  );
}

export function PageTitle({ hi, en, right }: { hi: string; en: string; right?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3" data-tour="page">
      <div>
        <h1 className="font-display text-3xl font-bold leading-tight text-pink-700">{hi}</h1>
        <p className="text-sm font-medium text-mauve">{en}</p>
      </div>
      {right}
    </div>
  );
}

export function Card({ children, className = "", title, en, right }: {
  children: ReactNode; className?: string; title?: string; en?: string; right?: ReactNode;
}) {
  return (
    <section className={`card p-4 sm:p-5 ${className}`}>
      {title ? (
        <div className="mb-3 flex items-start justify-between gap-2">
          <div>
            <h2 className="hi text-base font-bold text-rose-ink">{title}</h2>
            {en ? <p className="text-xs font-medium text-mauve">{en}</p> : null}
          </div>
          {right}
        </div>
      ) : null}
      {children}
    </section>
  );
}

export function Stat({ label, en, value, hint, tone = "pink" }: {
  label: string; en: string; value: ReactNode; hint?: ReactNode; tone?: "pink" | "green" | "amber" | "violet";
}) {
  const tones = {
    pink: "from-pink-500 to-rose-500",
    green: "from-emerald-500 to-teal-500",
    amber: "from-amber-500 to-orange-500",
    violet: "from-fuchsia-500 to-purple-500",
  };
  return (
    <div className="card relative overflow-hidden p-4">
      <div className={`absolute inset-x-0 top-0 h-1 bg-gradient-to-r ${tones[tone]}`} />
      <p className="hi text-xs font-semibold text-mauve">{label}</p>
      <p className="text-[10px] font-medium uppercase tracking-wider text-mauve/70">{en}</p>
      <p className="mt-1 font-display text-2xl font-bold text-rose-ink">{value}</p>
      {hint ? <p className="mt-0.5 text-xs text-mauve">{hint}</p> : null}
    </div>
  );
}

export function Progress({ value, max, className = "" }: { value: number; max: number; className?: string }) {
  const pct = max > 0 ? Math.min(100, Math.round((100 * value) / max)) : 0;
  return (
    <div className={`h-2.5 w-full overflow-hidden rounded-full bg-pink-100 ${className}`}>
      <div className="h-full rounded-full bg-gradient-to-r from-pink-500 to-rose-500 transition-all" style={{ width: `${pct}%` }} />
    </div>
  );
}

export function RiskBadge({ risk }: { risk: keyof typeof RISK }) {
  const r = RISK[risk] ?? RISK.on_track;
  return (
    <span className={`chip ${r.cls}`}>
      <span className="hi">{r.hi}</span> · {r.en}
    </span>
  );
}

export function StageChip({ stage }: { stage: string }) {
  const s = stageLabel(stage);
  const cls = stage === "closed" ? "bg-emerald-50 text-emerald-700 ring-emerald-200" : stage === "cancelled"
    ? "bg-gray-100 text-gray-600 ring-gray-200" : "bg-pink-50 text-pink-700 ring-pink-200";
  return (
    <span className={`chip ring-1 ${cls}`}>
      <span className="hi">{s.hi}</span> · {s.en}
    </span>
  );
}

export function SimLabel({ children = "SIMULATED" }: { children?: ReactNode }) {
  return <span className="chip bg-violet-50 text-violet-700 ring-1 ring-violet-200">{children}</span>;
}

export function StageStepper({ stage }: { stage: string }) {
  const idx = STAGES.findIndex((s) => s.key === stage);
  return (
    <ol className="scroll-thin flex gap-1 overflow-x-auto pb-1">
      {STAGES.map((s, i) => {
        const state = stage === "cancelled" ? "todo" : i < idx || stage === "closed" ? "done" : i === idx ? "now" : "todo";
        return (
          <li key={s.key} className="flex min-w-[78px] flex-1 flex-col items-center gap-1">
            <div className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold ${state === "done"
              ? "bg-pink-600 text-white" : state === "now" ? "bg-white text-pink-700 ring-4 ring-pink-300" : "bg-pink-100 text-pink-300"}`}>
              {state === "done" ? "✓" : i + 1}
            </div>
            <span className={`hi text-center text-[11px] font-semibold ${state === "todo" ? "text-pink-300" : "text-rose-ink"}`}>{s.hi}</span>
            <span className="-mt-1 text-[9px] text-mauve/70">{s.en}</span>
          </li>
        );
      })}
    </ol>
  );
}

export function Empty({ hi, en }: { hi: string; en: string }) {
  return (
    <div className="rounded-2xl border border-dashed border-pink-200 p-6 text-center">
      <p className="hi font-semibold text-mauve">{hi}</p>
      <p className="text-xs text-mauve/70">{en}</p>
    </div>
  );
}

export function ErrorBox({ error }: { error: string | null }) {
  if (!error) return null;
  return <div className="flex items-center gap-2 rounded-2xl bg-rose-50 p-3 text-sm text-rose-700 ring-1 ring-rose-200"><Icon name="alert" size={16} /> {error}</div>;
}

export function Loading() {
  return (
    <div className="flex items-center gap-2 p-6 text-mauve">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-pink-300 border-t-pink-600" />
      <span className="hi">लोड हो रहा है…</span>
    </div>
  );
}

export function Json({ value }: { value: unknown }) {
  const [open, setOpen] = useState(false);
  const text = JSON.stringify(value, null, 2);
  if (!value || text === "{}") return null;
  const short = text.length < 140;
  return (
    <div className="mt-1">
      {short || open ? (
        <pre className="scroll-thin max-h-72 overflow-auto rounded-xl bg-pink-50/70 p-2 text-[11px] leading-snug text-rose-ink">{text}</pre>
      ) : null}
      {!short ? (
        <button className="text-[11px] font-semibold text-pink-600 hover:underline" onClick={() => setOpen(!open)}>
          {open ? "hide" : "show details"}
        </button>
      ) : null}
    </div>
  );
}

export function BurnUp({ data, qty }: { data: { day: string; planned: number; done: number | null }[]; qty: number }) {
  if (!data?.length) return <Empty hi="काम शुरू होने पर चार्ट दिखेगा" en="Chart appears once production starts" />;
  const W = 560, H = 200, P = 30;
  const max = Math.max(qty, ...data.map((d) => d.planned), ...data.map((d) => d.done ?? 0)) || 1;
  const x = (i: number) => P + (i * (W - P * 2)) / Math.max(1, data.length - 1);
  const y = (v: number) => H - P - (v * (H - P * 2)) / max;
  const plan = data.map((d, i) => `${x(i)},${y(d.planned)}`).join(" ");
  const done = data.filter((d) => d.done != null).map((d, i) => `${x(i)},${y(d.done as number)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Planned vs done">
      <line x1={P} y1={y(qty)} x2={W - P} y2={y(qty)} stroke="#f9a8d4" strokeDasharray="4 4" />
      <text x={W - P} y={y(qty) - 4} textAnchor="end" fontSize="10" fill="#9d4b73">{qty}</text>
      <polyline points={plan} fill="none" stroke="#f9a8d4" strokeWidth="2.5" strokeDasharray="6 5" />
      {done ? <polyline points={done} fill="none" stroke="#db2777" strokeWidth="3" strokeLinejoin="round" /> : null}
      {data.map((d, i) => d.done != null ? <circle key={i} cx={x(i)} cy={y(d.done)} r="3.5" fill="#db2777" /> : null)}
      {data.map((d, i) => (i % Math.ceil(data.length / 7) === 0 ? (
        <text key={"t" + i} x={x(i)} y={H - 8} fontSize="10" textAnchor="middle" fill="#9d4b73">{d.day.slice(5)}</text>
      ) : null))}
      <g fontSize="10" fill="#4a0d2c">
        <line x1={P} y1="12" x2={P + 18} y2="12" stroke="#f9a8d4" strokeWidth="2.5" strokeDasharray="6 5" />
        <text x={P + 22} y="15">योजना · planned</text>
        <line x1={P + 120} y1="12" x2={P + 138} y2="12" stroke="#db2777" strokeWidth="3" />
        <text x={P + 142} y="15">बने · done</text>
      </g>
    </svg>
  );
}

export function useToast() {
  const [msg, setMsg] = useState<{ text: string; tone: "ok" | "err" } | null>(null);
  const show = (text: string, tone: "ok" | "err" = "ok") => {
    setMsg({ text, tone });
    window.setTimeout(() => setMsg(null), 3500);
  };
  const node = msg ? (
    <div className={`pop fixed bottom-4 left-1/2 z-50 -translate-x-1/2 rounded-2xl px-4 py-3 text-sm font-semibold shadow-xl ${msg.tone === "ok"
      ? "bg-pink-700 text-white" : "bg-rose-50 text-rose-700 ring-1 ring-rose-300"}`}>{msg.text}</div>
  ) : null;
  return { show, node };
}
