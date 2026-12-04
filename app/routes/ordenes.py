from datetime import timedelta, datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, jsonify
from sqlalchemy import func
from .. import hoy
from ..models import Presupuesto, PresupuestoItem, Intervencion, Tarea, db, Orden, Cliente, Instrumento, Usuario, HistorialEstado, Material, Movimiento, UsoAsistente
from ..security import requiere, audit, usuario_actual
from ..domain import *
from ..domain import TIPOS_TAREA
from .. import asistente
from ..notificaciones import notificar
from ..exportar import exportar

bp = Blueprint("ordenes", __name__)

def _permitido(o, u):
    return u.rol != "Luthier" or o.luthier_id in (None, u.id)

def previo_no_reapertura(o): return o.estado in ("En diagnóstico",)

@bp.route("/ordenes")
@requiere("ordenes.gestionar")
def lista():
    u = usuario_actual(); f = request.args
    qs = Orden.query
    est = f.get("estado", "abiertas")
    if est == "abiertas": qs = qs.filter(Orden.estado.in_(ABIERTOS))
    elif est != "todas": qs = qs.filter(Orden.estado == est)
    if f.get("luthier"): qs = qs.filter(Orden.luthier_id == int(f["luthier"]))
    if f.get("tipo"): qs = qs.filter(Orden.tipo_orden == f["tipo"])
    if f.get("vencidas"): qs = qs.filter(Orden.estado.in_(ABIERTOS), Orden.fecha_prometida < hoy())
    if f.get("q"):
        q = f["q"].strip(); qs = qs.join(Cliente).filter((Orden.codigo.ilike(f"%{q}%")) | (Cliente.nombre.ilike(f"%{q}%")))
    if f.get("formato") in ("csv", "xlsx"):
        audit("exportar", "ordenes", f"{qs.count()} filas"); db.session.commit()
        return exportar("ordenes", ["orden", "cliente", "tipo", "intervencion", "luthier", "estado", "recepcion", "prometida", "entrega_real", "valor_cop"],
                        [[x.codigo, x.cliente.nombre, x.tipo_orden, x.intervencion, x.luthier.nombre if x.luthier else "", x.estado, x.fecha_recepcion, x.fecha_prometida, x.fecha_entrega_real, int(x.valor_total or 0)]
                         for x in qs.order_by(Orden.fecha_recepcion.desc()).all()], f["formato"])
    pag = max(1, f.get("p", 1, type=int)); total = qs.count()
    filas = qs.order_by(Orden.fecha_recepcion.desc(), Orden.id.desc()).offset((pag - 1) * 25).limit(25).all()
    return render_template("ordenes.html", filas=filas, f=f, est=est, total=total, pag=pag, paginas=(total + 24) // 25,
                           luthiers=Usuario.query.filter_by(rol="Luthier").all(), estados=ESTADOS + ESTADOS_EXTRA)

@bp.route("/tablero")
@requiere("ordenes.gestionar")
def tablero():
    filtro = request.args.get("riesgo", ""); h = hoy()
    abiertas = Orden.query.filter(Orden.estado.in_(ABIERTOS)).order_by(Orden.fecha_prometida).all()
    elegibles = [o for o in abiertas if o.fecha_prometida and o.instrumento and o.fecha_prometida >= h]       # RF-22: solo con fecha prometida y sin vencer
    niveles = asistente.riesgo_lote([(o.tipo_orden, o.instrumento.tipo, o.intervencion, max(0, (o.fecha_prometida - o.fecha_recepcion).days)) for o in elegibles], h)
    riesgo = {o.id: niveles[k] for k, o in enumerate(elegibles) if k in niveles}
    cols = {e: [] for e in ESTADOS[:-1] + ["En espera"]}
    for o in abiertas:
        if filtro and riesgo.get(o.id) != filtro: continue
        cols[o.estado].append(o)
    return render_template("tablero.html", cols=cols, riesgo=riesgo, filtro=filtro, motor_riesgo=asistente.habilitada("riesgo"))

