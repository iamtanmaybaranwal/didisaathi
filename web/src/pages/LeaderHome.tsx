import { Link } from "react-router-dom";
import Icon from "../components/Icon";
import { Card, Empty, ErrorBox, Loading, PageTitle, Progress, RiskBadge, StageChip, Stat } from "../components/ui";
import { hiDate, inr, SUBSTAGE } from "../lib/format";
import { useApi } from "../lib/useApi";

export default function LeaderHome() {
  const { data: group } = useApi<any>("/api/group");
  const { data: orders, error, loading } = useApi<any[]>("/api/orders");
  const { data: history } = useApi<any[]>("/api/orders?include_history=true");
  const { data: approvals } = useApi<any[]>("/api/approvals?status=pending");

  const active = (orders ?? []).filter((o) => !["closed", "cancelled"].includes(o.stage));
  const done = (orders ?? []).filter((o) => o.stage === "closed");
  const past = (history ?? []).filter((o) => o.is_demo_history);
  const gain = (orders ?? []).reduce((sum, o) => {
    const old = o.product?.old_price_paise ?? 0;
    return o.quoted_price_paise && o.qty && !["cancelled", "intake"].includes(o.stage) ? sum + (o.quoted_price_paise - old) * o.qty : sum;
  }, 0);

  return (
    <div className="space-y-6">
      <PageTitle hi={`नमस्ते ${group?.leader?.name ?? ""} दीदी`} en={`${group?.name ?? ""} · ${group?.village ?? ""}, ${group?.district ?? ""}`}
        right={<Link to="/buyer" className="btn-primary">＋ नया ऑर्डर · New order</Link>} />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="चालू ऑर्डर" en="Active orders" value={active.length} />
        <Stat label="मंज़ूरी बाकी" en="Waiting for your हाँ" value={approvals?.length ?? 0} tone="amber"
          hint={approvals?.length ? <Link className="font-semibold text-pink-700 underline" to="/approvals">देखिए · open</Link> : "सब साफ़ · all clear"} />
        <Stat label="सही दाम से फ़ायदा" en="Extra earned via fair price" value={inr(gain)} tone="green" hint="vs. the old price" />
        <Stat label="समूह फंड" en="Group fund" value={inr(group?.group_fund_paise ?? 0)} tone="violet" />
      </div>

      <Card title="चालू ऑर्डर" en="Active orders">
        {loading ? <Loading /> : <ErrorBox error={error} />}
        {!loading && !active.length ? (
          <Empty hi="अभी कोई चालू ऑर्डर नहीं। ख़रीदार के फ़ोन से ऑर्डर भेजिए।" en="No active order. Send one from the buyer phone in the Simulator, or the Buyer page." />
        ) : null}
        <div className="grid gap-3 md:grid-cols-2">
          {active.map((o) => (
            <Link key={o.id} to={`/orders/${o.id}`} className="pop group rounded-3xl bg-gradient-to-br from-white to-pink-50 p-4 ring-1 ring-pink-100 transition hover:ring-pink-300">
              <div className="flex flex-wrap items-center gap-2">
                <StageChip stage={o.stage} />
                {o.stage === "in_production" ? <RiskBadge risk={o.risk} /> : null}
                {o.pending_approvals ? <span className="chip bg-amber-100 text-amber-800"><Icon name="clock" size={12} /> {o.pending_approvals} मंज़ूरी</span> : null}
              </div>
              <p className="hi mt-2 text-lg font-bold text-rose-ink">{o.qty ?? "?"} {o.product?.name_hi_plural ?? "…"}</p>
              <p className="text-sm text-mauve">{o.buyer?.name} · {hiDate(o.deadline)} तक · {o.quoted_price_paise ? `${inr(o.quoted_price_paise)}/पीस` : "दाम बाकी"}</p>
              <p className="mt-1 text-xs text-mauve/80">{SUBSTAGE[o.substage] ?? ""}</p>
              <div className="mt-3 flex items-center gap-3">
                <Progress value={o.done} max={o.qty || 1} />
                <span className="text-sm font-bold text-pink-700">{o.pct}%</span>
              </div>
            </Link>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 md:grid-cols-2">
        <Card title="पूरे हुए ऑर्डर" en="Closed with Didi Saathi">
          {!done.length ? <Empty hi="अभी कोई नहीं" en="None yet" /> : (
            <ul className="divide-y divide-pink-100">
              {done.map((o) => (
                <li key={o.id} className="flex items-center justify-between py-2">
                  <Link to={`/orders/${o.id}`} className="hi font-semibold text-pink-700 hover:underline">{o.qty} {o.product?.name_hi_plural}</Link>
                  <span className="text-sm text-mauve">{inr(o.quoted_price_paise)}/पीस</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="पहले के ऑर्डर (नोटबुक से)" en="Before Didi Saathi: priced by guesswork">
          <ul className="divide-y divide-pink-100">
            {past.map((o) => (
              <li key={o.id} className="flex items-center justify-between py-2 text-sm">
                <span className="hi">{o.qty} {o.product?.name_hi_plural} · {hiDate(o.created_at)}</span>
                <span className="chip bg-rose-50 text-rose-700 ring-1 ring-rose-200">{inr(o.quoted_price_paise)}/पीस · below cost</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-mauve">Old price ₹55 vs real cost ₹67 per bag: the group lost money on every piece.</p>
        </Card>
      </div>
    </div>
  );
}
