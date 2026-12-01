from .nodes import bp as nodes_bp

def register_blueprints(app):
    app.register_blueprint(nodes_bp)