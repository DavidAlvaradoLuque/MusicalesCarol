from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, current_app
from werkzeug.security import check_password_hash
from ..models import db, Usuario
from ..security import audit

bp = Blueprint("auth", __name__)

@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        correo = request.form.get("correo", "").strip().lower(); clave = request.form.get("clave", "")
        u = Usuario.query.filter_by(correo=correo).first()
        cfg = current_app.config
        if u and u.bloqueado_hasta and u.bloqueado_hasta > datetime.now():
            audit("login", "sesion", f"cuenta bloqueada: {correo}", "Denegado", usuario=u); db.session.commit()
            flash(f"Cuenta bloqueada temporalmente. Intente de nuevo después de las {u.bloqueado_hasta:%H:%M}.", "error")
        elif u and u.activo and check_password_hash(u.password_hash, clave):
            u.intentos = 0; u.bloqueado_hasta = None
            session.clear(); session.permanent = True; session["uid"] = u.id
            audit("login", "sesion", "inicio de sesión", usuario=u); db.session.commit()
            from .. import alertas as al, hoy; al.generar(u, hoy())
            nxt = request.args.get("next")
            return redirect(nxt if nxt and nxt.startswith("/") and not nxt.startswith("//") else url_for("core.inicio"))
        else:
            if u:
                u.intentos = (u.intentos or 0) + 1
                if u.intentos >= cfg["MAX_INTENTOS"]:
                    u.bloqueado_hasta = datetime.now() + timedelta(minutes=cfg["MINUTOS_BLOQUEO"]); u.intentos = 0
            audit("login", "sesion", f"credenciales inválidas: {correo}", "Fallido"); db.session.commit()
            flash("Correo o contraseña incorrectos.", "error")   # mensaje genérico: no revela si el correo existe
    return render_template("login.html")

@bp.route("/logout", methods=["POST"])
def logout():
    audit("logout", "sesion", "cierre de sesión"); db.session.commit(); session.clear()
    return redirect(url_for("auth.login"))

# ---------- recuperación y cambio de contraseña ----------
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.security import generate_password_hash
from ..notificaciones import notificar
from ..security import usuario_actual, requiere

def _ser(): return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="reset-clave")
def clave_valida(c): return len(c) >= 8 and not c.isalpha() and not c.isdigit()

@bp.route("/recuperar", methods=["GET", "POST"])
def recuperar():
    if request.method == "POST":
        u = Usuario.query.filter_by(correo=request.form.get("correo", "").strip().lower()).first()
        if u and u.activo:
            tok = _ser().dumps({"id": u.id, "h": u.password_hash[-8:]})      # el token deja de servir cuando la clave cambia (un solo uso)
            enlace = url_for("auth.restablecer", token=tok, _external=True)
            notificar("recuperacion", u.correo, "Restablecer su contraseña", f"Use este enlace (válido 1 hora): {enlace}")
            audit("recuperar", "sesion", f"solicitud para {u.correo}", usuario=u)
        db.session.commit()
        flash("Si el correo existe, se envió un enlace para restablecer la contraseña.", "ok")   # respuesta igual exista o no
        return redirect(url_for("auth.login"))
    return render_template("recuperar.html")

@bp.route("/restablecer/<token>", methods=["GET", "POST"])
def restablecer(token):
    try: d = _ser().loads(token, max_age=3600)
    except (BadSignature, SignatureExpired): flash("El enlace no es válido o venció. Solicite uno nuevo.", "error"); return redirect(url_for("auth.recuperar"))
    u = db.session.get(Usuario, d["id"])
    if not u or u.password_hash[-8:] != d["h"]: flash("Este enlace ya fue usado. Solicite uno nuevo.", "error"); return redirect(url_for("auth.recuperar"))
    if request.method == "POST":
        c = request.form.get("clave", "")
        if not clave_valida(c): flash("La contraseña debe tener mínimo 8 caracteres y combinar letras con números o símbolos.", "error")
        elif c != request.form.get("clave2"): flash("Las contraseñas no coinciden.", "error")
        else:
            u.password_hash = generate_password_hash(c); u.intentos = 0; u.bloqueado_hasta = None
            audit("cambiar_clave", "usuario", "restablecida por enlace", usuario=u); db.session.commit()
            flash("Contraseña actualizada. Ya puede ingresar.", "ok"); return redirect(url_for("auth.login"))
    return render_template("restablecer.html", token=token)

@bp.route("/cuenta/clave", methods=["GET", "POST"])
@requiere()
def cambiar_clave():
    u = usuario_actual()
    if request.method == "POST":
        f = request.form
        if not check_password_hash(u.password_hash, f.get("actual", "")): flash("La contraseña actual no es correcta.", "error")
        elif not clave_valida(f.get("nueva", "")): flash("La nueva contraseña debe tener mínimo 8 caracteres y combinar letras con números o símbolos.", "error")
        elif f.get("nueva") != f.get("nueva2"): flash("Las contraseñas nuevas no coinciden.", "error")
        else:
            u.password_hash = generate_password_hash(f["nueva"]); audit("cambiar_clave", "usuario", "cambio voluntario"); db.session.commit(); flash("Contraseña actualizada.", "ok")
            return redirect(url_for("core.inicio"))
    return render_template("cambiar_clave.html")

@bp.route("/notificaciones")
@requiere("notificaciones.ver")
def notificaciones():
    from ..models import Notificacion
    pag = max(1, request.args.get("p", 1, type=int)); q = Notificacion.query; total = q.count()
    return render_template("notificaciones.html", filas=q.order_by(Notificacion.id.desc()).offset((pag - 1) * 30).limit(30).all(), pag=pag, paginas=(total + 29) // 30, total=total)


@bp.route("/salud")
def salud():
    """Chequeo de salud para el servidor o el balanceador: confirma que la app responde y la base se puede leer."""
    from flask import jsonify
    try: db.session.execute(db.text("SELECT 1")); return jsonify(estado="ok", base="ok")
    except Exception: return jsonify(estado="error", base="no responde"), 503
