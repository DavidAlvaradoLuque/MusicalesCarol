"""Paso 4: búsqueda más amplia de parámetros del modelo de plazo, elegida por validación temporal."""
import os
AQUI=os.path.dirname(os.path.abspath(__file__))
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, itertools
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import mean_absolute_error as MAE
t=pd.read_pickle(''+AQUI+'/t2.pkl')
corte=pd.Timestamp('2025-10-01').date(); tr=t[t.fecha<corte]; te=t[t.fecha>=corte]
C=['tipo','inst','interv']; N=['carga_taller','mes','carga_tipo']
def pre(): return ColumnTransformer([('c',OneHotEncoder(handle_unknown='ignore',sparse_output=False),C),('n',Pipeline([('i',SimpleImputer(strategy='median')),('s',StandardScaler())]),N)])
grid=[dict(learning_rate=lr,max_iter=it,max_leaf_nodes=nl,min_samples_leaf=ml) for lr,it,nl,ml in itertools.product([.03,.05,.1],[150,300],[4,8,16],[10,20,40])]
F=C+N; res=[]
for g in grid:
    mk=lambda: Pipeline([('p',pre()),('m',HistGradientBoostingRegressor(loss='absolute_error',random_state=0,**g))])
    v=np.mean([MAE(tr.iloc[b].ciclo,mk().fit(tr.iloc[a][F],tr.iloc[a].ciclo).predict(tr.iloc[b][F])) for a,b in TimeSeriesSplit(5).split(tr)])
    res.append((v,g))
res.sort(key=lambda x:x[0]); print('top validación:'); 
for v,g in res[:3]: print(round(v,3),g)
g=res[0][1]; m=Pipeline([('p',pre()),('m',HistGradientBoostingRegressor(loss='absolute_error',random_state=0,**g))]).fit(tr[F],tr.ciclo)
ph=m.predict(te[F]); 
rf=Pipeline([('p',pre()),('m',RandomForestRegressor(criterion='absolute_error',max_features=.5,min_samples_leaf=5,n_estimators=200,random_state=0,n_jobs=-1))]).fit(tr[F],tr.ciclo); pr=rf.predict(te[F])
base=te.tipo.map(tr.groupby('tipo').ciclo.median())
print('base',round(MAE(te.ciclo,base),3),'HGB tuned',round(MAE(te.ciclo,ph),3),'RF',round(MAE(te.ciclo,pr),3),'mezcla',round(MAE(te.ciclo,(ph+pr)/2),3))
