from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class Status:
    RECEIVED = "RECEIVED"
    AWAITING_CLIENT = "AWAITING_CLIENT"
    STAGED = "STAGED"
    UPLOADED = "UPLOADED"
    ESCALATED = "ESCALATED"   # too many rounds / needs a human
    FAILED = "FAILED"
    MERGED = "MERGED"         # duplicate, its data now lives in another case


class Submission(Base):
    """One client request == one branch onboarding case, possibly spanning many emails."""

    __tablename__ = "submissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    ref: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    client_email: Mapped[str] = mapped_column(String(255))
    subject: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(32), default=Status.RECEIVED)
    data: Mapped[dict] = mapped_column(JSON, default=dict)      # always REASSIGN, never mutate
    issues: Mapped[list] = mapped_column(JSON, default=list)
    rounds: Mapped[int] = mapped_column(Integer, default=0)     # clarification emails sent
    staged: Mapped[bool] = mapped_column(default=False)         # import_branch succeeded
    erp_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    outbound_ids: Mapped[list] = mapped_column(JSON, default=list)  # Message-IDs we sent
    last_inbound_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)

    events: Mapped[list["Event"]] = relationship(
        order_by="Event.id", cascade="all, delete-orphan", back_populates="submission"
    )


class Event(Base):
    """Audit trail: every plan decision, tool call and email."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(Text, default="")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)

    submission: Mapped[Submission] = relationship(back_populates="events")


class ProcessedMessage(Base):
    """Idempotency: an email is processed once even if the poller sees it twice."""

    __tablename__ = "processed_messages"

    message_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
