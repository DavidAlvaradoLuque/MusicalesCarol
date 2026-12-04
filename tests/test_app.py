"""Pruebas automáticas: python -m pytest -q   (o:  python tests/test_app.py)"""
import os, sys, re, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from app import crear_app
from app.models import db, Orden, Cliente, Material, Usuario, AsistenteConfig

@pytest.fixture(scope="module")
def app():
    f = tempfile.mktemp(suffix=".db")
    os.environ["TALLER_DB"] = "sqlite:///" + f
    os.environ["TALLER_MODELOS"] = tempfile.mkdtemp()       # el seed entrena el modelo del asistente aquí (no toca el de la carpeta del proyecto)
    import importlib, app.config as c; importlib.reload(c)
    a = crear_app({"SQLALCHEMY_DATABASE_URI": "sqlite:///" + f})
    import subprocess
    env = dict(os.environ, TALLER_DB="sqlite:///" + f)
    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "seed.py")], env=env, check=True, capture_output=True)
    yield a

def cliente(app, correo="encargado@taller.test", clave="Taller2026!"):
    c = app.test_client(); r = c.get("/login"); tok = re.search(r'name="_csrf" value="(\w+)"', r.text).group(1)
    r = c.post("/login", data={"correo": correo, "clave": clave, "_csrf": tok}); return c, r

def presupuesto(c, t, oid, mo="60000", mat="40000", confirmar=True, aprobar=False):
    """Crea un presupuesto con dos ítems; opcionalmente lo confirma y lo aprueba. Devuelve su id."""
    c.post(f"/ordenes/{oid}/presupuesto", data={"_csrf": t})
    with c.application.app_context(): pid = db.session.get(Orden, oid).presupuestos[-1].id
    c.post(f"/presupuestos/{pid}/item", data={"_csrf": t, "tipo": "Mano de obra", "descripcion": "Trabajo", "cantidad": "1", "valor_unitario": mo})
    if float(mat): c.post(f"/presupuestos/{pid}/item", data={"_csrf": t, "tipo": "Material", "descripcion": "Corchos", "cantidad": "2", "valor_unitario": str(float(mat) / 2)})
    if confirmar: c.post(f"/presupuestos/{pid}/confirmar", data={"_csrf": t})
    if aprobar: c.post(f"/presupuestos/{pid}/decidir", data={"_csrf": t, "decision": "Aprobado"})
    return pid

def tok(c, url="/"):
    return re.search(r'name="_csrf" value="(\w+)"', c.get(url).text).group(1)

def test_sin_login_redirige(app):
    assert app.test_client().get("/ordenes").status_code == 302

def test_login_ok_y_mal(app):
    c, r = cliente(app); assert r.status_code == 302
    c2, r2 = cliente(app, clave="mala"); assert "incorrectos" in r2.text

def test_bloqueo_tras_5_intentos(app):
    for _ in range(5): cliente(app, "l3@taller.test", "x")
    c, r = cliente(app, "l3@taller.test", "Taller2026!"); assert "bloqueada" in r.text
    with app.app_context():
        u = Usuario.query.filter_by(correo="l3@taller.test").first(); u.bloqueado_hasta = None; db.session.commit()

def test_csrf_obligatorio(app):
    c, _ = cliente(app); assert c.post("/logout", data={}).status_code == 400

def test_roles(app):
    c, _ = cliente(app, "l1@taller.test"); assert c.get("/admin/usuarios").status_code == 403
    c, _ = cliente(app, "encargado@taller.test"); assert c.get("/admin/auditoria").status_code == 403
    c, _ = cliente(app, "admin@taller.test"); assert c.get("/admin/auditoria").status_code == 200

def test_paginas_principales(app):
    c, _ = cliente(app, "admin@taller.test")
    for u in ["/", "/tablero", "/ordenes", "/ordenes?vencidas=1", "/clientes", "/inventario", "/admin/usuarios", "/admin/asistente", "/ordenes/nueva", "/tareas", "/reportes", "/reportes?mes=9&anio=2026"]:
        assert c.get(u).status_code == 200, u

