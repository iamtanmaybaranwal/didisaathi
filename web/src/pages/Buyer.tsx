import { useEffect, useState } from "react";
import Icon from "../components/Icon";
import { Card, Empty, PageTitle, Progress, SimLabel, useToast } from "../components/ui";
import { post } from "../lib/api";
import { hiDate, inr } from "../lib/format";
import { useApi } from "../lib/useApi";

export default function Buyer() {
  const { data: buyers } = useApi<any[]>("/api/buyers", { live: false });
  const { data: products } = useApi<any[]>("/api/products", { live: false });
  const [buyerId, setBuyerId] = useState("");
  useEffect(() => {
    if (!buyerId && buyers?.length) setBuyerId(buyers[0].id);
  }, [buyers, buyerId]);
  const { data: orders } = useApi<any[]>(buyerId ? `/api/buyer/orders?buyer_id=${buyerId}` : null);
  const { show, node } = useToast();
  const soon = new Date(Date.now() + 10 * 864e5).toISOString().slice(0, 10);
  const [form, setForm] = useState({ product_id: "", qty: 500, deadline: soon, delivery_place: "Boring Road, Patna" });
  const [counter, setCounter] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const place = async () => {
    setBusy(true);
    try {
      await post("/api/orders", { ...form, product_id: form.product_id || products?.[0]?.id, buyer_id: buyerId });
      show("ऑर्डर भेजा · order placed. The leader will be asked to approve the price.");
    } catch (e: any) {
      show(e.message, "err");
    } finally {
      setBusy(false);
    }
  };
  const reply = async (id: string, action: string, price?: string) => {
    try {
      await post(`/api/buyer/orders/${id}/reply`, { action, price_rupees: price ? parseFloat(price) : undefined });
      show("भेज दिया · sent");
    } catch (e: any) {
      show(e.message, "err");
    }
  };
  return (
    <div className="space-y-5">
      {node}
      <PageTitle hi="ख़रीदार का पेज" en="Buyer page: place a bulk order, accept the quote, pay in TEST MODE. Buyers see the group, never a didi's name or phone."
        right={
          <select className="input !w-auto" value={buyerId} onChange={(e) => setBuyerId(e.target.value)}>
            {(buyers ?? []).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
        } />
      <div className="grid gap-5 lg:grid-cols-[380px_1fr]">
        <Card title="नया ऑर्डर" en="New bulk order">
          <div className="space-y-3">
            <label className="block"><span className="label">सामान · Product</span>
              <select className="input" value={form.product_id} onChange={(e) => setForm({ ...form, product_id: e.target.value })}>
                {(products ?? []).map((p) => <option key={p.id} value={p.id}>{p.name_hi} · {p.name_en}</option>)}
              </select>
            </label>
            <label className="block"><span className="label">कितने पीस · Quantity</span>
              <input className="input" type="number" min={1} value={form.qty} onChange={(e) => setForm({ ...form, qty: parseInt(e.target.value || "0", 10) })} />
            </label>
            <label className="block"><span className="label">कब तक · Deadline</span>
              <input className="input" type="date" value={form.deadline} onChange={(e) => setForm({ ...form, deadline: e.target.value })} />
            </label>
            <label className="block"><span className="label">डिलीवरी · Delivery place</span>
              <input className="input" value={form.delivery_place} onChange={(e) => setForm({ ...form, delivery_place: e.target.value })} />
            </label>
            <button className="btn-primary w-full" disabled={busy || !buyerId} onClick={place}>ऑर्डर भेजें · Place order</button>
            <p className="text-xs text-mauve">Or send a WhatsApp/voice message like “500 कपड़े के थैले चाहिए, 10 दिन में” from the buyer phone.</p>
          </div>
        </Card>
        <Card title="आपके ऑर्डर" en="Your orders">
          {!orders?.length ? <Empty hi="अभी कोई ऑर्डर नहीं" en="No orders yet" /> : (
            <div className="space-y-3">
              {orders.map((o) => (
                <div key={o.id} className="rounded-2xl bg-pink-50/60 p-4 ring-1 ring-pink-100">
                  <div className="flex flex-wrap items-center gap-2">
                    <b className="hi">{o.qty} {o.product}</b><span className="text-xs text-mauve">{o.group} · {hiDate(o.deadline)} तक</span>
                    <span className="chip ml-auto bg-white text-pink-700 ring-1 ring-pink-200">{o.stage}</span>
                  </div>
                  <div className="mt-2 flex items-center gap-2"><Progress value={o.pct} max={100} /><span className="text-xs font-bold">{o.pct}%</span></div>
                  {o.price_paise ? <p className="mt-2 text-sm">दाम · Price: <b>{inr(o.price_paise)}</b>/piece · total {inr(o.price_paise * o.qty)}</p> : <p className="mt-2 text-sm text-mauve">Price being prepared…</p>}
                  {o.waiting_for_you ? (
                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <span className="chip bg-amber-100 text-amber-800">waiting for you: {o.waiting_for_you.kind}</span>
                      <button className="btn-primary !py-1.5" onClick={() => reply(o.id, "accept")}>हाँ · Accept</button>
                      <button className="btn-danger !py-1.5" onClick={() => reply(o.id, "decline")}>नहीं · Decline</button>
                      {o.waiting_for_you.kind === "buyer_quote" ? (
                        <span className="flex items-center gap-1">
                          <input className="input !w-24 !py-1.5" placeholder="₹/piece" value={counter[o.id] ?? ""} onChange={(e) => setCounter({ ...counter, [o.id]: e.target.value })} />
                          <button className="btn-soft !py-1.5" disabled={!counter[o.id]} onClick={() => reply(o.id, "counter", counter[o.id])}>Counter-offer</button>
                        </span>
                      ) : null}
                    </div>
                  ) : null}
                  {o.payment ? (
                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <SimLabel>TEST MODE · असली पैसा नहीं</SimLabel>
                      <span className="text-sm font-semibold">{inr(o.payment.amount_paise)} · {o.payment.status}</span>
                      {o.payment.status !== "paid" ? <a className="btn-primary !py-1.5" href={o.payment.link_url} target="_blank" rel="noreferrer">Pay (test) ↗</a> : null}
                      {o.invoice_url ? <a className="btn-soft !py-1.5" href={o.invoice_url} target="_blank" rel="noreferrer"><Icon name="file" size={15} /> Invoice</a> : null}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
