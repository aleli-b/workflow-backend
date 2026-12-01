from flask import Flask, jsonify
from app.config import Config
from app.extensions import db, bcrypt, jwt
from app.services.errors import ServiceError
from flask_migrate import Migrate
from app import models

migrate = Migrate()

def register_error_handlers(app):
    @app.errorhandler(ServiceError)
    def handle_service_error(e):
        return jsonify(error=str(e)), e.status

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    db.init_app(app)
    migrate.init_app(app, db)
    bcrypt.init_app(app)
    jwt.init_app(app)

    from app.views import register_blueprints
    register_blueprints(app)
    
    return app