import { Link, useParams } from "react-router-dom";
import { ApprovalCard } from "./Approvals";
import { Card, Empty, ErrorBox, Loading, PageTitle, SimLabel, useToast } from "../components/ui";
import { post } from "../lib/api";
import { inr } from "../lib/format";
import { useApi } from "../lib/useApi";

export default function Payout() {
  const { id } = useParams();
  const { data: o, error, loading } = useApi<any>(`/api/orders/${id}`);
  const { show, node } = useToast();
  if (loading && !o) return <Loading />;
  if (!o) return <ErrorBox error={error} />;
  const p = o.plan?.payout;
  const apr = [...o.approvals].reverse().find((a: any) => a.type === "payout");
  const paidLines = o.payout_lines.filter((l: any) => l.kind === "member");
  const run = async () => {
    try {
      await post(`/api/orders/${o.id}/events`, { action: "run_payouts" });
      show("SIMULATED payouts sent");
    } catch (e: any) {
      show(e.message, "err");
    }
  };
  return (
    <div className="space-y-5">
      {node}
      <PageTitle hi="पैसे का बँटवारा" en={`Payout for ${o.qty} ${o.product?.name_en ?? ""} · computed in Python, approved by the group`}
        right={<Link to={`/orders/${o.id}`} className="btn-soft">← order</Link>} />
      {!p ? <Card><Empty hi="भुगतान आने के बाद बँटवारा बनेगा" en="The split is computed after the buyer pays" /></Card> : (
        <>
          <Card title="फ़ॉर्मूला" en="Formula">
            <div className="grid gap-3 sm:grid-cols-5">
              {[["P", "ख़रीदार से मिला", "Received", p.P], ["M", "सामान", "Material", p.M], ["E", "ख़र्च", "Expenses", p.E], ["F", "समूह फंड", `Group fund ${Math.round(parseFloat(p.group_fund_pct) * 100)}%`, p.F], ["L", "दीदियों में बँटेगा", "Labour pool", p.L]].map(([k, hi, en, v]) => (
                <div key={k as string} className={`rounded-2xl p-3 ${k === "L" ? "bg-pink-600 text-white" : "bg-pink-50"}`}>
                  <p className="font-mono text-xs opacity-80">{k}</p>
                  <p className="hi text-xs font-semibold">{hi}</p>
                  <p className="font-display text-xl font-bold">{inr(v as number)}</p>
                  <p className="text-[10px] opacity-80">{en}</p>
                </div>
              ))}
            </div>
            <p className="mt-3 rounded-xl bg-pink-50 p-2 font-mono text-xs">L = P − M − E − F ; s<sub>i</sub> = L × (n<sub>i</sub> × t) ÷ Σ(n<sub>j</sub> × t) · {inr(p.rate_per_piece_paise, "always")} per accepted piece · shares sum to L to the paisa</p>
          </Card>
          <Card title="हर दीदी का हिस्सा" en="Each didi's share" right={<SimLabel>SIMULATED PAYOUT</SimLabel>}>
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-mauve"><tr><th className="py-2">दीदी</th><th>पास पीस · n</th><th>हिस्सा · share</th><th>Txn</th></tr></thead>
              <tbody className="divide-y divide-pink-100">
                {p.lines.map((l: any) => {
                  const paid = paidLines.find((x: any) => x.member_id === l.member_id);
                  return (
                    <tr key={l.member_id}>
                      <td className="hi py-2 font-semibold">{l.name}</td><td>{l.pieces}</td><td className="font-bold text-pink-700">{inr(l.amount_paise, "always")}</td>
                      <td className="font-mono text-[11px]">{paid ? paid.txn_ref : "—"}</td>
                    </tr>
                  );
                })}
                <tr className="font-bold"><td className="py-2">कुल · Total</td><td>{p.total_pieces}</td><td>{inr(p.lines.reduce((s: number, l: any) => s + l.amount_paise, 0), "always")}</td><td /></tr>
              </tbody>
            </table>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button className="btn-primary" disabled={apr?.status !== "approved" || paidLines.length > 0} onClick={run}>
                Run SIMULATED payouts
              </button>
              <span className="text-xs text-mauve">{paidLines.length ? "Paid ✓ (agent ran them after quorum)" : apr?.status === "approved" ? "Approved: ready" : "Enabled only after the group approves"}</span>
            </div>
          </Card>
          {apr ? <ApprovalCard a={apr} toast={show} /> : null}
        </>
      )}
    </div>
  );
}
