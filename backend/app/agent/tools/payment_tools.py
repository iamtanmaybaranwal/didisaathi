from __future__ import annotations

from sqlalchemy.orm import Session

from ...db.models import Order, Payment, new_id
from ...integrations import payments
from ..runtime import tool
from . import common


@tool("create_payment_link")
def create_payment_link(s: Session, o: Order, amount_paise: int) -> dict:
    p = common.product_of(s, o)
    g = common.group_of(s, o)
    pid = new_id("pay")
    link = payments.create_link(pid, o.id, amount_paise,
                                f"{g.name}: {o.accepted_total} x {p.name_en if p else 'pieces'} (TEST MODE)")
    pay = Payment(id=pid, order_id=o.id, amount_paise=amount_paise, link_url=link["url"], provider=link["provider"],
                  provider_ref=link["ref"], simulated=link["simulated"], status="created")
    s.add(pay)
    s.flush()
    return {"payment_id": pid, **link}
