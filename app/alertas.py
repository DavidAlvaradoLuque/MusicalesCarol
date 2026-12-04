"""RF-19: alertas en pantalla. Se generan por usuario (el luthier solo ve las de sus órdenes); las ocultas quedan en el historial."""
from datetime import timedelta
from sqlalchemy.exc import IntegrityError
from .models import db, Alerta, Orden, Tarea, Cita
from .domain import ABIERTOS, fmt_fecha

def generar(u, h):
    if not u.alertas_on: return 0
    qo = Orden.query.filter(Orden.estado.in_(ABIERTOS))
    if u.rol == "Luthier": qo = qo.filter(Orden.luthier_id == u.id)
    nuevas = []
    for o in qo.all():
        if o.fecha_prometida and o.fecha_prometida < h and o.estado != "En espera":
            nuevas.append((f"venc:{o.id}", "Vencida", f"La orden {o.codigo} ({o.cliente.nombre}) venció el {fmt_fecha(o.fecha_prometida)}.", o.id))
        if o.estado == "Lista para entrega" and o.fecha_lista and o.fecha_lista <= h - timedelta(days=7):
            nuevas.append((f"lista:{o.id}", "Sin recoger", f"La orden {o.codigo} lleva más de 7 días lista para entrega.", o.id))
    qt = Tarea.query.join(Orden).filter(Tarea.estado == "Pendiente", Tarea.fecha_limite < h, Orden.estado.in_(ABIERTOS))
    if u.rol == "Luthier": qt = qt.filter(Orden.luthier_id == u.id)
    for t in qt.all(): nuevas.append((f"tarea:{t.id}", "Tarea vencida", f"Tarea «{t.tipo}» de la orden {t.orden.codigo} vencida desde el {fmt_fecha(t.fecha_limite)}.", t.orden_id))
    for c in Cita.query.filter(Cita.estado == "Programada", Cita.fecha >= h, Cita.fecha <= h + timedelta(days=3)).all():
        nuevas.append((f"cita:{c.id}", "Cita próxima", f"Cita de mantenimiento de {c.instrumento.tipo} de {c.instrumento.cliente.nombre} el {fmt_fecha(c.fecha)}{' a las ' + c.hora if c.hora else ''}.", None))
    existentes = {a.clave for a in Alerta.query.filter_by(usuario_id=u.id).all()}; n = 0
    for clave, tipo, texto, oid in nuevas:
        if clave not in existentes: db.session.add(Alerta(usuario_id=u.id, clave=clave, tipo=tipo, texto=texto, orden_id=oid)); n += 1
    db.session.commit(); return n

def nuevas(u):
    if not u or not u.alertas_on: return 0
    return Alerta.query.filter_by(usuario_id=u.id, estado="Nueva").count()
