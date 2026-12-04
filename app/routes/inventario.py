from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from .. import hoy
from ..models import db, Material, Movimiento, UsoAsistente
from ..security import requiere, audit, usuario_actual
from .. import asistente
from ..exportar import exportar

bp = Blueprint("inventario", __name__)

@bp.route("/inventario")
@requiere("inventario.ver")
def lista():
    if request.args.get("formato") in ("csv", "xlsx"):
        audit("exportar", "inventario", "listado"); db.session.commit()
        return exportar("inventario", ["codigo", "material", "categoria", "unidad", "precio_cop", "stock"], [[m.codigo, m.nombre, m.categoria, m.unidad, m.precio, m.stock] for m in Material.query.order_by(Material.categoria, Material.nombre).all()], request.args["formato"])
    pron = asistente.pronostico_consumo(hoy())
    rep = {f["categoria"]: f for f in pron.get("filas", [])} if pron.get("disponible") else {}
    return render_template("inventario.html", mats=Material.query.order_by(Material.categoria, Material.nombre).all(), pron=pron, rep=rep)

@bp.route("/inventario/<int:id>")
@requiere("inventario.ver")
def material(id):
    m = db.session.get(Material, id) or abort(404)
    movs = Movimiento.query.filter_by(material_id=id).order_by(Movimiento.fecha.desc(), Movimiento.id.desc()).limit(40).all()
    return render_template("material.html", m=m, movs=movs)

@bp.route("/inventario/<int:id>/movimiento", methods=["POST"])
@requiere("inventario.gestionar")
def movimiento(id):
    m = db.session.get(Material, id) or abort(404); u = usuario_actual()
    tipo = request.form.get("tipo"); motivo = request.form.get("motivo", "").strip()
    try: cant = float(request.form.get("cantidad", ""))
    except ValueError: cant = 0
    if tipo not in ("entrada", "ajuste") or cant == 0 or (tipo == "entrada" and cant < 0): flash("Indique tipo y una cantidad válida (las entradas deben ser positivas).", "error")
    elif tipo == "ajuste" and len(motivo) < 5: flash("Un ajuste requiere motivo.", "error")
    elif m.stock + cant < 0: flash("El movimiento dejaría el stock en negativo; no se permite.", "error")
    else:
        rep_pend = False      # H-02: ¿esta compra atiende un aviso «Reponer»? (se mide ANTES de sumar el stock)
        if tipo == "entrada":
            try:
                pron = asistente.pronostico_consumo(hoy())
                rep_pend = bool(pron.get("disponible") and any(fl["categoria"] == m.categoria and fl.get("reponer") for fl in pron.get("filas", [])))
            except Exception: rep_pend = False
        m.stock += cant
        db.session.add(Movimiento(material_id=id, tipo=tipo, cantidad=cant, fecha=hoy(), usuario_id=u.id, motivo=motivo or "Compra / reposición"))
        if rep_pend: db.session.add(UsoAsistente(funcion="pronostico", sugerido=f"reponer {m.categoria}", elegido=f"entrada de {cant:g} {m.unidad}", aceptada=True))
        audit(tipo, "inventario", f"{cant:+g} {m.unidad} de {m.nombre}"); db.session.commit(); flash("Movimiento registrado.", "ok")
    return redirect(url_for("inventario.material", id=id))


@bp.route("/inventario/nuevo", methods=["POST"])
@requiere("inventario.gestionar")
def material_nuevo():
    f = request.form; u = usuario_actual()
    nombre = f.get("nombre", "").strip(); cat = (f.get("categoria_nueva", "").strip() or f.get("categoria", "").strip())
    try: precio = float(f.get("precio") or 0); stock = float(f.get("stock") or 0)
    except ValueError: precio = stock = -1
    if not nombre or not cat or not f.get("unidad", "").strip(): flash("Nombre, categoría y unidad son obligatorios.", "error")
    elif precio < 0 or stock < 0: flash("El precio y el stock inicial no pueden ser negativos.", "error")
    elif Material.query.filter(db.func.lower(Material.nombre) == nombre.lower()).first(): flash("Ya existe un material con ese nombre.", "error")
    else:
        m = Material(nombre=nombre, categoria=cat, unidad=f["unidad"].strip(), precio=precio, stock=stock); db.session.add(m); db.session.flush(); m.codigo = f"M{m.id + 100:03d}"
        if stock > 0: db.session.add(Movimiento(material_id=m.id, tipo="entrada", cantidad=stock, fecha=hoy(), usuario_id=u.id, motivo="Stock inicial"))
        audit("crear", "inventario", f"{m.codigo} {nombre}"); db.session.commit(); flash("Material creado.", "ok"); return redirect(url_for("inventario.material", id=m.id))
    return redirect(url_for("inventario.lista"))
