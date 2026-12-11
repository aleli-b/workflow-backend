from flask import Flask, jsonify
from app.config import Config
from app.extensions import db, bcrypt, jwt, socketio
from app.services.errors import ServiceError
from app.celery_app import celery_init_app
from flask_migrate import Migrate
from flask_cors import CORS
from app import sockets
from app import models
from app import tasks

migrate = Migrate()

def register_error_handlers(app):
    @app.errorhandler(ServiceError)
    def handle_service_error(e):
        return jsonify(error=str(e)), e.status

def register_jwt_handlers():
    @jwt.unauthorized_loader
    def missing_token(reason):
        return jsonify(error=reason), 401

    @jwt.invalid_token_loader
    def invalid_token(reason):
        return jsonify(error=reason), 401

    @jwt.expired_token_loader
    def expired_token(_header, _payload):
        return jsonify(error="token expired"), 401

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    db.init_app(app)
    migrate.init_app(app, db)
    bcrypt.init_app(app)
    jwt.init_app(app)
    register_jwt_handlers()
    register_error_handlers(app)

    from app.views import register_blueprints
    register_blueprints(app)

    CORS(app, origins=[app.config["FRONTEND_URL"]])

    socketio.init_app(
        app,
        async_mode="threading",
        message_queue=app.config["REDIS_URL"],
        cors_allowed_origins=[app.config["FRONTEND_URL"]],
    )

    celery_init_app(app)
    
    return app