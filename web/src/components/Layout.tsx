import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { getActor, post, setActor } from "../lib/api";
import { useLive } from "../lib/live";
import { useApi } from "../lib/useApi";
import Icon, { type IconName } from "./Icon";
import LanguageMenu from "./LanguageMenu";
import TimelineBar from "./TimelineBar";
import { TourProvider } from "./Tour";

const NAV: { to: string; hi: string; en: string; icon: IconName }[] = [
  { to: "/", hi: "होम", en: "Home", icon: "home" },
  { to: "/approvals", hi: "मंज़ूरी", en: "Approvals", icon: "approvals" },
  { to: "/simulator", hi: "फ़ोन", en: "Simulator", icon: "phone" },
  { to: "/trace", hi: "एजेंट ट्रेस", en: "Agent trace", icon: "activity" },
  { to: "/ledger", hi: "हिसाब", en: "Ledger", icon: "book" },
  { to: "/ranking", hi: "स्टार दीदी", en: "Star didis", icon: "star" },
  { to: "/audit", hi: "ऑडिट", en: "Audit", icon: "link" },
  { to: "/buyer", hi: "ख़रीदार", en: "Buyer", icon: "bag" },
  { to: "/operator", hi: "जनAI कैफ़े", en: "Operator", icon: "monitor" },
  { to: "/settings", hi: "सेटिंग", en: "Settings", icon: "settings" },
  { to: "/guide", hi: "कैसे करें", en: "Steps to do", icon: "compass" },
];

function DemoBar() {
  const { data: h, reload } = useApi<any>("/api/health");
  const { connected } = useLive();
  const [busy, setBusy] = useState(false);
  const warp = async (hours: number) => {
    setBusy(true);
    try {
      await post(`/api/admin/time-warp?hours=${hours}`);
    } finally {
      setBusy(false);
      reload();
    }
  };
  if (!h) return null;
  const chip = (ok: boolean, label: string) => (
    <span className={`chip ${ok ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200" : "bg-white/70 text-mauve ring-1 ring-pink-200"}`}>
      {ok ? "●" : "○"} {label}
    </span>
  );
  return (
    <div className="border-b border-pink-200/70 bg-white/60 backdrop-blur" data-tour="demobar">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-2 px-4 py-2 text-xs">
        <span className={`chip ${connected ? "bg-pink-600 text-white" : "bg-gray-200 text-gray-600"}`}>
          {connected ? "● LIVE" : "○ offline"}
        </span>
        {h.demo_mode ? <span className="chip bg-violet-600 text-white">DEMO MODE</span> : null}
        {h.demo_mode ? <span className="hi font-semibold text-rose-ink">समय आगे करें · Skip time:</span> : null}
        {h.demo_mode ? (
          <span className="flex items-center gap-1" data-tour="warp">
            <button disabled={busy} className="btn-soft !px-2 !py-1 !text-xs" onClick={() => warp(1)}>+1 घंटा</button>
            <button disabled={busy} className="btn-soft !px-2 !py-1 !text-xs" onClick={() => warp(24)}>+1 दिन</button>
            <button disabled={busy} className="btn-soft !px-2 !py-1 !text-xs" onClick={() => warp(72)}>+3 दिन</button>
            {busy ? <span className="h-3 w-3 animate-spin rounded-full border-2 border-pink-300 border-t-pink-600" /> : null}
          </span>
        ) : null}
        <span className="ml-auto flex flex-wrap gap-1">
          {chip(h.integrations.gemini.configured && !h.drills.llm_off, "Gemini")}
          {chip(h.integrations.sarvam.configured && !h.drills.stt_off, "Sarvam voice")}
          {chip(h.integrations.whatsapp.configured && !h.drills.whatsapp_off, "WhatsApp")}
          {chip(h.integrations.razorpay.configured, "Razorpay test")}
        </span>
      </div>
    </div>
  );
}