def _nueva(app, fecha, extra=None, correo="encargado@taller.test"):
    c, _ = cliente(app, correo)
    with app.app_context():
        cl = Cliente.query.filter_by(estado="Activo").first(); inst = cl.instrumentos[0]; cid, iid, tp = cl.id, inst.id, inst.tipo
    t = tok(c, f"/ordenes/nueva?cliente={cid}")
    d = dict(_csrf=t, cliente=cid, instrumento_id=iid, tipo_orden="Reparación", intervencion="Ajuste general", fecha_prometida=fecha, valor_total="100000", sugerida="")
    d.update(extra or {}); return c, c.post("/ordenes/nueva", data=d, follow_redirects=True)

def test_orden_exige_fecha_prometida(app):
    c, r = _nueva(app, ""); assert "obligatoria" in r.text

def test_orden_no_acepta_fecha_pasada(app):
    c, r = _nueva(app, "2026-01-01"); assert "anterior" in r.text

def test_orden_valida_y_flujo_de_estados(app):
    c, r = _nueva(app, "2026-10-20", {"sugerida": "2026-10-18"})
    assert "registrada" in r.text; oid = int(re.search(r"/ordenes/(\d+)/estado", r.text).group(1)); t = tok(c, f"/ordenes/{oid}")
    # salto no permitido
    r = c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "Entregada"}, follow_redirects=True); assert "No se puede pasar" in r.text
    c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "En diagnóstico"})
    r = c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "En proceso"}, follow_redirects=True); assert "presupuesto aprobado" in r.text   # sin presupuesto no inicia
    presupuesto(c, t, oid, aprobar=True)
    r = c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "En proceso"}, follow_redirects=True); assert "En proceso" in r.text
    with app.app_context(): assert db.session.get(Orden, oid).valor_total == 100000
    r = c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "Lista para entrega"}, follow_redirects=True); assert "Control de calidad" in r.text   # bloqueado
    for est in ["Control de calidad", "Lista para entrega", "Entregada"]:
        r = c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": est}, follow_redirects=True)
    with app.app_context(): o = db.session.get(Orden, oid); assert o.estado == "Entregada" and o.fecha_entrega_real
    # reapertura exige motivo
    r = c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "En proceso", "motivo": ""}, follow_redirects=True); assert "requiere un motivo" in r.text
    r = c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "En proceso", "motivo": "Falla de afinación"}, follow_redirects=True)
    with app.app_context(): assert db.session.get(Orden, oid).reaperturas == 1

def test_cancelar_requiere_motivo(app):
    c, r = _nueva(app, "2026-10-25"); oid = int(re.search(r"/ordenes/(\d+)/estado", r.text).group(1)); t = tok(c, f"/ordenes/{oid}")
    r = c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "Cancelada", "motivo": "no"}, follow_redirects=True); assert "requiere un motivo" in r.text
    c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "Cancelada", "motivo": "El cliente desistió"})
    with app.app_context(): assert db.session.get(Orden, oid).estado == "Cancelada"

def test_consumo_no_deja_stock_negativo(app):
    c, r = _nueva(app, "2026-10-25"); oid = int(re.search(r"/ordenes/(\d+)/estado", r.text).group(1)); t = tok(c, f"/ordenes/{oid}")
    with app.app_context(): m = Material.query.first(); mid, st = m.id, m.stock
    r = c.post(f"/ordenes/{oid}/consumo", data={"_csrf": t, "material_id": mid, "cantidad": st + 5}, follow_redirects=True); assert "Stock insuficiente" in r.text
    c.post(f"/ordenes/{oid}/consumo", data={"_csrf": t, "material_id": mid, "cantidad": 1})
    with app.app_context(): assert db.session.get(Material, mid).stock == st - 1

def test_cliente_identificacion_unica(app):
    c, _ = cliente(app); t = tok(c, "/clientes/nuevo")
    with app.app_context(): ident = Cliente.query.first().identificacion
    r = c.post("/clientes/nuevo", data={"_csrf": t, "nombre": "X", "identificacion": ident, "tipo_cliente": "particular"}); assert "Ya existe" in r.text