@bp.route("/asistente/sugerencia")
@requiere("ordenes.gestionar")
def sugerencia():
    """Devuelve el plazo sugerido y el semáforo de riesgo para el formulario de nueva orden."""
    h = hoy(); a = request.args
    tipo, inst, interv = a.get("tipo"), a.get("inst"), a.get("interv")
    p = asistente.plazo_sugerido(tipo, inst, interv, h)
    if p.get("disponible"): p["fecha"] = p["fecha"].isoformat(); p["fecha_txt"] = fmt_fecha(h + timedelta(days=p["dias"]))
    r = None
    try: dias = int(a.get("dias", ""))
    except ValueError: dias = None
    if dias is not None and dias >= 0: r = asistente.riesgo_retraso(tipo, inst, interv, h, dias)
    return jsonify(plazo=p, riesgo=r)

@bp.route("/ordenes/nueva", methods=["GET", "POST"])
@requiere("ordenes.gestionar")
def nueva():
    u = usuario_actual(); h = hoy(); f = request.form
    cid = request.values.get("cliente", type=int)
    cli = db.session.get(Cliente, cid) if cid else None
    if request.method == "GET" and not cli:
        q = request.args.get("q", "").strip()
        res = Cliente.query.filter(Cliente.estado == "Activo", (Cliente.nombre.ilike(f"%{q}%")) | (Cliente.identificacion.ilike(f"%{q}%"))).order_by(Cliente.nombre).limit(15).all() if q else []
        return render_template("orden_cliente.html", q=q, res=res)
    if not cli or cli.estado != "Activo": abort(404)
    if request.method == "POST":
        err = []
        tipo = f.get("tipo_orden"); interv = f.get("intervencion"); inst = db.session.get(Instrumento, f.get("instrumento_id", type=int)) if f.get("instrumento_id") else None
        if tipo not in TIPOS_ORDEN: err.append("Elija el tipo de orden.")
        elif interv not in INTERVENCIONES[tipo]: err.append("Elija una intervención válida para ese tipo de orden.")
        if not inst or inst.cliente_id != cli.id: err.append("Elija un instrumento del cliente (o regístrelo primero).")
        try: prom = datetime.strptime(f.get("fecha_prometida", ""), "%Y-%m-%d").date()
        except ValueError: prom = None; err.append("La fecha de entrega prometida es obligatoria.")
        if prom and prom < h: err.append("La fecha prometida no puede ser anterior a la fecha de recepción (hoy).")
        if prom and (prom - h).days > 365: err.append("La fecha prometida está a más de un año; revise que sea correcta.")
        try: valor = float(f.get("valor_total") or 0)
        except ValueError: valor = 0; err.append("El valor debe ser numérico.")
        if valor < 0: err.append("El valor no puede ser negativo.")
        lid = f.get("luthier_id", type=int) if puede(u.rol, "ordenes.asignar") else (u.id if u.rol == "Luthier" else None)
        if err:
            for e in err: flash(e, "error")
        else:
            o = Orden(cliente_id=cli.id, instrumento_id=inst.id, tipo_orden=tipo, intervencion=interv, luthier_id=lid, estado="Recibida",
                      fecha_recepcion=h, fecha_prometida=prom, valor_total=valor, observaciones=f.get("observaciones", "").strip())
            db.session.add(o); db.session.flush(); o.codigo = f"O{o.id + 90000:05d}"
            db.session.add(HistorialEstado(orden_id=o.id, desde=None, hacia="Recibida", usuario_id=u.id, motivo="Creación"))
            sug = f.get("sugerida", "")      # D-05: registrar si aceptó o mantuvo su fecha
            if sug:
                db.session.add(UsoAsistente(funcion="plazo", orden_id=o.id, sugerido=sug, elegido=prom.isoformat(), aceptada=(sug == prom.isoformat())))
            nivel = f.get("riesgo_visto", "")      # H-02: registrar también el uso del semáforo de riesgo
            if nivel in ("Bajo", "Medio", "Alto"):
                ajusto = f.get("riesgo_ajusto") == "1"
                db.session.add(UsoAsistente(funcion="riesgo", orden_id=o.id, sugerido=nivel, elegido="ajustó la fecha" if ajusto else "mantuvo la fecha", aceptada=ajusto))
            audit("crear", "orden", f"{o.codigo} {tipo}/{interv} para {cli.nombre}"); db.session.commit()
            flash(f"Orden {o.codigo} registrada.", "ok"); return redirect(url_for("ordenes.detalle", id=o.id))
    ivs = {}
    for t, lst in INTERVENCIONES.items():
        for n in lst: ivs.setdefault(n, []).append(t)
    return render_template("orden_form.html", ivs=ivs, cli=cli, f=f, tipos=TIPOS_ORDEN, interv=INTERVENCIONES, h=h, luthiers=Usuario.query.filter_by(rol="Luthier").all(),
                           plazo_on=asistente.habilitada("plazo"), riesgo_on=asistente.habilitada("riesgo"))

