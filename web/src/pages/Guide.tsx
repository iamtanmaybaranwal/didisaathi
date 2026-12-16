import { Link } from "react-router-dom";
import Icon from "../components/Icon";
import { useTour } from "../components/Tour";
import { Card, PageTitle } from "../components/ui";
import { TOUR_STEPS } from "../lib/tourSteps";

const PAGE_NAME: Record<string, string> = {
  "/": "Home", "/simulator": "Simulator", "/approvals": "Approvals", "/trace": "Agent trace", "/ledger": "Ledger", "/ranking": "Star didis",
  "/audit": "Audit", "/settings": "Settings", "/guide": "Steps to do",
};

export default function Guide() {
  const { start } = useTour();
  const steps = TOUR_STEPS.filter((s) => s.id !== "done");
  return (
    <div className="space-y-5">
      <PageTitle hi="कैसे करें · Steps to do" en="Try a full order, from the buyer's message to every didi's payout, step by step"
        right={<button className="btn-primary" onClick={() => start(0)}><Icon name="compass" size={16} /> टूर शुरू करें · Start the tour</button>} />
      <Card>
        <p className="text-sm text-mauve">
          Everything here is demo data, so try anything. Money is never real: payments are TEST MODE and payouts are SIMULATED.
          The whole flow takes about 5 minutes.
        </p>
      </Card>
      <ol className="space-y-3">
        {steps.map((s, i) => (
          <li key={s.id} className="card flex flex-col gap-3 p-4 sm:flex-row sm:items-start">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-pink-600 font-bold text-white">{i + 1}</span>
            <div className="min-w-0 flex-1">
              <h2 className="hi text-base font-bold text-rose-ink">{s.hi}</h2>
              <p className="text-xs font-semibold text-mauve">{s.en}</p>
              <p className="mt-1 text-sm leading-relaxed text-rose-ink">{s.body}</p>
              {s.say ? <p className="hi mt-2 inline-block rounded-2xl bg-pink-50 px-3 py-1.5 text-sm font-semibold text-pink-800 ring-1 ring-pink-200">“{s.say}”</p> : null}
            </div>
            <div className="flex shrink-0 gap-2 sm:flex-col">
              <Link to={s.route} className="btn-soft !py-1.5 text-center">{PAGE_NAME[s.route] ?? "Open"} ↗</Link>
              <button className="btn-ghost !py-1.5" onClick={() => start(TOUR_STEPS.indexOf(s))}>Show me</button>
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
