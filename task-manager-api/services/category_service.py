"""Category use cases and validation."""

from database import db
from models.category import Category
from repositories import category_repository
from services.use_case_helpers import _commit_error, _error


def list_categories(limit, offset):
    rows, total = category_repository.list_categories(limit, offset)
    result = []
    for category, task_count in rows:
        item = category.to_dict()
        item["task_count"] = task_count
        result.append(item)
    return result, total


def create_category(data):
    if not isinstance(data, dict) or not data:
        return _error("Dados inválidos", 400)
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        return _error("Nome é obrigatório", 400)
    if len(name.strip()) > 100:
        return _error("Nome muito longo", 400)
    description = data.get("description", "")
    color = data.get("color", "#000000")
    if description is not None and (not isinstance(description, str) or len(description) > 300):
        return _error("Descrição inválida", 400)
    if color is not None and (not isinstance(color, str) or len(color) > 7):
        return _error("Cor inválida", 400)
    category = Category(
        name=name.strip(),
        description=description,
        color=color,
    )
    try:
        category_repository.add_category(category)
        db.session.commit()
        return category.to_dict(), 201
    except Exception:
        return _commit_error("Erro ao criar categoria")


def update_category(category_id, data):
    category = category_repository.get_category(category_id)
    if category is None:
        return _error("Categoria não encontrada", 404)
    if not isinstance(data, dict):
        return _error("Dados inválidos", 400)
    if not any(field in data for field in ("name", "description", "color")):
        return _error("Dados inválidos", 400)

    for field in ("name", "description", "color"):
        if field not in data:
            continue
        value = data[field]
        if field == "name":
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > 100:
                return _error("Nome inválido", 400)
            value = value.strip()
        elif field == "description":
            if value is not None and (not isinstance(value, str) or len(value) > 300):
                return _error("Descrição inválida", 400)
        elif value is not None and (not isinstance(value, str) or len(value) > 7):
            return _error("Cor inválida", 400)
        category_repository.apply_category_changes(category, {field: value})

    try:
        db.session.commit()
        return category.to_dict(), 200
    except Exception:
        return _commit_error("Erro ao atualizar")


def delete_category(category_id):
    category = category_repository.get_category(category_id)
    if category is None:
        return _error("Categoria não encontrada", 404)
    try:
        category_repository.delete_category(category)
        db.session.commit()
        return {"message": "Categoria deletada"}, 200
    except Exception:
        return _commit_error("Erro ao deletar")