@bp.route("/ordenes/<int:id>")
@requiere("ordenes.gestionar")
def detalle(id):
    o = db.session.get(Orden, id) or abort(404); u = usuario_actual()
    movs = Movimiento.query.filter_by(orden_id=id).order_by(Movimiento.fecha).all()
    ries = None
    if o.estado in ABIERTOS and o.fecha_prometida and o.instrumento and o.fecha_prometida >= hoy() and asistente.habilitada("riesgo"):
        ries = asistente.riesgo_retraso(o.tipo_orden, o.instrumento.tipo, o.intervencion, hoy(), max(0, (o.fecha_prometida - o.fecha_recepcion).days))
    return render_template("orden.html", ries=ries, o=o, movs=movs, sig=TRANSICIONES.get(o.estado, []), motivo_req=REQUIERE_MOTIVO | {"En proceso"} if o.estado == "Entregada" else REQUIERE_MOTIVO,
                           ok=_permitido(o, u), tipos_tarea=TIPOS_TAREA, materiales=Material.query.order_by(Material.nombre).all(), luthiers=Usuario.query.filter_by(rol="Luthier").all(), h=hoy())

@bp.route("/ordenes/<int:id>/estado", methods=["POST"])
@requiere("ordenes.gestionar")
def cambiar_estado(id):
    o = db.session.get(Orden, id) or abort(404); u = usuario_actual(); h = hoy()
    if not _permitido(o, u): abort(403)
    nuevo = request.form.get("hacia"); motivo = request.form.get("motivo", "").strip()
    if nuevo not in TRANSICIONES.get(o.estado, []):
        flash(motivo_bloqueo(o.estado, nuevo), "error"); audit("cambio_estado", "orden", f"{o.codigo}: {o.estado}→{nuevo} bloqueado", "Denegado"); db.session.commit()
        return redirect(url_for("ordenes.detalle", id=id))
    if (nuevo in REQUIERE_MOTIVO or o.estado == "Entregada") and len(motivo) < 5:
        flash("Este cambio requiere un motivo (mínimo 5 caracteres).", "error"); return redirect(url_for("ordenes.detalle", id=id))
    if nuevo == "En proceso" and previo_no_reapertura(o) and not any(p.estado == "Aprobado" for p in o.presupuestos):
        flash("Para iniciar el proceso la orden necesita un presupuesto aprobado por el cliente.", "error"); return redirect(url_for("ordenes.detalle", id=id))
    if nuevo == "Lista para entrega" and any(t.estado == "Pendiente" and t.tipo == "Control de calidad final" for t in o.tareas):
        flash("Bloqueado: hay tareas de control de calidad pendientes.", "error"); audit("cambio_estado", "orden", f"{o.codigo}: Lista bloqueada por control de calidad pendiente", "Denegado"); db.session.commit()
        return redirect(url_for("ordenes.detalle", id=id))
    if nuevo == "Lista para entrega" and not o.valor_total:
        flash("Antes de dejarla lista debe registrar el valor total de la orden.", "error"); return redirect(url_for("ordenes.detalle", id=id))
    previo = o.estado
    if previo == "Entregada":      # reapertura
        o.reaperturas = (o.reaperturas or 0) + 1; o.fecha_entrega_real = None
    campo = FECHA_CAMPO.get(nuevo)
    if campo and not getattr(o, campo): setattr(o, campo, h)
    o.estado = nuevo
    db.session.add(HistorialEstado(orden_id=id, desde=previo, hacia=nuevo, usuario_id=u.id, motivo=motivo or None))
    if nuevo == "Entregada" and o.instrumento_id and not Intervencion.query.filter_by(orden_id=o.id).first():
        db.session.add(Intervencion(instrumento_id=o.instrumento_id, orden_id=o.id, tipo=o.intervencion, fecha=h, descripcion=f"{o.tipo_orden} (orden {o.codigo})", usuario_id=u.id))   # RF-06
    if nuevo == "Lista para entrega":
        notificar("orden_lista", o.cliente.correo, f"Su instrumento está listo · orden {o.codigo}", f"Hola {o.cliente.nombre}, su {o.instrumento.tipo if o.instrumento else 'instrumento'} ya está listo para recoger en Musicales Carol. Valor: {cop(o.valor_total)}. (Mensaje de demostración.)", o.id)
    audit("cambio_estado", "orden", f"{o.codigo}: {previo}→{nuevo}" + (f" ({motivo})" if motivo else "")); db.session.commit()
    flash(f"Orden {o.codigo} ahora está «{nuevo}».", "ok")
    return redirect(url_for("ordenes.detalle", id=id))

