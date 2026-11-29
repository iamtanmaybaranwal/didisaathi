import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import Icon, { type IconName } from "../components/Icon";
import { Card, Empty, Json, Loading, PageTitle, StageChip } from "../components/ui";
import { time } from "../lib/format";
import { useApi } from "../lib/useApi";

const KIND: Record<string, { icon: IconName; cls: string; label: string }> = {
  event: { icon: "zap", cls: "bg-sky-50 text-sky-700 ring-sky-200", label: "event" },
  node: { icon: "diamond", cls: "bg-pink-600 text-white ring-pink-600", label: "node" },
  tool: { icon: "wrench", cls: "bg-white text-rose-ink ring-pink-200", label: "tool call" },
  message: { icon: "message", cls: "bg-pink-50 text-pink-700 ring-pink-200", label: "message" },
  plan: { icon: "map", cls: "bg-fuchsia-50 text-fuchsia-700 ring-fuchsia-200", label: "plan" },
  retry: { icon: "retry", cls: "bg-amber-50 text-amber-700 ring-amber-300", label: "retry" },
  fallback: { icon: "fallback", cls: "bg-orange-50 text-orange-700 ring-orange-300", label: "fallback" },
  error: { icon: "error", cls: "bg-rose-50 text-rose-700 ring-rose-300", label: "error" },
};

const GRAPH = ["intake", "quote", "capacity_check", "allocate", "track", "recover", "qc", "dispatch", "collect_payment", "payout", "close"];

function GraphStrip({ visited, current }: { visited: Set<string>; current?: string }) {
  return (
    <div className="scroll-thin flex items-center gap-1 overflow-x-auto pb-1">
      <span className="chip bg-sky-100 text-sky-800">route</span>
      {GRAPH.map((n, i) => (
        <span key={n} className="flex items-center gap-1">
          <span className="text-pink-300">{i === 0 ? "→" : "·"}</span>
          <span className={`chip ring-1 ${n === current ? "bg-pink-600 text-white ring-pink-600" : visited.has(n) ? "bg-pink-100 text-pink-800 ring-pink-200" : "bg-white text-mauve ring-pink-100"}`}>{n}</span>
        </span>
      ))}
    </div>
  );
}

export default function Trace() {
  const { id } = useParams();
  const nav = useNavigate();
  const { data: orders } = useApi<any[]>("/api/orders");
  const orderId = id ?? orders?.[0]?.id;
  const { data: rows, loading } = useApi<any[]>(orderId ? `/api/orders/${orderId}/trace` : null);
  const [kinds, setKinds] = useState<Set<string>>(new Set(Object.keys(KIND)));
  const [onlyIssues, setOnlyIssues] = useState(false);

  const runs = useMemo(() => {
    const out: { run: string; items: any[] }[] = [];
    for (const r of rows ?? []) {
      if (onlyIssues && !["retry", "fallback", "error"].includes(r.kind)) continue;
      if (!kinds.has(r.kind)) continue;
      const last = out[out.length - 1];
      if (last && last.run === r.run_id) last.items.push(r);
      else out.push({ run: r.run_id, items: [r] });
    }
    return out.reverse();
  }, [rows, kinds, onlyIssues]);
  const visited = new Set((rows ?? []).filter((r) => r.kind === "node").map((r) => r.name));
  const lastNode = [...(rows ?? [])].reverse().find((r) => r.kind === "node")?.name;
  const order = orders?.find((o) => o.id === orderId);
  const issues = (rows ?? []).filter((r) => ["retry", "fallback", "error"].includes(r.kind)).length;

  return (
    <div className="space-y-4">
      <PageTitle hi="एजेंट ट्रेस" en="What the agent saw, decided and did: event → node → tool calls → messages. Retries and fallbacks are highlighted."
        right={
          <select className="input !w-auto" value={orderId ?? ""} onChange={(e) => nav(`/trace/${e.target.value}`)}>
            {(orders ?? []).map((o) => <option key={o.id} value={o.id}>{o.qty} · {o.product?.name_en ?? "order"} · {o.stage} · {o.id.slice(-6)}</option>)}
          </select>
        } />
      {!orderId ? <Card><Empty hi="अभी कोई ऑर्डर नहीं" en="No order yet: send one from the buyer phone" /></Card> : null}
      {order ? (
        <Card>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <StageChip stage={order.stage} />
            <Link className="text-sm font-semibold text-pink-700 underline" to={`/orders/${order.id}`}>open order</Link>
            <span className="text-xs text-mauve">{rows?.length ?? 0} steps · {issues} retries/fallbacks/errors · one LangGraph thread per order</span>
          </div>
          <GraphStrip visited={visited} current={lastNode} />
        </Card>
      ) : null}
      <div className="flex flex-wrap items-center gap-1">
        {Object.entries(KIND).map(([k, v]) => (
          <button key={k} onClick={() => { const n = new Set(kinds); n.has(k) ? n.delete(k) : n.add(k); setKinds(n); }}
            className={`chip ring-1 ${kinds.has(k) ? v.cls : "bg-white text-gray-400 ring-gray-200"}`}><Icon name={v.icon} size={12} /> {v.label}</button>
        ))}
        <label className="ml-2 flex items-center gap-1 text-xs font-semibold text-mauve">
          <input type="checkbox" className="accent-pink-600" checked={onlyIssues} onChange={(e) => setOnlyIssues(e.target.checked)} /> only recovery steps
        </label>
      </div>
      {loading && !rows ? <Loading /> : null}
      <div className="space-y-3">
        {runs.map((g) => (
          <Card key={g.run + g.items[0].id} className="!p-3">
            <ol className="relative space-y-1.5 border-l-2 border-pink-100 pl-3">
              {g.items.map((r) => {
                const k = KIND[r.kind] ?? KIND.event;
                return (
                  <li key={r.id} className="pop">
                    <div className="flex flex-wrap items-center gap-1.5 text-sm">
                      <span className={`chip ring-1 ${k.cls}`}><Icon name={k.icon} size={12} /> {k.label}</span>
                      <b className="font-mono text-[13px]">{r.name}</b>
                      {r.status !== "ok" ? <span className="chip bg-amber-100 text-amber-800">{r.status}</span> : null}
                      <span className="ml-auto text-[11px] text-mauve">{time(r.at)}{r.duration_ms ? ` · ${r.duration_ms} ms` : ""}</span>
                    </div>
                    {r.kind === "message" ? <p className="hi ml-1 mt-0.5 text-sm text-rose-ink">“{r.output?.text}” <span className="text-xs text-mauve">→ {r.input?.to} ({r.output?.channel})</span></p> : null}
                    {r.kind !== "message" ? (
                      <div className="grid gap-1 md:grid-cols-2">
                        <Json value={r.input} />
                        <Json value={r.output} />
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ol>
          </Card>
        ))}
      </div>
    </div>
  );
}
