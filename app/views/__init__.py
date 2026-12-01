from .nodes import bp as nodes_bp
from .auth import bp as auth_bp

def register_blueprints(app):
    app.register_blueprint(nodes_bp)
    app.register_blueprint(auth_bp)