@bp.route("/ordenes/<int:id>/asignar", methods=["POST"])
@requiere("ordenes.asignar")
def asignar(id):
    o = db.session.get(Orden, id) or abort(404); l = db.session.get(Usuario, request.form.get("luthier_id", type=int) or 0)
    if not l or l.rol != "Luthier": flash("Elija un luthier válido.", "error")
    else:
        o.luthier_id = l.id; audit("asignar", "orden", f"{o.codigo} → {l.nombre}"); db.session.commit(); flash("Orden asignada.", "ok")
    return redirect(url_for("ordenes.detalle", id=id))

@bp.route("/ordenes/<int:id>/consumo", methods=["POST"])
@requiere("ordenes.gestionar")
def consumo(id):
    o = db.session.get(Orden, id) or abort(404); u = usuario_actual()
    if not _permitido(o, u): abort(403)
    m = db.session.get(Material, request.form.get("material_id", type=int) or 0)
    try: cant = float(request.form.get("cantidad", ""))
    except ValueError: cant = 0
    if o.estado not in ABIERTOS: flash("Solo se registra consumo en órdenes abiertas.", "error")
    elif not m or cant <= 0: flash("Elija un material y una cantidad mayor que cero.", "error")
    elif cant > m.stock: flash(f"Stock insuficiente: hay {m.stock:g} {m.unidad} de {m.nombre}.", "error")    # CS: nunca stock negativo
    else:
        m.stock -= cant
        db.session.add(Movimiento(material_id=m.id, tipo="consumo", cantidad=cant, fecha=hoy(), orden_id=id, usuario_id=u.id, motivo="Consumo en orden"))
        audit("consumo", "inventario", f"{cant:g} {m.unidad} de {m.nombre} en {o.codigo}"); db.session.commit(); flash("Consumo registrado.", "ok")
    return redirect(url_for("ordenes.detalle", id=id))


@bp.route("/ordenes/<int:id>/presupuesto", methods=["POST"])
@requiere("presupuestos.gestionar")
def presupuesto(id):
    """Crea un presupuesto en borrador; se le agregan ítems y luego se confirma (RF-10)."""
    o = db.session.get(Orden, id) or abort(404)
    if o.estado not in ABIERTOS: flash("Solo se presupuestan órdenes abiertas.", "error")
    elif any(p.estado in ("Borrador", "Pendiente") for p in o.presupuestos): flash("Ya hay un presupuesto en curso para esta orden.", "error")
    else:
        db.session.add(Presupuesto(orden_id=id, estado="Borrador", fecha_creacion=hoy(), mano_obra=0, materiales=0, total=0))
        audit("crear", "presupuesto", f"{o.codigo} (borrador)"); db.session.commit(); flash("Borrador creado. Agregue los ítems y confírmelo.", "ok")
    return redirect(url_for("ordenes.detalle", id=id))

def _recalcular(p):
    p.mano_obra = sum(i.subtotal for i in p.items if i.tipo == "Mano de obra"); p.materiales = sum(i.subtotal for i in p.items if i.tipo == "Material"); p.total = p.mano_obra + p.materiales

