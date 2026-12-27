from flask import Blueprint
from . import controllers as c
from .auth import require_admin, require_user

api = Blueprint('store', __name__)
api.add_url_rule('/', view_func=c.index)
api.add_url_rule('/health', view_func=c.health)
api.add_url_rule('/produtos', view_func=c.list_products, methods=['GET'])
api.add_url_rule('/produtos/busca', view_func=c.search_products)
api.add_url_rule('/produtos/<int:id>', view_func=c.get_product)
api.add_url_rule('/produtos', view_func=require_admin(c.create_product), methods=['POST'])
api.add_url_rule('/produtos/<int:id>', view_func=require_admin(c.update_product), methods=['PUT'])
api.add_url_rule('/produtos/<int:id>', view_func=require_admin(c.delete_product), methods=['DELETE'])
api.add_url_rule('/usuarios', view_func=require_admin(c.list_users))
api.add_url_rule('/usuarios/<int:id>', view_func=require_user(c.get_user))
api.add_url_rule('/usuarios', view_func=c.create_user, methods=['POST'])
api.add_url_rule('/login', view_func=c.login, methods=['POST'])
api.add_url_rule('/pedidos', view_func=require_admin(c.list_orders))
api.add_url_rule('/pedidos', view_func=require_user(c.create_order), methods=['POST'])
api.add_url_rule('/pedidos/usuario/<int:usuario_id>', view_func=require_user(c.user_orders))
api.add_url_rule('/pedidos/<int:pedido_id>/status', view_func=require_admin(c.update_status), methods=['PUT'])
api.add_url_rule('/relatorios/vendas', view_func=require_admin(c.sales_report))
api.add_url_rule('/admin/reset-db', view_func=require_admin(c.reset_database), methods=['POST'])
api.add_url_rule('/admin/query', view_func=c.arbitrary_query, methods=['POST'])
