# दीदी साथी · Didi Saathi

**A Hindi voice agent that runs a women's self-help group's bulk order: from a fair price to a fair payout.**

Didis talk to it in WhatsApp voice notes, or on a simple phone call. It prices the order fairly, splits the work,
checks in every evening, recovers when someone falls sick, checks quality from a photo, collects the payment and
pays everyone exactly, but only after the group says हाँ.

## Try it live

| | |
|---|---|
| **Live demo** | **https://didi-saathi.onrender.com/simulator** |
| Home | https://didi-saathi.onrender.com |
| Step-by-step guide | https://didi-saathi.onrender.com/guide |
| API docs | https://didi-saathi.onrender.com/docs |
| **Admin password** (for "Start fresh") | `Admin@0507` |

The live demo runs without any API keys. Hindi is understood with the built-in rules, voice uses the browser's
Hindi voice, and payments and payouts are clearly marked TEST MODE / SIMULATED. No real money moves.

### A full order in 5 minutes
A guided tour opens on the first visit. You can restart it any time from **कैसे करें · Steps to do** (top right).

1. **Buyer orders.** In the Simulator, on the buyer's phone (first one), send: `500 कपड़े के थैले चाहिए, 10 दिन में`
2. **Fair price.** Kiran didi (leader) gets the breakup: material ₹38 + labour ₹25 + overhead ₹4 = **₹74 a bag**, instead
   of the old ₹55 that was below cost. Tap **हाँ**. Then tap **हाँ** on the buyer's phone.
3. **Work split.** Choose how the didis answer:
   **Auto reply** (they answer by themselves, one after another) or **Manual reply** (you click each answer).
   Kiran didi gets the split by capacity × track record. Tap **हाँ**, or type `सुनीता को 10 कम` to change it.
4. **Days pass.** Press **+3 दिन** at the top. Sunita falls sick; her pieces are offered to didis with spare time,
   who accept. Press **+3 दिन** again: Pooja's photo shows a loose handle, and Kiran didi decides on rework.
5. **Dispatch and payment.** Kiran didi confirms dispatch. The buyer gets an invoice and a TEST MODE payment link.
6. **Payout.** The split is exact to the paisa (₹14,150 labour pool). Kiran didi plus 2 didis (for example Reena and
   Meena) tap **हाँ**, then every didi hears her own share.
7. **Star didis.** When the order closes, every didi hears her own rating out of 5 stars, and the top 3 are
   announced as star didis. Open **स्टार दीदी · Star didis** to see the ranking.
8. **Look inside.** Open **Agent trace** to see every step, tool call and recovery, and **Audit → Verify chain** to
   check the tamper-evident log.

**Start fresh:** the eraser button on the Simulator (and in Settings) clears every chat and order. It asks for the
admin password above.

## What makes it an agent
| Requirement | How Didi Saathi does it |
|---|---|
| Pursues a goal over many steps | Runs one order for days: quote → split → daily tracking → quality → payment → payout |
| Plans | Builds the costing and the work-split plan for each order |
| Acts in external systems | WhatsApp messages and voice notes, payment links, invoices, simulated payouts |
| Remembers the case | Per-order state in LangGraph checkpoints, and each member's reliability history |
| Recovers when something fails | Reallocates when a member drops out; chases late payments; retries, then falls back when a service fails |
| Asks humans first | Quote, work split, deadline extension and payout all stop for a हाँ; the payout needs the leader + 2 members |

Money is never calculated by the AI. Pricing, allocation and payout are plain Python in integer paise, with tests.

## Star didi rating
To motivate the group, every didi gets a rating out of 5 stars from her last 5 finished orders:

| Part | Weight | What it measures |
|---|---|---|
| Quality (गुणवत्ता) | 40% | The leader's stars on photos and on each finished order (a photo she did not rate counts as pass or rework) |
| Timing (समय पर) | 40% | Pieces finished before the deadline, out of pieces taken |
| Perfection (पास हुए पीस) | 20% | Pieces accepted at dispatch, out of pieces made |

**The leader gives the stars from her own phone.** Every photo a didi sends reaches the leader with the photo
itself and 1–5 star buttons; the AI suggests a number, 1–2 stars sends the piece back for rework, and the didi
hears her stars at once. When an order is finished the leader rates every didi one by one. If she does not answer
in 12 hours the suggested stars are used, so an order never waits on her. Then each didi hears her own score with
one tip for her weakest part, and the top 3 are announced as the group's star didis. The Star didis page has a
separate bar of the leader's stars for each didi. Badges: स्टार दीदी, समय की पक्की (most on time), हर फ़ोटो पास, हर पीस पास.
A didi sees only her own score (and the star names); buyers see nothing. Ratings are for recognition only: pay
depends only on accepted pieces. The rating is plain code in `backend/app/domain/rating.py`, not AI.

## Timeline and the buyer's date
A bar under the header shows the demo date and time, how far time was skipped (for example 1 Dec 10:10 + 3 days
= 4 Dec 10:10), the order's day (day 4 of 10), the buyer's date, a countdown to delivery, whether the work is on
track, and the date it will finish at the current pace. Skipping time runs everything that would have happened
in between: evening counts, reminders and sickness.

