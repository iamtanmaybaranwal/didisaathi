# Didi Saathi: build spec

This file keeps the parts of our build plan that the code depends on, plus the **Decisions** list made during the build.

## What it is
A Hindi voice agent that runs a women's SHG bulk order from quote to payout: it sets a fair price,
splits the work, tracks it daily, checks quality, collects payment and pays members after group approval.

## Non-negotiable rules (all enforced in code)
1. The LLM never does money arithmetic. Pricing, allocation, reallocation and payout are pure Python in
   `backend/app/domain/`, in integer paise, with unit tests (section 19 worked example included).
2. Anything not real (UPI payouts, IVR, bank, Jeevika records) is a mock with a visible label.
3. No money, legal or personal-data action runs without an approved row in `approvals`. Tools such as
   `send_payout`, `send_quote_to_buyer`, `dispatch_tasks` and `send_extension_to_buyer` check this themselves.
4. Everything a member, leader or buyer hears or reads is Hindi (Devanagari). Code and logs are English.
5. Every agent step, tool call and message is written to the hash-chained audit log and the trace view.

## Lifecycle (12 steps, 4 human gates)
intake → fair price → **leader approves quote** → capacity check → split → **leader approves split** →
daily check-ins → recovery (reallocate; **leader approves extension**) → photo QC (AI suggests, leader decides)
→ dispatch + invoice → buyer pays (TEST MODE) → payout split → **leader + 2 members approve** → SIMULATED
payouts + voice statements → close (reliability update, audit seal).

## Milestones
| # | Milestone | Status |
|---|---|---|
| M1 | Repo, models, seed | done |
| M2 | Domain logic + audit chain | done (`tests/test_money_logic.py`, `tests/test_audit.py`) |
| M3 | Channels (simulator, WhatsApp, IVR mock) + voice | done |
| M4 | Agent: intake → quote → capacity → split with approvals | done |
| M5 | Tracking, scheduler, time-warp, recovery | done |
| M6 | QC, dispatch, invoice, payment link, payout quorum, statements | done |
| M7 | Dashboard: 11 screens, live over SSE | done |
| M8 | Hardening, failure drills, demo polish | done (drills in Settings) |

## Decisions
Choices the spec left open, or where the build deliberately differs from it.

- **LLM = Google Gemini (free tier) instead of Claude.** The team's choice, to keep the cost at zero. All calls
  go through `integrations/llm.py` (REST, no SDK), so swapping back is one file. When the main model is
  overloaded, the agent tries the lite model, then falls back to the rules.
- **Rules first, then the LLM.** Intent parsing runs the Hindi rules first and only asks Gemini when they are
  unsure. This saves free-tier quota and keeps working offline. Hindi number words are parsed in code.
- **Approval gates are event-driven, not LangGraph `interrupt()`.** A run ends after `request_approval`; the vote
  that reaches quorum resumes the owning node. This way, a leader thinking over a payout never blocks
  didis from reporting their daily counts. LangGraph still holds per-order state (SQLite checkpointer, thread_id = order_id).
- **One event at a time.** A single worker (`agent/events.py`) processes events in order, each in its own DB
  transaction. This removes race conditions between check-ins, votes and the scheduler.
- **Scheduler = a durable `jobs` table plus a ticker, not APScheduler.** Time-warp then fires jobs in order, job by
  job, so a 10-day order replays exactly as it would in real time.
- **PDFs with fpdf2 + HarfBuzz instead of ReportLab.** ReportLab cannot shape Devanagari conjuncts. The Noto Sans
  Devanagari font is bundled.
- **SQLite by default and `create_all` instead of Alembic** for the hackathon. Docker Compose runs PostgreSQL.
- **Demo autopilot.** Simulator didis answer routine questions (capacity, task offers, daily counts) so the demo
  fits in 3 minutes. It is never used for approvals, payouts or QC decisions. Every reply is labelled AUTOPILOT,
  and it can be switched off per phone.
- **One question at a time.** A reply goes to the question it answers (button ids or WhatsApp reply context).
  If an older yes/no question is still open, the agent asks it again.
- **Speech:** Sarvam `saaras:v3` (STT) and `bulbul:v3`, speaker `priya` (TTS), because v2 models were retired.
  Fallbacks: Gemini audio transcription, then the browser's speech recognition; for TTS, the browser's Hindi voice.
- **Split edits keep the total.** When the leader changes one didi's pieces, the others rebalance so the sum stays Q.
- **Material (M) and expenses (E) in the payout** are based on accepted pieces × per-piece cost.
- **API paths are under `/api/…`**, with webhooks at `/webhooks/…`, so one server and one ngrok URL serve everything.
- **Pay page:** without Razorpay keys, a built-in TEST MODE page at `/pay/{id}` stands in. With test keys, real
  Razorpay test links are used, and their status is polled, because a local machine usually has no webhook.

- **Star didi rating.** Quality 40% (first photo check passed), timing 40% (pieces on time), perfection 20% (pieces
  accepted out of pieces made), over each didi's last 5 finished orders; top 3 are "स्टार दीदी". It is sent after an
  order closes, is for recognition only (pay never depends on it), and a didi sees only her own score.
- **The leader rates with stars.** Every photo goes to the leader (with the photo) for 1-5 stars; 1-2 = rework.
  After an order she rates every didi one by one. Unanswered after 12 hours: the suggested stars are used.
- **Tight buyer dates.** An infeasible split is planned over the days really needed (never leaving pieces
  unassigned), and an extension is asked once production starts.
- **Languages.** Templates stay Hindi; outgoing text is translated per party language by Gemini (cached), with
  Hindi as the labelled fallback. The website uses Google's website translator, loaded only when chosen.
