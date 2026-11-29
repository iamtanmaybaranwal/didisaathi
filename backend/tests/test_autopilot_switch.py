"""With the didis switched to manual, nobody answers by herself; switching back turns the autopilot on again."""
from fastapi.testclient import TestClient

from app import scheduler
from app.agent import events
from app.agent.tools import asks
from app.db import session as dbs
from app.main import app
from tests.helpers import buyer, fresh, member, say, the_order

client = TestClient(app)


def test_manual_mode_stops_automatic_replies():
    fresh()
    with dbs.session_scope() as s:
        bkey, lkey = f"buyer:{buyer(s).id}", f"member:{member(s, 'Kiran Devi').id}"
    r = client.post("/api/sim/autopilot", json={"on": False})
    assert r.status_code == 200 and r.json()["members"] == 12
    say(bkey, "200 थैले चाहिए 10 दिन में")
    say(lkey, "हाँ")
    say(bkey, "हाँ")
    scheduler.time_warp(0.2)
    events.drain()
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.substage == "capacity_check", "still waiting: nobody answered by herself"
        assert len(asks.open_asks(s, order_id=o.id, kind="capacity")) == 12
    client.post("/api/sim/autopilot", json={"on": True})
    with dbs.session_scope() as s:
        assert all(member(s, en).autopilot for en in ("Sunita", "Reena", "Geeta"))
