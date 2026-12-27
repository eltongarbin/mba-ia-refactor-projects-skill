"""Application services for business use cases."""

from collections import Counter

import models
from database import get_db


class OrderValidationError(ValueError):
    """An order violates a user-visible domain rule."""


_SQLITE_MAX_INTEGER = 2**63 - 1


def criar_pedido(usuario_id, itens):
    if type(usuario_id) is not int or usuario_id <= 0:
        raise OrderValidationError("Usuario ID é obrigatório")
    if not isinstance(itens, list) or not itens:
        raise OrderValidationError("Pedido deve ter pelo menos 1 item")

    normalized_items = []
    quantities_by_product = Counter()
    for item in itens:
        if not isinstance(item, dict):
            raise OrderValidationError("Item do pedido inválido")
        produto_id = item.get("produto_id")
        quantidade = item.get("quantidade")
        if type(produto_id) is not int or produto_id <= 0:
            raise OrderValidationError("Produto inválido")
        if type(quantidade) is not int or quantidade <= 0:
            raise OrderValidationError("Quantidade deve ser um inteiro positivo")
        normalized_items.append((produto_id, quantidade))
        quantities_by_product[produto_id] += quantidade

    db = get_db()
    # BEGIN IMMEDIATE prevents a concurrent checkout from passing the same
    # stock check before either request has reserved/decremented inventory.
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not models.usuario_existe(usuario_id):
            raise OrderValidationError("Usuário não encontrado")

        products = {}
        for produto_id, quantidade_total in quantities_by_product.items():
            produto = models.get_produto_para_pedido(produto_id)
            if produto is None:
                raise OrderValidationError(f"Produto {produto_id} não encontrado")
            if produto["estoque"] < quantidade_total:
                raise OrderValidationError(
                    f"Estoque insuficiente para {produto['nome']}"
                )
            products[produto_id] = produto

        total_centavos = sum(
            products[produto_id]["preco_centavos"] * quantidade
            for produto_id, quantidade in normalized_items
        )
        if total_centavos > _SQLITE_MAX_INTEGER:
            raise OrderValidationError("Total do pedido excede o limite permitido")
        pedido_id = models.inserir_pedido(usuario_id, total_centavos)
        for produto_id, quantidade in normalized_items:
            produto = products[produto_id]
            models.inserir_item_pedido(
                pedido_id, produto_id, quantidade, produto["preco_centavos"]
            )

        for produto_id, quantidade_total in quantities_by_product.items():
            if not models.decrementar_estoque(produto_id, quantidade_total):
                # Raising inside the connection context rolls back the order,
                # all order lines, and every inventory update.
                raise OrderValidationError(
                    f"Estoque insuficiente para {products[produto_id]['nome']}"
                )

    return {"pedido_id": pedido_id, "total": total_centavos / 100}
