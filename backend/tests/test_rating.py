"""Star didi rating: quality, timing and perfection; ranking; privacy; messages when an order closes."""
from fastapi.testclient import TestClient

from app.db import session as dbs
from app.domain.rating import Record, rank, score
from app.main import app
from tests.helpers import buyer, fresh, member

client = TestClient(app)


def test_score_weights_and_rounding():
    # quality 9/10, timing 80/100, perfection 98/100 -> 0.4*0.9 + 0.4*0.8 + 0.2*0.98 = 0.876 -> 4.4 / 5
    r = score(Record("a", orders=2, assigned=100, on_time=80, made=100, accepted=98, qc_checks=10, qc_passed=9))
    assert r["score"] == 4.4 and r["stars"] == 4.5 and r["weakest"] == "timing"


def test_missing_part_is_left_out_and_new_didi_has_no_rating():
    # no photo checks yet: timing and perfection only (weights 0.4 and 0.2 scaled up)
    r = score(Record("a", orders=1, assigned=10, on_time=10, made=10, accepted=10))
    assert r["quality"] is None and r["score"] == 5.0 and r["weakest"] is None
    assert score(Record("b"))["score"] is None


def test_ties_share_a_rank_and_top_three_are_stars():
    recs = [Record(i, orders=1, assigned=10, on_time=t, made=10, accepted=10, qc_checks=1, qc_passed=1)
            for i, t in (("a", 10), ("b", 9), ("c", 9), ("d", 5))] + [Record("e")]
    out = {x["member_id"]: x for x in rank(recs)}
    assert [out[k]["rank"] for k in "abcd"] == [1, 2, 2, 4] and out["e"]["rank"] is None
    assert all("star" in out[k]["badges"] for k in "abc") and "star" not in out["d"]["badges"]
    assert "most_on_time" in out["a"]["badges"] and out["e"]["badges"] == ["new"]


def test_seeded_group_ranking_and_privacy():
    fresh()
    r = client.get("/api/ranking")
    assert r.status_code == 200
    rows = {x["name_en"]: x for x in r.json()["members"]}
    assert len(rows) == 12 and all(x["score"] is not None for x in rows.values())
    assert rows["Kiran Devi"]["rank"] == 1
    assert rows["Reena"]["score"] > rows["Pooja"]["score"] > 0
    assert rows["Pooja"]["weakest"] == "quality"
    assert {s["name_en"] for s in r.json()["stars"]} == {"Kiran Devi", "Reena", "Meena"}
    with dbs.session_scope() as s:
        pooja, bid = member(s, "Pooja").id, buyer(s).id
    mine = client.get("/api/ranking", headers={"X-Actor": f"member:{pooja}"}).json()
    assert [x["member_id"] for x in mine["members"]] == [pooja], "a didi sees only her own rating"
    assert len(mine["stars"]) == 3, "but she can see who the star didis are"
    assert client.get("/api/ranking", headers={"X-Actor": f"buyer:{bid}"}).status_code == 403
    st = client.get(f"/api/members/{pooja}/statement", headers={"X-Actor": f"member:{pooja}"}).json()
    assert st["rating"]["member_id"] == pooja
