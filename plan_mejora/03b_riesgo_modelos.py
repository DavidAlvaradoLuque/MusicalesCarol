"""Paso 3b: modelos de riesgo (OM-02) con esas variables; el umbral se elige con validación temporal, no con la prueba."""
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
t=pd.read_pickle(''+AQUI+'/t2.pkl')
b=t.dropna(subset=['plazo','tarde']); b=b[b.plazo>=0].reset_index(drop=True)
corte=pd.Timestamp('2025-10-01').date(); tr=b[b.fecha<corte]; te=b[b.fecha>=corte]
C=['tipo','inst','interv']
def pre(c,n): return ColumnTransformer([('c',OneHotEncoder(handle_unknown='ignore',sparse_output=False),c),('n',Pipeline([('i',SimpleImputer(strategy='median')),('s',StandardScaler())]),n)])
N0=['carga_taller','mes','plazo']
sets={'base':N0,'+holg_h':N0+['holg_h','holg75'],'+p_emp':N0+['p_emp'],'+todas':N0+['holg_h','holg75','p_emp'],'+todas+cargatipo':N0+['holg_h','holg75','p_emp','carga_tipo']}
def mods(n):
    return {'RF':Pipeline([('p',pre(C,n)),('m',RandomForestClassifier(n_estimators=300,max_features=.5,min_samples_leaf=10,class_weight='balanced_subsample',random_state=0,n_jobs=-1))]),
            'HGB':Pipeline([('p',pre(C,n)),('m',HistGradientBoostingClassifier(learning_rate=.05,max_iter=150,max_leaf_nodes=6,min_samples_leaf=30,random_state=0))]),
            'LR':Pipeline([('p',pre(C,n)),('m',LogisticRegression(C=.5,max_iter=3000))])}
def best_thr(y,p):
    ths=np.linspace(.2,.8,61); acc=[accuracy_score(y,p>t) for t in ths]; return ths[int(np.argmax(acc))],max(acc)
for nm,n in sets.items():
    for mn in ['RF','HGB','LR']:
        mk=lambda: mods(n)[mn]; oof=[];yy=[]
        for a,bb in TimeSeriesSplit(5).split(tr):
            m=mk().fit(tr.iloc[a][C+n],tr.iloc[a].tarde); oof+=list(m.predict_proba(tr.iloc[bb][C+n])[:,1]); yy+=list(tr.iloc[bb].tarde)
        th,accv=best_thr(np.array(yy),np.array(oof)); auc_v=roc_auc_score(yy,oof)
        m=mk().fit(tr[C+n],tr.tarde); p=m.predict_proba(te[C+n])[:,1]
        print(f"{nm:17s}{mn:4s} val AUC {auc_v:.3f} acc {accv:.3f} umbral {th:.2f} | TEST AUC {roc_auc_score(te.tarde,p):.3f} exact {accuracy_score(te.tarde,p>th):.3f} detecta {((p>th)&(te.tarde==1)).sum()/te.tarde.sum():.2f}",flush=True)