def test_asistente_sugiere_y_se_desactiva(app):
    c, _ = cliente(app, "admin@taller.test")
    j = c.get("/asistente/sugerencia?tipo=Reparación&interv=Ajuste general&inst=Clarinete&dias=3").json
    assert j["plazo"]["disponible"] and j["plazo"]["dias"] > 0 and j["riesgo"]["nivel"] in ("Bajo", "Medio", "Alto") and j["plazo"]["motor"] == "aprendizaje automático"
    t = tok(c, "/admin/asistente"); c.post("/admin/asistente", data={"_csrf": t, "clave": "plazo"})       # pausa la función
    assert c.get("/asistente/sugerencia?tipo=Reparación&interv=Ajuste general&inst=Clarinete").json["plazo"]["disponible"] is False
    c.post("/admin/asistente", data={"_csrf": t, "clave": "plazo"})

def test_reporte_csv_y_permisos(app):
    c, _ = cliente(app); r = c.get("/reportes/csv?anio=2026&mes=9"); assert r.status_code == 200 and "orden,cliente" in r.text
    c, _ = cliente(app, "l1@taller.test"); assert c.get("/reportes").status_code == 403

def test_tarea_crear_y_completar(app):
    c, r = _nueva(app, "2026-10-25"); oid = int(re.search(r"/ordenes/(\d+)/estado", r.text).group(1)); t = tok(c, f"/ordenes/{oid}")
    c.post(f"/ordenes/{oid}/tarea", data={"_csrf": t, "tipo": "Prueba de afinación", "fecha_limite": "2026-10-10"})
    with app.app_context(): tid = db.session.get(Orden, oid).tareas[0].id
    c.post(f"/tareas/{tid}/completar", data={"_csrf": t})
    with app.app_context(): assert db.session.get(Orden, oid).tareas[0].estado == "Completada"

def test_recuperar_clave(app):
    c = app.test_client(); t = tok(c, "/recuperar")
    r = c.post("/recuperar", data={"_csrf": t, "correo": "noexiste@x.test"}, follow_redirects=True); assert "Si el correo existe" in r.text    # misma respuesta
    c.post("/recuperar", data={"_csrf": t, "correo": "l2@taller.test"})
    from app.models import Notificacion
    with app.app_context(): n = Notificacion.query.filter_by(tipo="recuperacion").first(); link = re.search(r"/restablecer/[\w\-\.]+", n.cuerpo).group(0)
    t2 = tok(c, link)
    assert "no coinciden" in c.post(link, data={"_csrf": t2, "clave": "NuevaClave9", "clave2": "otra"}).text
    assert "mínimo 8" in c.post(link, data={"_csrf": t2, "clave": "corta", "clave2": "corta"}).text
    c.post(link, data={"_csrf": t2, "clave": "NuevaClave9", "clave2": "NuevaClave9"})
    assert cliente(app, "l2@taller.test", "NuevaClave9")[1].status_code == 302
    assert "ya fue usado" in c.get(link, follow_redirects=True).text                      # un solo uso
    assert "no es válido" in c.get("/restablecer/basura", follow_redirects=True).text

def test_cambiar_clave_propia(app):
    c, _ = cliente(app, "l1@taller.test"); t = tok(c, "/cuenta/clave")
    assert "no es correcta" in c.post("/cuenta/clave", data={"_csrf": t, "actual": "mal", "nueva": "Otra12345", "nueva2": "Otra12345"}).text
    c.post("/cuenta/clave", data={"_csrf": t, "actual": "Taller2026!", "nueva": "Taller2026!", "nueva2": "Taller2026!"})

def test_notificaciones_al_cliente(app):
    from app.models import Notificacion
    c, r = _nueva(app, "2026-10-25"); oid = int(re.search(r"/ordenes/(\d+)/estado", r.text).group(1)); t = tok(c, f"/ordenes/{oid}")
    with app.app_context(): o = db.session.get(Orden, oid); o.cliente.correo = "cli@correo.test"; db.session.commit()
    presupuesto(c, t, oid, "50000", "0")
    with app.app_context(): assert Notificacion.query.filter_by(tipo="presupuesto", orden_id=oid).count() == 1
    assert c.get("/notificaciones").status_code == 200
    c2, _ = cliente(app, "l1@taller.test"); assert c2.get("/notificaciones").status_code == 403

