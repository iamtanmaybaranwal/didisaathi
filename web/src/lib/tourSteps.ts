// One list drives both the first-visit tour and the "Steps to do" page.
export interface TourStep {
  id: string;
  route: string; // page to open for this step
  target?: string; // data-tour attribute of the element to highlight
  hi: string; // title in Hindi
  en: string; // title in English
  body: string; // what to do, in simple English
  say?: string; // exact text to type or speak, if any
}

export const TOUR_STEPS: TourStep[] = [
  {
    id: "welcome", route: "/", hi: "दीदी साथी में स्वागत है", en: "Welcome to Didi Saathi",
    body: "Didi Saathi is a Hindi voice agent that runs a women's self-help group's bulk order: fair price, work split, daily "
      + "check-ins, quality check, payment and payout. This tour shows you a full order in about 5 minutes. "
      + "Everything here is demo data.",
  },
  {
    id: "topbar", route: "/", target: "demobar", hi: "ऊपर की पट्टी", en: "The top bar",
    body: "LIVE means the screen updates by itself. The +1 घंटा / +1 दिन / +3 दिन buttons move time forward, so a 10-day order "
      + "fits in a few minutes. The chips on the right show which services (Gemini, Sarvam voice, WhatsApp, Razorpay) are switched on.",
  },
  {
    id: "home", route: "/", target: "page", hi: "लीडर का होम", en: "Leader's home",
    body: "This is what the group leader, Kiran didi, sees: running orders, approvals waiting for her, the extra money earned "
      + "through fair pricing, and past orders that were sold below cost.",
  },
  {
    id: "simulator", route: "/simulator", target: "phone-buyer", hi: "फ़ोन सिम्युलेटर", en: "Phone Simulator",
    body: "Every person has a phone here: the buyer, Kiran didi (leader) and 12 didis. Type in the box, or hold the mic button and speak "
      + "Hindi. Start an order from the buyer's phone (the first one) by sending:",
    say: "500 कपड़े के थैले चाहिए, 10 दिन में",
  },
  {
    id: "quote", route: "/simulator", target: "phone-leader", hi: "सही दाम पर लीडर की हाँ", en: "Leader approves the fair price",
    body: "Kiran didi's phone gets the price breakup (material ₹38 + labour ₹25 + overhead ₹4 = ₹74 a bag, instead of the old ₹55). "
      + "Tap सुनें to hear it, then tap हाँ. Then tap हाँ on the buyer's phone to accept the quote.",
  },
  {
    id: "split", route: "/simulator", target: "phone-leader", hi: "काम का बँटवारा", en: "Work split",
    body: "With Auto reply the didis answer by themselves, one after another; choose Manual reply at the top of the Simulator to click every answer yourself. Kiran didi then gets the split: each didi's pieces by "
      + "capacity and track record. You can edit it by typing \"सुनीता को 10 कम\", or tap हाँ to send everyone her task.",
  },
  {
    id: "warp", route: "/simulator", target: "warp", hi: "समय आगे बढ़ाएँ", en: "Move time forward",
    body: "Press +3 दिन. Didis report their daily count at 7 pm, Sunita falls sick, and her pieces are offered to didis with spare "
      + "time, who accept. Kiran didi is told. Press +3 दिन again: Pooja's photo shows a loose handle and Kiran didi decides on rework.",
  },
  {
    id: "approvals", route: "/approvals", target: "page", hi: "मंज़ूरी", en: "Approvals",
    body: "Nothing involving money happens without a हाँ. Approve or reject here, or by voice on the leader's phone. "
      + "The payout needs Kiran didi plus 2 members: tap हाँ on Reena and Meena's phones in the Simulator.",
  },
  {
    id: "trace", route: "/trace", target: "page", hi: "एजेंट ट्रेस", en: "Agent trace",
    body: "See what the agent did and why: every event, step, tool call and message. Retries and fallbacks are highlighted, "
      + "so you can watch it recover when something fails.",
  },
  {
    id: "ledger", route: "/ledger", target: "page", hi: "हिसाब", en: "Ledger",
    body: "Each didi's orders, pieces and earnings. Open a didi and press Play statement to hear it. On her phone, the मेरा हिसाब "
      + "button plays only her own record.",
  },
  {
    id: "ranking", route: "/ranking", target: "page", hi: "स्टार दीदी", en: "Star didis",
    body: "Every didi gets a rating out of 5 stars for quality, timing and perfection. When an order is finished she hears "
      + "her own rating with one tip, and the top 3 are celebrated as star didis. Ratings never change anyone's pay.",
  },
  {
    id: "audit", route: "/audit", target: "page", hi: "ऑडिट", en: "Audit log",
    body: "Every step is written to a hash-chained log. Press Verify chain: if anyone changed a row, it points to the exact entry.",
  },
  {
    id: "settings", route: "/settings", target: "page", hi: "सेटिंग और ड्रिल", en: "Settings and failure drills",
    body: "Change the wage, margin and product recipe. Switch on a failure drill (for example, speech off) and the agent keeps "
      + "going with text and buttons. Start fresh clears everything; it needs the admin password.",
  },
  {
    id: "done", route: "/guide", target: "nav-guide", hi: "बस इतना ही!", en: "That's it!",
    body: "You can open these steps any time from the \"Steps to do\" tab at the top, and restart this tour from there.",
  },
];

const KEY = "didi.tour.done";

export function tourDone(): boolean {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function setTourDone(v: boolean) {
  try {
    if (v) localStorage.setItem(KEY, "1");
    else localStorage.removeItem(KEY);
  } catch {
    /* private mode: the tour simply shows again next time */
  }
}
