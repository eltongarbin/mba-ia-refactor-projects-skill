from flask import Blueprint
from controllers import report_controller as c
from auth import authenticated

report_bp = Blueprint('reports',__name__)
report_bp.add_url_rule('/reports/summary',view_func=authenticated(c.summary))
report_bp.add_url_rule('/reports/user/<int:user_id>',view_func=authenticated(c.user))
report_bp.add_url_rule('/categories',view_func=authenticated(c.categories))
report_bp.add_url_rule('/categories',view_func=authenticated(c.create_category),methods=['POST'])
report_bp.add_url_rule('/categories/<int:cat_id>',view_func=authenticated(c.update_category),methods=['PUT'])
report_bp.add_url_rule('/categories/<int:cat_id>',view_func=authenticated(c.delete_category),methods=['DELETE'])