@bp.route("/presupuestos/<int:pid>/item", methods=["POST"])
@requiere("presupuestos.gestionar")
def presupuesto_item(pid):
    p = db.session.get(Presupuesto, pid) or abort(404); f = request.form
    try: cant = float(f.get("cantidad") or 1); val = float(f.get("valor_unitario") or "x")
    except ValueError: cant, val = 0, -1
    if p.estado != "Borrador": flash("Solo se pueden cambiar ítems de un borrador.", "error")
    elif f.get("tipo") not in ("Mano de obra", "Material") or not f.get("descripcion", "").strip(): flash("Indique el tipo y la descripción del ítem.", "error")
    elif cant <= 0 or val < 0: flash("La cantidad debe ser mayor que cero y el valor no puede ser negativo.", "error")
    else:
        db.session.add(PresupuestoItem(presupuesto_id=pid, tipo=f["tipo"], descripcion=f["descripcion"].strip()[:150], cantidad=cant, valor_unitario=val)); db.session.flush(); db.session.refresh(p); _recalcular(p)
        db.session.commit(); flash("Ítem agregado.", "ok")
    return redirect(url_for("ordenes.detalle", id=p.orden_id))

@bp.route("/presupuestos/<int:pid>/item/<int:iid>/borrar", methods=["POST"])
@requiere("presupuestos.gestionar")
def presupuesto_item_borrar(pid, iid):
    p = db.session.get(Presupuesto, pid) or abort(404); it = db.session.get(PresupuestoItem, iid)
    if p.estado == "Borrador" and it and it.presupuesto_id == pid:
        db.session.delete(it); db.session.flush(); db.session.refresh(p); _recalcular(p); db.session.commit()
    return redirect(url_for("ordenes.detalle", id=p.orden_id))

@bp.route("/presupuestos/<int:pid>/confirmar", methods=["POST"])
@requiere("presupuestos.gestionar")
def presupuesto_confirmar(pid):
    p = db.session.get(Presupuesto, pid) or abort(404); o = p.orden
    if p.estado != "Borrador": flash("Ese presupuesto ya fue confirmado.", "error")
    elif not p.items: flash("Agregue al menos un ítem para confirmar el presupuesto.", "error")
    else:
        p.estado = "Pendiente"
        notificar("presupuesto", o.cliente.correo, f"Presupuesto de su orden {o.codigo}", f"Hola {o.cliente.nombre}, el presupuesto para su {o.intervencion.lower()} es de {cop(p.total)} (mano de obra {cop(p.mano_obra)}, materiales {cop(p.materiales)}). Responda para aprobarlo. (Mensaje de demostración.)", o.id)
        audit("confirmar", "presupuesto", f"{o.codigo} total {p.total:,.0f}"); db.session.commit(); flash("Presupuesto confirmado; espera la respuesta del cliente.", "ok")
    return redirect(url_for("ordenes.detalle", id=o.id))

@bp.route("/presupuestos/<int:pid>/decidir", methods=["POST"])
@requiere("presupuestos.gestionar")
def decidir(pid):
    p = db.session.get(Presupuesto, pid) or abort(404); dec = request.form.get("decision")
    if p.estado != "Pendiente" or dec not in ("Aprobado", "Rechazado"): flash("Ese presupuesto ya fue decidido.", "error")
    else:
        p.estado = dec; p.fecha_decision = hoy()
        if dec == "Aprobado": p.orden.valor_total = p.total
        audit(dec.lower(), "presupuesto", f"{p.orden.codigo} {p.total:,.0f}"); db.session.commit(); flash(f"Presupuesto {dec.lower()}.", "ok")
    return redirect(url_for("ordenes.detalle", id=p.orden_id))

@bp.route("/ordenes/<int:id>/tarea", methods=["POST"])
@requiere("tareas.gestionar")
def tarea_nueva(id):
    o = db.session.get(Orden, id) or abort(404); f = request.form
    try: lim = datetime.strptime(f.get("fecha_limite", ""), "%Y-%m-%d").date()
    except ValueError: lim = None
    if f.get("tipo") not in TIPOS_TAREA or not lim: flash("Elija el tipo de tarea y una fecha límite.", "error")
    else:
        db.session.add(Tarea(orden_id=id, tipo=f["tipo"], fecha_limite=lim)); audit("crear", "tarea", f"{o.codigo} {f['tipo']}"); db.session.commit(); flash("Tarea creada.", "ok")
    return redirect(url_for("ordenes.detalle", id=id))

