from flask import Flask
from app.config import Config
from app.extensions import db
from flask_migrate import Migrate
from app import models

migrate = Migrate()

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    db.init_app(app)
    migrate.init_app(app, db)
    
    # from app.main import bp as main_bp
    # app.register_blueprint(main_bp)
    
    return app