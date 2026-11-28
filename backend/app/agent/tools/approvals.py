"""Approval gates. Money, legal and personal-data actions check for an approved row
themselves (require_approved) — prompts alone are never trusted."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import audit, clock
from ...db.models import Approval, Member
from ..runtime import tool, trace


class ApprovalRequired(Exception):
    pass


@tool("request_approval")
def request(s: Session, *, order_id: str | None, type: str, payload: dict, approvers: list[str],
            quorum: dict) -> Approval:
    for old in s.execute(select(Approval).where(Approval.order_id == order_id, Approval.type == type,
                                                Approval.status == "pending")).scalars():
        old.status = "superseded"
        old.decided_at = clock.now()
    a = Approval(order_id=order_id, type=type, payload=payload, approvers=list(dict.fromkeys(approvers)), quorum=quorum,
                 votes={})
    s.add(a)
    s.flush()
    return a


def tally(a: Approval, leader_id: str) -> dict:
    votes = a.votes or {}
    q = a.quorum or {}
    leader_vote = votes.get(leader_id, {}).get("vote")
    member_yes = sum(1 for mid, v in votes.items() if mid != leader_id and v.get("vote") == "yes")
    member_no = sum(1 for mid, v in votes.items() if mid != leader_id and v.get("vote") == "no")
    other_approvers = [m for m in a.approvers if m != leader_id]
    need_members = min(int(q.get("members", 0)), len(other_approvers))
    status = "pending"
    if q.get("leader", True) and leader_vote == "no":
        status = "rejected"
    elif (not q.get("leader", True) or leader_vote == "yes") and member_yes >= need_members:
        status = "approved"
    elif need_members and len(other_approvers) - member_no < need_members:
        status = "rejected"  # quorum can no longer be reached
    return {"status": status, "leader": leader_vote, "member_yes": member_yes, "member_no": member_no,
            "need_members": need_members}


def vote(s: Session, a: Approval, member: Member, decision: str, *, via: str, leader_id: str) -> dict:
    """Record one vote. Returns the tally; tally['changed'] is True when the approval was decided by this vote."""
    if a.status != "pending":
        return {**tally(a, leader_id), "changed": False, "status": a.status, "ignored": "not pending"}
    if member.id not in (a.approvers or []):
        return {**tally(a, leader_id), "changed": False, "ignored": "not an approver"}
    decision = "yes" if decision in ("yes", "approve", "approved", "हाँ") else "no"
    votes = dict(a.votes or {})
    votes[member.id] = {"vote": decision, "at": clock.now().isoformat(), "via": via}
    a.votes = votes
    t = tally(a, leader_id)
    changed = t["status"] != "pending"
    if changed:
        a.status = t["status"]
        a.decided_at = clock.now()
    audit.append(s, actor="leader" if member.id == leader_id else "member", actor_id=member.id,
                 action=f"approval.vote.{decision}", entity="approval", entity_id=a.id,
                 data={"type": a.type, "order_id": a.order_id, "via": via, "status": a.status})
    trace("event", "approval_vote", {"approval": a.id, "type": a.type, "member": member.name, "vote": decision, "via": via},
          {"status": a.status, **t}, order_id=a.order_id)
    return {**t, "changed": changed}


def latest(s: Session, order_id: str, type: str) -> Approval | None:
    return s.execute(select(Approval).where(Approval.order_id == order_id, Approval.type == type)
                     .order_by(Approval.created_at.desc())).scalars().first()


def require_approved(s: Session, order_id: str, type: str, approval_id: str | None = None) -> Approval:
    q = select(Approval).where(Approval.order_id == order_id, Approval.type == type, Approval.status == "approved")
    if approval_id:
        q = q.where(Approval.id == approval_id)
    a = s.execute(q.order_by(Approval.decided_at.desc())).scalars().first()
    if a is None:
        trace("error", "approval_missing", {"order_id": order_id, "type": type}, {"blocked": True}, status="error",
              order_id=order_id)
        raise ApprovalRequired(f"no approved '{type}' approval for order {order_id}")
    return a


def pending(s: Session, order_id: str | None = None) -> list[Approval]:
    q = select(Approval).where(Approval.status == "pending")
    if order_id:
        q = q.where(Approval.order_id == order_id)
    return list(s.execute(q.order_by(Approval.created_at)).scalars())
