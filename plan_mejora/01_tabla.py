"""Paso 1 del plan de mejora: tabla de modelado ampliada (solo variables conocidas al recibir la orden).
Requiere haber ejecutado antes `python seed.py`. Uso:  python plan_mejora/01_tabla.py"""
import sys,os; AQUI=os.path.dirname(os.path.abspath(__file__)); RAIZ=os.path.dirname(AQUI); sys.path.insert(0,RAIZ); os.chdir(RAIZ)
import numpy as np, pandas as pd
from app import crear_app
from app.models import Orden
import app.asistente_ml as ml
def tabla():
    a=crear_app()
    with a.app_context():
        todas=Orden.query.all()
        ini=np.array([o.fecha_recepcion.toordinal() for o in todas]); fin=np.array([(ml._fin(o).toordinal() if ml._fin(o) else 10**9) for o in todas])
        filas=[]
        # órdenes previas por instrumento y por cliente (solo pasado)
        for k,o in enumerate(todas):
            if o.estado=="Cancelada" or not o.fecha_lista or not o.instrumento: continue
            ciclo=(o.fecha_lista-o.fecha_recepcion).days
            if ciclo<0 or ciclo>200: continue
            carga=int(((ini<ini[k])&(fin>ini[k])).sum())
            plazo=(o.fecha_prometida-o.fecha_recepcion).days if o.fecha_prometida else None
            tarde=int(o.fecha_lista>o.fecha_prometida) if o.fecha_prometida else None
            i=o.instrumento; c=o.cliente
            prev_i=sum(1 for x in i.ordenes if x.fecha_recepcion<o.fecha_recepcion)
            prev_c=sum(1 for x in c.ordenes if x.fecha_recepcion<o.fecha_recepcion) if hasattr(c,'ordenes') else 0
            abiertas_mismo_tipo=int(sum(1 for j,x in enumerate(todas) if ini[j]<ini[k] and fin[j]>ini[k] and x.tipo_orden==o.tipo_orden))
            filas.append(dict(fecha=o.fecha_recepcion,tipo=o.tipo_orden,inst=i.tipo,interv=o.intervencion,carga_taller=carga,mes=o.fecha_recepcion.month,
                ciclo=ciclo,plazo=plazo,tarde=tarde,marca=i.marca,material=i.material,
                edad=((o.fecha_recepcion-i.fecha_adquisicion).days/365.25 if i.fecha_adquisicion else np.nan),
                tipo_cliente=c.tipo_cliente,prev_inst=prev_i,prev_cli=prev_c,dow=o.fecha_recepcion.weekday(),carga_tipo=abiertas_mismo_tipo,
                valor=o.valor_total,lu=str(o.luthier_id)))
        return pd.DataFrame(filas)
if __name__=="__main__":
    t=tabla(); t.to_pickle(AQUI+'/t.pkl'); print(t.shape); print(t.describe(include='all').T[['count','unique','mean']].head(20))
