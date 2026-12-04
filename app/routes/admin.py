from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from werkzeug.security import generate_password_hash
from sqlalchemy import func
from ..models import db, Usuario, Auditoria, AsistenteConfig, UsoAsistente
from ..security import requiere, audit, usuario_actual
from ..domain import ROLES

bp = Blueprint("admin", __name__, url_prefix="/admin")
FUNCIONES = {"plazo": "Plazo sugerido para nuevas órdenes", "riesgo": "Semáforo de riesgo de retraso", "pronostico": "Pronóstico de consumo de materiales"}

@bp.route("/usuarios", methods=["GET", "POST"])
@requiere("admin.usuarios")
def usuarios():
    if request.method == "POST":
        f = request.form; correo = f.get("correo", "").strip().lower(); clave = f.get("clave", "")
        if not f.get("nombre", "").strip() or "@" not in correo: flash("Nombre y correo válidos son obligatorios.", "error")
        elif f.get("rol") not in ROLES: flash("Rol no válido.", "error")
        elif len(clave) < 8 or clave.isalpha() or clave.isdigit(): flash("La contraseña debe tener mínimo 8 caracteres y combinar letras con números o símbolos.", "error")
        elif Usuario.query.filter_by(correo=correo).first(): flash("Ya existe un usuario con ese correo.", "error")
        else:
            db.session.add(Usuario(nombre=f["nombre"].strip(), correo=correo, rol=f["rol"], password_hash=generate_password_hash(clave)))
            audit("crear", "usuario", f"{correo} ({f['rol']})"); db.session.commit(); flash("Usuario creado.", "ok")
        return redirect(url_for("admin.usuarios"))
    return render_template("admin_usuarios.html", us=Usuario.query.order_by(Usuario.rol, Usuario.nombre).all(), roles=ROLES)

@bp.route("/usuarios/<int:id>/estado", methods=["POST"])
@requiere("admin.usuarios")
def usuario_estado(id):
    u = db.session.get(Usuario, id) or abort(404)
    if u.id == usuario_actual().id: flash("No puede desactivar su propia cuenta.", "error")
    else:
        u.activo = not u.activo; audit("activar" if u.activo else "desactivar", "usuario", u.correo); db.session.commit(); flash("Estado actualizado.", "ok")
    return redirect(url_for("admin.usuarios"))

@bp.route("/auditoria")
@requiere("admin.auditoria")
def auditoria():
    q = Auditoria.query; f = request.args
    if f.get("accion"): q = q.filter(Auditoria.accion == f["accion"])
    if f.get("q"): q = q.filter(Auditoria.usuario.ilike(f"%{f['q']}%") | Auditoria.detalle.ilike(f"%{f['q']}%"))
    pag = max(1, f.get("p", 1, type=int)); total = q.count()
    filas = q.order_by(Auditoria.id.desc()).offset((pag - 1) * 40).limit(40).all()
    acciones = [a[0] for a in db.session.query(Auditoria.accion).distinct().order_by(Auditoria.accion)]
    return render_template("admin_auditoria.html", filas=filas, f=f, pag=pag, paginas=(total + 39) // 40, total=total, acciones=acciones)

@bp.route("/asistente", methods=["GET", "POST"])
@requiere("admin.asistente")
def asistente_cfg():
    from .. import asistente_ml as ml, hoy
    if request.method == "POST":
        clave = request.form.get("clave"); c = db.session.get(AsistenteConfig, clave) if clave in FUNCIONES else None     # solo se pausan/activan las funciones; no hay otro motor que elegir
        if c: c.activa = not c.activa; audit("asistente", "configuración", f"{c.clave} {'activada' if c.activa else 'pausada'}"); db.session.commit(); flash("Configuración guardada.", "ok")
        return redirect(url_for("admin.asistente_cfg"))
    uso = db.session.query(UsoAsistente.funcion, func.count(), func.sum(UsoAsistente.aceptada.cast(db.Integer))).group_by(UsoAsistente.funcion).all()
    ultimos = UsoAsistente.query.order_by(UsoAsistente.id.desc()).limit(15).all()
    return render_template("admin_asistente.html", ml_ok=ml.librerias_ok(), est=ml.estado(hoy()), cfg={c.clave: c.activa for c in AsistenteConfig.query.all()}, F=FUNCIONES, uso=uso, ultimos=ultimos, vigencia=ml.DIAS_VIGENCIA)


@bp.route("/respaldo", methods=["GET", "POST"])
@requiere("admin.respaldo")
def respaldo():
    import sqlite3, tempfile, os
    from datetime import datetime
    from flask import current_app, send_file
    uri = current_app.config["SQLALCHEMY_DATABASE_URI"]
    es_sqlite = uri.startswith("sqlite:///")
    if request.method == "POST":
        if not es_sqlite: flash("El respaldo desde la app solo aplica a SQLite; con otro motor use las herramientas del motor.", "error"); return redirect(url_for("admin.respaldo"))
        src = sqlite3.connect(uri.replace("sqlite:///", "", 1)); tmp = os.path.join(tempfile.mkdtemp(), "respaldo.db"); dst = sqlite3.connect(tmp)
        src.backup(dst); dst.close(); src.close()      # copia consistente aunque la app esté en uso
        audit("respaldo", "base_de_datos", "descarga de copia de seguridad"); db.session.commit()
        return send_file(tmp, as_attachment=True, download_name=f"taller_respaldo_{datetime.now():%Y%m%d_%H%M}.db")
    return render_template("admin_respaldo.html", es_sqlite=es_sqlite, uri=uri if not es_sqlite else "archivo local (taller.db)")


@bp.route("/asistente/entrenar", methods=["POST"])
@requiere("admin.asistente")
def asistente_entrenar():
    from .. import asistente_ml as ml, hoy
    try:
        info = ml.entrenar(hoy()); audit("entrenar", "asistente", f"{info['n_ordenes']} órdenes, {info['meses']} meses"); db.session.commit()
        flash(f"Modelo entrenado con {info['n_ordenes']} órdenes ({info['meses']} meses) y ya está en uso. Revise abajo su evaluación.", "ok")
    except ValueError as e:
        audit("entrenar", "asistente", str(e)[:200], "Denegado"); db.session.commit(); flash(str(e), "error")
    return redirect(url_for("admin.asistente_cfg"))


@bp.route("/usuarios/<int:id>/rol", methods=["POST"])
@requiere("admin.usuarios")
def usuario_rol(id):
    u = db.session.get(Usuario, id) or abort(404); rol = request.form.get("rol")
    if rol not in ROLES: flash("Rol no válido.", "error")
    elif u.id == usuario_actual().id: flash("No puede cambiar su propio rol.", "error")
    elif u.rol == rol: flash("El usuario ya tiene ese rol.", "error")
    else:
        antes = u.rol; u.rol = rol; audit("cambiar_rol", "usuario", f"{u.correo}: {antes} → {rol}"); db.session.commit(); flash("Rol actualizado.", "ok")
    return redirect(url_for("admin.usuarios"))
