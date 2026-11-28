import { useEffect, useState } from "react";
import { Card, PageTitle, useToast } from "../components/ui";
import { get, post, postForm, put } from "../lib/api";
import { useApi } from "../lib/useApi";

function GroupSettings({ toast }: { toast: (m: string, t?: "ok" | "err") => void }) {
  const { data: g } = useApi<any>("/api/group", { live: false });
  const [s, setS] = useState<any>(null);
  useEffect(() => { if (g) setS(g.settings); }, [g]);
  if (!s) return null;
  const save = async () => {
    try {
      await put("/api/group/settings", { ...s, wage_per_hour_paise: Number(s.wage_per_hour_paise), buffer_days: Number(s.buffer_days),
        payout_quorum_members: Number(s.payout_quorum_members), checkin_hour: Number(s.checkin_hour), fairness_floor: Number(s.fairness_floor),
        capacity_wait_hours: Number(s.capacity_wait_hours), margin: String(s.margin), group_fund_pct: String(s.group_fund_pct) });
      toast("सेव हो गया · saved");
    } catch (e: any) {
      toast(e.message, "err");
    }
  };
  const field = (k: string, hi: string, en: string, step = "1") => (
    <label key={k}><span className="label">{hi} · {en}</span><input className="input" type="number" step={step} value={s[k]} onChange={(e) => setS({ ...s, [k]: e.target.value })} /></label>
  );
  return (
    <Card title="समूह की सेटिंग" en={`Group settings · ${g?.name}`}>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {field("wage_per_hour_paise", "मज़दूरी/घंटा (पैसे)", "Wage per hour, paise")}
        {field("margin", "मार्जिन", "Margin (0.10 = 10%)", "0.01")}
        {field("group_fund_pct", "समूह फंड", "Group fund share", "0.01")}
        {field("buffer_days", "बफ़र दिन", "Buffer days")}
        {field("payout_quorum_members", "मंज़ूरी के लिए सदस्य", "Payout quorum members")}
        {field("checkin_hour", "रोज़ गिनती का समय", "Check-in hour (24h)")}
        {field("fairness_floor", "कम से कम पीस", "Fairness floor")}
        {field("capacity_wait_hours", "क्षमता का इंतज़ार (घंटे)", "Capacity wait (h)", "0.5")}
      </div>
      <button className="btn-primary mt-4" onClick={save}>सेव · Save</button>
    </Card>
  );
}

function Products({ toast }: { toast: (m: string, t?: "ok" | "err") => void }) {
  const { data, reload } = useApi<any[]>("/api/products", { live: false });
  const [edit, setEdit] = useState<Record<string, any>>({});
  if (!data) return null;
  return (
    <Card title="सामान की सूची" en="Product library: recipe (material, minutes, overhead), reference photo, QC checklist">
      {data.map((p) => {
        const e = edit[p.id] ?? { ...p, checklist: (p.qc_checklist || []).join("\n") };
        const set = (k: string, v: any) => setEdit({ ...edit, [p.id]: { ...e, [k]: v } });
        const save = async () => {
          try {
            await put(`/api/products/${p.id}`, { name_hi: e.name_hi, name_en: e.name_en, material_cost_paise: Math.round(Number(e.material_cost_paise)),
              minutes_per_piece: Number(e.minutes_per_piece), overhead_paise: Math.round(Number(e.overhead_paise)), old_price_paise: Math.round(Number(e.old_price_paise)),
              qc_checklist: String(e.checklist).split("\n").map((x: string) => x.trim()).filter(Boolean) });
            toast("सेव हो गया · saved");
            reload();
          } catch (err: any) {
            toast(err.message, "err");
          }
        };
        const upload = async (file: File) => {
          const fd = new FormData();
          fd.set("file", file);
          try {
            await postForm(`/api/products/${p.id}/photo`, fd);
            toast("फ़ोटो बदली · reference photo updated");
            reload();
          } catch (err: any) {
            toast(err.message, "err");
          }
        };
        return (
          <div key={p.id} className="grid gap-4 md:grid-cols-[160px_1fr]">
            <div>
              {p.reference_photo_url ? <img src={p.reference_photo_url} alt="reference" className="w-full rounded-2xl ring-1 ring-pink-200" /> : null}
              <label className="btn-soft mt-2 w-full cursor-pointer !py-1.5 text-xs">📷 Replace photo<input hidden type="file" accept="image/*" onChange={(ev) => ev.target.files?.[0] && upload(ev.target.files[0])} /></label>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              <label><span className="label">नाम</span><input className="input hi" value={e.name_hi} onChange={(x) => set("name_hi", x.target.value)} /></label>
              <label className="col-span-2"><span className="label">Name</span><input className="input" value={e.name_en} onChange={(x) => set("name_en", x.target.value)} /></label>
              <label><span className="label">सामान (पैसे) · Material</span><input className="input" type="number" value={e.material_cost_paise} onChange={(x) => set("material_cost_paise", x.target.value)} /></label>
              <label><span className="label">मिनट/पीस · Minutes</span><input className="input" type="number" value={e.minutes_per_piece} onChange={(x) => set("minutes_per_piece", x.target.value)} /></label>
              <label><span className="label">ख़र्च (पैसे) · Overhead</span><input className="input" type="number" value={e.overhead_paise} onChange={(x) => set("overhead_paise", x.target.value)} /></label>
              <label><span className="label">पुराना दाम (पैसे) · Old price</span><input className="input" type="number" value={e.old_price_paise} onChange={(x) => set("old_price_paise", x.target.value)} /></label>
              <label className="col-span-2"><span className="label">QC checklist (one per line)</span><textarea className="input" rows={4} value={e.checklist} onChange={(x) => set("checklist", x.target.value)} /></label>
              <div className="col-span-full"><button className="btn-primary" onClick={save}>सेव · Save product</button></div>
            </div>
          </div>
        );
      })}
    </Card>
  );
}