def test_excel_comprobante_y_respaldo(app):
    c, _ = cliente(app, "admin@taller.test")
    r = c.get("/reportes/xlsx?anio=2026&mes=9"); assert r.status_code == 200 and r.data[:2] == b"PK"
    with app.app_context(): oid = Orden.query.first().id
    assert "Firma del cliente" in c.get(f"/ordenes/{oid}/comprobante").text
    t = tok(c, "/admin/respaldo"); r = c.post("/admin/respaldo", data={"_csrf": t}); assert r.status_code == 200 and r.data[:15] == b"SQLite format 3"
    c2, _ = cliente(app, "encargado@taller.test"); assert c2.get("/admin/respaldo").status_code == 403

def test_el_asistente_usa_solo_el_modelo(app):
    """El modelo se entrena al cargar los datos y es el ÚNICO motor: no hay interruptor para volver a reglas, y si el modelo falta
    la función queda «no disponible» con una explicación (no se sustituye en silencio por otro método)."""
    pytest.importorskip("sklearn")
    c, _ = cliente(app, "admin@taller.test"); t = tok(c, "/admin/asistente")
    pag = c.get("/admin/asistente").text
    assert "Modelo del asistente" in pag and "Error medio del plazo" in pag and "Volver a entrenar" in pag
    assert "Volver a las reglas" not in pag and "Usar aprendizaje automático" not in pag and "Etapa 1" not in pag       # ya no hay otro motor que elegir
    q = "/asistente/sugerencia?tipo=Reparación&interv=Ajuste general&inst=Clarinete&dias=4"
    j = c.get(q).json; assert j["plazo"]["motor"] == "aprendizaje automático" and j["plazo"]["dias"] > 0 and j["riesgo"]["nivel"] in ("Bajo", "Medio", "Alto") and j["riesgo"]["factores"]
    c.post("/admin/asistente", data={"_csrf": t, "clave": "motor_ml"})                  # una petición antigua para cambiar de motor no hace nada
    assert c.get(q).json["plazo"]["motor"] == "aprendizaje automático"
    poco = c.get("/asistente/sugerencia?tipo=Fabricación&interv=Construcción&inst=Fagot&dias=60").json["plazo"]; assert poco["disponible"]       # pocos similares -> mediana del tipo
    assert "Reponer" in c.get("/inventario").text or "Modelo: aprendizaje automático" in c.get("/inventario").text
    # si el modelo desaparece NO se usan reglas: la función queda no disponible y el resto de la app sigue funcionando
    import shutil; d = os.environ["TALLER_MODELOS"]; copia = tempfile.mkdtemp(); shutil.rmtree(copia); shutil.copytree(d, copia); shutil.rmtree(d); os.makedirs(d)
    j = c.get(q).json
    assert j["plazo"]["disponible"] is False and "no está entrenado" in j["plazo"]["mensaje"] and "motor" not in j["plazo"] and j["riesgo"]["disponible"] is False
    assert c.get("/tablero").status_code == 200 and c.get("/inventario").status_code == 200 and c.get("/ordenes/nueva").status_code == 200
    res = c.get("/asistente/resumen").get_json(); assert res["motor"] == "modelo sin entrenar" and any(s["id"] == "modelo" for s in res["sugerencias"])      # el Administrador recibe el aviso
    assert "no está entrenado" in c.get("/admin/asistente").text.replace("todavía ", "")
    # se vuelve a entrenar desde la pantalla del Administrador y queda en uso de inmediato
    r = c.post("/admin/asistente/entrenar", data={"_csrf": t}, follow_redirects=True); assert "ya está en uso" in r.text
    assert c.get(q).json["plazo"]["motor"] == "aprendizaje automático"; shutil.rmtree(copia)

def test_cabeceras_y_cookie(app):
    c, r = cliente(app); r = c.get("/"); assert r.headers["X-Frame-Options"] == "DENY" and r.headers["X-Content-Type-Options"] == "nosniff" and "no-store" in r.headers["Cache-Control"]

def test_html_se_escapa_y_codigos_unicos(app):
    c, _ = cliente(app); t = tok(c, "/clientes/nuevo")
    r = c.post("/clientes/nuevo", data={"_csrf": t, "nombre": "<script>alert(1)</script>", "identificacion": "XSS-1", "tipo_cliente": "particular"}, follow_redirects=True)
    assert "<script>alert(1)</script>" not in r.text and "&lt;script&gt;" in r.text
    with app.app_context(): cod = Cliente.query.filter_by(identificacion="XSS-1").first().codigo; assert cod and Cliente.query.filter_by(codigo=cod).count() == 1

