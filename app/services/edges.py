import uuid

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Edge, Node, Pipeline
from app.services.errors import ConflictError, NotFoundError, ValidationError
from app.services.pipelines import get_owned_pipeline


def _require_object(data) -> dict:
    if not isinstance(data, dict):
        raise ValidationError("body must be a JSON object")
    return data


def _parse_node_id(value, field: str) -> uuid.UUID:
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a node id")
    try:
        return uuid.UUID(value)
    except ValueError:
        raise ValidationError(f"{field} must be a node id")


def _creates_cycle(
    pipeline_id: uuid.UUID, source_id: uuid.UUID, target_id: uuid.UUID
) -> bool:
    rows = db.session.execute(
        db.select(Edge.source_node_id, Edge.target_node_id).where(
            Edge.pipeline_id == pipeline_id
        )
    ).all()
    graph: dict[uuid.UUID, list[uuid.UUID]] = {}
    for src, dst in rows:
        graph.setdefault(src, []).append(dst)

    stack, seen = [target_id], set()
    while stack:
        node = stack.pop()
        if node == source_id:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(graph.get(node, []))
    return False


def get_owned_edge(user_id: uuid.UUID, edge_id: uuid.UUID) -> Edge:
    edge = db.session.scalar(
        db.select(Edge)
        .join(Pipeline, Edge.pipeline_id == Pipeline.id)
        .where(
            Edge.id == edge_id,
            Pipeline.owner_id == user_id,
            Pipeline.is_active.is_(True),
        )
    )
    if edge is None:
        raise NotFoundError("edge not found")
    return edge


def list_edges(user_id: uuid.UUID, pipeline_id: uuid.UUID) -> list[Edge]:
    pipeline = get_owned_pipeline(user_id, pipeline_id)
    return list(
        db.session.scalars(
            db.select(Edge).where(Edge.pipeline_id == pipeline.id)
        ).all()
    )


def create_edge(user_id: uuid.UUID, pipeline_id: uuid.UUID, data) -> Edge:
    data = _require_object(data)
    pipeline = get_owned_pipeline(user_id, pipeline_id)

    source_id = _parse_node_id(data.get("source"), "source")
    target_id = _parse_node_id(data.get("target"), "target")
    if source_id == target_id:
        raise ValidationError("a node can't connect to itself")

    found = set(
        db.session.scalars(
            db.select(Node.id).where(
                Node.pipeline_id == pipeline.id,
                Node.id.in_([source_id, target_id]),
            )
        ).all()
    )
    if found != {source_id, target_id}:
        raise ValidationError("source and target must be nodes in this pipeline")

    if _creates_cycle(pipeline.id, source_id, target_id):
        raise ValidationError("this connection would create a cycle")

    edge = Edge(
        pipeline_id=pipeline.id,
        source_node_id=source_id,
        target_node_id=target_id,
    )
    db.session.add(edge)
    try:
        db.session.commit()
    except IntegrityError as e:
        db.session.rollback()
        constraint = getattr(getattr(e.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_edge_unique":
            raise ConflictError("edge already exists")
        raise
    return edge


def delete_edge(user_id: uuid.UUID, edge_id: uuid.UUID) -> None:
    edge = get_owned_edge(user_id, edge_id)
    db.session.delete(edge)
    db.session.commit()