If the buyer's date is too close for the whole order, every piece is still planned (over the days really needed),
and once work starts the agent asks the leader, then the buyer, for the extra days.

## Languages
29 languages, including Kannada, Tamil, Telugu, Malayalam and Tulu:
- **Website:** the भाषा · Language dropdown in the header translates the whole site (Google's website translator).
- **Messages:** every phone in the Simulator has its own language, or set everyone at once. Messages are written
  in Hindi and translated by Gemini; Sarvam speaks voice notes in 11 languages (hi, en, kn, ta, te, ml, mr, gu, bn,
  pa, or) and understands speech in them. Yes/no is understood in South Indian languages even without the AI.
  Without a Gemini key the Hindi text is sent and labelled.

## Run it yourself

**Docker, one command:**
```bash
docker compose up --build
```
Open http://localhost:8000. No keys or `.env` file are needed. Features that need a key show "not configured"
and use their fallback.

**Windows without Docker:**
```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

### Optional keys (`.env`, see `.env.example`)
| Key | What it adds | Without it |
|---|---|---|
| `GEMINI_API_KEY` | Better Hindi/Hinglish understanding, photo quality check, voice transcription | Rule-based Hindi parsing; demo photos get a SIMULATED verdict |
| `SARVAM_API_KEY` | Natural Hindi voice in and out | Browser Hindi voice and browser speech recognition |
| `WHATSAPP_*` + `DEMO_LEADER_PHONE`, `DEMO_BUYER_PHONE` | Real WhatsApp for the leader and the buyer | Simulator only |
| `RAZORPAY_KEY_ID/SECRET` (`rzp_test_` only) | Real Razorpay test-mode payment links | Built-in TEST MODE payment page |
| `ADMIN_PASSWORD` | Enables "Start fresh" | Clearing is disabled |

### Connect real WhatsApp
1. Meta developers → your app → **WhatsApp → Configuration → Webhook → Edit**.
   Callback URL: `<your public URL>/webhooks/whatsapp`, Verify token: `WHATSAPP_VERIFY_TOKEN` from `.env`.
   Then subscribe to the **messages** field.
2. Put the access token in `WHATSAPP_TOKEN`. A temporary token lasts 24 hours; a System User token
   (business.facebook.com → Users → System users) does not expire.
3. From each real phone, send "hi" to the test number first. If the token expires, messages fall back to the
   simulator by themselves and are labelled so.

## Deployment
The live demo runs on Render's free plan from `render.yaml` (Dashboard → New → Blueprint). A GitHub Action
(`.github/workflows/keep-awake.yml`) pings it every 10 minutes so it stays awake. Data lives on the instance and
resets when it restarts, which simply reloads the demo group.

## Simulated integrations (disclosed)
| Integration | Real or mock | Label shown |
|---|---|---|
| WhatsApp messaging | Real (Meta test number) when configured | Falls back to the simulator |
| Speech (Sarvam) | Real when configured | — |
| Gemini intent parsing and photo check | Real when configured | "AI सुझाव, अंतिम फ़ैसला लीडर का" |
| Buyer payment | Razorpay test mode or built-in page | TEST MODE · असली पैसा नहीं |
| Member UPI payouts | Mock | SIMULATED PAYOUT |
| IVR calls | Mock inside the simulator | SIMULATED CALL |
| Auto replies in the demo | Mock | AUTOPILOT |
| Bank, Jeevika, federation records | Not integrated | — |

All names, phones and numbers in the demo data are fictional.

## Tests
```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest
```
77 tests cover pricing, allocation, reallocation and payout (including the worked example, exact to the paisa);
audit-chain tamper detection; Hindi number words ("बारह", "डेढ़ दर्जन"); intents; full multi-day orders with sickness
recovery, quality rework and quorum payout; `send_payout` refused without approval; members cannot read each
other's records; buyers never see member names or phones; duplicate WhatsApp deliveries; expired WhatsApp tokens;
the admin password; the Auto / Manual reply switch; the star didi rating, ranking and its privacy rules; the leader's stars from her phone and the 12-hour fallback;
a buyer date that is too close; and languages.

## Project layout
```
backend/app/domain/      pricing.py, allocation.py, payout.py, rating.py   (pure, tested logic)
backend/app/agent/       graph.py (LangGraph), nodes/, tools/, inbound.py, events.py, autopilot.py
backend/app/channels/    whatsapp.py, simulator.py, ivr_mock.py
backend/app/voice/       stt.py, tts.py, audio.py (bundled ffmpeg)
backend/app/nlu/         hindi_numbers.py, rules.py, intents.py
backend/app/api/         REST, live updates (SSE), webhooks
web/src/pages/           Home, Order, Approvals, Simulator, Agent trace, Ledger, Star didis, Audit, Buyer, Operator, Settings, Guide
```
`SPEC.md` lists the design decisions made during the build.
