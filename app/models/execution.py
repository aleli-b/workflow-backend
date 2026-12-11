import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import (
    ForeignKey, Integer, DateTime, String, Text, Index
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db

if TYPE_CHECKING:
    from app.models.pipeline import Pipeline
    from app.models.user import User
    from app.models.node import NodeExecution


def _uuid() -> uuid.UUID:
    return uuid.uuid4()

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)

ACTIVE_STATUSES = ("pending", "running", "cancelling")

class Execution(db.Model):
    __tablename__ = "executions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=_uuid
    )
    pipeline_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pipelines.id", ondelete="CASCADE"),
        nullable=False,
    )
    triggered_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    total_duration_ms: Mapped[int | None] = mapped_column(Integer)
    pipeline_version: Mapped[int | None] = mapped_column(Integer)
    meta: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    pipeline: Mapped["Pipeline"] = relationship(back_populates="executions")
    trigger_user: Mapped["User | None"] = relationship(
        foreign_keys=[triggered_by]
    )
    node_executions: Mapped[list["NodeExecution"]] = relationship(
        back_populates="execution", cascade="all, delete-orphan"
    )
    logs: Mapped[list["ExecutionLog"]] = relationship(
        back_populates="execution", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("idx_executions_pipeline", "pipeline_id"),
        Index(
            "idx_executions_running",
            "status",
            postgresql_where=(status == "running"),
        ),
        Index(
            "uq_executions_pipeline_active",
            "pipeline_id",
            unique=True,
            postgresql_where=status.in_(ACTIVE_STATUSES),
        ),
        Index("idx_executions_created", "created_at"),
    )

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "pipeline_id": str(self.pipeline_id),
            "triggered_by": str(self.triggered_by) if self.triggered_by else None,
            "status": self.status,
            "error": (self.meta or {}).get("error"),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "total_duration_ms": self.total_duration_ms,
            "pipeline_version": self.pipeline_version,
            "created_at": self.created_at.isoformat(),
        }

class ExecutionLog(db.Model):
    __tablename__ = "execution_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    execution_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("executions.id", ondelete="CASCADE"),
        nullable=False,
    )
    node_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    level: Mapped[str] = mapped_column(String, nullable=False, default="info")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    execution: Mapped["Execution"] = relationship(back_populates="logs")

    __table_args__ = (
        Index("idx_logs_execution", "execution_id", "created_at"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "node_id": str(self.node_id) if self.node_id else None,
            "level": self.level,
            "message": self.message,
            "created_at": self.created_at.isoformat(),
        }