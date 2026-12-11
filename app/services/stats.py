import uuid

from app.extensions import db
from app.services.pipelines import get_owned_pipeline

EMPTY = {
    "total_runs": 0,
    "success_rate": None,
    "median_duration_ms": None,
    "rolling_avg_duration_ms": None,
    "last_run_at": None,
}


def _row(row) -> dict:
    data = dict(row._mapping)
    data["pipeline_id"] = str(data["pipeline_id"])
    data["last_run_at"] = data["last_run_at"].isoformat() if data["last_run_at"] else None
    data["total_runs"] = data["total_runs"] or 0
    return data


def get_stats(user_id: uuid.UUID, pipeline_id: uuid.UUID) -> dict:
    pipeline = get_owned_pipeline(user_id, pipeline_id)
    row = db.session.execute(
        db.text("SELECT * FROM pipeline_stats WHERE pipeline_id = :id"),
        {"id": str(pipeline.id)},
    ).first()
    return _row(row) if row else {"pipeline_id": str(pipeline.id), **EMPTY}


def list_stats(user_id: uuid.UUID) -> list[dict]:
    rows = db.session.execute(
        db.text("""
            SELECT p.id AS pipeline_id, p.name,
                   s.total_runs, s.success_rate, s.median_duration_ms,
                   s.rolling_avg_duration_ms, s.last_run_at
            FROM pipelines p
            LEFT JOIN pipeline_stats s ON s.pipeline_id = p.id
            WHERE p.owner_id = :user_id AND p.is_active
            ORDER BY p.created_at DESC
        """),
        {"user_id": str(user_id)},
    )
    return [_row(r) for r in rows]


def refresh_stats() -> None:
    db.session.execute(db.text("REFRESH MATERIALIZED VIEW CONCURRENTLY pipeline_stats"))
    db.session.commit()