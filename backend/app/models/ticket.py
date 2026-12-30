from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow
from app.models.enums import TicketPriority, TicketStatus
from app.models.types import UTCDateTime, timestamp_server_default


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        UniqueConstraint("ticket_no", name="uk_tickets_ticket_no"),
        Index("idx_tickets_creator_status", "creator_id", "status", "is_deleted", "created_at"),
        Index("idx_tickets_status_updated", "status", "is_deleted", "updated_at"),
        Index("idx_tickets_assignee_status", "assignee_id", "status", "is_deleted", "created_at"),
        Index("idx_tickets_fault_priority", "fault_type", "priority", "is_deleted", "created_at"),
        CheckConstraint(
            "status IN ('pending','processing','resolved','closed')", name="ticket_status_valid"
        ),
        CheckConstraint("priority IN ('P1','P2','P3','P4')", name="ticket_priority_valid"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ticket_no: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    fault_type: Mapped[str] = mapped_column(String(50), nullable=False)
    priority: Mapped[str] = mapped_column(String(10), nullable=False, default=TicketPriority.P3.value)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=TicketStatus.PENDING.value
    )
    creator_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    assignee_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    ai_analysis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    solution: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utcnow, server_default=timestamp_server_default()
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
        server_default=timestamp_server_default(),
    )

    status_logs: Mapped[list["TicketStatusLog"]] = relationship(
        "TicketStatusLog",
        back_populates="ticket",
        lazy="raise",
        order_by="TicketStatusLog.id",
    )


class TicketStatusLog(Base):
    __tablename__ = "ticket_status_logs"
    __table_args__ = (
        Index("idx_ticket_status_logs_ticket_created", "ticket_id", "created_at"),
        Index("idx_ticket_status_logs_operator", "operator_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("tickets.id", ondelete="RESTRICT"), nullable=False
    )
    from_status: Mapped[str] = mapped_column(String(20), nullable=False)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    operator_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utcnow, server_default=timestamp_server_default()
    )
    ticket: Mapped[Ticket] = relationship("Ticket", back_populates="status_logs")
