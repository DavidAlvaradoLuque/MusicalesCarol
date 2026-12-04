from datetime import timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from sqlalchemy import func, or_
from .. import hoy
from ..models import db, Cliente, Instrumento, Orden, Material, Intervencion, Alerta, Cita
from ..security import requiere, audit, usuario_actual
from ..domain import fmt_fecha, ABIERTOS, TIPOS_INSTRUMENTO, INTERVENCIONES, puede
from datetime import date, datetime
from .. import alertas as al
from ..notificaciones import notificar
from .. import asistente
from ..exportar import exportar
from ..asistente_resumen import resumen as resumen_asistente
from flask import jsonify

bp = Blueprint("core", __name__)

def rango_fechas(a, h):
    """Rango desde/hasta (RF-16/17). También acepta anio+mes. Devuelve (desde, hasta, error)."""
    try:
        if a.get("desde") or a.get("hasta"):
            d = datetime.strptime(a.get("desde") or "", "%Y-%m-%d").date(); f = datetime.strptime(a.get("hasta") or "", "%Y-%m-%d").date()
        elif a.get("anio") or a.get("mes"):
            an = int(a.get("anio") or h.year); me = int(a.get("mes") or h.month); d = date(an, me, 1); f = date(an + (me == 12), me % 12 + 1, 1) - timedelta(days=1)
        else: d = h.replace(day=1); f = h
    except ValueError: return h.replace(day=1), h, "Las fechas no son válidas."
    if d > f: return h.replace(day=1), h, "La fecha inicial no puede ser posterior a la final."
    return d, f, None

@bp.route("/")
@requiere()
def inicio():
    u = usuario_actual(); h = hoy()
    abiertas = Orden.query.filter(Orden.estado.in_(ABIERTOS))
    if u.rol == "Luthier":
        mias = abiertas.filter(Orden.luthier_id == u.id).order_by(Orden.fecha_prometida).all()
        return render_template("inicio_luthier.html", ordenes=mias, asis=resumen_asistente(u, h))
    todas = abiertas.all()
    vencidas = [o for o in todas if o.fecha_prometida and o.fecha_prometida < h]
    por_estado = {}
    for o in todas: por_estado[o.estado] = por_estado.get(o.estado, 0) + 1
    desde, hasta, err = rango_fechas(request.args, h)
    if err: flash(err, "error"); desde, hasta, _ = rango_fechas({}, h)
    entregadas_mes = Orden.query.filter(Orden.estado == "Entregada", Orden.fecha_entrega_real >= desde, Orden.fecha_entrega_real <= hasta).all()
    cumplidas = [o for o in entregadas_mes if o.fecha_prometida and o.fecha_entrega_real <= o.fecha_prometida]
    pct = round(100 * len(cumplidas) / len(entregadas_mes)) if entregadas_mes else None
    ingresos = sum(o.valor_total or 0 for o in entregadas_mes)
    carga = {}
    for o in todas:
        k = o.luthier.nombre if o.luthier else "Sin asignar"; carga[k] = carga.get(k, 0) + 1
    pron = asistente.pronostico_consumo(h) if puede(u.rol, "asistente.pronostico") else None
    reponer = [f for f in (pron or {}).get("filas", []) if f["reponer"]]
    return render_template("inicio.html", abiertas=len(todas), vencidas=sorted(vencidas, key=lambda o: o.fecha_prometida)[:8], n_vencidas=len(vencidas),
                           por_estado=por_estado, desde=desde, hasta=hasta, entregadas=len(entregadas_mes), pct=pct, ingresos=ingresos, carga=carga, reponer=reponer, pron=pron, asis=resumen_asistente(u, h))

@bp.route("/asistente/resumen")
@requiere("alertas.ver")
def asistente_resumen():
    """Lo que el asistente virtual recomienda mirar hoy (solo lectura)."""
    return jsonify(resumen_asistente(usuario_actual(), hoy()))

# ---------- clientes ----------
def _datos_cliente(f):
    d = dict(nombre=f.get("nombre", "").strip(), tipo_cliente=f.get("tipo_cliente", "particular"), identificacion=f.get("identificacion", "").strip(),
             direccion=f.get("direccion", "").strip(), telefono=f.get("telefono", "").strip(), correo=f.get("correo", "").strip() or None)
    err = []
    if not d["nombre"]: err.append("El nombre es obligatorio.")
    if not d["identificacion"]: err.append("La identificación es obligatoria.")
    if d["correo"] and ("@" not in d["correo"] or "." not in d["correo"].split("@")[-1]): err.append("El correo no tiene un formato válido.")
    if d["telefono"] and not d["telefono"].replace(" ", "").replace("+", "").isdigit(): err.append("El teléfono solo debe tener números.")
    if d["tipo_cliente"] not in ("particular", "escuela", "orquesta"): err.append("Tipo de cliente no válido.")
    return d, err

