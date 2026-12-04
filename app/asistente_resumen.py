"""Resumen del asistente virtual: junta, en lenguaje simple, lo que conviene mirar hoy.
SOLO LEE datos y reutiliza las funciones del asistente, que trabajan únicamente con el modelo entrenado (no guarda nada). Entregas vencidas, tareas y alertas son consultas directas a los datos, no predicciones.
Principios D-04: sugiere y explica; la persona decide; no usa datos personales."""
from flask import url_for
from .models import Orden, Tarea
from .domain import ABIERTOS, puede
from . import asistente, alertas as al

def _lista(nombres, tope=3):
    nombres = list(nombres)
    return ", ".join(nombres[:tope]) + (f" y {len(nombres) - tope} más" if len(nombres) > tope else "")

def resumen(u, h):
    es_luthier = u.rol == "Luthier"
    abiertas = Orden.query.filter(Orden.estado.in_(ABIERTOS)).all()
    mias = [o for o in abiertas if o.luthier_id == u.id] if es_luthier else abiertas
    out = []
    # 1) entregas vencidas
    venc = [o for o in mias if o.fecha_prometida and o.fecha_prometida < h]
    if venc:
        out.append(dict(id="vencidas", nivel="Alto", titulo=f"{len(venc)} entrega(s) vencida(s)",
                        detalle="Ya pasó la fecha prometida: " + _lista(o.codigo for o in sorted(venc, key=lambda o: o.fecha_prometida)) + ". Conviene avisar al cliente.",
                        url=url_for("core.inicio") if es_luthier else url_for("ordenes.lista", vencidas=1), enlace="Ver órdenes"))
    # 2) riesgo alto (mismo modelo que el tablero)
    if asistente.habilitada("riesgo"):
        eleg = [o for o in mias if o.fecha_prometida and o.instrumento and o.fecha_prometida >= h]
        niv = asistente.riesgo_lote([(o.tipo_orden, o.instrumento.tipo, o.intervencion, max(0, (o.fecha_prometida - o.fecha_recepcion).days)) for o in eleg], h)
        altas = [o for k, o in enumerate(eleg) if niv.get(k) == "Alto"]
        if altas:
            out.append(dict(id="riesgo", nivel="Medio", titulo=f"{len(altas)} orden(es) con riesgo alto de retraso",
                            detalle="Con la fecha prometida es probable que se retrasen: " + _lista(o.codigo for o in altas) + ". Revise material y carga de trabajo.",
                            url=url_for("ordenes.tablero", riesgo="Alto"), enlace="Ver en el tablero"))
    # 2b) al Administrador: sin modelo entrenado no hay sugerencias de plazo, riesgo ni consumo
    if not asistente.modelo_listo() and puede(u.rol, "admin.asistente"):
        out.append(dict(id="modelo", nivel="Medio", titulo="El modelo del asistente no está entrenado",
                        detalle="Sin el modelo no hay plazo sugerido, semáforo de riesgo ni pronóstico de consumo. Entrénelo con las órdenes del taller.", url=url_for("admin.asistente_cfg"), enlace="Entrenar el modelo"))
    # 3) tareas atrasadas
    ids = {o.id for o in mias}
    tv = [t for t in Tarea.query.filter(Tarea.estado == "Pendiente").all() if t.fecha_limite and t.fecha_limite < h and t.orden_id in ids]
    if tv:
        out.append(dict(id="tareas", nivel="Medio", titulo=f"{len(tv)} tarea(s) atrasada(s)",
                        detalle="Controles o pruebas que ya pasaron su fecha límite.", url=url_for("ordenes.tareas"), enlace="Ver tareas"))
    # 4) materiales a reponer
    if puede(u.rol, "asistente.pronostico"):
        p = asistente.pronostico_consumo(h)
        rep = [f["categoria"] for f in (p or {}).get("filas", []) if f.get("reponer")]
        if rep:
            out.append(dict(id="reponer", nivel="Medio", titulo=f"Reponer: {_lista(rep)}",
                            detalle="Según el consumo de los últimos meses, el stock de estas categorías alcanza para poco tiempo.", url=url_for("inventario.lista"), enlace="Ver inventario"))
    # 5) alertas sin leer
    n = al.nuevas(u)
    if n:
        out.append(dict(id="alertas", nivel="Info", titulo=f"{n} alerta(s) sin revisar", detalle="Vencimientos, tareas y órdenes sin recoger.", url=url_for("core.alertas"), enlace="Ver alertas"))
    funciones = [("Plazo sugerido", asistente.habilitada("plazo")), ("Riesgo de retraso", asistente.habilitada("riesgo"))]
    if puede(u.rol, "asistente.pronostico"): funciones.append(("Reposición de materiales", asistente.habilitada("pronostico")))
    return dict(sugerencias=out, motor=asistente.MOTOR if asistente.modelo_listo() else "modelo sin entrenar", funciones=[dict(nombre=a, activa=b) for a, b in funciones], nombre=u.nombre.split(" ")[0])