def test_fecha_prometida_a_mas_de_un_anio(app):
    c, r = _nueva(app, "2028-01-01"); assert "más de un año" in r.text

def test_bloqueo_lista_con_control_calidad_pendiente(app):
    c, r = _nueva(app, "2026-10-25"); oid = int(re.search(r"/ordenes/(\d+)/estado", r.text).group(1)); t = tok(c, f"/ordenes/{oid}")
    pid = presupuesto(c, t, oid, "80000", "0", aprobar=True)
    c.post(f"/ordenes/{oid}/tarea", data={"_csrf": t, "tipo": "Control de calidad final", "fecha_limite": "2026-10-10"})
    for e in ["En diagnóstico", "En proceso", "Control de calidad"]: c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": e})
    r = c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "Lista para entrega"}, follow_redirects=True); assert "tareas de control de calidad pendientes" in r.text
    with app.app_context(): tid = db.session.get(Orden, oid).tareas[0].id
    c.post(f"/tareas/{tid}/completar", data={"_csrf": t})
    r = c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "Lista para entrega"}, follow_redirects=True); assert "Lista para entrega" in r.text and "pendientes" not in r.text
    r = c.get(f"/presupuestos/{pid}/pdf"); assert r.status_code == 200 and r.data[:4] == b"%PDF"

def test_mejoras_de_usabilidad_visibles(app):
    """Mejoras surgidas de la simulación de usabilidad: el bloqueo, los pasos del presupuesto y la acción sugerida se ven en pantalla."""
    c, r = _nueva(app, "2026-10-25"); oid = int(re.search(r"/ordenes/(\d+)/estado", r.text).group(1)); t = tok(c, f"/ordenes/{oid}")
    assert "Qué hacer" in c.get(f"/ordenes/{oid}").text
    pid = presupuesto(c, t, oid, "80000", "0", confirmar=False)
    assert "agregue ítems y pulse" in c.get(f"/ordenes/{oid}").text
    c.post(f"/presupuestos/{pid}/confirmar", data={"_csrf": t}); assert "registre la respuesta del cliente" in c.get(f"/ordenes/{oid}").text
    c.post(f"/presupuestos/{pid}/decidir", data={"_csrf": t, "decision": "Aprobado"}); assert "ya puede descargar el PDF" in c.get(f"/ordenes/{oid}").text
    c.post(f"/ordenes/{oid}/tarea", data={"_csrf": t, "tipo": "Control de calidad final", "fecha_limite": "2026-10-10"})
    for e in ["En diagnóstico", "En proceso"]: c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": e})
    assert "Siguiente paso obligatorio" in c.get(f"/ordenes/{oid}").text
    c.post(f"/ordenes/{oid}/estado", data={"_csrf": t, "hacia": "Control de calidad"})
    assert "está bloqueada" in c.get(f"/ordenes/{oid}").text
    h = c.get("/").text; assert "Tablero (órdenes por estado)" in h and "lista y búsqueda" in h
    assert c.get("/ordenes?vencidas=1&formato=xlsx").headers["Content-Type"].startswith("application/vnd.openxmlformats")

def test_asistente_virtual_visible_y_resumen(app):
    """El asistente virtual aparece en todas las pantallas y su resumen respeta el rol (solo lee datos)."""
    c, _ = cliente(app)
    h = c.get("/").text; assert "asisBtn" in h and "Su asistente virtual sugiere hoy" in h and "gEstados" in h
    r = c.get("/asistente/resumen"); assert r.status_code == 200
    d = r.get_json(); assert set(d) == {"sugerencias", "motor", "funciones", "nombre"} and d["motor"] in ("modelo sin entrenar", "aprendizaje automático")
    for s in d["sugerencias"]: assert s["nivel"] in ("Alto", "Medio", "Info") and s["url"].startswith("/")
    cl, _ = cliente(app, "l1@taller.test"); dl = cl.get("/asistente/resumen").get_json()
    assert not any(s["id"] == "reponer" for s in dl["sugerencias"]) and len(dl["funciones"]) == 2       # el luthier no ve el pronóstico de materiales
    assert "Bienvenido" in app.test_client().get("/login").text and app.test_client().get("/asistente/resumen").status_code == 302

