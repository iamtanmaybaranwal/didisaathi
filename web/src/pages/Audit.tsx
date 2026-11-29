import { useState } from "react";
import Icon from "../components/Icon";
import { Card, ErrorBox, Json, Loading, PageTitle } from "../components/ui";
import { post } from "../lib/api";
import { dt } from "../lib/format";
import { useApi } from "../lib/useApi";

export default function Audit() {
  const [q, setQ] = useState("");
  const [actorKind, setActorKind] = useState("");
  const path = `/api/audit?limit=400${q ? `&action=${encodeURIComponent(q)}` : ""}${actorKind ? `&actor_kind=${actorKind}` : ""}`;
  const { data, error, loading } = useApi<any>(path);
  const [verify, setVerify] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      setVerify(await post("/api/audit/verify"));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-4">
      <PageTitle hi="ऑडिट लॉग" en="Append-only and hash-chained: hash = sha256(prev_hash + entry). Change one row and verification points at it."
        right={<button className="btn-primary" disabled={busy} onClick={run}><Icon name="link" size={16} /> Verify chain</button>} />
      {verify ? (
        <div className={`card p-4 text-sm font-semibold ${verify.ok ? "text-emerald-700" : "text-rose-700"}`}>
          {verify.ok ? `✓ Chain intact · ${verify.checked} entries · head ${verify.head?.slice(0, 16)}…` : `✗ Broken at entry #${verify.broken_at}: ${verify.reason}`}
        </div>
      ) : null}
      <Card>
        <div className="mb-3 flex flex-wrap gap-2">
          <input className="input !w-64" placeholder="filter action (e.g. payout, vote, message)" value={q} onChange={(e) => setQ(e.target.value)} />
          <select className="input !w-auto" value={actorKind} onChange={(e) => setActorKind(e.target.value)}>
            <option value="">all actors</option>
            {["agent", "leader", "member", "buyer", "operator", "system"].map((a) => <option key={a}>{a}</option>)}
          </select>
          <span className="self-center text-xs text-mauve">{data?.total ?? 0} entries in total</span>
        </div>
        {loading && !data ? <Loading /> : <ErrorBox error={error} />}
        <div className="scroll-thin max-h-[70vh] overflow-y-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-white text-left text-xs text-mauve"><tr><th className="py-2">#</th><th>When</th><th>Actor</th><th>Action</th><th>Entity</th><th>Hash</th></tr></thead>
            <tbody className="divide-y divide-pink-100">
              {(data?.entries ?? []).map((r: any) => (
                <tr key={r.id} className={`align-top ${verify && verify.broken_at === r.id ? "bg-rose-50" : ""}`}>
                  <td className="py-1.5 font-mono text-xs">{r.id}</td>
                  <td className="whitespace-nowrap text-xs">{dt(r.at)}</td>
                  <td><span className="chip bg-pink-50 text-pink-700">{r.actor}</span></td>
                  <td className="font-mono text-xs">{r.action}<Json value={r.data} /></td>
                  <td className="text-xs">{r.entity}<br /><span className="font-mono text-[10px] text-mauve">{r.entity_id}</span></td>
                  <td className="font-mono text-[10px] text-mauve">{r.hash.slice(0, 10)}…<br />← {r.prev_hash.slice(0, 10)}…</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
