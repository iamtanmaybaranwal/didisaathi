import { get } from "./api";

// Play a message: Sarvam TTS audio from the server when available, else the browser's Hindi voice.
let current: HTMLAudioElement | null = null;

export function stopVoice() {
  current?.pause();
  current = null;
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}

export function speakBrowser(text: string) {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text.replace(/₹/g, "रुपये "));
  u.lang = "hi-IN";
  const voices = window.speechSynthesis.getVoices();
  const hi = voices.find((v) => v.lang?.toLowerCase().startsWith("hi")) ?? null;
  if (hi) u.voice = hi;
  u.rate = 0.95;
  window.speechSynthesis.speak(u);
}

export async function playMessage(msg: { id: string; text: string; audio_url?: string | null; direction: string }) {
  stopVoice();
  let url = msg.audio_url ?? null;
  if (!url && msg.direction === "out") {
    try {
      const r = await get<{ audio_url: string | null }>(`/api/messages/${msg.id}/audio`);
      url = r.audio_url;
    } catch {
      url = null;
    }
  }
  if (url) {
    current = new Audio(url);
    try {
      await current.play();
      return;
    } catch {
      /* fall back */
    }
  }
  speakBrowser(msg.text);
}

// Browser speech recognition (Chrome/Edge) gives a free Hindi transcript as a fallback for STT.
export function makeRecognizer(): any | null {
  const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
  if (!SR) return null;
  const r = new SR();
  r.lang = "hi-IN";
  r.interimResults = false;
  r.continuous = true;
  return r;
}
