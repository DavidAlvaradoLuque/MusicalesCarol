import os
from app import crear_app
from app.models import db
app = crear_app()
with app.app_context():
    db.create_all()
    if not os.environ.get("TALLER_NO_AVISO"):
        from app.models import Usuario
        if Usuario.query.count() == 0: print("\n*** La base está vacía. Ejecute primero:  python seed.py ***\n")
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.environ.get("TALLER_DEBUG") == "1")   # TALLER_DEBUG=1 recarga solo al editar el código
