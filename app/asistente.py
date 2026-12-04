"""Asistente de apoyo: trabaja ÚNICAMENTE con el modelo de aprendizaje automático ya entrenado (app/asistente_ml.py).
No existe un motor de reglas de respaldo: si el modelo no está entrenado o no puede calcular, la función se muestra como
«no disponible» con una explicación clara; nunca se sustituye en silencio por otro método (así todas las sugerencias salen del
mismo modelo, evaluado y auditado). Cada función puede pausarla el Administrador (interruptor de seguridad).
Principios (D-04): sugiere y no decide · explica · muestra incertidumbre · no usa datos personales · el luthier NO es variable."""
import logging
from .models import db, Orden, AsistenteConfig
from .domain import ABIERTOS
from . import asistente_ml as ml

log = logging.getLogger(__name__)
MOTOR = "aprendizaje automático"
NOMBRES = {"plazo": "El asistente de plazos", "riesgo": "El asistente de riesgo", "pronostico": "El pronóstico de consumo"}
MSG_SIN_MODELO = "El modelo del asistente todavía no está entrenado. El Administrador puede entrenarlo en Administración > Asistente."
MSG_FALLO = "El modelo no pudo calcular esta sugerencia ahora. Continúe sin ella e informe al Administrador."

def activa(clave):
    """¿La función está permitida por el Administrador? (interruptor de seguridad por función)."""
    c = db.session.get(AsistenteConfig, clave); return bool(c and c.activa)

def modelo_listo(): return ml.disponible()
def habilitada(clave):
    """La función se puede usar: no está pausada y el modelo está entrenado."""
    return activa(clave) and modelo_listo()

def carga_taller(hoy, excluir_id=None):
    from flask import g, has_request_context
    if excluir_id is None and has_request_context() and hasattr(g, "_carga"): return g._carga
    v = _carga(hoy, excluir_id)
    if excluir_id is None and has_request_context(): g._carga = v
    return v

def _carga(hoy, excluir_id=None):
    return Orden.query.filter(Orden.estado.in_(ABIERTOS), Orden.fecha_recepcion <= hoy, *([Orden.id != excluir_id] if excluir_id else [])).count()

def _calcular(clave, f, sin_datos=None):
    if not activa(clave): return dict(disponible=False, mensaje=f"{NOMBRES[clave]} está desactivado por el Administrador.")
    if not ml.disponible(): return dict(disponible=False, mensaje=MSG_SIN_MODELO)
    try: r = f()
    except ValueError as e:
        if sin_datos: return dict(disponible=False, mensaje=sin_datos)
        log.exception("Asistente (%s): %s", clave, e); return dict(disponible=False, mensaje=MSG_FALLO)
    except Exception as e:
        log.exception("Asistente (%s): %s", clave, e); return dict(disponible=False, mensaje=MSG_FALLO)
    if isinstance(r, dict) and r.get("disponible"): r["motor"] = MOTOR
    return r

def plazo_sugerido(tipo, inst, interv, hoy):
    return _calcular("plazo", lambda: ml.plazo_sugerido(tipo, inst, interv, hoy, carga_taller(hoy)))

def riesgo_retraso(tipo, inst, interv, hoy, plazo_dias, con_factores=True):
    return _calcular("riesgo", lambda: ml.riesgo_retraso(tipo, inst, interv, hoy, plazo_dias, carga_taller(hoy), con_factores))

def pronostico_consumo(hoy):
    return _calcular("pronostico", lambda: ml.pronostico_consumo(hoy), sin_datos="Aún no hay consumo registrado suficiente (al menos 15 meses) para pronosticar.")

def riesgo_lote(items, hoy):
    """[(tipo, inst, interv, plazo_dias)] -> {indice: nivel}. Una sola llamada al modelo por lote (rápido en el tablero).
    Si el modelo no está listo o falla, devuelve {} (no se muestra semáforo; no se inventa otro método)."""
    if not habilitada("riesgo"): return {}
    try: return dict(enumerate(ml.niveles_lote(items, hoy, carga_taller(hoy))))
    except Exception as e:
        log.exception("Asistente (riesgo en lote): %s", e); return {}
