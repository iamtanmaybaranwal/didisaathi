import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApprovalCard } from "./Approvals";
import Icon from "../components/Icon";
import { BurnUp, Card, Empty, ErrorBox, Loading, PageTitle, Progress, RiskBadge, SimLabel, StageStepper, useToast } from "../components/ui";
import { post } from "../lib/api";
import { hiDate, inr, SUBSTAGE, time } from "../lib/format";
import { useApi } from "../lib/useApi";

function Costing({ c }: { c: any }) {
  if (!c) return <Empty hi="दाम अभी नहीं बना" en="Not priced yet" />;
  const parts = [
    { hi: "सामान", en: "Material", v: c.material_paise, cls: "bg-pink-300" },
    { hi: "मज़दूरी", en: "Labour", v: c.labour_paise, cls: "bg-pink-500" },
    { hi: "ख़र्च", en: "Overhead", v: c.overhead_paise, cls: "bg-rose-300" },
    { hi: "मार्जिन", en: "Margin", v: c.margin_paise, cls: "bg-fuchsia-500" },
  ];
  return (
    <div>
      <div className="flex flex-wrap items-end gap-6">
        <div>
          <p className="text-xs font-semibold text-mauve">पहले · Old price</p>
          <p className="font-display text-2xl font-bold text-rose-400 line-through">{inr(c.old_price_paise)}</p>
        </div>
        <div className="text-2xl text-pink-300">→</div>
        <div>
          <p className="text-xs font-semibold text-mauve">सही दाम · Fair price</p>
          <p className="font-display text-4xl font-bold text-pink-700">{inr(c.price_paise)}</p>
        </div>
        {c.gap_pct != null ? <span className="chip bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200">+{c.gap_pct}%</span> : null}
      </div>
      {c.old_below_cost ? (
        <p className="hi mt-2 rounded-2xl bg-rose-50 px-3 py-2 text-sm font-semibold text-rose-700 ring-1 ring-rose-200">
          आप घाटे में बेच रही थीं · old price was {inr(c.old_loss_per_piece_paise)} below cost per piece
        </p>
      ) : null}
      <div className="mt-4 flex h-4 overflow-hidden rounded-full">
        {parts.map((p) => <div key={p.en} className={p.cls} style={{ width: `${(100 * Math.max(0, p.v)) / c.price_paise}%` }} title={p.en} />)}
      </div>
      <div className="mt-2 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
        {parts.map((p) => (
          <div key={p.en}><span className={`mr-1 inline-block h-2.5 w-2.5 rounded-full ${p.cls}`} /><span className="hi font-semibold">{p.hi}</span> {inr(p.v)}<span className="en">{p.en}</span></div>
        ))}
      </div>
      <p className="mt-3 rounded-xl bg-pink-50 p-2 font-mono text-[11px] text-mauve">
        cost = {inr(c.material_paise)} + {c.minutes_per_piece} min × {inr(c.wage_per_hour_paise)}/h ÷ 60 + {inr(c.overhead_paise)} = {inr(c.cost_paise)} ;
        price = ceil(cost × (1 + {c.target_margin_pct}%)) = {inr(c.fair_price_paise)} {c.price_paise !== c.fair_price_paise ? `→ agreed ${inr(c.price_paise)}` : ""}
      </p>
    </div>
  );
}

