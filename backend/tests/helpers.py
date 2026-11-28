from sqlalchemy import select

from app import clock
from app.agent import events, graph
from app.agent.tools import asks
from app.db import session as dbs
from app.db.models import Approval, Ask, Buyer, Member, Message, Order


def fresh():
    from app import seed

    dbs.init_engine()
    seed.reset_all()


def member(s, en: str) -> Member:
    return s.execute(select(Member).where(Member.name_en == en)).scalars().one()


def buyer(s) -> Buyer:
    return s.execute(select(Buyer).order_by(Buyer.created_at)).scalars().first()


def say(party_key: str, text: str = "", *, button_id: str | None = None, image_url: str | None = None,
        external_id: str | None = None) -> dict:
    ptype, pid = party_key.split(":")
    with dbs.session_scope() as s:
        m = Message(direction="in", channel="simulator", party_type=ptype,
                    member_id=pid if ptype == "member" else None, buyer_id=pid if ptype == "buyer" else None,
                    text=text, image_url=image_url, entities={"button_id": button_id} if button_id else {},
                    external_id=external_id, at=clock.now())
        s.add(m)
        s.flush()
        mid = m.id
    res = events.dispatch({"type": "inbound", "message_id": mid})
    assert res["ok"], res
    return res


def open_ask(s, party_id: str, kind: str | None = None) -> Ask | None:
    return asks.latest_open(s, "member" if party_id.startswith("mem") else "buyer", party_id,
                            (kind,) if kind else None)


def the_order(s) -> Order:
    return s.execute(select(Order).where(Order.is_demo_history.is_(False)).order_by(Order.created_at.desc())).scalars().first()


def pending_approval(s, order_id: str, type: str) -> Approval | None:
    return s.execute(select(Approval).where(Approval.order_id == order_id, Approval.type == type,
                                            Approval.status == "pending")).scalars().first()


def outbox(s, party_id: str) -> list[Message]:
    return list(s.execute(select(Message).where(Message.direction == "out",
                                                (Message.member_id == party_id) | (Message.buyer_id == party_id))
                          .order_by(Message.at, Message.id)).scalars())
