import { useEffect, useMemo, useRef, useState } from "react";
import { PageTitle, SimLabel, useToast } from "../components/ui";
import AdminReset from "../components/AdminReset";
import Icon from "../components/Icon";
import { get, post, postForm, put } from "../lib/api";
import { ASK_LABEL, time } from "../lib/format";
import { useLive } from "../lib/live";
import { useApi } from "../lib/useApi";
import { LANGS } from "../lib/languages";
import { makeRecognizer, playMessage } from "../lib/voice";

type Phone = any;
type Msg = any;

// Links in a message (bill PDF, payment link) become buttons that open in a new tab.
const LINK_RE = /(https?:\/\/[^\s]+|\/(?:media|pay)\/[^\s]+)/g;
function linkLabel(url: string): string {
  if (url.includes("/invoices/")) return "बिल खोलें · Open bill";
  if (url.includes("rzp.io") || url.includes("razorpay") || url.includes("/pay/")) return "भुगतान करें · Pay";
  if (url.includes("/media/")) return "फ़ाइल खोलें · Open file";
  return url.replace(/^https?:\/\//, "").slice(0, 40);
}
function MessageText({ text }: { text: string }) {
  const parts = text.split(LINK_RE);
  return (
    <>
      {parts.map((p, i) =>
        i % 2 === 1 ? (
          <a key={i} href={p.replace(/[).,।]+$/, "")} target="_blank" rel="noreferrer"
            className="mx-0.5 inline-flex items-center rounded-full bg-pink-100 px-2 py-0.5 text-xs font-bold text-pink-700 underline-offset-2 hover:bg-pink-200 hover:underline">
            {linkLabel(p)}
          </a>
        ) : (
          <span key={i}>{p}</span>
        ),
      )}
    </>
  );
}

