from __future__ import annotations

from sqlalchemy.orm import Session

from .. import clock
from ..agent.runtime import tool
from ..agent.tools import common
from ..config import settings
from ..db.models import Order
from ..domain.money import fmt_inr
from ..templates import hi_date
from .pdf import Doc


@tool("create_invoice")
def create_invoice(s: Session, o: Order) -> str:
    g = common.group_of(s, o)
    b = common.buyer_of(s, o)
    p = common.product_of(s, o)
    qty = o.accepted_total or o.qty or 0
    total = qty * (o.quoted_price_paise or 0)
    d = Doc("बिल / Invoice", f"{g.name}, {g.village}, {g.district}")
    d.kv([
        ("बिल नंबर / Invoice no.", f"INV-{o.id[-8:].upper()}"),
        ("तारीख / Date", f"{hi_date(clock.now())} {clock.now().year}"),
        ("ख़रीदार / Buyer", b.name),
        ("डिलीवरी / Delivery", o.delivery_place or b.address or "—"),
    ])
    d.table(["सामान / Item", "पीस / Qty", "दर / Rate", "रकम / Amount"],
            [[f"{p.name_hi} ({p.name_en})", str(qty), fmt_inr(o.quoted_price_paise or 0), fmt_inr(total)]],
            [80, 28, 32, 38])
    d.para(f"कुल / Total: {fmt_inr(total)}", 14, True)
    d.ln(2)
    d.para("दाम का हिसाब खुला है: सामान + मज़दूरी + ख़र्च + समूह का मार्जिन। "
           "Fair price = material + labour + overhead + group margin.", 9)
    d.ln(4)
    d.stamp("TEST MODE · असली पैसा नहीं · Prototype invoice, not a tax invoice")
    path = settings.media_dir / "invoices" / f"invoice_{o.id}.pdf"
    d.save(path)
    return "/media/invoices/" + path.name
