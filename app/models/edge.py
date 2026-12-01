import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    ForeignKey, UniqueConstraint, Index
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db

if TYPE_CHECKING:
    from app.models.pipeline import Pipeline
    from app.models.node import Node


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


class Edge(db.Model):
    __tablename__ = "edges"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=_uuid
    )
    pipeline_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pipelines.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("nodes.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("nodes.id", ondelete="CASCADE"),
        nullable=False,
    )

    pipeline: Mapped["Pipeline"] = relationship(back_populates="edges")
    source_node: Mapped["Node"] = relationship(
        foreign_keys=[source_node_id], back_populates="outgoing_edges"
    )
    target_node: Mapped["Node"] = relationship(
        foreign_keys=[target_node_id], back_populates="incoming_edges"
    )

    __table_args__ = (
        UniqueConstraint(
            "pipeline_id", "source_node_id", "target_node_id",
            name="uq_edge_unique",
        ),
        Index("idx_edges_source", "source_node_id"),
        Index("idx_edges_target", "target_node_id"),
    )

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "source": str(self.source_node_id),
            "target": str(self.target_node_id),
        }