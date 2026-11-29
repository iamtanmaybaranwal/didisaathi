"""Auto replies come one didi after another (about 2 seconds apart), not all at once."""
from sqlalchemy import select

from app.db import session as dbs
from app.db.models import Job
from tests.helpers import buyer, fresh, member, say


def test_auto_replies_are_spaced_out():
    fresh()
    with dbs.session_scope() as s:
        bkey, lkey = f"buyer:{buyer(s).id}", f"member:{member(s, 'Kiran Devi').id}"
    say(bkey, "200 थैले चाहिए 10 दिन में")
    say(lkey, "हाँ")
    say(bkey, "हाँ")  # capacity questions go to all 12 didis now
    with dbs.session_scope() as s:
        due = sorted(j.due_at for j in s.execute(select(Job).where(Job.kind == "autopilot_reply",
                                                                   Job.status == "pending")).scalars())
    assert len(due) == 12
    gaps = [(b - a).total_seconds() for a, b in zip(due, due[1:])]
    assert all(1.5 <= g <= 2.5 for g in gaps), gaps
    assert 20 <= (due[-1] - due[0]).total_seconds() <= 25
