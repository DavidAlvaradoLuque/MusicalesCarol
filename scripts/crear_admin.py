"""Crea el primer Administrador en una base VACÍA (despliegue real, sin datos de demostración).
Uso:  python scripts/crear_admin.py correo@taller.com "Nombre Apellido"      (pide la contraseña por teclado)"""
import sys, os, getpass
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from werkzeug.security import generate_password_hash
from app import crear_app
from app.models import db, Usuario, AsistenteConfig
if len(sys.argv) < 3: sys.exit(__doc__)
correo, nombre = sys.argv[1].strip().lower(), sys.argv[2].strip()
clave = getpass.getpass("Contraseña (mín. 8, letras y números): ")
if len(clave) < 8 or clave.isalpha() or clave.isdigit(): sys.exit("Contraseña débil.")
if clave != getpass.getpass("Repita la contraseña: "): sys.exit("No coinciden.")
a = crear_app()
with a.app_context():
    db.create_all()
    if Usuario.query.filter_by(correo=correo).first(): sys.exit("Ya existe un usuario con ese correo.")
    db.session.add(Usuario(nombre=nombre, correo=correo, rol="Administrador", password_hash=generate_password_hash(clave)))
    for k in ("plazo", "riesgo", "pronostico"):
        if not db.session.get(AsistenteConfig, k): db.session.add(AsistenteConfig(clave=k, activa=True))
    db.session.commit(); print("Administrador creado:", correo); print("El modelo del asistente se entrena en Administración > Asistente cuando haya al menos 12 meses y 300 órdenes entregadas.")
