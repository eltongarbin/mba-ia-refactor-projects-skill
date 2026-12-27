from ..models import orders, users, products
from ..validation import number, STATUSES
from ..errors import DomainError

DISCOUNT_TIERS = ((10000, .10), (5000, .05), (1000, .02))


def create(data):
    user_id = number(data.get('usuario_id'), 'Usuario ID', True, 1)
    items = data.get('itens')
    if not isinstance(items, list) or not items or len(items) > 100:
        raise DomainError('Pedido deve ter entre 1 e 100 itens')
    quantities = {}
    for item in items:
        if not isinstance(item, dict):
            raise DomainError('Item inválido')
        product_id = number(item.get('produto_id'), 'Produto ID', True, 1)
        quantity = number(item.get('quantidade'), 'Quantidade', True, 1)
        quantities[product_id] = quantities.get(product_id, 0) + quantity
    with orders.transaction():
        if users.find(user_id) is None:
            raise DomainError('Usuário não encontrado', 404)
        selected = []
        for product_id, quantity in quantities.items():
            product = products.find(product_id)
            if product is None:
                raise DomainError('Produto não encontrado', 404)
            if product['estoque'] < quantity:
                raise DomainError('Estoque insuficiente')
            selected.append((product, quantity))
        total = round(sum(product['preco'] * quantity for product, quantity in selected), 2)
        order_id = orders.insert(user_id, total)
        for product, quantity in selected:
            if not orders.reserve(product['id'], quantity):
                raise DomainError('Estoque insuficiente')
            orders.add_item(order_id, product['id'], quantity, product['preco'])
        return {'pedido_id': order_id, 'total': total}


def change_status(order_id, data):
    status = data.get('status')
    if not isinstance(status, str) or status not in STATUSES:
        raise DomainError('Status inválido')
    with orders.transaction():
        order = orders.find(order_id)
        if order is None:
            raise DomainError('Pedido não encontrado', 404)
        if order['status'] == 'cancelado' and status != 'cancelado':
            raise DomainError('Pedido cancelado não pode ser reativado', 409)
        if status == 'cancelado' and order['status'] != 'cancelado':
            orders.restore_stock(order_id)
        orders.set_status(order_id, status)


def sales_report():
    totals = orders.sales_totals()
    revenue = totals['faturamento']
    rate = next((rate for minimum, rate in DISCOUNT_TIERS if revenue > minimum), 0)
    discount = revenue * rate
    count = totals['total_pedidos']
    return {'total_pedidos': count, 'faturamento_bruto': round(revenue, 2),
            'desconto_aplicavel': round(discount, 2), 'faturamento_liquido': round(revenue-discount, 2),
            'pedidos_pendentes': totals['pendentes'], 'pedidos_aprovados': totals['aprovados'],
            'pedidos_cancelados': totals['cancelados'], 'ticket_medio': round(revenue/count, 2) if count else 0}
