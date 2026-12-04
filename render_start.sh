#!/usr/bin/env bash
# Arranque en Render (plan gratuito: el disco se borra al reiniciar o dormirse).
# Si no hay base de datos, la crea con los datos de demostración y entrena el modelo; luego arranca el servidor.
set -e
if [ ! -f taller.db ]; then
  python seed.py
fi
exec gunicorn -c gunicorn.conf.py wsgi:app