function Bubble({ m, onButton }: { m: Msg; onButton: (id: string, title: string) => void }) {
  const out = m.direction === "out"; // from the agent to this phone
  return (
    <div className={`pop flex ${out ? "justify-start" : "justify-end"}`}>
      <div className={`max-w-[86%] rounded-2xl px-3 py-2 text-[13px] leading-snug shadow-sm ${out ? "rounded-tl-sm bg-white text-rose-ink" : "rounded-tr-sm bg-pink-600 text-white"}`}>
        {m.image_url ? <img src={m.image_url} alt="photo" className="mb-1 max-h-32 rounded-lg" /> : null}
        {m.audio_url && !out ? <p className="flex items-center gap-1 text-[11px] opacity-80"><Icon name="mic" size={12} /> voice note</p> : null}
        <p className="hi whitespace-pre-wrap break-words">{m.transcript ? m.transcript : m.text ? <MessageText text={m.text} /> : (m.image_url ? "" : "…")}</p>
        <div className={`mt-1 flex flex-wrap items-center gap-1 text-[10px] ${out ? "text-mauve" : "text-pink-100"}`}>
          {out ? (
            <button className="inline-flex items-center gap-1 rounded-full bg-pink-50 px-1.5 py-0.5 font-semibold text-pink-700 hover:bg-pink-100" onClick={() => playMessage(m)} title="Play voice"><Icon name="play" size={10} /> सुनें</button>
          ) : null}
          <span>{time(m.at)}</span>
          {m.intent && !out ? <span className="rounded bg-white/20 px-1">{m.intent}</span> : null}
          {(m.labels || []).filter((l: string) => l !== "SIMULATOR").map((l: string) => (
            <span key={l} className={`rounded px-1 font-semibold ${out ? "bg-violet-50 text-violet-700" : "bg-white/25"}`}>{l}</span>
          ))}
        </div>
        {out && m.buttons?.length ? (
          <div className="mt-2 flex flex-wrap gap-1">
            {m.buttons.map((b: any) => (
              <button key={b.id} onClick={() => onButton(b.id, b.title)} className="rounded-full border border-pink-300 bg-pink-50 px-2.5 py-1 text-xs font-semibold text-pink-700 hover:bg-pink-100">
                {b.title}
              </button>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function PhoneCard({ p, autoplay, focus, onFocus, toast }: { p: Phone; autoplay: boolean; focus: boolean; onFocus: () => void; toast: (m: string, t?: "ok" | "err") => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [rec, setRec] = useState<{ mr: MediaRecorder; chunks: Blob[]; sr: any; transcript: string } | null>(null);
  const [digits, setDigits] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const { subscribe } = useLive();
  const ivr = p.channel === "ivr";

  useEffect(() => {
    let alive = true;
    get<Msg[]>(`/api/sim/messages?party=${encodeURIComponent(p.key)}&limit=60`).then((m) => alive && setMsgs(m)).catch(() => {});
    const off = subscribe((ev) => {
      if (ev.type === "reset") setMsgs([]);
      if (ev.type !== "sim_message" || ev.party !== p.key) return;
      setMsgs((cur) => {
        const i = cur.findIndex((x) => x.id === ev.message.id);
        if (i >= 0) {
          const copy = cur.slice();
          copy[i] = ev.message;
          return copy;
        }
        return [...cur.slice(-80), ev.message];
      });
      if (autoplay && ev.message.direction === "out" && (focus || p.type === "buyer" || p.role === "leader")) playMessage(ev.message);
    });
    return () => {
      alive = false;
      off();
    };
  }, [p.key, autoplay, focus]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    box.current?.scrollTo({ top: box.current.scrollHeight, behavior: "smooth" });
  }, [msgs.length]);

  const send = async (fields: Record<string, string | Blob>) => {
    const f = new FormData();
    f.set("party", p.key);
    Object.entries(fields).forEach(([k, v]) => f.set(k, v));
    try {
      const m = await postForm<Msg>("/api/sim/inbound", f);
      setMsgs((cur) => (cur.some((x) => x.id === m.id) ? cur : [...cur, m]));
    } catch (e: any) {
      toast(e.message, "err");
    }
  };

  const startRec = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      mr.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      const sr = makeRecognizer();
      const state = { mr, chunks, sr, transcript: "" };
      if (sr) {
        sr.onresult = (e: any) => {
          for (let i = e.resultIndex; i < e.results.length; i++) if (e.results[i].isFinal) state.transcript += e.results[i][0].transcript + " ";
        };
        try { sr.start(); } catch { /* already running */ }
      }
      mr.start();
      setRec(state);
    } catch {
      toast("माइक की अनुमति दीजिए · allow the microphone", "err");
    }
  };
  const stopRec = () => {
    if (!rec) return;
    const r = rec;
    setRec(null);
    r.mr.onstop = () => {
      r.mr.stream.getTracks().forEach((t) => t.stop());
      const blob = new Blob(r.chunks, { type: r.mr.mimeType || "audio/webm" });
      setTimeout(() => {
        send({ audio: new File([blob], "voice.webm", { type: blob.type }), browser_transcript: r.transcript.trim() });
      }, 400); // give speech recognition a moment to deliver its last result
    };
    try { r.sr?.stop(); } catch { /* ignore */ }
    r.mr.stop();
  };

  const [lang, setLang] = useState<string>(p.language || "hi");
  useEffect(() => setLang(p.language || "hi"), [p.language]);
  const changeLang = async (code: string) => {
    setLang(code);
    try {
      if (p.type === "buyer") await put(`/api/buyers/${p.id}/language`, { language: code });
      else await put(`/api/members/${p.id}`, { language: code }, "PATCH");
      toast(`${p.name}: ${LANGS.find((l) => l.code === code)?.native ?? code}`);
    } catch (e: any) {
      toast(e.message, "err");
    }
  };

  const toggleAuto = async () => {
    try {
      await put(`/api/members/${p.id}`, { autopilot: !p.autopilot }, "PATCH");
    } catch (e: any) {
      toast(e.message, "err");
    }
  };

  const head = p.type === "buyer" ? "from-violet-600 to-fuchsia-600" : p.role === "leader" ? "from-pink-600 to-rose-600" : ivr ? "from-slate-600 to-slate-700" : "from-pink-400 to-pink-500";
  return (
    <div data-tour={p.type === "buyer" ? "phone-buyer" : p.role === "leader" ? "phone-leader" : undefined}
      className={`flex h-[520px] flex-col overflow-hidden rounded-[2rem] border-[6px] bg-pink-50 shadow-xl ${focus ? "border-pink-600" : "border-rose-ink/90"}`} onClick={onFocus}>
      <div className={`bg-gradient-to-r ${head} px-3 py-2 text-white`}>
        <div className="flex items-center gap-2">
          <span translate="no" className="notranslate flex h-8 w-8 items-center justify-center rounded-full bg-white/25 text-sm font-bold">{p.type === "buyer" ? <Icon name="bag" size={16} /> : p.role === "leader" ? <Icon name="crown" size={16} /> : p.name?.[0]}</span>
          <div className="min-w-0 flex-1 leading-tight">
            <p className="hi truncate text-sm font-bold"><span translate="no" className="notranslate">{p.name}</span>{p.type === "member" ? " दीदी" : ""}</p>
            <p className="truncate text-[10px] opacity-90">{p.name_en} · {p.channel === "whatsapp" ? "real WhatsApp ↔ mirrored" : ivr ? "SIMULATED CALL (IVR)" : "SIMULATOR"}</p>
          </div>
          {p.type === "member" ? (
            <button onClick={(e) => { e.stopPropagation(); toggleAuto(); }}
              className={`rounded-full px-2.5 py-1 text-[10px] font-bold shadow-sm ring-1 ring-white/70 transition hover:scale-105 ${p.autopilot ? "bg-white text-pink-700" : "bg-amber-300 text-amber-950"}`}
              title={p.autopilot ? "Auto reply: she answers by herself. Click for manual reply." : "Manual reply: you click her answers. Click for auto reply."}>
              {p.autopilot ? "Auto reply" : "Manual reply"}
            </button>
          ) : null}
        </div>
        <div className="mt-1 flex items-center justify-between gap-2">
          {p.pending ? <p className="flex min-w-0 items-center gap-1 truncate text-[10px] opacity-90"><Icon name="clock" size={11} /> waiting for: {ASK_LABEL[p.pending.kind] ?? p.pending.kind}</p> : <span />}
          <label className="notranslate flex shrink-0 items-center gap-1 rounded-full bg-white/20 px-1.5 py-0.5 text-[10px]" translate="no"
            onClick={(e) => e.stopPropagation()} title="इस फ़ोन की भाषा · this phone's message language">
            <Icon name="globe" size={11} />
            <select value={lang} onChange={(e) => changeLang(e.target.value)} aria-label="Message language"
              className="max-w-[6.5rem] cursor-pointer bg-transparent font-semibold text-white outline-none [&>option]:text-rose-ink">
              {LANGS.map((l) => <option key={l.code} value={l.code}>{l.native}</option>)}
            </select>
          </label>
        </div>
      </div>
      <div ref={box} className="scroll-thin flex-1 space-y-2 overflow-y-auto bg-[radial-gradient(circle_at_20%_20%,#fdf2f8,transparent_60%)] p-2">
        {msgs.map((m) => <Bubble key={m.id} m={m} onButton={(id, title) => send({ button_id: id, text: title })} />)}
        {!msgs.length ? <p className="hi mt-8 text-center text-xs text-mauve">अभी कोई संदेश नहीं</p> : null}
      </div>
      {ivr ? (
        <div className="border-t border-pink-200 bg-white p-2">
          <div className="mb-1 flex items-center justify-between text-xs"><SimLabel>SIMULATED CALL</SimLabel><span className="font-mono">{digits || "1 = हाँ · 2 = नहीं"}</span></div>
          <div className="grid grid-cols-6 gap-1">
            {["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"].map((d) => (
              <button key={d} className="rounded-lg bg-pink-50 py-1.5 text-sm font-bold text-pink-700" onClick={() => setDigits(digits + d)}>{d}</button>
            ))}
            <button className="flex items-center justify-center rounded-lg bg-gray-100 py-1.5 text-xs" onClick={() => setDigits("")} aria-label="Clear"><Icon name="backspace" size={15} /></button>
            <button className="rounded-lg bg-pink-600 py-1.5 text-xs font-bold text-white" onClick={() => { if (digits) send({ ivr_digits: digits }); setDigits(""); }}>#</button>
          </div>
        </div>
      ) : (
        <form className="flex items-center gap-1 border-t border-pink-200 bg-white p-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) { send({ text }); setText(""); } }}>
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="लिखें या बोलें…" className="hi min-w-0 flex-1 rounded-full bg-pink-50 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-pink-300" />
          <input ref={fileRef} type="file" accept="image/*" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) send({ image: f }); e.target.value = ""; }} />
          <button type="button" className="rounded-full p-2 text-pink-700 hover:bg-pink-50" title="Send product photo" aria-label="Send photo" onClick={() => fileRef.current?.click()}><Icon name="camera" size={19} /></button>
          <button type="button" title="Hold to record a voice note"
            onPointerDown={(e) => { e.preventDefault(); startRec(); }} onPointerUp={stopRec} onPointerLeave={() => rec && stopRec()}
            aria-label="Hold to record a voice note"
            className={`rounded-full p-2 ${rec ? "recording bg-pink-600 text-white" : "bg-pink-100 text-pink-700"}`}><Icon name="mic" size={19} /></button>
          <button type="submit" className="rounded-full bg-pink-600 p-2 text-white" aria-label="Send"><Icon name="send" size={18} /></button>
        </form>
      )}
    </div>
  );
}

export default function Simulator() {
  const { data: phones, reload } = useApi<Phone[]>("/api/sim/phones");
  const [filter, setFilter] = useState<"all" | "key" | "members">("all");
  const [autoplay, setAutoplay] = useState(false);
  const [focus, setFocus] = useState<string | null>(null);
  const { show, node } = useToast();
  const [switching, setSwitching] = useState(false);
  const members = (phones ?? []).filter((p) => p.type === "member");
  const autoCount = members.filter((p) => p.autopilot).length;
  const setAllAuto = async (on: boolean) => {
    setSwitching(true);
    try {
      await post("/api/sim/autopilot", { on });
      show(on ? "दीदियाँ अब खुद जवाब देंगी · didis answer by themselves" : "अब आप हर दीदी का जवाब देंगी · you answer for every didi");
      reload();
    } catch (e: any) {
      show(e.message, "err");
    } finally {
      setSwitching(false);
    }
  };
  const [groupLang, setGroupLang] = useState("");
  const setEveryoneLang = async (code: string) => {
    setGroupLang(code);
    try {
      await put("/api/group/language", { language: code });
      show(`सबकी भाषा · everyone: ${LANGS.find((l) => l.code === code)?.native ?? code}`);
      reload();
    } catch (e: any) {
      show(e.message, "err");
    }
  };
  const list = useMemo(() => {
    const ps = phones ?? [];
    const sorted = [...ps].sort((a, b) => rank(a) - rank(b));
    if (filter === "key") return sorted.filter((p) => p.type === "buyer" || p.role === "leader");
    if (filter === "members") return sorted.filter((p) => p.type === "member");
    return sorted;
  }, [phones, filter]);
  return (
    <div>
      {node}
      <PageTitle hi="फ़ोन सिम्युलेटर" en="Phone Simulator · 12 didis, the leader and the buyer. Hold the mic to talk in Hindi, tap the buttons, or send a photo"
        right={
          <div className="flex flex-wrap items-center gap-2">
            <SimLabel>SIMULATOR</SimLabel>
            {(["all", "key", "members"] as const).map((f) => (
              <button key={f} className={filter === f ? "btn-primary !py-1.5" : "btn-soft !py-1.5"} onClick={() => setFilter(f)}>
                {f === "all" ? "सब · All" : f === "key" ? "लीडर + ख़रीदार" : "दीदियाँ · Members"}
              </button>
            ))}
            <label className="flex items-center gap-1 text-sm font-semibold text-mauve">
              <input type="checkbox" checked={autoplay} onChange={(e) => setAutoplay(e.target.checked)} className="accent-pink-600" /> <Icon name="volume" size={15} /> Auto-play
            </label>
            <AdminReset toast={show} onDone={reload} />
          </div>
        } />
      <div className="card mb-3 flex flex-col gap-2 p-4 md:flex-row md:items-center">
        <div className="min-w-0 flex-1">
          <p className="hi flex items-center gap-1.5 text-sm font-bold text-rose-ink"><Icon name="globe" size={16} className="text-pink-600" /> दीदियों की भाषा · Message language</p>
          <p className="mt-0.5 text-xs text-mauve">
            29 languages, including Kannada, Tamil, Telugu, Malayalam and Tulu. Each phone has its own language (top of the phone),
            or set everyone here. Messages are translated by the AI (Gemini) and voice notes are spoken by Sarvam in 11 languages.
            Without an AI key the Hindi text is sent, and labelled.
          </p>
        </div>
        <label className="notranslate flex shrink-0 items-center gap-2 rounded-2xl border-2 border-pink-200 bg-white px-3 py-2" translate="no">
          <span className="text-xs font-semibold text-mauve">सबके लिए · Everyone</span>
          <select value={groupLang} onChange={(e) => e.target.value && setEveryoneLang(e.target.value)}
            className="cursor-pointer bg-transparent text-sm font-bold text-rose-ink outline-none" aria-label="Everyone's message language">
            <option value="">चुनिए · Choose</option>
            {LANGS.map((l) => <option key={l.code} value={l.code}>{l.native} · {l.en}</option>)}
          </select>
        </label>
      </div>
      <div className="card mb-4 flex flex-col gap-3 p-4 md:flex-row md:items-center">
        <div className="min-w-0 flex-1">
          <p className="hi text-sm font-bold text-rose-ink">दीदियों के जवाब · Didi replies</p>
          <p className="mt-0.5 text-xs text-mauve">
            <b>Auto reply:</b> the 12 didis answer by themselves, one after another (daily capacity, हाँ to a task, the evening count).
            <b> Manual reply:</b> nothing happens until you click हाँ / नहीं or type on each didi's phone.
            The leader's approvals, payout votes and quality decisions are always yours. Each phone also has its own switch.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2" role="group" aria-label="Didi replies">
          {([
            { on: true, hi: "ऑटो रिप्लाई", en: "Auto reply", active: autoCount === members.length && members.length > 0,
              cls: "bg-pink-600 text-white border-pink-600 shadow-md shadow-pink-600/30" },
            { on: false, hi: "मैनुअल रिप्लाई", en: "Manual reply", active: autoCount === 0 && members.length > 0,
              cls: "bg-amber-400 text-amber-950 border-amber-400 shadow-md shadow-amber-400/30" },
          ]).map((b) => (
            <button key={b.en} type="button" disabled={switching} onClick={() => setAllAuto(b.on)} aria-pressed={b.active}
              className={`flex items-center gap-2 rounded-2xl border-2 px-4 py-2 text-left leading-tight transition hover:-translate-y-0.5 active:translate-y-0 ${b.active
                ? b.cls : "border-pink-200 bg-white text-rose-ink hover:border-pink-400 hover:bg-pink-50"}`}>
              <span className={`flex h-4 w-4 items-center justify-center rounded-full border-2 ${b.active ? "border-current" : "border-pink-300"}`}>
                {b.active ? <span className="h-2 w-2 rounded-full bg-current" /> : null}
              </span>
              <span>
                <span className="hi block text-sm font-bold">{b.hi}</span>
                <span className="block text-[11px] font-semibold opacity-80">{b.en}</span>
              </span>
            </button>
          ))}
        </div>
        {members.length && autoCount > 0 && autoCount < members.length ? (
          <span className="text-xs font-semibold text-mauve">{autoCount}/{members.length} on Auto</span>
        ) : null}
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {list.map((p) => <PhoneCard key={p.key} p={p} autoplay={autoplay} focus={focus === p.key} onFocus={() => setFocus(p.key)} toast={show} />)}
      </div>
    </div>
  );
}

function rank(p: Phone) {
  if (p.type === "buyer") return 0;
  if (p.role === "leader") return 1;
  return 2;
}