def test_pdf_exige_datos_del_cliente(app):
    c, r = _nueva(app, "2026-10-25"); oid = int(re.search(r"/ordenes/(\d+)/estado", r.text).group(1)); t = tok(c, f"/ordenes/{oid}")
    pid = presupuesto(c, t, oid, "10000", "0")
    with app.app_context(): o = db.session.get(Orden, oid); o.cliente.telefono = ""; o.cliente.correo = None; db.session.commit()
    assert "Complete los datos del cliente" in c.get(f"/presupuestos/{pid}/pdf", follow_redirects=True).text

def test_serie_duplicada_pide_confirmacion(app):
    from app.models import Instrumento
    c, _ = cliente(app)
    with app.app_context(): i = Instrumento.query.filter(Instrumento.serie.like("S%")).first(); serie, cid = i.serie, Cliente.query.filter(Cliente.id != i.cliente_id).first().id
    t = tok(c, f"/clientes/{cid}"); d = {"_csrf": t, "tipo": "Clarinete", "marca": "X", "modelo": "Y", "serie": serie}
    assert "ya está registrada" in c.post(f"/clientes/{cid}/instrumentos", data=d, follow_redirects=True).text
    assert "Instrumento registrado" in c.post(f"/clientes/{cid}/instrumentos", data=dict(d, confirmar="1"), follow_redirects=True).text

def test_exportaciones_y_vacio(app):
    c, _ = cliente(app)
    for u in ["/clientes?formato=csv", "/ordenes?formato=xlsx", "/inventario?formato=csv"]: assert c.get(u).status_code == 200
    r = c.get("/clientes?q=zzzzinexistente&formato=csv"); assert r.status_code == 200 and r.text.count("\n") == 1 and "codigo" in r.text

def test_tablero_con_riesgo_y_filtro(app):
    c, _ = cliente(app); r = c.get("/tablero"); assert r.status_code == 200 and "Riesgo" in r.text
    assert c.get("/tablero?riesgo=Alto").status_code == 200

