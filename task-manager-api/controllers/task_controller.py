from flask import g, jsonify, request
from services import task_service
from views.serializers import task_view
from .common import body


def listing(): return jsonify([task_view(task, True) for task in task_service.listing(g.identity)])
def get(task_id): return task_view(task_service.get(task_id,g.identity))
def create(): return task_view(task_service.save(body(),g.identity)),201
def update(task_id): return task_view(task_service.save(body(),g.identity,task_id))
def delete(task_id):
    task_service.delete(task_id,g.identity)
    return {'message':'Task deletada com sucesso'}
def search(): return jsonify([task_view(task) for task in task_service.listing(g.identity,request.args)])
def stats(): return task_service.stats(g.identity)
