import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { getActor, post, setActor } from "../lib/api";
import { dt } from "../lib/format";
import { useLive } from "../lib/live";
import { useApi } from "../lib/useApi";
import ServerWaking from "./ServerWaking";
import { TourProvider } from "./Tour";

const NAV = [
  { to: "/", hi: "होम", en: "Home", icon: "🏠" },
  { to: "/approvals", hi: "मंज़ूरी", en: "Approvals", icon: "✅" },
  { to: "/simulator", hi: "फ़ोन", en: "Simulator", icon: "📱" },
  { to: "/trace", hi: "एजेंट ट्रेस", en: "Agent trace", icon: "🧠" },
  { to: "/ledger", hi: "हिसाब", en: "Ledger", icon: "📒" },
  { to: "/audit", hi: "ऑडिट", en: "Audit", icon: "🔗" },
  { to: "/buyer", hi: "ख़रीदार", en: "Buyer", icon: "🛍️" },
  { to: "/operator", hi: "जनAI कैफ़े", en: "Operator", icon: "🧑‍💻" },
  { to: "/settings", hi: "सेटिंग", en: "Settings", icon: "⚙️" },
  { to: "/guide", hi: "कैसे करें", en: "Steps to do", icon: "🧭" },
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
        <span className="font-semibold text-rose-ink">🕖 {dt(h.now)}</span>
        {h.offset_hours ? <span className="chip bg-amber-50 text-amber-700 ring-1 ring-amber-200">time-warp +{h.offset_hours}h</span> : null}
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
  return (
    <TourProvider>
    <div className="min-h-screen">
      <DemoBar />
      <header className="sticky top-0 z-30 border-b border-pink-200/60 bg-white/80 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-3">
          <NavLink to="/" className="flex items-center gap-2">
            <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-pink-500 to-rose-600 font-display text-lg font-bold text-white shadow-lg shadow-pink-500/30">दी</span>
            <span className="leading-tight">
              <span className="block font-display text-xl font-bold text-pink-700">दीदी साथी</span>
              <span className="block text-[11px] font-semibold tracking-wide text-mauve">Didi Saathi · SHG order agent</span>
            </span>
          </NavLink>
          <nav className="ml-4 hidden flex-1 flex-wrap gap-1 lg:flex">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.to === "/"} data-tour={n.to === "/guide" ? "nav-guide" : undefined}
                className={({ isActive }) => `rounded-2xl px-3 py-1.5 text-center leading-tight transition ${isActive ? "bg-pink-600 text-white shadow-md shadow-pink-600/25" : n.to === "/guide" ? "text-pink-700 ring-1 ring-pink-300 hover:bg-pink-50" : "text-rose-ink hover:bg-pink-50"}`}>
                <span className="hi block text-sm font-semibold">{n.hi}</span>
                <span className="block text-[10px] opacity-75">{n.en}</span>
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <select aria-label="View as" value={actor} onChange={(e) => change(e.target.value)} className="input !w-auto !py-1.5 !text-xs">
              <option value="leader">👑 Leader view</option>
              <option value="admin">🛠 Admin</option>
              {(ops ?? []).map((o) => <option key={o.id} value={`operator:${o.id}`}>🧑‍💻 {o.name}</option>)}
            </select>
            <button className="btn-soft !px-3 lg:hidden" onClick={() => setOpen(!open)} aria-label="Menu">☰</button>
          </div>
        </div>
        {open ? (
          <nav className="grid grid-cols-3 gap-1 border-t border-pink-100 px-4 py-3 lg:hidden">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.to === "/"} onClick={() => setOpen(false)}
                className={({ isActive }) => `rounded-2xl px-2 py-2 text-center ${isActive ? "bg-pink-600 text-white" : "bg-pink-50 text-rose-ink"}`}>
                <span className="block text-lg">{n.icon}</span>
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
      <ServerWaking />
    </div>
    </TourProvider>
  );
}