function SplitTable({ o, onSaved }: { o: any; onSaved: (msg: string, tone?: "ok" | "err") => void }) {
  const editable = o.stage === "allocating" && ["awaiting_split_approval", "split_rejected"].includes(o.substage);
  const [edits, setEdits] = useState<Record<string, number>>({});
  useEffect(() => setEdits({}), [o.substage]);
  const rows = o.allocations.filter((a: any) => a.status !== "declined" || a.qty_done > 0);
  const total = rows.reduce((s: number, a: any) => s + (edits[a.member_id] ?? a.qty_assigned), 0);
  const save = async () => {
    try {
      await post(`/api/orders/${o.id}/events`, { action: "edit_split", payload: { lines: Object.entries(edits).map(([member_id, qty]) => ({ member_id, qty })) } });
      onSaved("बदलाव भेजा · split updated, leader asked again");
    } catch (e: any) {
      onSaved(e.message, "err");
    }
  };
  if (!rows.length) return <Empty hi="बँटवारा अभी नहीं बना" en="Split not planned yet" />;
  return (
    <div>
      <div className="scroll-thin overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-mauve">
            <tr><th className="py-2">दीदी · Didi</th><th>हिस्सा · Pieces</th><th>रोज़ · Daily</th><th className="min-w-[140px]">बने · Done</th><th>भरोसा · Rel.</th><th>स्थिति · Status</th></tr>
          </thead>
          <tbody className="divide-y divide-pink-100">
            {rows.map((a: any) => (
              <tr key={a.id}>
                <td className="py-2"><span className="hi font-semibold">{a.name}</span><span className="en">{a.name_en}{a.channel === "whatsapp" ? " · WhatsApp" : a.channel === "ivr" ? " · IVR" : ""}</span></td>
                <td>
                  {editable ? (
                    <input type="number" min={0} className="input !w-20 !py-1" value={edits[a.member_id] ?? a.qty_assigned}
                      onChange={(e) => setEdits({ ...edits, [a.member_id]: Math.max(0, parseInt(e.target.value || "0", 10)) })} />
                  ) : <b>{a.qty_assigned}</b>}
                </td>
                <td>{a.daily_target}</td>
                <td><div className="flex items-center gap-2"><Progress value={a.qty_done} max={a.qty_assigned || 1} /><span className="text-xs">{a.qty_done}</span></div></td>
                <td>{Math.round((a.reliability ?? 0) * 100)}%</td>
                <td className="space-x-1">
                  <span className="chip bg-pink-50 text-pink-700">{a.status}</span>
                  {a.rework_pending ? <span className="chip bg-amber-100 text-amber-800">rework</span> : null}
                  {!a.available ? <span className="chip bg-gray-100 text-gray-600">unavailable</span> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable ? (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <span className={`text-sm font-semibold ${total === o.qty ? "text-emerald-700" : "text-amber-700"}`}>कुल · Total {total} / {o.qty}</span>
          <button className="btn-primary" disabled={!Object.keys(edits).length} onClick={save}>बदलाव भेजें · Save edits</button>
          <span className="text-xs text-mauve">Other lines rebalance automatically so the total stays {o.qty}.</span>
        </div>
      ) : null}
    </div>
  );
}

function Dispatch({ o, toast }: { o: any; toast: (m: string, t?: "ok" | "err") => void }) {
  const [acc, setAcc] = useState<Record<string, number>>({});
  if (!["in_production", "dispatch"].includes(o.stage) || o.substage === "dispatched") return null;
  const rows = o.allocations.filter((a: any) => a.qty_done > 0);
  const go = async () => {
    try {
      await post(`/api/orders/${o.id}/events`, { action: "mark_dispatched", payload: { accepted: acc } });
      toast("माल भेजा, बिल बना · dispatched, invoice + payment link sent");
    } catch (e: any) {
      toast(e.message, "err");
    }
  };
  return (
    <Card title="माल भेजना" en="Dispatch: leader confirms accepted pieces per didi">
      <div className="grid gap-2 sm:grid-cols-3">
        {rows.map((a: any) => (
          <label key={a.id} className="flex items-center justify-between gap-2 rounded-2xl bg-pink-50/60 px-3 py-2 text-sm">
            <span className="hi font-semibold">{a.name}</span>
            <input type="number" min={0} max={a.qty_done} className="input !w-20 !py-1" value={acc[a.id] ?? a.qty_done}
              onChange={(e) => setAcc({ ...acc, [a.id]: Math.min(a.qty_done, Math.max(0, parseInt(e.target.value || "0", 10))) })} />
          </label>
        ))}
      </div>
      <button className="btn-primary mt-3" onClick={go} disabled={!rows.length}>भेजें और बिल बनाएँ · Dispatch & invoice</button>
    </Card>
  );
}

export default function OrderDetail() {
  const { id } = useParams();
  const { data: o, error, loading } = useApi<any>(`/api/orders/${id}`);
  const { show, node } = useToast();
  if (loading && !o) return <Loading />;
  if (!o) return <ErrorBox error={error ?? "not found"} />;
  const pending = o.approvals.filter((a: any) => a.status === "pending");
  const pay = o.payments?.[0];
  const qcRate = async (qc_id: string, stars: number) => {
    try {
      await post(`/api/orders/${o.id}/events`, { action: "qc_decision", payload: { qc_id, stars } });
      show(stars <= 2 ? `${stars} ★ · दोबारा बनवाने को कहा · rework requested` : `${stars} ★ दिए · rated`);
    } catch (e: any) {
      show(e.message, "err");
    }
  };
  const markPaid = async () => {
    try {
      await post(`/api/payments/${pay.id}/mock-pay`);
      show("TEST MODE payment received");
    } catch (e: any) {
      show(e.message, "err");
    }
  };
  return (
    <div className="space-y-5">
      {node}
      <PageTitle hi={`${o.qty ?? "?"} ${o.product?.name_hi_plural ?? "ऑर्डर"}`} en={`${o.buyer?.name} · due ${hiDate(o.deadline)}${o.original_deadline && o.deadline !== o.original_deadline ? ` (was ${hiDate(o.original_deadline)})` : ""} · ${o.id}`}
        right={
          <div className="flex flex-wrap gap-2">
            <Link to={`/trace/${o.id}`} className="btn-soft"><Icon name="activity" size={16} /> Agent trace</Link>
            {["payout", "closed"].includes(o.stage) ? <Link to={`/orders/${o.id}/payout`} className="btn-primary">Payout</Link> : null}
          </div>
        } />
      <Card>
        <StageStepper stage={o.stage} />
        <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
          <span className="font-semibold text-rose-ink">{SUBSTAGE[o.substage] ?? o.substage}</span>
          {o.stage === "in_production" ? <RiskBadge risk={o.risk} /> : null}
          <span className="ml-auto font-bold text-pink-700">{o.done}/{o.qty} · {o.pct}%</span>
        </div>
      </Card>

      {pending.length ? (
        <div className="grid gap-4 md:grid-cols-2">{pending.map((a: any) => <ApprovalCard key={a.id} a={a} toast={show} compact />)}</div>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="सही दाम" en="Fair price, with the formula"><Costing c={o.costing} /></Card>
        <Card title="योजना बनाम काम" en="Planned vs done (burn-up)"><BurnUp data={o.burnup} qty={o.qty ?? 0} /></Card>
      </div>

      <Card title="काम का बँटवारा" en="Work split by capacity × reliability"><SplitTable o={o} onSaved={show} /></Card>

      <Dispatch o={o} toast={show} />

      {pay ? (
        <Card title="भुगतान" en="Buyer payment" right={<SimLabel>TEST MODE · असली पैसा नहीं</SimLabel>}>
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span className="font-display text-2xl font-bold">{inr(pay.amount_paise)}</span>
            <span className={`chip ${pay.status === "paid" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}>{pay.status}</span>
            <span className="text-mauve">{pay.provider}</span>
            <a className="btn-soft" href={pay.link_url} target="_blank" rel="noreferrer">Open payment link ↗</a>
            {o.invoice_url ? <a className="btn-soft" href={o.invoice_url} target="_blank" rel="noreferrer"><Icon name="file" size={15} /> Invoice PDF</a> : null}
            {pay.status !== "paid" && pay.provider === "mock" ? <button className="btn-primary" onClick={markPaid}>Simulate buyer pays</button> : null}
          </div>
        </Card>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="फ़ोटो जाँच" en="Quality check queue · AI suggests, leader decides">
          {!o.qc.length ? <Empty hi="अभी कोई फ़ोटो नहीं" en="No photos yet" /> : (
            <ul className="space-y-3">
              {o.qc.map((q: any) => (
                <li key={q.id} className="flex gap-3 rounded-2xl bg-pink-50/50 p-2">
                  <a href={q.photo_url} target="_blank" rel="noreferrer"><img src={q.photo_url} alt="product" className="h-20 w-20 rounded-xl object-cover ring-1 ring-pink-200" /></a>
                  <div className="min-w-0 flex-1 text-sm">
                    <div className="flex flex-wrap items-center gap-1">
                      <span className="hi font-semibold">{q.name}</span>
                      <span className={`chip ${q.verdict === "pass" ? "bg-emerald-100 text-emerald-800" : q.verdict === "flag" ? "bg-rose-100 text-rose-800" : "bg-amber-100 text-amber-800"}`}>{q.verdict}</span>
                      {q.source === "simulated" ? <SimLabel>SIMULATED QC</SimLabel> : <span className="chip bg-pink-100 text-pink-700">AI सुझाव · {q.source}</span>}
                      {q.leader_stars ? <span className="chip bg-amber-100 text-amber-800 ring-1 ring-amber-300">{"★".repeat(q.leader_stars)}{"☆".repeat(5 - q.leader_stars)} लीडर</span> : null}
                      {q.leader_decision ? <span className="chip bg-white ring-1 ring-pink-200">leader: {q.leader_decision}</span> : null}
                    </div>
                    <p className="hi mt-1">{q.reason_hi}</p>
                    <p className="text-xs text-mauve">{(q.reasons || []).join("; ")}</p>
                    {!q.leader_decision ? (
                      <div className="mt-2">
                        <p className="hi mb-1 text-xs font-semibold text-rose-ink">स्टार दीजिए · Rate 1-5 (1-2 = rework)</p>
                        <div className="flex flex-wrap gap-1">
                          {[5, 4, 3, 2, 1].map((n) => (
                            <button key={n} className={`${n >= 3 ? "btn-soft" : "btn-primary"} !px-2.5 !py-1 !text-xs`} onClick={() => qcRate(q.id, n)}>
                              {n} ★{n <= 2 ? " दोबारा" : ""}
                            </button>
                          ))}
                        </div>
                      </div>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="बातचीत" en="Event timeline (every message, newest first)">
          <ul className="scroll-thin max-h-[420px] space-y-2 overflow-y-auto pr-1">
            {o.messages.map((m: any) => (
              <li key={m.id} className={`rounded-2xl px-3 py-2 text-sm ${m.direction === "out" ? "bg-white ring-1 ring-pink-100" : "bg-pink-100/70"}`}>
                <div className="flex flex-wrap items-center gap-1 text-[11px] text-mauve">
                  <b className="hi text-rose-ink">{m.direction === "out" ? `→ ${m.party_name}` : `${m.party_name} →`}</b>
                  <span>{time(m.at)}</span><span>· {m.channel}</span>
                  {m.intent ? <span className="chip bg-pink-50 text-pink-700">{m.intent}</span> : null}
                  {(m.labels || []).map((l: string) => <SimLabel key={l}>{l}</SimLabel>)}
                </div>
                <p className="hi mt-0.5">{m.transcript || m.text}</p>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}
