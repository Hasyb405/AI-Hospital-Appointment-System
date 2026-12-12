"""Models trained on reproducible, simulated appointment history (not clinical data)."""
from datetime import date
import numpy as np
from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, accuracy_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

DEPTS = ['General Medicine', 'Cardiology', 'Dermatology']
FEATURES = ['Department', 'Visit type', 'Hour', 'Weekday', 'Booking lead days', 'Previous missed visits']
class Models:
    def __init__(self):
        r = np.random.default_rng(42)
        n=2400
        d=r.integers(0,3,n); v=r.integers(0,2,n); h=r.integers(9,16,n); w=r.integers(0,7,n); lead=r.integers(0,15,n); missed=r.integers(0,4,n)
        X=np.column_stack([d,v,h,w,lead,missed]); y=np.maximum(8, 13+5*d+9*v+3*(h>=12)+r.normal(0,3,n))
        probability=1/(1+np.exp(-(-2.7+.48*missed+.10*lead+.35*(w>=5)+.30*(h>=14))))
        no=r.binomial(1,probability)
        a,b=train_test_split(np.arange(n),test_size=.25,random_state=42)
        self.duration=RandomForestRegressor(n_estimators=65,max_depth=9,random_state=42,n_jobs=2).fit(X[a],y[a])
        self.no_show=RandomForestClassifier(n_estimators=80,max_depth=7,min_samples_leaf=8,random_state=42,n_jobs=2).fit(X[a],no[a])
        pred=self.duration.predict(X[b]); p=self.no_show.predict_proba(X[b])[:,1]
        DX=np.array([[dep,day,hour] for dep in range(3) for day in range(7) for hour in range(9,16) for _ in range(12)])
        DY=np.maximum(0,r.poisson(2+2*(DX[:,2]<12)+1.6*(DX[:,1]<2)+.7*DX[:,0]))
        da,db=train_test_split(np.arange(len(DX)),test_size=.25,random_state=42)
        self.demand=RandomForestRegressor(n_estimators=60,max_depth=7,random_state=42,n_jobs=2).fit(DX[da],DY[da])
        self.metrics={'samples':n,'test_samples':len(b),'duration_mae':round(float(mean_absolute_error(y[b],pred)),2),'duration_baseline_mae':round(float(mean_absolute_error(y[b],np.full(len(b),np.mean(y[a])))),2),'no_show_accuracy':round(float(accuracy_score(no[b],p>=.5)),3),'no_show_auc':round(float(roc_auc_score(no[b],p)),3),'demand_mae':round(float(mean_absolute_error(DY[db],self.demand.predict(DX[db]))),2),'source':'Simulated data; held-out test set; not clinically validated'}
        examples={'book':['book appointment','schedule a visit','need an appointment','find a doctor slot','new booking','reserve a consultation','appointment chahiye'], 'wait':['waiting time','how long is the queue','my queue position','when is my turn','check delay','how much longer','kitna wait'], 'cancel':['cancel appointment','remove booking','cannot attend','cancel my visit','delete reservation'], 'reschedule':['change appointment','reschedule my visit','move booking to tomorrow','different time','change slot'], 'rush':['busy hours','hospital rush','when is clinic crowded','quiet time','peak hours','demand forecast']}
        texts=[]; labels=[]
        for intent, phrases in examples.items():
            texts.extend(phrases); labels.extend([intent]*len(phrases))
        self.assistant=make_pipeline(TfidfVectorizer(ngram_range=(1,2)),LogisticRegression(max_iter=500,C=5,random_state=42)).fit(texts,labels)
    def vector(self,department,visit,hour,day,lead=0,missed=0):
        return np.array([DEPTS.index(department),int(visit=='New'),hour,day,max(0,min(lead,14)),max(0,min(missed,3))],dtype=float)
    def predict(self,x):
        x=np.asarray(x).reshape(1,-1)
        return round(float(self.duration.predict(x)[0]),1), round(float(self.no_show.predict_proba(x)[0,1]),3)
    def explain(self,x):
        # Local one-feature-at-a-time sensitivity, not SHAP or causal attribution.
        base=np.array([0,0,10,1,3,0],dtype=float); x=np.asarray(x); actual=float(self.duration.predict([x])[0]); out=[]
        for i,name in enumerate(FEATURES):
            modified=x.copy(); modified[i]=base[i]
            out.append({'factor':name,'minutes':round(actual-float(self.duration.predict([modified])[0]),2)})
        return sorted(out,key=lambda a:abs(a['minutes']),reverse=True)
    def forecast(self,department,day):
        return [{'hour':f'{h:02d}:00','demand':round(float(self.demand.predict([[DEPTS.index(department),day,h]])[0]),1)} for h in range(9,16)]
    def intent(self,text):
        vec=self.assistant[0].transform([text]); p=self.assistant.predict_proba([text])[0]; i=int(np.argmax(p)); return (str(self.assistant.classes_[i]) if vec.nnz and p[i]>=.32 else 'unknown',round(float(p[i]),2))
