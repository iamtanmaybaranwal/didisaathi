from sqlalchemy import text

from app import audit
from app.db import session as dbs


def test_chain_verifies_and_detects_tampering():
    dbs.init_engine()
    dbs.drop_all()
    dbs.create_all()
    with dbs.session_scope() as s:
        for i in range(5):
            audit.append(s, actor="agent", action="test", entity="order", entity_id=f"o{i}", data={"i": i, "हिंदी": "हाँ"})
    with dbs.session_scope() as s:
        res = audit.verify(s)
        assert res["ok"] is True and res["checked"] == 5
    with dbs.session_scope() as s:
        s.execute(text("UPDATE audit_log SET data = :d WHERE id = 3"), {"d": '{"i": 999}'})
    with dbs.session_scope() as s:
        res = audit.verify(s)
        assert res["ok"] is False and res["broken_at"] == 3