function Demo({ toast }: { toast: (m: string, t?: "ok" | "err") => void }) {
  const { data: h, reload } = useApi<any>("/api/health");
  const { data: clock } = useApi<any>("/api/admin/clock");
  const [deep, setDeep] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  if (!h) return null;
  const drill = async (k: string, v: boolean) => {
    await post("/api/admin/drills", { [k]: v });
    reload();
  };
  const reset = async () => {
    if (!window.confirm("Reset the demo? All orders and messages are wiped and the seed data is reloaded.")) return;
    setBusy(true);
    try {
      await post("/api/admin/reset");
      toast("डेमो रीसेट · demo reset");
      window.setTimeout(() => window.location.assign("/"), 600);
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setBusy(false);
    }
  };
  const check = async () => {
    setDeep({ loading: true });
    setDeep(await get("/api/health/deep"));
  };
  const drills: [string, string, string][] = [
    ["stt_off", "आवाज़ पहचान बंद", "Speech-to-text off → text/buttons fallback"],
    ["tts_off", "बोलने वाली आवाज़ बंद", "Text-to-speech off → text only / browser voice"],
    ["llm_off", "AI बंद", "Gemini off → rules-based Hindi parsing"],
    ["whatsapp_off", "WhatsApp बंद", "WhatsApp off → simulator fallback"],
  ];
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card title="डेमो कंट्रोल" en="Demo controls (demo mode only)">
        <div className="flex flex-wrap gap-2">
          {[1, 6, 24, 72].map((hrs) => (
            <button key={hrs} className="btn-soft" onClick={async () => { await post(`/api/admin/time-warp?hours=${hrs}`); reload(); }}>⏩ +{hrs}h</button>
          ))}
          <button className="btn-danger" disabled={busy} onClick={reset}>↺ Reset demo</button>
        </div>
        <p className="mt-3 text-xs text-mauve">Time-warp moves the clock forward job by job: every check-in, reminder and recovery fires in order, exactly as in real time.</p>
        <p className="mt-3 text-xs font-semibold text-mauve">Next scheduled jobs</p>
        <ul className="mt-1 max-h-40 space-y-0.5 overflow-y-auto text-xs">
          {(clock?.next_jobs ?? []).map((j: any) => <li key={j.id} className="font-mono">{j.due_at.replace("T", " ").slice(0, 16)} · {j.kind}</li>)}
        </ul>
      </Card>
      <Card title="फ़ेल होने की ड्रिल" en="Failure drills: the agent must keep going">
        <div className="space-y-2">
          {drills.map(([k, hi, en]) => (
            <label key={k} className="flex items-center justify-between gap-3 rounded-2xl bg-pink-50/60 px-3 py-2">
              <span><span className="hi block text-sm font-semibold">{hi}</span><span className="en">{en}</span></span>
              <input type="checkbox" className="h-5 w-5 accent-pink-600" checked={h.drills[k]} onChange={(e) => drill(k, e.target.checked)} />
            </label>
          ))}
        </div>
      </Card>
      <Card title="कनेक्शन जाँच" en="Integrations" className="lg:col-span-2">
        <button className="btn-soft" onClick={check}>Run live check</button>
        {deep && !deep.loading ? (
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {Object.entries(deep).map(([k, v]: any) => (
              <div key={k} className={`rounded-2xl p-3 text-sm ring-1 ${v.ok ? "bg-emerald-50 ring-emerald-200" : v.configured ? "bg-rose-50 ring-rose-200" : "bg-white ring-pink-100"}`}>
                <b className="capitalize">{k}</b> · {v.ok ? "✔ working" : v.configured ? "✗ problem" : "not configured (fallback in use)"}
                <p className="mt-1 break-words text-xs text-mauve">{v.detail}</p>
              </div>
            ))}
          </div>
        ) : deep?.loading ? <p className="mt-2 text-sm text-mauve">checking…</p> : null}
        <p className="mt-3 text-xs text-mauve">Simulated, and labelled wherever people see them: member UPI payouts (SIMULATED PAYOUT), IVR calls (SIMULATED CALL), buyer payments (TEST MODE), demo autopilot replies (AUTOPILOT). Bank, Jeevika and federation records are not integrated.</p>
      </Card>
    </div>
  );
}

export default function Settings() {
  const { show, node } = useToast();
  return (
    <div className="space-y-5">
      {node}
      <PageTitle hi="सेटिंग" en="Group settings, product library, demo controls" />
      <GroupSettings toast={show} />
      <Products toast={show} />
      <Demo toast={show} />
    </div>
  );
}
