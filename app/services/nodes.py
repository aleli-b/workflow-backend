import math
import uuid

from app.extensions import db
from app.models import Node
from app.services.errors import NotFoundError, ValidationError
from app.services.pipelines import get_owned_pipeline
from app.services.handlers import HANDLERS, validate_config
from app.services.versions import lock_pipeline, record_version

NODE_TYPES = {"default", "input", "output"}


def _require_object(data) -> dict:
    if not isinstance(data, dict):
        raise ValidationError("body must be a JSON object")
    return data


def _clean_label(value) -> str:
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 100:
        raise ValidationError("label must be 1-100 characters")
    return value.strip()


def _clean_type(value) -> str:
    if not isinstance(value, str) or value not in HANDLERS:
        raise ValidationError("unknown node type")
    return value


def _clean_position(value) -> tuple[float, float]:
    if not isinstance(value, dict):
        raise ValidationError("position must be {x, y}")
    coords = []
    for axis in ("x", "y"):
        n = value.get(axis)
        if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n):
            raise ValidationError(f"position.{axis} must be a finite number")
        coords.append(float(n))
    return coords[0], coords[1]


def get_owned_node(user_id: uuid.UUID, node_id: uuid.UUID) -> Node:
    from app.models import Pipeline

    node = db.session.scalar(
        db.select(Node)
        .join(Pipeline, Node.pipeline_id == Pipeline.id)
        .where(
            Node.id == node_id,
            Pipeline.owner_id == user_id,
            Pipeline.is_active.is_(True),
        )
    )
    if node is None:
        raise NotFoundError("node not found")
    return node


def list_nodes(user_id: uuid.UUID, pipeline_id: uuid.UUID) -> list[Node]:
    pipeline = get_owned_pipeline(user_id, pipeline_id)
    return list(
        db.session.scalars(
            db.select(Node)
            .where(Node.pipeline_id == pipeline.id)
            .order_by(Node.created_at)
        ).all()
    )


def create_node(user_id: uuid.UUID, pipeline_id: uuid.UUID, data) -> Node:
    data = _require_object(data)
    pipeline = get_owned_pipeline(user_id, pipeline_id)
    lock_pipeline(pipeline.id)
    x, y = _clean_position(data.get("position", {"x": 0, "y": 0}))
    node_type = _clean_type(data.get("type"))
    node = Node(
        pipeline_id=pipeline.id,
        type=node_type,
        label=_clean_label(data.get("label")),
        position_x=x,
        position_y=y,
        config=validate_config(node_type, data.get("config", {})),
    )
    db.session.add(node)
    record_version(pipeline.id, user_id)
    db.session.commit()
    return node


def update_node(user_id: uuid.UUID, node_id: uuid.UUID, data) -> Node:
    data = _require_object(data)
    node = get_owned_node(user_id, node_id)
    lock_pipeline(node.pipeline_id)
    if "label" in data:
        node.label = _clean_label(data["label"])
    if "type" in data or "config" in data:
        new_type = _clean_type(data["type"]) if "type" in data else node.type
        node.config = validate_config(new_type, data.get("config", node.config))
        node.type = new_type
    if "position" in data:
        node.position_x, node.position_y = _clean_position(data["position"])
    record_version(node.pipeline_id, user_id)
    db.session.commit()
    return node


def delete_node(user_id: uuid.UUID, node_id: uuid.UUID) -> None:
    node = get_owned_node(user_id, node_id)
    pipeline_id = node.pipeline_id
    lock_pipeline(pipeline_id)
    db.session.delete(node)
    record_version(pipeline_id, user_id)
    db.session.commit()