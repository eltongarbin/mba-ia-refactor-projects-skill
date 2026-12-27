import os
from pathlib import Path


def settings():
    return {'SECRET_KEY': os.getenv('SECRET_KEY'), 'DEBUG': False,
            'DATABASE': os.getenv('DATABASE', str(Path(__file__).resolve().parents[1] / 'loja.db')),
            'TOKEN_MAX_AGE': 3600,
            'CORS_ORIGINS': os.getenv('CORS_ORIGINS', 'http://localhost:3000').split(',')}
