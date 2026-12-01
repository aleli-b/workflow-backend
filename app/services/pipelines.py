import uuid

from app.extensions import db
from app.models import Pipeline
from app.services.errors import NotFoundError, ValidationError


def get_owned_pipeline(user_id: uuid.UUID, pipeline_id: uuid.UUID) -> Pipeline:
    pipeline = db.session.scalar(
        db.select(Pipeline).where(
            Pipeline.id == pipeline_id,
            Pipeline.owner_id == user_id,
            Pipeline.is_active.is_(True),
        )
    )
    if pipeline is None:
        raise NotFoundError("pipeline not found")
    return pipeline


def list_pipelines(user_id: uuid.UUID) -> list[Pipeline]:
    return list(
        db.session.scalars(
            db.select(Pipeline)
            .where(Pipeline.owner_id == user_id, Pipeline.is_active.is_(True))
            .order_by(Pipeline.created_at.desc())
        ).all()
    )


def create_pipeline(user_id: uuid.UUID, name) -> Pipeline:
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        raise ValidationError("name must be 1-100 characters")
    pipeline = Pipeline(owner_id=user_id, name=name.strip())
    db.session.add(pipeline)
    db.session.commit()
    return pipeline