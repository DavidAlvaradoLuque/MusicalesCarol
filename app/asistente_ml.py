"""MODELO DEL ASISTENTE (único motor): modelos de aprendizaje automático (scikit-learn) entrenados con las órdenes guardadas en la base de la app.
 · Plazo sugerido   -> Bosque aleatorio (regresión)           · Riesgo de retraso -> Bosque aleatorio (clasificación)
 · Pronóstico de consumo -> K vecinos (regresión sobre rezagos)
Principios (D-04): sugiere y no decide, explica, muestra incertidumbre, <30 similares -> mediana del tipo de orden, sin datos personales, el luthier NO es variable.
D-03: solo se entrena con >= 12 meses de datos. Compuerta de calidad: un modelo nuevo NO reemplaza al vigente si no supera a la referencia simple (mediana por tipo)
ni tiene AUC > 0,5 en la prueba con datos posteriores al corte. Las librerías están en requirements.txt."""
import os, json, warnings
from datetime import date, datetime, timedelta
from .models import db, Orden, Material, Movimiento
from .domain import ABIERTOS

MIN_SIMILARES = 30; MIN_MESES = 12; MIN_FILAS = 300
CAT = ["tipo", "inst", "interv"]; NUM = ["carga_taller", "mes"]
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARAMS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ml_params.json"), encoding="utf-8"))

def _dir():
    d = os.environ.get("TALLER_MODELOS", os.path.join(BASE, "modelos")); os.makedirs(d, exist_ok=True); return d
def _f(n): return os.path.join(_dir(), n)

def librerias_ok():
    try: import sklearn, pandas, numpy, joblib; return True
    except ImportError: return False

def disponible(): return os.path.exists(_f("asistente.joblib")) and librerias_ok()
def meta():
    try: return json.load(open(_f("meta.json"), encoding="utf-8"))
    except Exception: return None

DIAS_VIGENCIA = 90      # pasado este tiempo desde la fecha de los datos de entrenamiento se recomienda volver a entrenar
def estado(hoy):
    """Estado del modelo para la pantalla del Administrador: ¿listo?, ¿desactualizado?"""
    m = meta() if disponible() else None
    if not m: return dict(listo=False, desactualizado=False, dias=None, meta=None)
    try: dias = (hoy - date.fromisoformat(m.get("hasta", ""))).days
    except ValueError: dias = None
    return dict(listo=True, desactualizado=bool(dias is not None and dias > DIAS_VIGENCIA), dias=dias, meta=m)

# ---------- datos ----------
def _fin(o):
    if o.estado == "Entregada": return o.fecha_entrega_real
    if o.estado == "Cancelada":
        return max([d for d in (o.fecha_recepcion, o.fecha_diagnostico, o.fecha_inicio_proceso, o.fecha_control_calidad, o.fecha_lista) if d])   # D: se cierra en su última fecha (A3-11)
    return None

def tabla_ordenes():
    """Misma definición que la Fase 3: ciclo = recepción -> orden LISTA (0-200 días, sin canceladas); carga = órdenes abiertas ANTES de recibir ésta (sin fuga de información)."""
    import pandas as pd, numpy as np
    todas = Orden.query.all(); ini = np.array([o.fecha_recepcion.toordinal() for o in todas]); fin = np.array([(_fin(o).toordinal() if _fin(o) else 10**9) for o in todas])
    filas = []
    for k, o in enumerate(todas):
        if o.estado == "Cancelada" or not o.fecha_lista or not o.instrumento: continue
        ciclo = (o.fecha_lista - o.fecha_recepcion).days
        if ciclo < 0 or ciclo > 200: continue
        carga = int(((ini < ini[k]) & (fin > ini[k])).sum())
        plazo = (o.fecha_prometida - o.fecha_recepcion).days if o.fecha_prometida else None
        tarde = int(o.fecha_lista > o.fecha_prometida) if o.fecha_prometida else None
        filas.append(dict(fecha=o.fecha_recepcion, tipo=o.tipo_orden, inst=o.instrumento.tipo, interv=o.intervencion, carga_taller=carga, mes=o.fecha_recepcion.month, ciclo=ciclo, plazo=plazo, tarde=tarde))
    return pd.DataFrame(filas).sort_values("fecha").reset_index(drop=True)

