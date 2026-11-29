import { useState } from "react";
import { Link } from "react-router-dom";
import Icon from "../components/Icon";
import { Card, Empty, ErrorBox, Loading, PageTitle, useToast } from "../components/ui";
import { post } from "../lib/api";
import { APPROVAL_LABEL, dt, hiDate, inr } from "../lib/format";
import { useApi } from "../lib/useApi";

function Summary({ a }: { a: any }) {
  const p = a.payload || {};
  if (a.type === "quote" && p.kind === "counter") {
    return <p className="text-sm">Buyer offers <b>{inr(p.offer_paise)}</b>/piece · margin <b className={p.margin_pct < 0 ? "text-rose-700" : ""}>{p.margin_pct}%</b> over cost {inr(p.cost_paise)}</p>;
  }
  if (a.type === "quote") {
    const c = p.costing || {};
    return (
      <p className="text-sm">
        सामान {inr(c.material_paise)} + मज़दूरी {inr(c.labour_paise)} + ख़र्च {inr(c.overhead_paise)} + मार्जिन {inr(c.margin_paise)} = <b className="text-pink-700">{inr(c.price_paise)}/पीस</b>
        {c.old_below_cost ? <span className="hi ml-1 font-semibold text-rose-700">(पहले {inr(c.old_price_paise)}: घाटा)</span> : null}
      </p>
    );
  }
  if (a.type === "split") {
    return (
      <div className="text-sm">
        <p className="mb-1">{(p.lines || []).length} didis · {p.working_days} working days {p.feasible === false ? <span className="font-semibold text-amber-700">· needs {p.extra_days_needed} more days</span> : null}</p>
        <div className="flex flex-wrap gap-1">
          {(p.lines || []).map((l: any) => <span key={l.member_id} className="chip bg-pink-50 text-pink-800 ring-1 ring-pink-100"><span className="hi">{l.name}</span> {l.qty} · {l.daily_target}/day</span>)}
        </div>
      </div>
    );
  }
  if (a.type === "extension") {
    return <p className="text-sm">{p.remaining} pieces left, {p.days_left} days → ask buyer for <b>{p.extra_days} more days</b> (new date {hiDate(p.new_deadline)})</p>;
  }
  if (a.type === "payout") {
    return (
      <div className="text-sm">
        <p className="font-mono text-xs">L = P − M − E − F = {inr(p.P)} − {inr(p.M)} − {inr(p.E)} − {inr(p.F)} = <b>{inr(p.L)}</b></p>
        <div className="mt-1 flex flex-wrap gap-1">{(p.lines || []).map((l: any) => <span key={l.member_id} className="chip bg-pink-50 text-pink-800">{l.name} {inr(l.amount_paise)}</span>)}</div>
      </div>
    );
  }
  return null;
}

export function ApprovalCard({ a, toast, compact = false }: { a: any; toast: (m: string, t?: "ok" | "err") => void; compact?: boolean }) {
  const [busy, setBusy] = useState(false);
  const label = APPROVAL_LABEL[a.type] ?? { hi: a.type, en: a.type };
  const vote = async (decision: "yes" | "no", member_id?: string) => {
    setBusy(true);
    try {
      await post(`/api/approvals/${a.id}/vote`, { decision, member_id });
      toast(decision === "yes" ? "हाँ दर्ज · approved vote recorded" : "नहीं दर्ज · rejected");
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setBusy(false);
    }
  };
  const t = a.tally || {};
  return (
    <div className="card pop border-l-4 border-pink-500 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="chip bg-pink-600 text-white">{label.en}</span>
        <span className="hi font-bold">{label.hi}</span>
        {!compact && a.order ? <Link to={`/orders/${a.order.id}`} className="text-xs font-semibold text-pink-700 underline">{a.order.qty} {a.order.product?.name_hi_plural} · {a.order.buyer?.name}</Link> : null}
        <span className="ml-auto text-xs text-mauve">{dt(a.created_at)}</span>
      </div>
      <div className="mt-2"><Summary a={a} /></div>
      <div className="mt-3 flex flex-wrap items-center gap-1 text-xs">
        {a.approvers.map((p: any) => (
          <span key={p.id} className={`chip ring-1 ${p.vote === "yes" ? "bg-emerald-50 text-emerald-700 ring-emerald-200" : p.vote === "no" ? "bg-rose-50 text-rose-700 ring-rose-200" : "bg-white text-mauve ring-pink-100"}`}>
            {p.is_leader ? <Icon name="crown" size={12} /> : null}{p.name} {p.vote === "yes" ? "✓" : p.vote === "no" ? "✗" : "…"}
          </span>
        ))}
      </div>
      {a.type === "payout" ? (
        <p className="mt-1 text-xs font-semibold text-mauve">Quorum: leader {t.leader === "yes" ? "✓" : "…"} + members {t.member_yes ?? 0}/{t.need_members ?? a.quorum?.members}</p>
      ) : null}
      {a.status === "pending" ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <button disabled={busy} className="btn-primary" onClick={() => vote("yes")}>हाँ · Approve (leader)</button>
          <button disabled={busy} className="btn-danger" onClick={() => vote("no")}>नहीं · Reject</button>
          {a.type === "payout" ? <span className="self-center text-xs text-mauve">Members vote from their phones (Simulator)</span> : null}
        </div>
      ) : <p className="mt-2 text-sm font-semibold">{a.status}</p>}
    </div>
  );
}

export default function Approvals() {
  const [tab, setTab] = useState<"pending" | "approved" | "rejected">("pending");
  const { data, error, loading } = useApi<any[]>(`/api/approvals?status=${tab}`);
  const { show, node } = useToast();
  return (
    <div className="space-y-4">
      {node}
      <PageTitle hi="मंज़ूरी" en="Approval gates: nothing involving money, legal commitment or personal data passes without a हाँ" />
      <div className="flex gap-2">
        {(["pending", "approved", "rejected"] as const).map((t) => (
          <button key={t} className={tab === t ? "btn-primary" : "btn-soft"} onClick={() => setTab(t)}>{t}</button>
        ))}
      </div>
      {loading ? <Loading /> : <ErrorBox error={error} />}
      {data && !data.length ? <Card><Empty hi="कुछ बाकी नहीं" en="Nothing here" /></Card> : null}
      <div className="grid gap-4 md:grid-cols-2">{(data ?? []).map((a) => <ApprovalCard key={a.id} a={a} toast={show} />)}</div>
    </div>
  );
}
