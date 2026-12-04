import csv, io
from datetime import date
from flask import Blueprint, render_template, request, Response, redirect, url_for
from .. import hoy
from ..models import db, Orden, Presupuesto
from ..security import requiere, audit
from flask import flash
from .core import rango_fechas

bp = Blueprint("reportes", __name__)

def _datos(ini, fin):
    """ini y fin inclusivos."""
    rec = Orden.query.filter(Orden.fecha_recepcion >= ini, Orden.fecha_recepcion <= fin).all()
    ent = Orden.query.filter(Orden.estado == "Entregada", Orden.fecha_entrega_real >= ini, Orden.fecha_entrega_real <= fin).all()
    def a_tiempo(l): return [o for o in l if o.fecha_prometida and o.fecha_entrega_real <= o.fecha_prometida]
    por = lambda key: {k: [o for o in ent if key(o) == k] for k in sorted({key(o) for o in ent}, key=str)}
    def resumen(g): return [dict(clave=k, n=len(v), ingresos=sum(o.valor_total or 0 for o in v), pct=round(100 * len(a_tiempo(v)) / len(v)) if v else None) for k, v in g.items()]
    pres = Presupuesto.query.filter(Presupuesto.fecha_decision >= ini, Presupuesto.fecha_decision <= fin).all()
    dec = [p for p in pres if p.estado in ("Aprobado", "Rechazado")]
    return dict(recibidas=len(rec), entregadas=len(ent), ingresos=sum(o.valor_total or 0 for o in ent), pct=round(100 * len(a_tiempo(ent)) / len(ent)) if ent else None,
                reaperturas=sum(o.reaperturas or 0 for o in ent), canceladas=sum(1 for o in rec if o.estado == "Cancelada"),
                aprobacion=round(100 * sum(p.estado == "Aprobado" for p in dec) / len(dec)) if dec else None,
                tipo=resumen(por(lambda o: o.tipo_orden)), luthier=resumen(por(lambda o: o.luthier.nombre if o.luthier else "Sin asignar")), ent=ent)

@bp.route("/reportes")
@requiere("reportes.ver")
def mensual():
    h = hoy(); desde, hasta, err = rango_fechas(request.args, h)
    if err:      # RF-17 CA2: con fechas inválidas no se genera el reporte
        flash(err, "error"); return render_template("reportes.html", d=None, desde=h.replace(day=1), hasta=h)
    return render_template("reportes.html", d=_datos(desde, hasta), desde=desde, hasta=hasta)

@bp.route("/reportes/csv")
@requiere("reportes.ver")
def csv_mensual():
    h = hoy(); desde, hasta, err = rango_fechas(request.args, h)
    if err: flash(err, "error"); return redirect(url_for("reportes.mensual"))
    d = _datos(desde, hasta); b = io.StringIO(); w = csv.writer(b)
    w.writerow(["orden", "cliente", "tipo", "intervencion", "luthier", "recepcion", "prometida", "entrega_real", "a_tiempo", "valor_cop"])
    for o in d["ent"]:
        w.writerow([o.codigo, o.cliente.nombre, o.tipo_orden, o.intervencion, o.luthier.nombre if o.luthier else "", o.fecha_recepcion, o.fecha_prometida, o.fecha_entrega_real,
                    "si" if o.fecha_prometida and o.fecha_entrega_real <= o.fecha_prometida else "no", int(o.valor_total or 0)])
    audit("exportar", "reporte", f"{desde} a {hasta}"); db.session.commit()
    return Response("﻿" + b.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename=reporte_{desde}_{hasta}.csv"})


@bp.route("/reportes/xlsx")
@requiere("reportes.ver")
def xlsx_mensual():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    h = hoy(); desde, hasta, err = rango_fechas(request.args, h)
    if err: flash(err, "error"); return redirect(url_for("reportes.mensual"))
    d = _datos(desde, hasta); wb = Workbook(); ws = wb.active; ws.title = "Resumen"
    ws.append([f"Reporte del {desde} al {hasta} · Musicales Carol (datos ficticios)"]); ws["A1"].font = Font(bold=True, size=13); ws.append([])
    for k, v in [("Órdenes recibidas", d["recibidas"]), ("Órdenes entregadas", d["entregadas"]), ("% entregas a tiempo", d["pct"]), ("Ingresos entregados (COP)", d["ingresos"]),
                 ("Reaperturas", d["reaperturas"]), ("Canceladas", d["canceladas"]), ("% presupuestos aprobados", d["aprobacion"])]: ws.append([k, v])
    for tit, lst in (("Por tipo de orden", d["tipo"]), ("Por luthier", d["luthier"])):
        ws.append([]); ws.append([tit, "Entregas", "% a tiempo", "Ingresos (COP)"])
        for c in ws[ws.max_row]: c.font = Font(bold=True); c.fill = PatternFill("solid", fgColor="EADBC8")
        for x in lst: ws.append([x["clave"], x["n"], x["pct"], x["ingresos"]])
    ws.column_dimensions["A"].width = 34
    for col in "BCD": ws.column_dimensions[col].width = 18
    w2 = wb.create_sheet("Entregas"); w2.append(["Orden", "Cliente", "Tipo", "Intervención", "Luthier", "Recepción", "Prometida", "Entrega real", "A tiempo", "Valor (COP)"])
    for c in w2[1]: c.font = Font(bold=True); c.fill = PatternFill("solid", fgColor="EADBC8")
    for o in d["ent"]:
        w2.append([o.codigo, o.cliente.nombre, o.tipo_orden, o.intervencion, o.luthier.nombre if o.luthier else "", o.fecha_recepcion, o.fecha_prometida, o.fecha_entrega_real,
                   "Sí" if o.fecha_prometida and o.fecha_entrega_real <= o.fecha_prometida else "No", o.valor_total or 0])
    for i, w in enumerate([10, 28, 14, 30, 20, 12, 12, 12, 9, 14], 1): w2.column_dimensions[chr(64 + i)].width = w
    b = io.BytesIO(); wb.save(b); audit("exportar", "reporte", f"xlsx {desde} a {hasta}"); db.session.commit()
    return Response(b.getvalue(), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f"attachment; filename=reporte_{desde}_{hasta}.xlsx"})