def test_rf_parciales_cerrados(app):
    from app.models import Intervencion, Instrumento, Material, Alerta, PresupuestoItem
    c, _ = cliente(app, "admin@taller.test")
    # RF-17: rango libre y rango inválido
    assert "Sin datos" in c.get("/reportes?desde=2030-01-01&hasta=2030-01-31").text
    assert "no puede ser posterior" in c.get("/reportes?desde=2026-09-30&hasta=2026-09-01").text
    assert c.get("/reportes/xlsx?desde=2026-07-01&hasta=2026-09-30").data[:2] == b"PK"
    # RF-16: dashboard con rango y sin datos
    assert "Sin datos en el período" in c.get("/?desde=2030-01-01&hasta=2030-01-31").text
    # RF-06: intervención con fecha futura rechazada y válida registrada
    with app.app_context(): i = Instrumento.query.first(); iid = i.id; n0 = Intervencion.query.filter_by(instrumento_id=iid).count()
    t = tok(c, f"/instrumentos/{iid}")
    assert "posterior a hoy" in c.post(f"/instrumentos/{iid}/intervencion", data={"_csrf": t, "tipo": "Ajuste general", "fecha": "2030-01-01"}, follow_redirects=True).text
    c.post(f"/instrumentos/{iid}/intervencion", data={"_csrf": t, "tipo": "Ajuste general", "fecha": "2026-09-01"})
    with app.app_context(): assert Intervencion.query.filter_by(instrumento_id=iid).count() == n0 + 1
    # RF-10: confirmar sin ítems se rechaza
    c2, r = _nueva(app, "2026-10-25"); oid = int(re.search(r"/ordenes/(\d+)/estado", r.text).group(1)); t2 = tok(c2, f"/ordenes/{oid}")
    pid = presupuesto(c2, t2, oid, confirmar=False)
    with app.app_context(): p = db.session.get(PresupuestoItem.presupuesto.property.mapper.class_, pid); assert p.total == 100000 and p.estado == "Borrador"
    assert "en curso" in c2.post(f"/ordenes/{oid}/presupuesto", data={"_csrf": t2}, follow_redirects=True).text         # no se duplica
    c3, r3 = _nueva(app, "2026-10-26"); oid3 = int(re.search(r"/ordenes/(\d+)/estado", r3.text).group(1)); t3 = tok(c3, f"/ordenes/{oid3}")
    c3.post(f"/ordenes/{oid3}/presupuesto", data={"_csrf": t3})
    with app.app_context(): pid3 = db.session.get(Orden, oid3).presupuestos[0].id
    assert "al menos un ítem" in c3.post(f"/presupuestos/{pid3}/confirmar", data={"_csrf": t3}, follow_redirects=True).text
    # RF-12: material nuevo, duplicado y stock negativo
    t = tok(c, "/inventario")
    assert "Material creado" in c.post("/inventario/nuevo", data={"_csrf": t, "nombre": "Pegante especial", "categoria": "Madera", "unidad": "frasco", "precio": "9000", "stock": "5"}, follow_redirects=True).text
    assert "Ya existe" in c.post("/inventario/nuevo", data={"_csrf": t, "nombre": "pegante ESPECIAL", "categoria": "Madera", "unidad": "frasco"}, follow_redirects=True).text
    assert "no pueden ser negativos" in c.post("/inventario/nuevo", data={"_csrf": t, "nombre": "X1", "categoria": "Madera", "unidad": "u", "stock": "-1"}, follow_redirects=True).text
    # RF-13: cambio de rol (y no el propio)
    with app.app_context(): l = Usuario.query.filter_by(correo="l2@taller.test").first(); lid = l.id; yo = Usuario.query.filter_by(correo="admin@taller.test").first().id
    t = tok(c, "/admin/usuarios")
    assert "Rol actualizado" in c.post(f"/admin/usuarios/{lid}/rol", data={"_csrf": t, "rol": "Encargado de taller"}, follow_redirects=True).text
    assert "propio rol" in c.post(f"/admin/usuarios/{yo}/rol", data={"_csrf": t, "rol": "Luthier"}, follow_redirects=True).text
    c.post(f"/admin/usuarios/{lid}/rol", data={"_csrf": t, "rol": "Luthier"})
    # RF-19: alertas, ocultar y historial, interruptor
    r = c.get("/alertas"); assert "venció" in r.text
    with app.app_context(): a = Alerta.query.filter_by(usuario_id=yo, estado="Vista").first(); aid = a.id
    t = tok(c, "/alertas"); c.post(f"/alertas/{aid}/ocultar", data={"_csrf": t})
    assert "Historial de alertas ocultas" in c.get("/alertas").text
    c.post("/alertas/interruptor", data={"_csrf": t}); assert "desactivadas" in c.get("/alertas").text
    c.post("/alertas/interruptor", data={"_csrf": t})
    # el luthier solo ve alertas de sus órdenes
    cl, _ = cliente(app, "l1@taller.test"); assert cl.get("/alertas").status_code == 200

def test_citas_de_mantenimiento(app):
    from app.models import Cita, Instrumento, Notificacion
    c, _ = cliente(app)
    with app.app_context(): i = Instrumento.query.first(); iid = i.id; i.cliente.correo = "cita@correo.test"; db.session.commit()
    t = tok(c, f"/instrumentos/{iid}")
    assert "fecha pasada" in c.post(f"/instrumentos/{iid}/cita", data={"_csrf": t, "fecha": "2026-01-01"}, follow_redirects=True).text
    assert "HH:MM" in c.post(f"/instrumentos/{iid}/cita", data={"_csrf": t, "fecha": "2026-10-02", "hora": "25:99"}, follow_redirects=True).text
    assert "Cita programada" in c.post(f"/instrumentos/{iid}/cita", data={"_csrf": t, "fecha": "2026-10-02", "hora": "10:30", "motivo": "Revisión"}, follow_redirects=True).text
    assert "Ya hay una cita" in c.post(f"/instrumentos/{iid}/cita", data={"_csrf": t, "fecha": "2026-10-02", "hora": "10:30"}, follow_redirects=True).text
    with app.app_context(): assert Notificacion.query.filter_by(tipo="cita").count() >= 1; cid = Cita.query.filter_by(instrumento_id=iid).first().id
    assert "Revisión" in c.get("/citas").text and "Cita próxima" in c.get("/alertas").text
    c.post(f"/citas/{cid}/estado", data={"_csrf": t, "estado": "Realizada"})
    with app.app_context(): assert db.session.get(Cita, cid).estado == "Realizada"

