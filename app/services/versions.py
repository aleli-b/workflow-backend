import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.dialects.postgresql import insert

from app.extensions import db
from app.models import Edge, Execution, Node, Pipeline, PipelineVersion
from app.models.execution import ACTIVE_STATUSES
from app.services.errors import ConflictError, NotFoundError, ValidationError
from app.services.handlers import validate_config
from app.services.pipelines import get_owned_pipeline

COALESCE_WINDOW = timedelta(seconds=60)
NODE_FIELDS = ("type", "label", "position_x", "position_y", "config")


def lock_pipeline(pipeline_id: uuid.UUID) -> None:
    db.session.execute(
        db.select(Pipeline.id).where(Pipeline.id == pipeline_id).with_for_update()
    )


def _snapshot(pipeline_id: uuid.UUID) -> dict:
    nodes = db.session.scalars(
        db.select(Node).where(Node.pipeline_id == pipeline_id).order_by(Node.id)
    ).all()
    edges = db.session.scalars(
        db.select(Edge).where(Edge.pipeline_id == pipeline_id).order_by(Edge.id)
    ).all()
    return {"nodes": [n.to_dict() for n in nodes], "edges": [e.to_dict() for e in edges]}


def _latest(pipeline_id: uuid.UUID) -> PipelineVersion | None:
    return db.session.scalar(
        db.select(PipelineVersion)
        .where(PipelineVersion.pipeline_id == pipeline_id)
        .order_by(PipelineVersion.version.desc())
        .limit(1)
    )


def _used_by_run(version: PipelineVersion) -> bool:
    return db.session.scalar(
        db.select(Execution.id)
        .where(
            Execution.pipeline_id == version.pipeline_id,
            Execution.pipeline_version == version.version,
        )
        .limit(1)
    ) is not None


def record_version(
    pipeline_id: uuid.UUID, user_id: uuid.UUID, coalesce: bool = True
) -> PipelineVersion:
    lock_pipeline(pipeline_id)
    snapshot = _snapshot(pipeline_id)
    latest = _latest(pipeline_id)
    if latest and latest.snapshot == snapshot:
        return latest
    if (
        coalesce
        and latest
        and datetime.now(timezone.utc) - latest.created_at < COALESCE_WINDOW
        and not _used_by_run(latest)
    ):
        latest.snapshot = snapshot
        return latest

    version = PipelineVersion(
        pipeline_id=pipeline_id,
        version=latest.version + 1 if latest else 1,
        snapshot=snapshot,
        created_by=user_id,
    )
    db.session.add(version)
    db.session.execute(
        db.update(Pipeline).where(Pipeline.id == pipeline_id).values(version=version.version)
    )
    return version


def list_versions(user_id: uuid.UUID, pipeline_id: uuid.UUID) -> list[PipelineVersion]:
    pipeline = get_owned_pipeline(user_id, pipeline_id)
    return list(
        db.session.scalars(
            db.select(PipelineVersion)
            .where(PipelineVersion.pipeline_id == pipeline.id)
            .order_by(PipelineVersion.version.desc())
        ).all()
    )


def get_version(user_id: uuid.UUID, pipeline_id: uuid.UUID, version: int) -> PipelineVersion:
    pipeline = get_owned_pipeline(user_id, pipeline_id)
    found = db.session.scalar(
        db.select(PipelineVersion).where(
            PipelineVersion.pipeline_id == pipeline.id,
            PipelineVersion.version == version,
        )
    )
    if found is None:
        raise NotFoundError("version not found")
    return found


def _diff_items(old: list[dict], new: list[dict]) -> dict:
    before = {item["id"]: item for item in old}
    after = {item["id"]: item for item in new}
    return {
        "added": [after[i] for i in sorted(after.keys() - before.keys())],
        "removed": [before[i] for i in sorted(before.keys() - after.keys())],
        "modified": [
            {
                "id": i,
                "fields": sorted(k for k in after[i] if before[i].get(k) != after[i][k]),
                "before": before[i],
                "after": after[i],
            }
            for i in sorted(before.keys() & after.keys())
            if before[i] != after[i]
        ],
    }


def diff_versions(
    user_id: uuid.UUID, pipeline_id: uuid.UUID, from_version: int | None, to_version: int | None
) -> dict:
    if from_version is None or to_version is None:
        raise ValidationError("from and to must be version numbers")
    old = get_version(user_id, pipeline_id, from_version).snapshot
    new = get_version(user_id, pipeline_id, to_version).snapshot
    return {
        "from": from_version,
        "to": to_version,
        "nodes": _diff_items(old["nodes"], new["nodes"]),
        "edges": _diff_items(old["edges"], new["edges"]),
    }


def rollback(user_id: uuid.UUID, pipeline_id: uuid.UUID, version: int) -> PipelineVersion:
    target = get_version(user_id, pipeline_id, version)
    lock_pipeline(target.pipeline_id)

    running = db.session.scalar(
        db.select(Execution.id)
        .where(
            Execution.pipeline_id == target.pipeline_id,
            Execution.status.in_(ACTIVE_STATUSES),
        )
        .limit(1)
    )
    if running:
        raise ConflictError("can't roll back while the pipeline is running")

    nodes = []
    for n in target.snapshot["nodes"]:
        try:
            config = validate_config(n["type"], n["config"])
        except ValidationError as e:
            raise ValidationError(f"node '{n['label']}': {e}")
        nodes.append({
            "id": uuid.UUID(n["id"]),
            "pipeline_id": target.pipeline_id,
            "type": n["type"],
            "label": n["label"],
            "position_x": n["position"]["x"],
            "position_y": n["position"]["y"],
            "config": config,
        })
    edges = [
        {
            "id": uuid.UUID(e["id"]),
            "pipeline_id": target.pipeline_id,
            "source_node_id": uuid.UUID(e["source"]),
            "target_node_id": uuid.UUID(e["target"]),
        }
        for e in target.snapshot["edges"]
    ]

    db.session.execute(
        db.delete(Node).where(
            Node.pipeline_id == target.pipeline_id,
            Node.id.not_in([n["id"] for n in nodes]),
        )
    )
    db.session.execute(db.delete(Edge).where(Edge.pipeline_id == target.pipeline_id))
    if nodes:
        stmt = insert(Node).values(nodes)
        db.session.execute(
            stmt.on_conflict_do_update(
                index_elements=[Node.id],
                set_={field: stmt.excluded[field] for field in NODE_FIELDS},
            )
        )
    if edges:
        db.session.execute(insert(Edge).values(edges))

    db.session.expire_all()
    restored = record_version(target.pipeline_id, user_id, coalesce=False)
    db.session.commit()
    return restored