@bp.route("/clientes")
@requiere("clientes.gestionar")
def clientes():
    q = request.args.get("q", "").strip(); inc = request.args.get("inactivos"); tc = request.args.get("tipo", "")
    qs = Cliente.query
    if q: qs = qs.filter(or_(Cliente.nombre.ilike(f"%{q}%"), Cliente.identificacion.ilike(f"%{q}%"), Cliente.correo.ilike(f"%{q}%")))
    if tc: qs = qs.filter(Cliente.tipo_cliente == tc)
    if not inc: qs = qs.filter(Cliente.estado == "Activo")
    if request.args.get("formato") in ("csv", "xlsx"):
        audit("exportar", "clientes", f"{qs.count()} filas"); db.session.commit()
        return exportar("clientes", ["codigo", "nombre", "tipo", "identificacion", "telefono", "correo", "estado"], [[c.codigo, c.nombre, c.tipo_cliente, c.identificacion, c.telefono, c.correo, c.estado] for c in qs.order_by(Cliente.nombre).all()], request.args["formato"])
    pag = max(1, request.args.get("p", 1, type=int))
    total = qs.count(); filas = qs.order_by(Cliente.nombre).offset((pag - 1) * 25).limit(25).all()
    return render_template("clientes.html", filas=filas, q=q, inc=inc, tc=tc, pag=pag, total=total, paginas=(total + 24) // 25)

@bp.route("/clientes/nuevo", methods=["GET", "POST"])
@requiere("clientes.gestionar")
def cliente_nuevo():
    d = {}
    if request.method == "POST":
        d, err = _datos_cliente(request.form)
        if not err and Cliente.query.filter_by(identificacion=d["identificacion"]).first(): err.append("Ya existe un cliente con esa identificación.")
        if err:
            for e in err: flash(e, "error")
        else:
            c = Cliente(**d); db.session.add(c); db.session.flush(); c.codigo = f"C{c.id + 9000:04d}"
            audit("crear", "cliente", d["nombre"]); db.session.commit()
            flash("Cliente registrado.", "ok"); return redirect(url_for("core.cliente", id=c.id))
    return render_template("cliente_form.html", c=d, nuevo=True)

@bp.route("/clientes/<int:id>")
@requiere("clientes.gestionar")
def cliente(id):
    c = db.session.get(Cliente, id) or abort(404)
    ords = Orden.query.filter_by(cliente_id=id).order_by(Orden.fecha_recepcion.desc()).all()
    return render_template("cliente.html", c=c, ords=ords, tipos=TIPOS_INSTRUMENTO)

@bp.route("/clientes/<int:id>/editar", methods=["GET", "POST"])
@requiere("clientes.gestionar")
def cliente_editar(id):
    c = db.session.get(Cliente, id) or abort(404)
    if request.method == "POST":
        d, err = _datos_cliente(request.form)
        otro = Cliente.query.filter(Cliente.identificacion == d["identificacion"], Cliente.id != id).first()
        if otro: err.append("Ya existe otro cliente con esa identificación.")
        if err:
            for e in err: flash(e, "error")
        else:
            for k, v in d.items(): setattr(c, k, v)
            audit("editar", "cliente", c.nombre); db.session.commit(); flash("Cambios guardados.", "ok"); return redirect(url_for("core.cliente", id=id))
    return render_template("cliente_form.html", c=c, nuevo=False)

@bp.route("/clientes/<int:id>/baja", methods=["POST"])
@requiere("clientes.baja")
def cliente_baja(id):
    c = db.session.get(Cliente, id) or abort(404)
    abiertas = Orden.query.filter(Orden.cliente_id == id, Orden.estado.in_(ABIERTOS)).count()
    if abiertas: flash(f"No se puede dar de baja: el cliente tiene {abiertas} orden(es) abierta(s).", "error")
    else:
        c.estado = "Inactivo" if c.estado == "Activo" else "Activo"
        audit("baja" if c.estado == "Inactivo" else "reactivar", "cliente", c.nombre); db.session.commit()   # baja lógica: no se borra historial
        flash(f"Cliente marcado como {c.estado}.", "ok")
    return redirect(url_for("core.cliente", id=id))

# ---------- instrumentos ----------
@bp.route("/clientes/<int:id>/instrumentos", methods=["POST"])
@requiere("instrumentos.gestionar")
def instrumento_nuevo(id):
    c = db.session.get(Cliente, id) or abort(404); f = request.form
    tipo = f.get("tipo"); 
    if tipo not in TIPOS_INSTRUMENTO: flash("Tipo de instrumento no válido.", "error")
    elif (f.get("serie", "").strip() and f["serie"].strip().lower() not in ("no disponible", "n/d", "-") and not f.get("confirmar")
          and (dup := Instrumento.query.filter(func.lower(Instrumento.serie) == f["serie"].strip().lower()).first())):
        flash(f"Esta serie ya está registrada ({dup.tipo} de {dup.cliente.nombre}). ¿Desea vincularlo a un nuevo propietario? Marque «Confirmar» y vuelva a agregar.", "error")
        return redirect(url_for("core.cliente", id=id, serie=f["serie"].strip(), tipo=tipo, marca=f.get("marca", ""), modelo=f.get("modelo", "")))
    else:
        i = Instrumento(cliente_id=id, tipo=tipo, marca=f.get("marca", "").strip(), modelo=f.get("modelo", "").strip(),
                        serie=f.get("serie", "").strip() or "No disponible", material=f.get("material", "").strip())
        db.session.add(i); db.session.flush(); i.codigo = f"I{i.id + 90000:05d}"; audit("crear", "instrumento", f"{tipo} de {c.nombre}"); db.session.commit(); flash("Instrumento registrado.", "ok")
    return redirect(url_for("core.cliente", id=id))


@bp.route("/instrumentos/<int:id>", methods=["GET", "POST"])
@requiere("instrumentos.gestionar")
def instrumento(id):
    i = db.session.get(Instrumento, id) or abort(404)
    if request.method == "POST":      # edición de la ficha técnica
        f = request.form; serie = f.get("serie", "").strip()
        dup = Instrumento.query.filter(func.lower(Instrumento.serie) == serie.lower(), Instrumento.id != id).first() if serie and serie.lower() not in ("no disponible", "n/d", "-") else None
        if f.get("tipo") not in TIPOS_INSTRUMENTO: flash("Tipo de instrumento no válido.", "error")
        elif dup and not f.get("confirmar"): flash(f"Esta serie ya está registrada ({dup.tipo} de {dup.cliente.nombre}). Marque «Confirmar» si es correcto.", "error")
        else:
            i.tipo, i.marca, i.modelo, i.serie, i.material = f["tipo"], f.get("marca", "").strip(), f.get("modelo", "").strip(), serie or "No disponible", f.get("material", "").strip()
            audit("editar", "instrumento", f"{i.codigo}"); db.session.commit(); flash("Ficha actualizada.", "ok"); return redirect(url_for("core.instrumento", id=id))
    hist = Intervencion.query.filter_by(instrumento_id=id).order_by(Intervencion.fecha.desc(), Intervencion.id.desc()).all()
    ords = Orden.query.filter_by(instrumento_id=id).order_by(Orden.fecha_recepcion.desc()).all()
    cat = sorted({n for l in INTERVENCIONES.values() for n in l})
    return render_template("instrumento.html", citas=Cita.query.filter_by(instrumento_id=id).order_by(Cita.fecha.desc()).all(), i=i, hist=hist, ords=ords, tipos=TIPOS_INSTRUMENTO, catalogo=cat, h=hoy())

@bp.route("/instrumentos/<int:id>/intervencion", methods=["POST"])
@requiere("intervenciones.gestionar")
def intervencion_nueva(id):
    i = db.session.get(Instrumento, id) or abort(404); f = request.form; u = usuario_actual()
    cat = {n for l in INTERVENCIONES.values() for n in l}
    try: fe = datetime.strptime(f.get("fecha", ""), "%Y-%m-%d").date()
    except ValueError: fe = None
    oid = f.get("orden_id", type=int); orden = db.session.get(Orden, oid) if oid else None
    if f.get("tipo") not in cat: flash("Elija una intervención del catálogo.", "error")
    elif not fe: flash("Indique la fecha de la intervención.", "error")
    elif fe > hoy(): flash("La fecha no puede ser posterior a hoy.", "error")
    elif orden and orden.instrumento_id != id: flash("La orden elegida no pertenece a este instrumento.", "error")
    else:
        db.session.add(Intervencion(instrumento_id=id, orden_id=oid, tipo=f["tipo"], fecha=fe, descripcion=f.get("descripcion", "").strip()[:300], usuario_id=u.id))
        audit("crear", "intervención", f"{i.codigo} {f['tipo']}"); db.session.commit(); flash("Intervención registrada.", "ok")
    return redirect(url_for("core.instrumento", id=id))

# ---------- alertas (RF-19) ----------
@bp.route("/alertas")
@requiere("alertas.ver")
def alertas():
    u = usuario_actual(); al.generar(u, hoy())
    activas = Alerta.query.filter(Alerta.usuario_id == u.id, Alerta.estado != "Oculta").order_by(Alerta.id.desc()).all()
    ocultas = Alerta.query.filter_by(usuario_id=u.id, estado="Oculta").order_by(Alerta.id.desc()).limit(50).all()
    html = render_template("alertas.html", activas=activas, ocultas=ocultas)
    for a in activas:
        if a.estado == "Nueva": a.estado = "Vista"
    db.session.commit(); return html

@bp.route("/alertas/<int:id>/ocultar", methods=["POST"])
@requiere("alertas.ver")
def alerta_ocultar(id):
    a = db.session.get(Alerta, id) or abort(404)
    if a.usuario_id != usuario_actual().id: abort(403)
    a.estado = "Oculta"; db.session.commit(); return redirect(url_for("core.alertas"))

@bp.route("/alertas/interruptor", methods=["POST"])
@requiere("alertas.ver")
def alertas_interruptor():
    u = usuario_actual(); u.alertas_on = not u.alertas_on; audit("alertas", "usuario", "activadas" if u.alertas_on else "desactivadas"); db.session.commit()
    flash("Alertas " + ("activadas." if u.alertas_on else "desactivadas. Las ya ocultas siguen en el historial."), "ok"); return redirect(url_for("core.alertas"))


# ---------- citas de mantenimiento (CU-21) ----------
@bp.route("/citas")
@requiere("citas.gestionar")
def citas():
    h = hoy(); ver = request.args.get("ver", "proximas")
    q = Cita.query.join(Instrumento)
    q = q.filter(Cita.estado == "Programada", Cita.fecha >= h) if ver == "proximas" else q
    return render_template("citas.html", filas=q.order_by(Cita.fecha, Cita.hora).limit(200).all(), ver=ver, h=h)

@bp.route("/instrumentos/<int:id>/cita", methods=["POST"])
@requiere("citas.gestionar")
def cita_nueva(id):
    i = db.session.get(Instrumento, id) or abort(404); f = request.form; u = usuario_actual(); h = hoy()
    try: fe = datetime.strptime(f.get("fecha", ""), "%Y-%m-%d").date()
    except ValueError: fe = None
    hora = f.get("hora", "").strip()
    if not fe: flash("Indique la fecha de la cita.", "error")
    elif fe < h: flash("La cita no puede ser en una fecha pasada.", "error")
    elif hora and not (len(hora) == 5 and hora[2] == ":" and hora[:2].isdigit() and hora[3:].isdigit() and int(hora[:2]) < 24 and int(hora[3:]) < 60): flash("La hora debe tener el formato HH:MM.", "error")
    elif Cita.query.filter_by(instrumento_id=id, fecha=fe, hora=hora or None, estado="Programada").first(): flash("Ya hay una cita igual para este instrumento.", "error")
    else:
        c = Cita(instrumento_id=id, fecha=fe, hora=hora or None, motivo=f.get("motivo", "").strip()[:200] or "Mantenimiento preventivo", usuario_id=u.id); db.session.add(c)
        notificar("cita", i.cliente.correo, "Cita de mantenimiento en Musicales Carol", f"Hola {i.cliente.nombre}, su {i.tipo} tiene una cita de mantenimiento el {fmt_fecha(fe)}{' a las ' + hora if hora else ''}. Motivo: {c.motivo}. (Mensaje de demostración.)")
        audit("crear", "cita", f"{i.codigo} {fe}"); db.session.commit(); flash("Cita programada.", "ok")
    return redirect(url_for("core.instrumento", id=id))

@bp.route("/citas/<int:id>/estado", methods=["POST"])
@requiere("citas.gestionar")
def cita_estado(id):
    c = db.session.get(Cita, id) or abort(404); e = request.form.get("estado")
    if c.estado == "Programada" and e in ("Realizada", "Cancelada"):
        c.estado = e; audit(e.lower(), "cita", f"{c.instrumento.codigo} {c.fecha}"); db.session.commit(); flash(f"Cita marcada como {e.lower()}.", "ok")
    return redirect(request.referrer or url_for("core.citas"))
