from flask import Blueprint
from controllers import task_controller as c
from auth import authenticated

task_bp = Blueprint('tasks',__name__)
task_bp.add_url_rule('/tasks',view_func=authenticated(c.listing))
task_bp.add_url_rule('/tasks/<int:task_id>',view_func=authenticated(c.get))
task_bp.add_url_rule('/tasks',view_func=authenticated(c.create),methods=['POST'])
task_bp.add_url_rule('/tasks/<int:task_id>',view_func=authenticated(c.update),methods=['PUT'])
task_bp.add_url_rule('/tasks/<int:task_id>',view_func=authenticated(c.delete),methods=['DELETE'])
task_bp.add_url_rule('/tasks/search',view_func=authenticated(c.search))
task_bp.add_url_rule('/tasks/stats',view_func=authenticated(c.stats))
