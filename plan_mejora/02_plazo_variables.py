"""Paso 2: ¿mejoran el plazo (OM-01) las variables nuevas o un algoritmo distinto? Validación temporal de 5 pliegues y prueba con datos posteriores al 01/10/2025."""
import os
AQUI=os.path.dirname(os.path.abspath(__file__))
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, json
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor, GradientBoostingRegressor
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import mean_absolute_error as MAE
t=pd.read_pickle(''+AQUI+'/t.pkl').sort_values('fecha').reset_index(drop=True)
corte=pd.Timestamp('2025-10-01').date(); tr=t[t.fecha<corte]; te=t[t.fecha>=corte]
print(len(tr),len(te))
base=te.tipo.map(tr.groupby('tipo').ciclo.median()); mb=MAE(te.ciclo,base); print('base',round(mb,3),'meta',round(mb*.8,3))
BASEC=['tipo','inst','interv']; BASEN=['carga_taller','mes']
sets={'base':(BASEC,BASEN),
 '+material':(BASEC+['material'],BASEN),
 '+marca':(BASEC+['marca'],BASEN),
 '+cliente':(BASEC+['tipo_cliente'],BASEN),
 '+edad':(BASEC,BASEN+['edad']),
 '+prev':(BASEC,BASEN+['prev_inst','prev_cli']),
 '+cargatipo':(BASEC,BASEN+['carga_tipo']),
 '+dow':(BASEC,BASEN+['dow']),
 'todo':(BASEC+['material','marca','tipo_cliente'],BASEN+['edad','prev_inst','prev_cli','carga_tipo','dow']),
 'mat+cli+cargatipo':(BASEC+['material','tipo_cliente'],BASEN+['carga_tipo']),
}
def pre(c,n): return ColumnTransformer([('c',OneHotEncoder(handle_unknown='ignore',sparse_output=False),c),('n',Pipeline([('i',__import__('sklearn.impute',fromlist=['SimpleImputer']).SimpleImputer(strategy='median')),('s',StandardScaler())]),n)])
def models(c,n):
    return {
     'RF_abs':Pipeline([('p',pre(c,n)),('m',RandomForestRegressor(criterion='absolute_error',max_features=.5,min_samples_leaf=5,n_estimators=200,random_state=0,n_jobs=-1))]),
     'HGB_abs':Pipeline([('p',pre(c,n)),('m',HistGradientBoostingRegressor(loss='absolute_error',learning_rate=.05,max_iter=300,max_leaf_nodes=8,min_samples_leaf=20,random_state=0))]),
    }
def val(mk,X,y):
    e=[]
    for a,b in TimeSeriesSplit(5).split(X): e.append(MAE(y.iloc[b],mk().fit(X.iloc[a],y.iloc[a]).predict(X.iloc[b])))
    return np.mean(e)
res=[]
for nm,(c,n) in sets.items():
    F=c+n
    for mn in ['RF_abs','HGB_abs']:
        mk=lambda: models(c,n)[mn]
        v=val(mk,tr[F],tr.ciclo); m=mk().fit(tr[F],tr.ciclo); p=MAE(te.ciclo,m.predict(te[F]))
        res.append((nm,mn,round(v,3),round(p,3))); print(nm,mn,'val',round(v,3),'test',round(p,3),flush=True)

# Informativo: cuánto aportaría la variable luthier. NO se adopta: la decisión D-04 excluye al luthier como variable.
c,n=BASEC+['lu'],BASEN; F=c+n
for mn in ['RF_abs','HGB_abs']:
    m=models(c,n)[mn].fit(tr[F],tr.ciclo); print('+luthier (solo informativo)',mn,'test',round(MAE(te.ciclo,m.predict(te[F])),3),flush=True)
