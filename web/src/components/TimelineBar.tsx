import { Link } from "react-router-dom";
import { hiDate } from "../lib/format";
import { useApi } from "../lib/useApi";
import Icon from "./Icon";

type Timeline = {
  now: string; real_now: string; skipped_hours: number;
  order: null | {
    id: string; product: string; qty: number; done: number; stage: string; start: string; deadline: string;
    original_deadline: string; finished: string | null; projected_finish: string | null; day: number;
    total_days: number; days_left_or_early: number; status: string;
  };
};

const STATUS: Record<string, { hi: string; en: string; cls: string; bar: string }> = {
  on_track: { hi: "समय पर", en: "On track", cls: "bg-emerald-100 text-emerald-800 ring-emerald-300", bar: "bg-emerald-500" },
  at_risk: { hi: "ख़तरा", en: "At risk", cls: "bg-amber-100 text-amber-800 ring-amber-300", bar: "bg-amber-500" },
  late: { hi: "देर हो गई", en: "Late", cls: "bg-rose-100 text-rose-800 ring-rose-300", bar: "bg-rose-500" },
  done_early: { hi: "समय से पहले पूरा", en: "Finished early", cls: "bg-emerald-100 text-emerald-800 ring-emerald-300", bar: "bg-emerald-500" },
  done_on_time: { hi: "समय पर पूरा", en: "Finished on time", cls: "bg-emerald-100 text-emerald-800 ring-emerald-300", bar: "bg-emerald-500" },
  done_late: { hi: "देर से पूरा", en: "Finished late", cls: "bg-rose-100 text-rose-800 ring-rose-300", bar: "bg-rose-500" },
};

const clock = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function skippedText(h: number): string {
  if (h < 1) return "";
  const d = Math.floor(h / 24);
  const hr = Math.round(h - d * 24);
  return [d ? `${d} दिन` : "", hr ? `${hr} घंटे` : ""].filter(Boolean).join(" ");
}

// The demo clock (with how far it was skipped) and the current order's day against the buyer's date.
export default function TimelineBar() {
  const { data: t } = useApi<Timeline>("/api/timeline");
  if (!t) return null;
  const o = t.order;
  const skipped = skippedText(t.skipped_hours);
  const st = o ? STATUS[o.status] ?? STATUS.on_track : null;
  const pctTime = o ? Math.min(100, Math.round((100 * Math.min(o.day, o.total_days)) / o.total_days)) : 0;
  const pctWork = o && o.qty ? Math.min(100, Math.round((100 * o.done) / o.qty)) : 0;
  const n = o ? Math.abs(o.days_left_or_early) : 0;
  const msLeft = o && !o.finished ? new Date(o.deadline).getTime() - new Date(t.now).getTime() : 0;
  const countdown = (() => {
    if (!o || o.finished) return "";
    const late = msLeft < 0;
    const h = Math.floor(Math.abs(msLeft) / 3_600_000);
    const d = Math.floor(h / 24);
    const txt = [d ? `${d} दिन` : "", `${h - d * 24} घंटे`].filter(Boolean).join(" ");
    return late ? `डिलीवरी की तारीख ${txt} पहले निकल गई` : `डिलीवरी में ${txt} बाकी`;
  })();
  const note = !o ? "" : o.status === "done_early" ? `${n} दिन पहले`
    : o.status === "done_late" ? `${n} दिन देर से`
    : o.status === "done_on_time" ? "ठीक तारीख पर"
    : o.status === "late" ? `${n} दिन देर`
    : `${n} दिन बाकी`;
  return (
    <div className="border-b border-pink-200/70 bg-gradient-to-r from-pink-50 via-white to-pink-50" data-tour="timeline">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2 text-xs">
        {/* key: a new node on every change, so the website translator re-translates it instead of showing old text */}
        <span key={`${t.now}|${t.skipped_hours}`} className="inline-flex items-center gap-2 rounded-xl bg-white px-2.5 py-1 shadow-sm ring-1 ring-pink-200">
          <Icon name="clock" size={15} className="text-pink-600" />
          <span>
            <span className="hi block font-bold text-rose-ink">आज (डेमो): {clock(t.now)}</span>
            {skipped ? (
              <span className="block text-[10px] text-mauve">
                <b className="hi text-pink-700">{skipped} आगे किए</b> · असली समय {clock(t.real_now)}
              </span>
            ) : <span className="block text-[10px] text-mauve">Demo clock · no time skipped yet</span>}
          </span>
        </span>
        {o && st ? (
          <Link key={`${o.id}|${o.done}|${o.status}|${o.day}|${countdown}|${o.deadline}`} to={`/orders/${o.id}`} className="flex min-w-[260px] flex-1 flex-wrap items-center gap-x-3 gap-y-1 rounded-xl bg-white px-3 py-1.5 shadow-sm ring-1 ring-pink-200 hover:ring-pink-400">
            <span className="hi font-bold text-rose-ink">{o.qty} {o.product}</span>
            <span className="hi text-mauve">दिन <b className="text-rose-ink">{Math.min(o.day, o.total_days + 30)}</b> / {o.total_days}</span>
            <span className="hi text-mauve">ख़रीदार की तारीख: <b className="text-rose-ink">{hiDate(o.deadline)}</b>
              {o.original_deadline !== o.deadline ? <span className="text-amber-700"> (पहले {hiDate(o.original_deadline)})</span> : null}</span>
            <span className={`chip ring-1 ${st.cls}`}><span className="hi">{st.hi}</span> · {note}</span>
            {countdown ? (
              <span className={`hi inline-flex items-center gap-1 rounded-lg px-2 py-0.5 font-bold ${msLeft < 0 ? "bg-rose-600 text-white" : "bg-pink-600 text-white"}`}>
                <Icon name="clock" size={12} /> {countdown}
              </span>
            ) : null}
            <span className="flex w-full items-center gap-2">
              <span className="w-10 text-[10px] text-mauve">समय</span>
              <span className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-pink-100">
                <span className="absolute inset-y-0 left-0 rounded-full bg-pink-300" style={{ width: `${pctTime}%` }} />
              </span>
              <span className="w-10 text-right text-[10px] text-mauve">{pctTime}%</span>
            </span>
            <span className="flex w-full items-center gap-2">
              <span className="w-10 text-[10px] text-mauve">काम</span>
              <span className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-pink-100">
                <span className={`absolute inset-y-0 left-0 rounded-full ${st.bar}`} style={{ width: `${pctWork}%` }} />
              </span>
              <span className="w-10 text-right text-[10px] text-mauve">{o.done}/{o.qty}</span>
            </span>
            {o.projected_finish && !o.finished ? (
              <span className="hi text-[10px] text-mauve">इस रफ़्तार से पूरा होगा: <b className="text-rose-ink">{hiDate(o.projected_finish)}</b></span>
            ) : null}
          </Link>
        ) : null}
      </div>
    </div>
  );
}