export default function Layout() {
  const [actor, setA] = useState(getActor());
  const [open, setOpen] = useState(false);
  const { data: ops } = useApi<any[]>("/api/operators", { live: false });
  const change = (a: string) => {
    setActor(a);
    setA(a);
    window.location.reload();
  };
  // After "Start fresh" the operators get new ids: a remembered old one would block pages, so fall back to the leader
  useEffect(() => {
    if (ops && actor.startsWith("operator:") && !ops.some((o) => `operator:${o.id}` === actor)) change("leader");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ops, actor]);
  return (
    <TourProvider>
    <div className="min-h-screen">
      <DemoBar />
      <TimelineBar />
      <header className="sticky top-0 z-30 border-b border-pink-200/60 bg-white/80 backdrop-blur">
        {/* row 1: brand, guide, role */}
        <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 pt-3 pb-2">
          <NavLink to="/" className="flex shrink-0 items-center gap-2" translate="no">
            <span className="notranslate flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-pink-500 to-rose-600 font-display text-lg font-bold text-white shadow-lg shadow-pink-500/30">दी</span>
            <span className="leading-tight">
              <span className="notranslate block font-display text-xl font-bold text-pink-700">दीदी साथी</span>
              <span className="block text-[11px] font-semibold tracking-wide text-mauve">Didi Saathi · SHG order agent</span>
            </span>
          </NavLink>
          <div className="ml-auto flex items-center gap-2">
            {/* "Steps to do" stands apart from the pink tabs: amber, with a compass and a pulsing dot */}
            <NavLink to="/guide" data-tour="nav-guide" title="कैसे करें · Steps to do: step-by-step guide and tour"
              className={({ isActive }) => `relative inline-flex items-center gap-2 rounded-2xl px-3 py-1.5 leading-tight shadow-md transition ${isActive
                ? "bg-amber-500 text-white shadow-amber-500/40 ring-2 ring-amber-300"
                : "bg-gradient-to-r from-amber-300 to-yellow-300 text-amber-950 shadow-amber-400/40 hover:from-amber-400 hover:to-yellow-400"}`}>
              <Icon name="compass" size={20} />
              <span className="hidden whitespace-nowrap text-left sm:block">
                <span className="hi block text-sm font-bold">कैसे करें</span>
                <span className="block text-[10px] font-semibold opacity-80">Steps to do</span>
              </span>
              <span className="absolute -right-1 -top-1 flex h-3 w-3" aria-hidden>
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-amber-400 opacity-75" />
                <span className="relative inline-flex h-3 w-3 rounded-full bg-amber-500 ring-2 ring-white" />
              </span>
            </NavLink>
            <LanguageMenu />
            <select aria-label="View as" value={actor} onChange={(e) => change(e.target.value)} className="input !w-auto !py-1.5 !text-xs">
              <option value="leader">Leader view</option>
              <option value="admin">Admin view</option>
              {(ops ?? []).map((o) => <option key={o.id} value={`operator:${o.id}`}>Operator: {o.name}</option>)}
            </select>
            <button className="btn-soft !px-3 lg:hidden" onClick={() => setOpen(!open)} aria-label="Menu"><Icon name="menu" /></button>
          </div>
        </div>
        {/* row 2: one line of tabs that never wraps (scrolls sideways if the screen is narrow) */}
        <nav className="scroll-thin mx-auto hidden max-w-7xl gap-1 overflow-x-auto px-4 pb-2 lg:flex" aria-label="Main">
          {NAV.filter((n) => n.to !== "/guide").map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"}
              className={({ isActive }) => `flex shrink-0 items-center gap-2 whitespace-nowrap rounded-xl px-3 py-1.5 leading-tight transition ${isActive
                ? "bg-pink-600 text-white shadow-md shadow-pink-600/25" : "text-rose-ink hover:bg-pink-50"}`}>
              <Icon name={n.icon} size={17} className="opacity-80" />
              <span>
                <span className="hi block text-sm font-semibold">{n.hi}</span>
                <span className="block text-[10px] opacity-75">{n.en}</span>
              </span>
            </NavLink>
          ))}
        </nav>
        {open ? (
          <nav className="grid grid-cols-3 gap-1 border-t border-pink-100 px-4 py-3 lg:hidden">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.to === "/"} onClick={() => setOpen(false)}
                className={({ isActive }) => `rounded-2xl px-2 py-2 text-center ${n.to === "/guide"
                  ? (isActive ? "bg-amber-500 text-white" : "bg-gradient-to-r from-amber-300 to-yellow-300 font-bold text-amber-950")
                  : (isActive ? "bg-pink-600 text-white" : "bg-pink-50 text-rose-ink")}`}>
                <Icon name={n.icon} size={20} className="mx-auto mb-0.5" />
                <span className="hi block text-xs font-semibold">{n.hi}</span>
                <span className="block text-[10px] opacity-75">{n.en}</span>
              </NavLink>
            ))}
          </nav>
        ) : null}
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">
        <Outlet />
      </main>
      <footer className="mx-auto max-w-7xl px-4 pb-8 text-center text-xs text-mauve/80">
        Didi Saathi prototype · money math in plain Python · every simulated integration is labelled
      </footer>
    </div>
    </TourProvider>
  );
}