@bp.route("/tareas/<int:tid>/completar", methods=["POST"])
@requiere("tareas.gestionar")
def tarea_completar(tid):
    t = db.session.get(Tarea, tid) or abort(404)
    if t.estado == "Pendiente": t.estado = "Completada"; t.fecha_fin = hoy(); audit("completar", "tarea", f"{t.orden.codigo} {t.tipo}"); db.session.commit(); flash("Tarea completada.", "ok")
    return redirect(url_for("ordenes.detalle", id=t.orden_id))

@bp.route("/tareas")
@requiere("tareas.gestionar")
def tareas():
    u = usuario_actual(); q = Tarea.query.join(Orden).filter(Tarea.estado == "Pendiente", Orden.estado.in_(ABIERTOS))
    if u.rol == "Luthier": q = q.filter(Orden.luthier_id == u.id)
    return render_template("tareas.html", ts=q.order_by(Tarea.fecha_limite).limit(100).all(), h=hoy())


@bp.route("/ordenes/<int:id>/comprobante")
@requiere("ordenes.gestionar")
def comprobante(id):
    o = db.session.get(Orden, id) or abort(404)
    audit("imprimir", "orden", f"comprobante {o.codigo}"); db.session.commit()
    return render_template("comprobante.html", o=o)


@bp.route("/presupuestos/<int:pid>/pdf")
@requiere("ordenes.gestionar")
def presupuesto_pdf(pid):
    """RF-11: presupuesto en PDF. CA2: si faltan datos del cliente, se pide completarlos antes."""
    import io
    from flask import send_file
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    p = db.session.get(Presupuesto, pid) or abort(404); o = p.orden; c = o.cliente
    faltan = [n for n, v in (("nombre", c.nombre), ("identificación", c.identificacion), ("teléfono o correo", c.telefono or c.correo)) if not v]
    if faltan:
        flash("Complete los datos del cliente antes de generar el PDF: " + ", ".join(faltan) + ".", "error"); return redirect(url_for("core.cliente_editar", id=c.id))
    b = io.BytesIO(); pdf = canvas.Canvas(b, pagesize=letter); W, H = letter; y = H - 60
    def ln(t, size=11, bold=False, dy=18, x=60):
        nonlocal y; pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size); pdf.drawString(x, y, t); y -= dy
    ln("Musicales Carol - Taller de luteria", 18, True, 26); ln("Presupuesto (documento de demostracion, datos ficticios)", 9, dy=26)
    ln(f"Orden {o.codigo}   |   Fecha: {fmt_fecha(p.fecha_creacion)}   |   Estado: {p.estado}", 11, True, 24)
    ln(f"Cliente: {c.nombre}   ({c.identificacion})"); ln(f"Contacto: {c.telefono or ''}  {c.correo or ''}")
    ln(f"Instrumento: {(o.instrumento.tipo + ' ' + (o.instrumento.marca or '') + ' ' + (o.instrumento.modelo or '')) if o.instrumento else '-'}")
    ln(f"Trabajo: {o.tipo_orden} - {o.intervencion}", dy=28)
    pdf.line(60, y + 10, W - 60, y + 10); y -= 8
    ln("Concepto", 11, True, 20)
    filas = [(f"{i.tipo}: {i.descripcion} ({i.cantidad:g} x {cop(i.valor_unitario)})", i.subtotal) for i in p.items] or [("Mano de obra", p.mano_obra), ("Materiales", p.materiales)]
    for k, v in filas:
        pdf.setFont("Helvetica", 10.5); pdf.drawString(60, y, k[:78]); pdf.drawRightString(W - 60, y, cop(v)); y -= 17
    pdf.line(60, y + 12, W - 60, y + 12); y -= 6
    pdf.setFont("Helvetica-Bold", 13); pdf.drawString(60, y, "TOTAL"); pdf.drawRightString(W - 60, y, cop(p.total)); y -= 34
    ln(f"Entrega prometida: {fmt_fecha(o.fecha_prometida)}", 10)
    ln("Valores en pesos colombianos. Este presupuesto debe ser aprobado por el cliente para iniciar el trabajo.", 9)
    pdf.showPage(); pdf.save(); b.seek(0); audit("pdf", "presupuesto", f"{o.codigo}"); db.session.commit()
    return send_file(b, mimetype="application/pdf", download_name=f"presupuesto_{o.codigo}.pdf")
