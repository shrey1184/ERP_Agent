"""Decides when two sets of fields describe the same branch, and merges duplicate cases."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Status, Submission
from .tools import log

# If both sides have one of these and the values differ, they are NOT the same branch.
CONFLICT_FIELDS = ("branch_id", "city", "state", "pincode")
# At least one of these must be present on both sides and equal.
MATCH_FIELDS = ("branch_id", "branch_name")
# Only unfinished cases can absorb new data.
OPEN = (Status.AWAITING_CLIENT, Status.FAILED)


def _key(data: dict, name: str) -> str:
    return re.sub(r"[\W_]+", "", str(data.get(name) or "").casefold())


def same_branch(a: dict, b: dict) -> bool:
    if any(_key(a, f) and _key(b, f) and _key(a, f) != _key(b, f) for f in CONFLICT_FIELDS):
        return False
    return any(_key(a, f) and _key(a, f) == _key(b, f) for f in MATCH_FIELDS)


def open_cases(db: Session, client_email: str | None = None) -> list[Submission]:
    q = select(Submission).where(Submission.status.in_(OPEN)).order_by(Submission.id)
    if client_email:
        q = q.where(Submission.client_email == client_email)
    return [s for s in db.scalars(q) if s.data.get("kind") != "batch"]   # batches are never merged


def find_same_branch(db: Session, client_email: str, fields: dict) -> Submission | None:
    """Same sender, same branch, still open. If several cases match, don't guess."""
    found = [s for s in open_cases(db, client_email) if same_branch(s.data, fields)]
    return found[0] if len(found) == 1 else None


def resolve_merged(db: Session, sub: Submission) -> Submission:
    """A reply quoting the REF of a merged case belongs to the case it was merged into."""
    while sub.status == Status.MERGED:
        ref = next(e.detail for e in reversed(sub.events) if e.kind == "merged_into")
        sub = db.scalar(select(Submission).where(Submission.ref == ref))
    return sub


def merge_cases(db: Session, target: Submission, source: Submission) -> None:
    """Move source's data into target (source is newer, so its values win). Does not run the graph."""
    target.data = {**target.data, **source.data}
    target.outbound_ids = [*target.outbound_ids, *source.outbound_ids]  # keeps In-Reply-To matching
    target.last_inbound_id = source.last_inbound_id or target.last_inbound_id
    target.staged = False
    source.status = Status.MERGED
    source.issues = []
    db.commit()
    log(db, source, "merged_into", target.ref)
    log(db, target, "merged", f"Added data from REF-{source.ref}")
