from datetime import datetime, timezone
from .task_routes import task_bp
from .user_routes import user_bp
from .report_routes import report_bp


def register_routes(app):
    app.register_blueprint(task_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(report_bp)
    app.add_url_rule('/', 'index', lambda: {'message':'Task Manager API','version':'1.0'})
    app.add_url_rule('/health', 'health', lambda: {'status':'ok','timestamp':datetime.now(timezone.utc).isoformat()})
