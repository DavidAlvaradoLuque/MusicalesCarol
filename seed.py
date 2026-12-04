"""Carga la base de datos con los datos SINTÉTICOS (ficticios) del proyecto. Uso: python seed.py"""
import csv, os, sys
from datetime import datetime
from werkzeug.security import generate_password_hash
from app import crear_app
from app.models import *
from app.domain import norm_tipo_orden, norm_instrumento

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
def leer(n): return list(csv.DictReader(open(os.path.join(D, n + ".csv"), encoding="utf-8")))
def fe(s):
    s = (s or "").strip()
    return datetime.strptime(s[:10], "%Y-%m-%d").date() if s else None
def fl(s):
    try: return float(s)
    except Exception: return None

app = crear_app()
with app.app_context():
    db.create_all()
    if Usuario.query.count() and "--forzar" not in sys.argv:      # protección: seed.py BORRA todo; nunca debe correr sobre datos reales por accidente
        sys.exit("La base ya tiene datos. seed.py la BORRARÍA y volvería a cargar los datos ficticios.\nSi es lo que quiere (solo en demostración), ejecute:  python seed.py --forzar")
    db.drop_all(); db.create_all()
    pw = generate_password_hash(app.config["PASSWORD_DEMO"])
    U = {}
    for r in leer("usuarios"):
        u = Usuario(codigo=r["id_usuario"] if "id_usuario" in r else list(r.values())[0], nombre=r.get("nombre") or list(r.values())[1],
                    rol=r.get("rol") or list(r.values())[2], correo=r.get("correo") or list(r.values())[3], password_hash=pw)
        db.session.add(u); U[u.codigo] = u
    db.session.flush()
    lut = {"L1": U["U01"], "L2": U["U02"], "L3": U["U03"]}
    C = {}; ident = {}; dup = 0
    for r in leer("clientes"):
        k = r["identificacion"].strip()
        if k in ident: dup += 1; C[r['id_cliente']] = ident[k]; continue   # CQ-10: identificación única -> el duplicado se fusiona con el cliente original

        c = Cliente(codigo=r["id_cliente"], nombre=r["nombre"].strip(), tipo_cliente=r["tipo_cliente"], identificacion=k, direccion=r["direccion"],
                    telefono=r["telefono"], correo=r["correo"] or None, estado=r["estado"] or "Activo")
        db.session.add(c); C[c.codigo] = c; ident[k] = c
    db.session.flush()
    I = {}
    for r in leer("instrumentos"):
        if r["id_cliente"] not in C: continue
        i = Instrumento(codigo=r["id_instrumento"], cliente_id=C[r["id_cliente"]].id, tipo=norm_instrumento(r["tipo_instrumento"]), marca=r["marca"], modelo=r["modelo"],
                        serie=r["numero_serie"], material=r["material_cuerpo"], fecha_adquisicion=fe(r["fecha_adquisicion"]))
        db.session.add(i); I[i.codigo] = i
    db.session.flush()
    O = {}; omit = 0
    for r in leer("ordenes"):
        if r["id_cliente"] not in C: omit += 1; continue
        t = norm_tipo_orden(r["tipo_orden"])
        o = Orden(codigo=r["id_orden"], cliente_id=C[r["id_cliente"]].id, instrumento_id=(I[r["id_instrumento"]].id if r["id_instrumento"] in I else None),
                  tipo_orden=t, intervencion=r["tipo_intervencion"], luthier_id=(lut[r["id_luthier"]].id if r["id_luthier"] in lut else None),
                  estado=r["estado_actual"], fecha_recepcion=fe(r["fecha_recepcion"]), fecha_diagnostico=fe(r["fecha_diagnostico"]), fecha_inicio_proceso=fe(r["fecha_inicio_proceso"]),
                  fecha_control_calidad=fe(r["fecha_control_calidad"]), fecha_lista=fe(r["fecha_lista"]), fecha_entrega_real=fe(r["fecha_entrega_real"]),
                  fecha_prometida=fe(r["fecha_entrega_prometida"]), valor_total=fl(r["valor_total"]), reaperturas=int(float(r["n_reaperturas"] or 0)))
        db.session.add(o); O[o.codigo] = o
    db.session.flush()
    M = {}
    for r in leer("materiales"):
        m = Material(codigo=r["id_material"], nombre=r["nombre"], categoria=r["categoria"], unidad=r["unidad_medida"], precio=fl(r["precio"]) or 0, stock=fl(r["stock_actual"]) or 0)
        db.session.add(m); M[m.codigo] = m
    db.session.flush()
    # limpieza de consumos como en la Fase 3: cantidades >= 5 veces la mediana del material (error de digitación, I-21) se dividen entre 10;
    # consumos sin fecha (I-22) toman la fecha de inicio de proceso (o de recepción) de su orden.
    import statistics
    CO = [r for r in leer("consumos") if r["id_orden"] in O and r["id_material"] in M]
    med = {}
    for r in CO: med.setdefault(r["id_material"], []).append(fl(r["cantidad"]) or 0)
    med = {k: statistics.median(v) for k, v in med.items()}
    corr = sinf = 0
    for r in CO:
        cant = fl(r["cantidad"]) or 0
        if med[r["id_material"]] > 0 and cant >= 5 * med[r["id_material"]]: cant /= 10; corr += 1
        o = O[r["id_orden"]]; f = fe(r["fecha"])
        if f is None: f = o.fecha_inicio_proceso or o.fecha_recepcion; sinf += 1
        db.session.add(Movimiento(material_id=M[r["id_material"]].id, tipo="consumo", cantidad=cant, fecha=f, orden_id=o.id, motivo="Consumo histórico"))
    # RF-06: historial de intervenciones a partir de las órdenes ya cerradas (entregadas)
    for o in O.values():
        if o.estado == "Entregada" and o.instrumento_id and o.intervencion:
            db.session.add(Intervencion(instrumento_id=o.instrumento_id, orden_id=o.id, tipo=o.intervencion, fecha=o.fecha_entrega_real or o.fecha_recepcion, descripcion=f"{o.tipo_orden} (orden {o.codigo})"))
    for r in leer("presupuestos"):
        if r["id_orden"] in O:
            db.session.add(Presupuesto(codigo=r["id_presupuesto"], orden_id=O[r["id_orden"]].id, estado=r["estado"], fecha_creacion=fe(r["fecha_creacion"]), fecha_decision=fe(r["fecha_aprobacion"]),
                                       mano_obra=fl(r["valor_mano_obra"]) or 0, materiales=fl(r["valor_materiales"]) or 0, total=fl(r["total"]) or 0))
    for r in leer("tareas"):
        if r["id_orden"] in O:
            db.session.add(Tarea(orden_id=O[r["id_orden"]].id, tipo=r["tipo_tarea"], fecha_limite=fe(r["fecha_limite"]), fecha_fin=fe(r["fecha_finalizacion"]), estado=r["estado"]))
    for k in ("plazo", "riesgo", "pronostico"): db.session.add(AsistenteConfig(clave=k, activa=True))
    db.session.add(Auditoria(usuario="sistema", accion="carga_inicial", entidad="base_de_datos", detalle=f"{len(C)} clientes ({dup} duplicados fusionados), {len(I)} instrumentos, {len(O)} órdenes, {len(M)} materiales; consumos corregidos: {corr} cantidades atípicas, {sinf} sin fecha"))
    db.session.commit()
    print(f"Listo: {len(C)} clientes ({dup} duplicados fusionados), {len(I)} instrumentos, {len(O)} órdenes ({omit} omitidas), {len(M)} materiales.")
    print("Usuarios de demostración (clave", app.config["PASSWORD_DEMO"] + "):", ", ".join(u.correo for u in U.values()))
    # El asistente trabaja solo con el modelo: se entrena aquí con las órdenes recién cargadas para que funcione desde el primer día
    try:
        from app import asistente_ml as ml, hoy as _hoy
        info = ml.entrenar(_hoy(app)); ev = info["evaluacion"]
        print(f"Modelo del asistente entrenado: {info['n_ordenes']} órdenes, {info['meses']} meses; error medio del plazo {ev['mae_modelo']} días frente a {ev['mae_base']} de la referencia simple.")
    except Exception as e:
        print("AVISO: no se pudo entrenar el modelo del asistente (" + str(e) + "). Entrénelo después en Administración > Asistente.")
