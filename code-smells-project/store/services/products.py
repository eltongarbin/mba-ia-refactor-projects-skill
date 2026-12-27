from ..models import products
from ..validation import product
from ..errors import DomainError


def get(product_id):
    result = products.find(product_id)
    if result is None:
        raise DomainError('Produto não encontrado', 404)
    return result


def create(data):
    return products.create(product(data))


def update(product_id, data):
    get(product_id)
    products.update(product_id, product(data))


def delete(product_id):
    get(product_id)
    products.delete(product_id)


def search(args):
    filters = []
    if args.get('q'):
        term = '%' + args['q'] + '%'
        filters.append(('(nome LIKE ? OR descricao LIKE ?)', (term, term)))
    if args.get('categoria'):
        filters.append(('categoria=?', (args['categoria'],)))
    for key, comparison in (('preco_min', '>='), ('preco_max', '<=')):
        if key in args:
            try:
                from ..validation import number
                value = number(float(args[key]), key)
            except (ValueError, TypeError):
                raise DomainError('Filtro de preço inválido') from None
            filters.append(('preco ' + comparison + ' ?', (value,)))
    return products.all_products(filters)