def serie_consumo(hoy):
    import pandas as pd
    fin_mes = (hoy + timedelta(days=1)).day == 1
    ult = hoy if fin_mes else hoy.replace(day=1) - timedelta(days=1)
    mats = {m.id: m.categoria for m in Material.query.all()}; acc = {}
    for mv in Movimiento.query.filter(Movimiento.tipo == "consumo", Movimiento.fecha <= ult).all():
        acc[(mats[mv.material_id], mv.fecha.strftime("%Y-%m"))] = acc.get((mats[mv.material_id], mv.fecha.strftime("%Y-%m")), 0) + mv.cantidad
    if not acc: return pd.DataFrame()
    meses = pd.period_range(min(k[1] for k in acc), ult.strftime("%Y-%m"), freq="M").strftime("%Y-%m")
    return pd.DataFrame({c: [acc.get((c, m), 0.0) for m in meses] for c in sorted(set(mats.values()))}, index=meses)

# ---------- entrenamiento ----------
def _prep(extra=()):
    from sklearn.compose import ColumnTransformer
    from sklearn.preprocessing import OneHotEncoder, StandardScaler
    return ColumnTransformer([("c", OneHotEncoder(handle_unknown="ignore"), CAT), ("n", StandardScaler(), NUM + list(extra))])

def _feat_knn(s, t, mes):
    import numpy as np
    sc = max(s.iloc[max(0, t - 12):t].mean(), 1e-6); l = [s.iloc[t - k] / sc for k in (1, 2, 3)]
    return l + [float(np.mean(l)), float(np.sin(2 * np.pi * mes / 12)), float(np.cos(2 * np.pi * mes / 12))], sc

