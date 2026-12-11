from .auth import bp as auth_bp
from .pipelines import bp as pipelines_bp
from .nodes import bp as nodes_bp
from .edges import bp as edges_bp
from .executions import bp as executions_bp
from .versions import bp as versions_bp
from .stats import bp as stats_bp

def register_blueprints(app):
    app.register_blueprint(auth_bp)
    app.register_blueprint(pipelines_bp)
    app.register_blueprint(nodes_bp)
    app.register_blueprint(edges_bp)
    app.register_blueprint(executions_bp)
    app.register_blueprint(versions_bp)
    app.register_blueprint(stats_bp)