"""Punto de entrada para servidores de producción:  gunicorn -c gunicorn.conf.py wsgi:app   (Linux/Mac)   |   waitress-serve --port=8000 wsgi:app   (Windows)"""
from app import crear_app
from app.models import db
app = crear_app()
with app.app_context(): db.create_all()
