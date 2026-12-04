"""Reglas del dominio: estados de la orden, roles y permisos (matriz de acceso del documento de diseño)."""
import unicodedata
from datetime import date, datetime

ESTADOS = ["Recibida", "En diagnóstico", "En proceso", "Control de calidad", "Lista para entrega", "Entregada"]
ESTADOS_EXTRA = ["En espera", "Cancelada"]
ABIERTOS = ["Recibida", "En diagnóstico", "En proceso", "Control de calidad", "Lista para entrega", "En espera"]

# transición -> (requiere_motivo, mensaje de bloqueo si no se permite)
TRANSICIONES = {
    "Recibida": ["En diagnóstico", "Cancelada"],
    "En diagnóstico": ["En proceso", "Cancelada"],
    "En proceso": ["Control de calidad", "En espera"],
    "En espera": ["En proceso", "Cancelada"],
    "Control de calidad": ["Lista para entrega", "En proceso"],
    "Lista para entrega": ["Entregada"],
    "Entregada": ["En proceso"],          # reapertura (siempre con motivo)
    "Cancelada": [],
}
REQUIERE_MOTIVO = {"Cancelada", "En espera"}
FECHA_CAMPO = {"En diagnóstico": "fecha_diagnostico", "En proceso": "fecha_inicio_proceso", "Control de calidad": "fecha_control_calidad",
               "Lista para entrega": "fecha_lista", "Entregada": "fecha_entrega_real"}

def motivo_bloqueo(desde, hacia):
    """Texto que se muestra al usuario cuando una transición no es válida (se bloquea y se explica)."""
    if desde == "En proceso" and hacia in ("Lista para entrega", "Entregada"):
        return "Una orden no puede pasar de «En proceso» a «%s» sin pasar por «Control de calidad»." % hacia
    if desde == "Cancelada":
        return "Una orden cancelada no se puede cambiar."
    return "No se puede pasar de «%s» a «%s». Siguiente paso permitido: %s." % (desde, hacia, ", ".join(TRANSICIONES.get(desde, [])) or "ninguno")

ROLES = ["Luthier", "Encargado de taller", "Administrador"]
ADMIN, ENC, LUT = "Administrador", "Encargado de taller", "Luthier"
# Permisos por acción (matriz de acceso por rol, RF-15)
PERMISOS = {
    "clientes.gestionar": {LUT, ENC, ADMIN}, "clientes.baja": {ADMIN},
    "instrumentos.gestionar": {LUT, ENC, ADMIN},
    "ordenes.gestionar": {LUT, ENC, ADMIN}, "ordenes.asignar": {ENC, ADMIN},
    "dashboard.ver": {ENC, ADMIN},
    "inventario.ver": {LUT, ENC, ADMIN}, "inventario.gestionar": {ADMIN},
    "admin.usuarios": {ADMIN}, "admin.auditoria": {ADMIN}, "admin.asistente": {ADMIN}, "admin.respaldo": {ADMIN},
    "intervenciones.gestionar": {LUT, ENC, ADMIN}, "citas.gestionar": {LUT, ENC, ADMIN}, "alertas.ver": {LUT, ENC, ADMIN}, "notificaciones.ver": {ENC, ADMIN}, "presupuestos.gestionar": {ENC, ADMIN}, "reportes.ver": {ENC, ADMIN}, "tareas.gestionar": {LUT, ENC, ADMIN},
    "asistente.plazo": {LUT, ENC, ADMIN}, "asistente.riesgo": {LUT, ENC, ADMIN}, "asistente.pronostico": {ENC, ADMIN},
}
def puede(rol, accion): return rol in PERMISOS.get(accion, set())

def sin_tildes(s): return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower().strip()
def norm_tipo_orden(s):
    s = sin_tildes(s); return "Reparación" if s.startswith("repar") else "Mantenimiento" if s.startswith("mant") else "Fabricación" if s.startswith("fabr") else None
def norm_instrumento(s):
    s = sin_tildes(s)
    for k, v in (("clarin", "Clarinete"), ("flauta", "Flauta traversa"), ("saxof", "Saxofón"), ("sax", "Saxofón"), ("oboe", "Oboe"), ("fagot", "Fagot"), ("picc", "Flauta traversa")):
        if s.startswith(k): return v
    return "Otro"
TIPOS_ORDEN = ["Reparación", "Mantenimiento", "Fabricación"]
TIPOS_INSTRUMENTO = ["Clarinete", "Flauta traversa", "Saxofón", "Oboe", "Fagot", "Otro"]
INTERVENCIONES = {  # catálogo cerrado (calidad de datos, CQ-16)
 "Reparación": ["Ajuste general", "Cambio de zapatillas", "Reparación de llaves", "Cambio de corchos", "Reparación de grieta", "Soldadura", "Restauración", "Afinación"],
 "Mantenimiento": ["Limpieza y mantenimiento preventivo", "Ajuste general", "Cambio de corchos", "Cambio de zapatillas"],
 "Fabricación": ["Construcción"]}

def fmt_fecha(d):
    return d.strftime("%d/%m/%Y") if isinstance(d, (date, datetime)) else "—"
def cop(v):
    return "COP " + format(int(round(v or 0)), ",").replace(",", ".")

TIPOS_TAREA = ["Control de calidad final", "Prueba de afinación", "Secado/aclimatación", "Control de humedad"]
