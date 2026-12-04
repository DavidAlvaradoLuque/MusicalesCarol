"""Sesión, roles, CSRF propio y bitácora de auditoría."""
import secrets
from functools import wraps
from flask import session, request, abort, redirect, url_for, flash, g
from .models import db, Usuario, Auditoria
from .domain import puede

def csrf_token():
    if "_csrf" not in session: session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]

def proteger_csrf():
    if request.method == "POST":
        t = request.form.get("_csrf") or request.headers.get("X-CSRF")
        if not t or t != session.get("_csrf"): abort(400, "Formulario caducado o inválido (CSRF). Recargue la página.")

def usuario_actual():
    if "uid" not in session: return None
    if not hasattr(g, "_u"): g._u = db.session.get(Usuario, session["uid"])
    return g._u

def audit(accion, entidad, detalle="", resultado="Correcto", usuario=None):
    u = usuario or usuario_actual()
    db.session.add(Auditoria(usuario=(u.correo if u else "anónimo"), accion=accion, entidad=entidad, detalle=detalle[:400], resultado=resultado))

def requiere(accion=None):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            u = usuario_actual()
            if not u or not u.activo: return redirect(url_for("auth.login", next=request.path))
            if accion and not puede(u.rol, accion):
                audit("acceso_denegado", "permiso", f"{accion} en {request.path}", "Denegado"); db.session.commit()
                abort(403)
            return f(*a, **k)
        return w
    return deco
