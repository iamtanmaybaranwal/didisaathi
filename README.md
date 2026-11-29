# दीदी साथी · Didi Saathi

A Hindi voice agent that runs a women's self-help group (SHG) bulk order from quote to payout, built for
**Tech4Bharat 2026, problem statement 8.1**. It works over WhatsApp voice notes, a 12-phone web simulator,
and an IVR mock for didis without smartphones.

- **Fair price:** material + labour + overhead + margin, with the formula shown (old ₹55 → fair ₹74 per bag).
- **Fair split:** work is divided by capacity × reliability, and the leader approves it.
- **Daily Hindi check-ins**, with automatic recovery when a didi falls sick.
- **Photo quality check:** the AI suggests, the leader decides.
- **Payment and payout:** a TEST MODE payment link, a payout split exact to the paisa, approval by the leader + 2 members, and every didi hears her statement.
- **Records:** a hash-chained audit log and an agent trace screen show every step.

## Run it: one command (Docker)

```bash
docker compose up --build
```
Open **http://localhost:8000** (port 8000, mapped in `docker-compose.yml`).

- No keys and no `.env` file are needed. The app starts, loads the demo group (12 didis, a buyer, 3 past orders) and shows the leader home screen.
- Features that need a key show it as **not configured** (top bar and Settings → Run live check) and use the fallback listed below.
- To add keys, copy `.env.example` to `.env`, fill in what you have, and run `docker compose up --build` again.
- API docs: http://localhost:8000/docs
- **Start fresh (admin only):** the 🧹 button on the Simulator (and Settings) clears every chat, order and approval.
  It asks for the admin password, which the server checks against `ADMIN_PASSWORD` in `.env`.
  If `ADMIN_PASSWORD` is empty, clearing is disabled. Time-warp and the rest of the demo stay open.

### Without Docker (Windows)
```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```
For development, use two terminals:
```powershell
cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000   # API + built dashboard
cd web; npm run dev                                                           # live-reload dashboard on :5173
```

## Keys (`.env`)
Every key is optional. With none, the app still runs fully on the simulator.

| Key | What it adds | Without it |
|---|---|---|
| `GEMINI_API_KEY` | Better Hindi understanding, photo QC, voice transcription | Rule-based Hindi parsing; demo photos get a SIMULATED verdict |
| `SARVAM_API_KEY` | Natural Hindi voice in and out | Browser Hindi voice and browser speech recognition |
| `WHATSAPP_*` + `DEMO_*_PHONE` | Real WhatsApp for the leader, the buyer and 1 member | Simulator only |
| `RAZORPAY_KEY_ID/SECRET` (`rzp_test_`) | Real Razorpay test-mode payment link | Built-in TEST MODE pay page |
| `PUBLIC_BASE_URL` | Links in messages, and the address WhatsApp reaches | localhost |

Settings → **Run live check** tests every key.

## Connect WhatsApp (once)
1. Run the server and ngrok: `ngrok http 8000`. Put the https URL in `.env` as `PUBLIC_BASE_URL`, then restart the server.
2. Go to Meta developer dashboard → your app → **WhatsApp → Configuration → Webhook → Edit**:
   - Callback URL: `<PUBLIC_BASE_URL>/webhooks/whatsapp`
   - Verify token: the value of `WHATSAPP_VERIFY_TOKEN` in `.env`
   - Click **Verify and save**, then **Manage** and subscribe to **messages**.
3. From each real phone, first send "hi" to the test number. WhatsApp only allows free-form replies within
   24 hours of the user's last message.
4. Run **Settings → Reset demo**, so `DEMO_LEADER_PHONE` and `DEMO_BUYER_PHONE` become Kiran didi and the buyer.
5. The temporary WhatsApp token expires every 24 hours. Paste a fresh one into `.env` and restart.

## The 3-minute demo
1. The judge's phone (buyer) sends: **"500 कपड़े के थैले चाहिए, 10 दिन में"**.
2. The leader's phone gets the quote: old ₹55 vs fair ₹74, with "आप घाटे में बेच रही थीं". She says **"हाँ"**.
3. The buyer says "हाँ". The simulator didis report their capacity, a split is proposed, the leader says "हाँ", and 12 task voice notes go out.
4. Press **+3 दिन** (time-warp). Sunita says she is sick, and the agent offers her pieces to Reena and Meena, who accept.
5. Pooja's photo shows a loose handle. It is flagged, and the leader chooses rework.
6. Warp to delivery. The leader approves dispatch, and the buyer pays the TEST MODE link.
7. The payout split appears. The leader, Reena and Meena say "हाँ", SIMULATED payouts run, and every didi hears her statement.
8. Settings → failure drill "Speech-to-text off". The agent switches to text and buttons and keeps going.

Keep **Agent trace** open on a second screen throughout.

## Simulated integrations (disclosed)
| Integration | Real or mock | Label people see |
|---|---|---|
| WhatsApp messaging | Real (Meta test number) | — (falls back to the simulator if it fails) |
| Speech (Sarvam) | Real | — |
| Gemini intent parsing + photo QC | Real | "AI सुझाव, अंतिम फ़ैसला लीडर का" |
| Buyer payment | Razorpay test mode / built-in page | TEST MODE · असली पैसा नहीं |
| Member UPI payouts | Mock | SIMULATED PAYOUT |
| IVR calls | Mock inside the simulator | SIMULATED CALL |
| Demo autopilot replies | Mock | AUTOPILOT |
| Bank, Jeevika, federation records | Not integrated | stated here and in the pitch |

All names, phones and numbers in the seed data are fictional placeholders. Replace them with field-visit numbers before the final demo.

## Tests
```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest
```
61 tests cover: pricing, allocation, reallocation and payout (including the section 19 worked example to the paisa);
audit chain tamper detection; Hindi number words ("बारह", "डेढ़ दर्जन", "दो दर्जन"); intents; the full order
lifecycle with sickness recovery, QC rework and quorum payout; `send_payout` refused without approval; members
cannot read each other's statements; buyer payloads never contain member names or phones; duplicate WhatsApp
deliveries ignored; low-confidence counts read back.

## Layout
```
backend/app/domain/      pricing.py, allocation.py, payout.py   (pure, tested money logic)
backend/app/agent/       graph.py (LangGraph), nodes/, tools/, inbound.py, events.py, autopilot.py
backend/app/channels/    whatsapp.py, simulator.py, ivr_mock.py
backend/app/voice/       stt.py, tts.py, audio.py (bundled ffmpeg)
backend/app/nlu/         hindi_numbers.py, rules.py, intents.py
backend/app/api/         REST + SSE + webhooks
web/src/pages/           LeaderHome, OrderDetail, Approvals, Trace, Ledger, Payout, Audit, Buyer, Operator, Simulator, Settings
```
See `SPEC.md` for the decisions made during the build.
