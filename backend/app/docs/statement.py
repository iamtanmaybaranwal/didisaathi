from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from .. import clock
from ..agent.tools import statement as st
from ..config import settings
from ..db.models import Member
from ..domain.money import fmt_inr
from ..templates import hi_date
from .pdf import Doc


def member_statement_pdf(s: Session, m: Member) -> Path:
    data = st.member_statement(s, m)
    d = Doc(f"{m.name} दीदी का हिसाब", f"Member statement · {hi_date(clock.now())} {clock.now().year}")
    d.kv([("कुल कमाई / Total earned", fmt_inr(data["total_earned_paise"])),
          ("कुल पीस / Pieces accepted", str(data["total_pieces"])),
          ("भरोसा / Reliability", f"{round(m.reliability * 100)}%")] + _rating_rows(data.get("rating")))
    rows = [[o["product"], hi_date_from_iso(o["date"]), str(o["pieces"]), fmt_inr(o["amount_paise"]), o["txn_ref"] or "—"]
            for o in data["orders"]]
    if rows:
        d.table(["ऑर्डर / Order", "तारीख / Date", "पीस", "हिस्सा / Share", "Txn"], rows, [52, 28, 18, 30, 50])
    for a in data["active"]:
        d.para(f"चालू ऑर्डर: {a['product']} — {a['assigned']} में से {a['done']} पीस बने।", 10)
    d.ln(3)
    d.stamp("SIMULATED PAYOUT · डेमो, असली पैसा नहीं")
    path = settings.media_dir / "statements" / f"statement_{m.id}.pdf"
    return d.save(path)


def _rating_rows(r: dict | None) -> list[tuple[str, str]]:
    if not r or r.get("score") is None:
        return [("रेटिंग / Rating", "नई दीदी · New")]

    def pct(v):
        return "—" if v is None else f"{round(v * 100)}%"

    return [("रेटिंग / Rating", f"{r['score']:.1f} / 5 · रैंक {r['rank']}"),
            ("गुणवत्ता · समय · पास पीस", f"{pct(r['quality'])} · {pct(r['timing'])} · {pct(r['perfection'])}")]


def hi_date_from_iso(iso: str | None) -> str:
    from datetime import datetime

    if not iso:
        return "—"
    return hi_date(datetime.fromisoformat(iso))
