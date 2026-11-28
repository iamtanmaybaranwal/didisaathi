export function inr(paise: number | null | undefined, decimals: "auto" | "always" = "auto"): string {
  if (paise == null || Number.isNaN(paise)) return "—";
  const neg = paise < 0;
  const abs = Math.abs(Math.round(paise));
  const rupees = Math.floor(abs / 100);
  const p = abs % 100;
  const s = rupees.toLocaleString("en-IN");
  const dec = p || decimals === "always" ? "." + String(p).padStart(2, "0") : "";
  return `${neg ? "-" : ""}₹${s}${dec}`;
}

const MONTHS = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"];

export function hiDate(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return `${d.getDate()} ${MONTHS[d.getMonth()]}`;
}

export function dt(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function time(iso?: string | null): string {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });
}

export const STAGES: { key: string; hi: string; en: string }[] = [
  { key: "intake", hi: "ऑर्डर", en: "Intake" },
  { key: "quoting", hi: "दाम", en: "Quote" },
  { key: "allocating", hi: "बँटवारा", en: "Split" },
  { key: "in_production", hi: "काम चालू", en: "Production" },
  { key: "dispatch", hi: "भेजना", en: "Dispatch" },
  { key: "awaiting_payment", hi: "भुगतान", en: "Payment" },
  { key: "payout", hi: "हिस्सा", en: "Payout" },
  { key: "closed", hi: "पूरा", en: "Closed" },
];

export function stageLabel(stage: string) {
  if (stage === "cancelled") return { hi: "रद्द", en: "Cancelled" };
  return STAGES.find((s) => s.key === stage) ?? { hi: stage, en: stage };
}

export const SUBSTAGE: Record<string, string> = {
  awaiting_details: "Waiting for buyer details",
  awaiting_quote_approval: "Leader approves the quote",
  awaiting_buyer: "Waiting for buyer",
  awaiting_counter_approval: "Leader decides on counter-offer",
  quote_rejected: "Quote rejected",
  capacity_check: "Asking didis for daily capacity",
  awaiting_split_approval: "Leader approves the split",
  split_rejected: "Split rejected: edit and resend",
  awaiting_accepts: "Didis accepting tasks",
  awaiting_dispatch_confirm: "Leader confirms dispatch",
  dispatched: "Dispatched",
  awaiting_payout_approval: "Group approves payout (leader + 2)",
  payout_rejected: "Payout rejected",
  buyer_declined: "Buyer declined",
};

export const RISK = {
  on_track: { hi: "समय पर", en: "On track", cls: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200" },
  at_risk: { hi: "ख़तरा", en: "At risk", cls: "bg-amber-50 text-amber-700 ring-1 ring-amber-200" },
  late: { hi: "देर", en: "Late", cls: "bg-rose-100 text-rose-700 ring-1 ring-rose-300" },
} as const;

export const APPROVAL_LABEL: Record<string, { hi: string; en: string }> = {
  quote: { hi: "दाम", en: "Quote to buyer" },
  split: { hi: "काम का बँटवारा", en: "Work split" },
  extension: { hi: "समय बढ़ाना", en: "Extension request" },
  payout: { hi: "पैसे का बँटवारा", en: "Payout (quorum)" },
  share_detail: { hi: "जानकारी साझा", en: "Share member detail" },
};

export const ASK_LABEL: Record<string, string> = {
  approval: "approval",
  capacity: "capacity?",
  task_offer: "task offer",
  realloc_offer: "extra pieces?",
  checkin: "daily count?",
  confirm_qty: "confirm count",
  qc_decision: "QC decision",
  dispatch_confirm: "dispatch?",
  buyer_quote: "quote",
  extension_buyer: "extension?",
  order_details: "order details",
  consent: "consent",
  operator_confirm: "operator entry ok?",
};
