"""Paso 3a: variables históricas para el riesgo (tasa empírica de tardanza y holguras), calculadas solo con órdenes ya terminadas al recibir cada orden (sin fuga)."""
import os
AQUI=os.path.dirname(os.path.abspath(__file__))
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import roc_auc_score, accuracy_score
t=pd.read_pickle(''+AQUI+'/t.pkl').sort_values('fecha').reset_index(drop=True)
t['cierre']=pd.to_datetime(t.fecha)+pd.to_timedelta(t.ciclo,unit='D'); t['f']=pd.to_datetime(t.fecha)
def hist_feat(t,minn=15):
    out=[]
    for i,r in t.iterrows():
        h=t[(t.cierre<=r.f)&(t.index!=i)]
        pe=np.nan; q75=np.nan; med=np.nan
        for keys in (['tipo','interv','inst'],['tipo','interv'],['tipo']):
            g=h
            for k in keys: g=g[g[k]==r[k]]
            if len(g)>=minn:
                pe=(g.ciclo>r.plazo).mean() if not np.isnan(r.plazo) else np.nan; q75=g.ciclo.quantile(.75); med=g.ciclo.median(); break
        out.append((pe,q75,med))
    return pd.DataFrame(out,columns=['p_emp','q75','med_h'],index=t.index)
H=hist_feat(t); t=pd.concat([t,H],axis=1); t['holg_h']=t.plazo-t.med_h; t['holg75']=t.plazo-t.q75
t.to_pickle(''+AQUI+'/t2.pkl')
print(t[['p_emp','q75','med_h']].isna().mean())
