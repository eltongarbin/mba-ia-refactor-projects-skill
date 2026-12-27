from flask import g, jsonify
from services import user_service
from views.serializers import user_view, task_view
from auth import issue_token
from .common import body


def listing(): return jsonify([user_view(user,count) for user,count in user_service.listing(g.identity)])
def get(user_id):
    result = user_view(user_service.get(user_id,g.identity))
    result['tasks'] = [task_view(task) for task in user_service.assigned(user_id,g.identity)]
    return result
def create(): return user_view(user_service.create(body())),201
def update(user_id): return user_view(user_service.update(user_id,body(),g.identity))
def delete(user_id):
    user_service.delete(user_id,g.identity)
    return {'message':'Usuário deletado com sucesso'}
def assigned(user_id): return jsonify([task_view(task) for task in user_service.assigned(user_id,g.identity)])
def login():
    user = user_service.login(body())
    return {'message':'Login realizado com sucesso','user':user_view(user),'token':issue_token(user)}
