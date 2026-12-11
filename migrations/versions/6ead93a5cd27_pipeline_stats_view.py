"""pipeline stats view

Revision ID: 6ead93a5cd27
Revises: 07f9914b82f6
Create Date: 2026-12-11 10:01:56.797003

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6ead93a5cd27'
down_revision: Union[str, Sequence[str], None] = '07f9914b82f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE MATERIALIZED VIEW pipeline_stats AS
        WITH finished AS (
            SELECT pipeline_id, status, total_duration_ms, finished_at,
                   row_number() OVER (PARTITION BY pipeline_id ORDER BY finished_at DESC) AS recency
            FROM executions
            WHERE status IN ('success', 'failed', 'cancelled')
        )
        SELECT p.id AS pipeline_id,
               count(f.status) AS total_runs,
               avg((f.status = 'success')::int)::float AS success_rate,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY f.total_duration_ms) AS median_duration_ms,
               (avg(f.total_duration_ms) FILTER (WHERE f.recency <= 10))::float AS rolling_avg_duration_ms,
               max(f.finished_at) AS last_run_at
        FROM pipelines p
        LEFT JOIN finished f ON f.pipeline_id = p.id
        GROUP BY p.id
    """)
    op.execute("CREATE UNIQUE INDEX uq_pipeline_stats_pipeline ON pipeline_stats (pipeline_id)")


def downgrade() -> None:
    op.execute("DROP MATERIALIZED VIEW pipeline_stats")
