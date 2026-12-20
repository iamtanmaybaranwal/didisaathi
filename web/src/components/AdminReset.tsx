import { useState } from "react";
import { getActor, post, setActor } from "../lib/api";
import Icon from "./Icon";

// Admin-only "start fresh": wipes all chats, orders and approvals after the admin password is checked by the server.
export default function AdminReset({ onDone, toast, className = "" }: {
  onDone?: () => void;
  toast: (m: string, t?: "ok" | "err") => void;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const [pw, setPw] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const close = () => {
    setOpen(false);
    setPw("");
    setErr(null);
  };
  const submit = async () => {
    if (!pw) return;
    setBusy(true);
    setErr(null);
    try {
      await post("/api/admin/reset", undefined, { "X-Admin-Password": pw });
      // people and operators get new ids: an old operator/member view would no longer be valid
      if (/^(operator|member|buyer):/.test(getActor())) setActor("leader");
      close();
      toast("सब साफ़ · everything cleared, start a new order from the buyer phone");
      onDone?.();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <button className={`btn-danger !py-1.5 ${className}`} onClick={() => setOpen(true)} title="Admin: clear all chats and orders">
        <Icon name="eraser" size={16} /> नया शुरू करें · Start fresh
      </button>
      {open ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-rose-ink/40 p-4" onClick={close}>
          <form className="card pop w-full max-w-sm p-5" onClick={(e) => e.stopPropagation()}
            onSubmit={(e) => { e.preventDefault(); submit(); }}>
            <h2 className="hi text-lg font-bold text-rose-ink">सब कुछ साफ़ करें?</h2>
            <p className="mt-1 text-sm text-mauve">
              Clears every chat, order, approval and payout, and reloads the demo group. Only the admin can do this.
            </p>
            <label className="label mt-4" htmlFor="admin-pw">एडमिन पासवर्ड · Admin password</label>
            <input id="admin-pw" type="password" autoComplete="current-password" autoFocus className="input"
              value={pw} onChange={(e) => setPw(e.target.value)} />
            {err ? <p className="mt-2 flex items-center gap-1.5 text-sm font-semibold text-rose-700"><Icon name="alert" size={15} /> {err}</p> : null}
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" className="btn-soft" onClick={close}>रद्द · Cancel</button>
              <button type="submit" className="btn-primary" disabled={busy || !pw}>{busy ? "…" : "साफ़ करें · Clear all"}</button>
            </div>
          </form>
        </div>
      ) : null}
    </>
  );
}
