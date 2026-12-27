import os
from pathlib import Path


def settings():
    default_db = 'sqlite:///' + str(Path(__file__).resolve().parent / 'instance/tasks.db')
    return {'SECRET_KEY': os.getenv('SECRET_KEY'), 'DEBUG': False,
            'SQLALCHEMY_DATABASE_URI': os.getenv('DATABASE_URL', default_db),
            'SQLALCHEMY_TRACK_MODIFICATIONS': False, 'TOKEN_MAX_AGE': 3600,
            'CORS_ORIGINS': os.getenv('CORS_ORIGINS', 'http://localhost:3000').split(',')}