def entrenar(hoy):
    if not librerias_ok(): raise ValueError("Faltan librerías de aprendizaje automático. Ejecute: pip install -r requirements.txt")
    import numpy as np, pandas as pd, joblib
    from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier
    from sklearn.neighbors import KNeighborsRegressor
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.model_selection import TimeSeriesSplit
    from sklearn.metrics import mean_absolute_error, roc_auc_score
    warnings.filterwarnings("ignore")
    a = tabla_ordenes()
    if len(a) < MIN_FILAS: raise ValueError(f"Hay solo {len(a)} órdenes entregadas; se necesitan al menos {MIN_FILAS}.")
    meses = (a.fecha.max().year - a.fecha.min().year) * 12 + a.fecha.max().month - a.fecha.min().month + 1
    if meses < MIN_MESES: raise ValueError(f"Hay {meses} meses de histórico; la regla D-03 exige al menos {MIN_MESES} para entrenar.")
    F = CAT + NUM; p1, p2 = PARAMS["om01"], PARAMS["om02"]
    mk1 = lambda: Pipeline([("p", _prep()), ("m", RandomForestRegressor(random_state=0, n_jobs=-1, **p1))])
    mk2 = lambda: Pipeline([("p", _prep(["plazo"])), ("m", RandomForestClassifier(random_state=0, n_jobs=-1, class_weight="balanced_subsample", **p2))])
    # --- evaluación honesta: división temporal (se entrena con lo antiguo, se prueba con lo reciente) ---
    corte = pd.Timestamp("2025-10-01").date()
    if (a.fecha < corte).sum() < 200 or (a.fecha >= corte).sum() < 50: corte = a.fecha.iloc[int(len(a) * 0.8)]
    tr, te = a[a.fecha < corte], a[a.fecha >= corte]
    ev = {"corte": str(corte), "n_prueba": int(len(te))}
    m = mk1().fit(tr[F], tr.ciclo); base = te.tipo.map(tr.groupby("tipo").ciclo.median()).fillna(tr.ciclo.median())
    ev["mae_modelo"] = round(float(mean_absolute_error(te.ciclo, m.predict(te[F]))), 2); ev["mae_base"] = round(float(mean_absolute_error(te.ciclo, base)), 2)
    b = a.dropna(subset=["plazo", "tarde"]).copy(); b = b[b.plazo >= 0]; F2 = F + ["plazo"]
    btr, bte = b[b.fecha < corte], b[b.fecha >= corte]
    if bte.tarde.nunique() > 1 and btr.tarde.nunique() > 1:
        ev["auc_riesgo"] = round(float(roc_auc_score(bte.tarde, mk2().fit(btr[F2], btr.tarde).predict_proba(bte[F2])[:, 1])), 3)
    # --- compuerta de calidad: no reemplazar el modelo vigente por uno que no supera a la referencia simple ---
    if ev["mae_modelo"] >= ev["mae_base"]:
        raise ValueError(f"El modelo nuevo no supera a la referencia simple (error medio {ev['mae_modelo']} frente a {ev['mae_base']} días); se conserva el modelo vigente.")
    if ev.get("auc_riesgo") is not None and ev["auc_riesgo"] <= 0.5:
        raise ValueError(f"El modelo de riesgo nuevo no es mejor que el azar (AUC {ev['auc_riesgo']}); se conserva el modelo vigente.")
    # --- modelos finales con todo el histórico ---
    res = []
    for i1, i2 in TimeSeriesSplit(5).split(a):
        mm = mk1().fit(a.iloc[i1][F], a.iloc[i1].ciclo); res += list(a.iloc[i2].ciclo.values - mm.predict(a.iloc[i2][F]))
    m1 = mk1().fit(a[F], a.ciclo); m2 = mk2().fit(b[F2], b.tarde)
    oof = []
    for i1, i2 in TimeSeriesSplit(5).split(b):
        mm = mk2().fit(b.iloc[i1][F2], b.iloc[i1].tarde); oof += list(mm.predict_proba(b.iloc[i2][F2])[:, 1])
    cortes = [float(x) for x in np.quantile(oof, [1 / 3, 2 / 3])]
    ref = {c: b[c].mode()[0] for c in CAT} | {"carga_taller": float(b.carga_taller.median()), "mes": 6, "plazo": float(b.plazo.median())}
    # --- pronóstico de consumo ---
    ser = serie_consumo(hoy); knn = None
    if len(ser) >= 15:
        X, y = [], []
        for c in ser.columns:
            for t in range(12, len(ser)):
                ft, sc = _feat_knn(ser[c], t, int(ser.index[t][5:7])); X.append(ft); y.append(ser[c].iloc[t] / sc)
        knn = Pipeline([("s", StandardScaler()), ("k", KNeighborsRegressor(**PARAMS["knn_om03"]))]).fit(np.array(X), y)
    joblib.dump(dict(m1=m1, m2=m2, q=(float(np.quantile(res, .1)), float(np.quantile(res, .9))), cortes=cortes, ref=ref, hist=a[CAT + ["ciclo"]],
                     med_tipo=a.groupby("tipo").ciclo.median().to_dict(), med_gen=float(a.ciclo.median()), ser=ser, knn=knn), _f("asistente.joblib"))
    info = dict(entrenado=datetime.now().strftime("%d/%m/%Y %H:%M"), n_ordenes=int(len(a)), n_riesgo=int(len(b)), meses=int(meses), hasta=str(hoy), evaluacion=ev, pronostico=bool(knn is not None))
    json.dump(info, open(_f("meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    global _M; _M = None
    return info

# ---------- uso ----------
_M = None; _MT = None
def _m():
    """Carga el modelo y lo recarga solo si el archivo cambió (así, con varios procesos, todos usan el último entrenamiento)."""
    global _M, _MT
    t = os.path.getmtime(_f("asistente.joblib"))
    if _M is None or _MT != t:
        import joblib; _M = joblib.load(_f("asistente.joblib")); _MT = t
    return _M

def plazo_sugerido(tipo, inst, interv, hoy, carga):
    import pandas as pd
    M = _m(); h = M["hist"]; sim = int(((h.tipo == tipo) & (h.inst == inst) & (h.interv == interv)).sum())
    if sim < MIN_SIMILARES:
        d = int(round(M["med_tipo"].get(tipo, M["med_gen"])))
        return dict(disponible=True, dias=d, rango=None, similares=sim, base="mediana del tipo de orden", fecha=hoy + timedelta(days=d),
                    mensaje=f"Hay pocos casos similares (menos de {MIN_SIMILARES}). Se muestra la mediana general del tipo de orden; úsela con cautela.")
    p = float(M["m1"].predict(pd.DataFrame([dict(tipo=tipo, inst=inst, interv=interv, carga_taller=carga, mes=hoy.month)]))[0]); lo, hi = max(1, p + M["q"][0]), p + M["q"][1]
    d = int(round(p))
    return dict(disponible=True, dias=d, rango=(int(round(lo)), int(round(hi))), similares=sim, base="órdenes similares", fecha=hoy + timedelta(days=d),
                mensaje=f"Modelo de aprendizaje automático con {sim} órdenes similares y la carga actual ({carga} abiertas). El rango cubre el 80 % de los casos pasados.")

def niveles_lote(items, hoy, carga):
    """Niveles de riesgo de muchas órdenes con UNA sola llamada al modelo (tablero). items = [(tipo, inst, interv, plazo)]."""
    import pandas as pd
    if not items: return []
    M = _m(); x = pd.DataFrame([dict(tipo=t, inst=i, interv=v, carga_taller=carga, mes=hoy.month, plazo=p) for t, i, v, p in items])
    return ["Bajo" if p < M["cortes"][0] else "Medio" if p < M["cortes"][1] else "Alto" for p in M["m2"].predict_proba(x)[:, 1]]

ETQ = {"tipo": "El tipo de orden", "inst": "El instrumento", "interv": "La intervención", "carga_taller": "La carga actual del taller", "plazo": "El plazo prometido"}
def riesgo_retraso(tipo, inst, interv, hoy, plazo, carga, con_factores=True):
    import pandas as pd
    M = _m(); x = pd.DataFrame([dict(tipo=tipo, inst=inst, interv=interv, carga_taller=carga, mes=hoy.month, plazo=plazo)])
    p = float(M["m2"].predict_proba(x)[0, 1]); nivel = "Bajo" if p < M["cortes"][0] else "Medio" if p < M["cortes"][1] else "Alto"; fs = []
    for c in (["tipo", "inst", "interv", "carga_taller", "plazo"] if con_factores else []):
        y = x.copy(); y[c] = M["ref"][c]; fs.append((float(p - M["m2"].predict_proba(y)[0, 1]), c, x[c].iloc[0]))
    fac = [f"{ETQ[c]} ({v}) {'aumenta' if d > 0 else 'reduce'} el riesgo." for d, c, v in sorted(fs, key=lambda t: -abs(t[0]))[:3] if abs(d) > 0.005]
    return dict(disponible=True, nivel=nivel, factores=fac or ["Ningún dato se aparta de lo habitual."], similares=None,
                mensaje="Semáforo de 3 niveles de un modelo de aprendizaje automático. Es una orientación: su acierto en las pruebas con datos ficticios fue modesto; no sustituye el criterio del luthier.")

def pronostico_consumo(hoy):
    import numpy as np
    M = _m()
    if M["knn"] is None: raise ValueError("sin serie")
    ser = M["ser"]; T = len(ser); mes = (int(ser.index[-1][5:7]) % 12) + 1; filas = []
    stock = {}
    for mt in Material.query.all(): stock[mt.categoria] = stock.get(mt.categoria, 0) + mt.stock
    for c in ser.columns:
        ft, sc = _feat_knn(ser[c], T, mes); pr = max(0.0, float(M["knn"].predict(np.array([ft]))[0])) * sc
        st = round(stock.get(c, 0), 1); meses = round(st / pr, 1) if pr > 0 else None
        filas.append(dict(categoria=c, mensual=round(pr, 1), stock=st, meses=meses, reponer=bool(pr > st)))
    return dict(disponible=True, filas=filas, mensaje="Pronóstico del mes siguiente (K vecinos sobre el consumo de los últimos meses). «Reponer» = el consumo esperado supera el stock. La decisión de comprar es del Administrador.")
