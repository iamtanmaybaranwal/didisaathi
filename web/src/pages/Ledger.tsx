import { useState } from "react";
import Icon from "../components/Icon";
import { Card, ErrorBox, Loading, PageTitle, Progress, SimLabel } from "../components/ui";
import { get } from "../lib/api";
import { hiDate, inr } from "../lib/format";
import { useApi } from "../lib/useApi";
import { playMessage, speakBrowser } from "../lib/voice";

function Statement({ id }: { id: string }) {
  const { data, error } = useApi<any>(`/api/members/${id}/statement`);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const play = async () => {
    try {
      const r = await get<any>(`/api/members/${id}/statement?format=audio`);
      if (r.audio_url) playMessage({ id: "", text: r.text, audio_url: r.audio_url, direction: "in" });
      else speakBrowser(r.text);
    } catch {
      speakBrowser(data.text);
    }
  };
  return (
    <div className="space-y-3 rounded-2xl bg-pink-50/60 p-3">
      <p className="hi flex items-start gap-2 rounded-xl bg-white p-3 text-sm ring-1 ring-pink-100"><Icon name="volume" size={16} className="mt-0.5 text-pink-600" /> “{data.text}”</p>
      <div className="flex flex-wrap gap-2">
        <button className="btn-primary !py-1.5" onClick={play}><Icon name="play" size={13} /> सुनाएँ · Play statement</button>
        <a className="btn-soft !py-1.5" href={`/api/members/${id}/statement?format=pdf`} target="_blank" rel="noreferrer"><Icon name="file" size={15} /> PDF</a>
      </div>
      {data.orders.length ? (
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-mauve"><tr><th>ऑर्डर</th><th>तारीख</th><th>पीस</th><th>हिस्सा</th><th>Txn</th></tr></thead>
          <tbody>{data.orders.map((o: any) => (
            <tr key={o.order_id + o.date} className="border-t border-pink-100">
              <td className="hi py-1">{o.product}</td><td>{hiDate(o.date)}</td><td>{o.pieces}</td><td className="font-semibold">{inr(o.amount_paise)}</td>
              <td className="font-mono text-[11px]">{o.txn_ref?.startsWith("SIMULATED") ? <SimLabel>{o.txn_ref}</SimLabel> : o.txn_ref}</td>
            </tr>
          ))}</tbody>
        </table>
      ) : null}
    </div>
  );
}

export default function Ledger() {
  const { data, error, loading } = useApi<any[]>("/api/members");
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="space-y-4">
      <PageTitle hi="हिसाब" en="Member ledger: every didi can hear her own record any time (“मेरा हिसाब”)" />
      {loading ? <Loading /> : <ErrorBox error={error} />}
      <Card>
        <div className="divide-y divide-pink-100">
          {(data ?? []).map((m) => (
            <div key={m.id} className="py-3">
              <button className="flex w-full flex-wrap items-center gap-3 text-left" onClick={() => setOpen(open === m.id ? null : m.id)}>
                <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-pink-400 to-rose-500 font-bold text-white">{m.role === "leader" ? <Icon name="crown" size={18} /> : m.name?.[0]}</span>
                <span className="min-w-[120px] flex-1">
                  <span className="hi block font-bold">{m.name}</span>
                  <span className="text-xs text-mauve">{m.name_en} · {m.channel}{!m.has_smartphone ? " · no smartphone" : ""}{!m.active ? " · left" : ""}</span>
                </span>
                <span className="w-28 text-xs text-mauve">रोज़ {m.daily_capacity} पीस<br />{m.orders} orders · {m.pieces} pcs</span>
                <span className="w-32"><span className="text-xs text-mauve">भरोसा {Math.round(m.reliability * 100)}%</span><Progress value={m.reliability * 100} max={100} /></span>
                <span className="w-24 text-right font-display text-lg font-bold text-pink-700">{inr(m.earned_paise)}</span>
              </button>
              {open === m.id ? <div className="mt-3"><Statement id={m.id} /></div> : null}
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
