import { useEffect, useRef, useState } from "react";
import Icon from "../components/Icon";
import { Card, PageTitle, useToast } from "../components/ui";
import { getActor, post, postForm } from "../lib/api";
import { speakBrowser } from "../lib/voice";
import { useApi } from "../lib/useApi";

const CONSENT = "दीदी साथी आपका नाम, फ़ोन नंबर और काम का हिसाब रखेगा, ताकि आपको सही पैसा मिले। ये जानकारी किसी ख़रीदार को नहीं दी जाएगी। मंज़ूर हो तो 'हाँ' बोलिए।";

export default function Operator() {
  const { data: ops } = useApi<any[]>("/api/operators");
  const { data: members } = useApi<any[]>("/api/members");
  const actor = getActor();
  const [opId, setOpId] = useState("");
  useEffect(() => {
    if (!opId && ops?.length) setOpId(actor.startsWith("operator:") ? actor.split(":")[1] : ops[0].id);
  }, [ops, opId, actor]);
  const op = ops?.find((o) => o.id === opId);
  const { show, node } = useToast();

  const [f, setF] = useState({ name: "", name_en: "", phone: "", daily_capacity: 10, has_smartphone: true, skills: "silai" });
  const [audio, setAudio] = useState<Blob | null>(null);
  const [rec, setRec] = useState<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const record = async () => {
    if (rec) {
      rec.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      chunks.current = [];
      mr.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
      mr.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        setAudio(new Blob(chunks.current, { type: mr.mimeType || "audio/webm" }));
        setRec(null);
      };
      mr.start();
      setRec(mr);
    } catch {
      show("माइक की अनुमति दीजिए · allow the microphone", "err");
    }
  };
  const onboard = async () => {
    const fd = new FormData();
    fd.set("operator_id", opId);
    Object.entries(f).forEach(([k, v]) => fd.set(k, String(v)));
    if (audio) fd.set("consent_audio", new File([audio], "consent.webm", { type: audio.type }));
    try {
      await postForm("/api/operator/members", fd);
      show(audio ? "दीदी जुड़ गईं, सहमति दर्ज · onboarded with recorded consent" : "Only name + phone saved (no consent recorded yet)");
      setF({ ...f, name: "", name_en: "", phone: "" });
      setAudio(null);
    } catch (e: any) {
      show(e.message, "err");
    }
  };

  const [p, setP] = useState({ member_id: "", qty: 10 });
  const enter = async () => {
    try {
      await post("/api/operator/progress", { operator_id: opId, member_id: p.member_id || members?.[1]?.id, qty: p.qty });
      show("गिनती दर्ज, दीदी से पुष्टि माँगी · entered; she confirms on her phone");
    } catch (e: any) {
      show(e.message, "err");
    }
  };
  return (
    <div className="space-y-5">
      {node}
      <PageTitle hi="जनAI कैफ़े ऑपरेटर" en="Assisted path: onboard didis, record consent, enter work for those who need help. Every action is audited with the operator's id."
        right={
          <select className="input !w-auto" value={opId} onChange={(e) => setOpId(e.target.value)}>
            {(ops ?? []).map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
        } />
      {op ? <p className="text-sm text-mauve">{op.cafe} · assisted actions so far: <b>{op.actions_count}</b> (paid per assisted action: job creation)</p> : null}
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="नई दीदी जोड़ें" en="Onboard a member">
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2">
              <label><span className="label">नाम (हिंदी)</span><input className="input hi" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="सरिता" /></label>
              <label><span className="label">Name (English)</span><input className="input" value={f.name_en} onChange={(e) => setF({ ...f, name_en: e.target.value })} placeholder="Sarita" /></label>
              <label><span className="label">फ़ोन · Phone</span><input className="input" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} placeholder="98xxxxxxxx" /></label>
              <label><span className="label">रोज़ कितने · Daily capacity</span><input className="input" type="number" value={f.daily_capacity} onChange={(e) => setF({ ...f, daily_capacity: parseInt(e.target.value || "0", 10) })} /></label>
            </div>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-pink-600" checked={f.has_smartphone} onChange={(e) => setF({ ...f, has_smartphone: e.target.checked })} /> स्मार्टफ़ोन है · has a smartphone (else IVR)</label>
            <div className="rounded-2xl bg-pink-50 p-3">
              <p className="label">सहमति · Consent (read aloud, record her “हाँ”)</p>
              <p className="hi text-sm">{CONSENT}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button className="btn-soft !py-1.5" onClick={() => speakBrowser(CONSENT)}><Icon name="play" size={13} /> पढ़कर सुनाएँ</button>
                <button className={`btn !py-1.5 ${rec ? "recording bg-pink-600 text-white" : "btn-primary"}`} onClick={record}>{rec ? "■ रोकें · Stop" : "● सहमति रिकॉर्ड करें · Record"}</button>
                {audio ? <audio controls src={URL.createObjectURL(audio)} className="h-9" /> : null}
              </div>
              <p className="mt-1 text-[11px] text-mauve">Without recorded consent only name and phone are stored. No Aadhaar, bank account, caste or religion is ever collected.</p>
            </div>
            <button className="btn-primary w-full" disabled={!f.name || !f.phone} onClick={onboard}>जोड़ें · Onboard</button>
          </div>
        </Card>
        <Card title="दीदी की गिनती दर्ज करें" en="Enter progress on her behalf (she confirms on her next message)">
          <div className="space-y-3">
            <label className="block"><span className="label">दीदी · Member</span>
              <select className="input" value={p.member_id} onChange={(e) => setP({ ...p, member_id: e.target.value })}>
                {(members ?? []).filter((m) => m.active).map((m) => <option key={m.id} value={m.id}>{m.name} · {m.name_en}{!m.has_smartphone ? " (no smartphone)" : ""}</option>)}
              </select>
            </label>
            <label className="block"><span className="label">आज कितने बने · Pieces made</span>
              <input className="input" type="number" min={0} value={p.qty} onChange={(e) => setP({ ...p, qty: parseInt(e.target.value || "0", 10) })} />
            </label>
            <button className="btn-primary w-full" onClick={enter}>दर्ज करें · Enter</button>
          </div>
        </Card>
      </div>
    </div>
  );
}
