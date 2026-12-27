from flask import Blueprint
from controllers import user_controller as c
from auth import authenticated

user_bp = Blueprint('users',__name__)
user_bp.add_url_rule('/users',view_func=authenticated(c.listing))
user_bp.add_url_rule('/users/<int:user_id>',view_func=authenticated(c.get))
user_bp.add_url_rule('/users',view_func=c.create,methods=['POST'])
user_bp.add_url_rule('/users/<int:user_id>',view_func=authenticated(c.update),methods=['PUT'])
user_bp.add_url_rule('/users/<int:user_id>',view_func=authenticated(c.delete),methods=['DELETE'])
user_bp.add_url_rule('/users/<int:user_id>/tasks',view_func=authenticated(c.assigned))
user_bp.add_url_rule('/login',view_func=c.login,methods=['POST'])
