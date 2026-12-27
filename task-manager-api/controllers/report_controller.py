from flask import g, jsonify
from repositories import reports
from services import report_service
from .common import body


def summary(): return report_service.summary(g.identity)
def user(user_id): return report_service.user_report(user_id,g.identity)
def categories(): return jsonify([category.to_dict() | {'task_count':count} for category,count in reports.category_counts()])
def create_category(): return report_service.save_category(body(),g.identity).to_dict(),201
def update_category(cat_id): return report_service.save_category(body(),g.identity,cat_id).to_dict()
def delete_category(cat_id):
    report_service.delete_category(cat_id,g.identity)
    return {'message':'Categoria deletada'}
