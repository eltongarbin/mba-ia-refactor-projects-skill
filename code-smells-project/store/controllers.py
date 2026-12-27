from flask import request
from .services import products, users, orders
from .models import products as product_model, users as user_model, orders as order_model
from .models import operations
from .auth import token, require_owner
from .errors import DomainError


def body():
    data = request.get_json()
    if not isinstance(data, dict):
        raise DomainError('Dados inválidos')
    return data


def response(data=None, message=None, status=200):
    result = {'sucesso': True}
    if data is not None:
        result['dados'] = data
    if message:
        result['mensagem'] = message
    return result, status


def list_products(): return response(product_model.all_products())
def get_product(id): return response(products.get(id))
def create_product(): return response({'id': products.create(body())}, 'Produto criado', 201)
def update_product(id):
    products.update(id, body())
    return response(message='Produto atualizado')
def delete_product(id):
    products.delete(id)
    return response(message='Produto deletado')
def search_products():
    results = products.search(request.args)
    return {'dados': results, 'total': len(results), 'sucesso': True}
def list_users(): return response(user_model.all_users())
def get_user(id):
    require_owner(id)
    return response(users.get(id))
def create_user(): return response({'id': users.create(body())}, status=201)
def login():
    user = users.login(body())
    return {'dados': user, 'sucesso': True, 'mensagem': 'Login OK', 'token': token(user['id'])}
def create_order():
    data = body()
    require_owner(data.get('usuario_id'))
    return response(orders.create(data), 'Pedido criado com sucesso', 201)
def list_orders(): return response(order_model.list_orders())
def user_orders(usuario_id):
    require_owner(usuario_id)
    return response(order_model.list_orders(usuario_id))
def update_status(pedido_id):
    orders.change_status(pedido_id, body())
    return response(message='Status atualizado')
def sales_report(): return response(orders.sales_report())
def health():
    return {'status': 'ok', 'database': 'connected', 'counts': operations.counts(), 'versao': '1.0.0'}

def index():
    return {'mensagem': 'Bem-vindo à API da Loja', 'versao': '1.0.0',
            'endpoints': {'produtos': '/produtos', 'usuarios': '/usuarios', 'pedidos': '/pedidos',
                          'login': '/login', 'relatorios': '/relatorios/vendas', 'health': '/health'}}
def reset_database():
    operations.reset()
    return response(message='Banco de dados resetado')
def arbitrary_query():
    raise DomainError('SQL arbitrário desabilitado', 403)