def test_correo_real_por_smtp(app):
    """Envía un correo de verdad contra un servidor SMTP local de pruebas (aiosmtpd) y comprueba el caso de servidor caído."""
    pytest.importorskip("aiosmtpd")
    from aiosmtpd.controller import Controller
    from app.notificaciones import notificar
    from app.models import Notificacion
    recibidos = []
    class H:
        async def handle_DATA(self, server, session, envelope):
            recibidos.append((envelope.rcpt_tos, envelope.content.decode("utf-8", "ignore"))); return "250 OK"
    ctl = Controller(H(), hostname="127.0.0.1", port=8026); ctl.start()
    try:
        os.environ["TALLER_SMTP_HOST"] = "127.0.0.1"; os.environ["TALLER_SMTP_PORT"] = "8026"
        with app.app_context():
            n = notificar("prueba", "cliente@correo.test", "Asunto de prueba", "Cuerpo del mensaje"); db.session.commit(); assert n.estado == "Enviado"
        assert recibidos and recibidos[0][0] == ["cliente@correo.test"]
    finally: ctl.stop()
    os.environ["TALLER_SMTP_PORT"] = "8027"      # nadie escucha: debe quedar «Falló» sin romper la app
    with app.app_context():
        n = notificar("prueba", "x@correo.test", "Asunto", "Cuerpo"); db.session.commit(); assert n.estado == "Falló"
    os.environ.pop("TALLER_SMTP_HOST"); os.environ.pop("TALLER_SMTP_PORT")

def test_auditoria_registra(app):
    c, _ = cliente(app, "admin@taller.test"); r = c.get("/admin/auditoria"); assert "cambio_estado" in r.text and "login" in r.text

if __name__ == "__main__": sys.exit(pytest.main([__file__, "-q"]))


def test_h02_registra_uso_del_riesgo_y_favicon(app):
    """H-02: el semáforo de riesgo también deja registro de uso (aceptada = la persona ajustó la fecha)."""
    from app.models import UsoAsistente
    c, r = _nueva(app, "2026-10-25", {"riesgo_visto": "Alto", "riesgo_ajusto": "1"})
    assert r.status_code == 200
    with app.app_context():
        u = UsoAsistente.query.filter_by(funcion="riesgo").order_by(UsoAsistente.id.desc()).first()
        assert u and u.sugerido == "Alto" and u.aceptada is True and u.elegido == "ajustó la fecha"
    assert 'rel="icon"' in c.get("/").text          # ya no hay 404 de favicon


def test_h02_registra_uso_del_pronostico(app):
    """H-02: una entrada de material de una categoría marcada «Reponer» queda registrada como uso del pronóstico."""
    from app import asistente, hoy
    from app.models import UsoAsistente
    c, _ = cliente(app, "admin@taller.test")      # solo el Administrador gestiona inventario
    with app.app_context():
        filas = asistente.pronostico_consumo(hoy()).get("filas", [])
        cat = next((f["categoria"] for f in filas if f.get("reponer")), None)
        mid = db.session.query(Material.id).filter_by(categoria=cat).first()[0] if cat else None
    assert cat and mid, "el dataset de prueba debe tener al menos una categoría por reponer"
    t = tok(c, f"/inventario/{mid}")
    c.post(f"/inventario/{mid}/movimiento", data={"_csrf": t, "tipo": "entrada", "cantidad": "5", "motivo": ""})
    with app.app_context():
        u = UsoAsistente.query.filter_by(funcion="pronostico").first()
        assert u and u.sugerido == f"reponer {cat}" and u.aceptada is True


def test_h05_respaldos_en_el_mismo_segundo_no_se_sobrescriben(app, tmp_path):
    import subprocess
    env = dict(os.environ, TALLER_DB=os.environ["TALLER_DB"])
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for _ in range(3): subprocess.run([sys.executable, os.path.join(raiz, "scripts", "respaldo.py"), str(tmp_path), "10"], env=env, check=True, capture_output=True)
    assert len(list(tmp_path.glob("taller_*.db"))) == 3
