import os
from datetime import date, datetime, timedelta
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, String, Integer, Float, ForeignKey, UniqueConstraint, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy.engine import URL
from ai import Models, DEPTS

# SQLite is only an explicit demo/test fallback. MySQL is the default.
if os.getenv('DEMO_SQLITE')=='1':
    engine=create_engine('sqlite:///./demo.db',connect_args={'check_same_thread':False})
else:
    engine=create_engine(URL.create('mysql+pymysql',username=os.getenv('DB_USER','root'),password=os.getenv('DB_PASSWORD',''),host=os.getenv('DB_HOST','127.0.0.1'),port=int(os.getenv('DB_PORT','3306')),database=os.getenv('DB_NAME','hospital_ai')),pool_pre_ping=True)
class Base(DeclarativeBase): pass
class Doctor(Base):
    __tablename__='doctors'
    id:Mapped[int]=mapped_column(Integer,primary_key=True)
    name:Mapped[str]=mapped_column(String(100))
    department:Mapped[str]=mapped_column(String(50))
class Appointment(Base):
    __tablename__='appointments'
    __table_args__=(UniqueConstraint('doctor_id','day','slot',name='unique_doctor_slot'),)
    id:Mapped[int]=mapped_column(Integer,primary_key=True)
    patient:Mapped[str]=mapped_column(String(100))
    doctor_id:Mapped[int]=mapped_column(ForeignKey('doctors.id'))
    day:Mapped[str]=mapped_column(String(10))
    slot:Mapped[str]=mapped_column(String(5),nullable=True)
    original_slot:Mapped[str]=mapped_column(String(5))
    visit:Mapped[str]=mapped_column(String(20))
    lead:Mapped[int]=mapped_column(Integer,default=0)
    missed:Mapped[int]=mapped_column(Integer,default=0)
    duration:Mapped[float]=mapped_column(Float)
    risk:Mapped[float]=mapped_column(Float)
    status:Mapped[str]=mapped_column(String(20),default='Booked')
    checkin:Mapped[str]=mapped_column(String(30),nullable=True)

app=FastAPI(title='Hospital Appointment System')
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5173','http://127.0.0.1:5173'],allow_methods=['*'],allow_headers=['*'])
ml=Models()
SLOTS=[f'{h:02d}:{m:02d}' for h in range(9,16) for m in (0,30)]
def parse_day(day):
    try: return date.fromisoformat(day)
    except ValueError: raise HTTPException(400,'Invalid date')
def vector(d,day,slot,visit,lead,missed): return ml.vector(d.department,visit,int(slot[:2]),parse_day(day).weekday(),lead,missed)
def serialize(a,d):
    return dict(id=a.id,patient=a.patient,doctor_id=d.id,doctor=d.name,department=d.department,day=a.day,slot=a.original_slot,visit=a.visit,missed=a.missed,duration=a.duration,risk=a.risk,status=a.status,checkin=a.checkin,explanation=ml.explain(vector(d,a.day,a.original_slot,a.visit,a.lead,a.missed)))
def seed():
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        if not s.scalars(select(Doctor)).first():
            s.add_all([Doctor(name=n,department=d) for n,d in [('Dr. Ayesha Khan',DEPTS[0]),('Dr. Hamza Ali',DEPTS[0]),('Dr. Sara Ahmed',DEPTS[1]),('Dr. Omar Malik',DEPTS[1]),('Dr. Fatima Noor',DEPTS[2]),('Dr. Usman Shah',DEPTS[2])]]); s.commit()
        if not s.scalars(select(Appointment)).first():
            today=date.today().isoformat(); names=['Sample Patient A','Sample Patient B','Sample Patient C','Sample Patient D','Sample Patient E','Sample Patient F','Sample Patient G','Sample Patient H']
            for i,n in enumerate(names):
                d=s.get(Doctor,1 if i<4 else (2 if i<6 else 3)); slot=SLOTS[i if i<4 else i%2]; visit='New' if i%2==0 else 'Follow-up'; duration,risk=ml.predict(vector(d,today,slot,visit,3,i%3)); status='Checked in' if i in (0,1,4) else ('In consultation' if i==2 else 'Booked')
                s.add(Appointment(patient=n,doctor_id=d.id,day=today,slot=slot,original_slot=slot,visit=visit,lead=3,missed=i%3,duration=duration,risk=risk,status=status,checkin=f'{today}T08:{45+i:02d}:00' if status!='Booked' else None))
            s.commit()
@app.on_event('startup')
def startup(): seed()
@app.get('/api/health')
def health(): return {'ok':True,'database':engine.dialect.name}
@app.get('/api/dashboard')
def dashboard(day:str=date.today().isoformat()):
    parse_day(day)
    with Session(engine) as s:
        doctors=s.scalars(select(Doctor).order_by(Doctor.id)).all(); rows=s.scalars(select(Appointment).where(Appointment.day==day).order_by(Appointment.original_slot,Appointment.id)).all(); data=[serialize(a,next(d for d in doctors if d.id==a.doctor_id)) for a in rows]
        queues=[]; workload=[]
        for d in doctors:
            active=[x for x in data if x['doctor_id']==d.id and x['status'] not in ['Cancelled','Completed','No-show']]
            # Checked-in patients ordered by scheduled slot, then arrival; no risk-based deprioritization.
            ready=sorted([x for x in active if x['status']=='Checked in'],key=lambda x:(x['slot'],x['checkin'] or '',x['id']))
            current=[x for x in active if x['status']=='In consultation']; wait=round(sum(x['duration'] for x in current),1)
            for pos,x in enumerate(ready,1): queues.append({**x,'position':pos,'eta':round(wait,1)}); wait+=x['duration']
            workload.append({'id':d.id,'doctor':d.name,'department':d.department,'count':len(active),'minutes':round(sum(x['duration'] for x in active),1)})
        return {'appointments':data,'doctors':[{'id':d.id,'name':d.name,'department':d.department} for d in doctors],'queue':queues,'workload':workload,'metrics':ml.metrics,'date':day,'stats':{'booked':len([x for x in data if x['status']!='Cancelled']),'waiting':len(queues),'avg_wait':round(sum(x['eta'] for x in queues)/len(queues),1) if queues else 0,'reminders':sum(x['risk']>=.4 and x['status']=='Booked' for x in data)}}
@app.get('/api/slots')
def slots(department:str,day:str,visit:str='New',missed:int=0,doctor_id:int=0):
    dt=parse_day(day)
    if department not in DEPTS or visit not in ['New','Follow-up'] or not 0<=missed<=3: raise HTTPException(400,'Invalid selection')
    lead=max(0,(dt-date.today()).days); candidates=[]
    with Session(engine) as s:
        ds=s.scalars(select(Doctor).where(Doctor.department==department)).all()
        for d in ds:
            if doctor_id and d.id!=doctor_id: continue
            rows=s.scalars(select(Appointment).where(Appointment.doctor_id==d.id,Appointment.day==day)).all(); active=[a for a in rows if a.slot and a.status not in ['Cancelled','No-show']]; occupied={a.slot for a in active}; load=sum(a.duration for a in active if a.status!='Completed')
            for i,slot in enumerate(SLOTS):
                if slot in occupied: continue
                dur,risk=ml.predict(vector(d,day,slot,visit,lead,missed)); earlier=[a for a in active if a.slot<slot]; predicted_delay=max([0]+[(SLOTS.index(a.slot)-i)*30+a.duration for a in earlier]); later=[SLOTS.index(a.slot) for a in active if a.slot>slot]; future_overlap=max(0,dur-(min(later)-i)*30) if later else 0
                if i*30+dur>420: continue
                # Exact enumeration of feasible single-slot assignments and weighted operational objective.
                score=predicted_delay*3+future_overlap*3+load*.12+i*.35+dur*.05
                candidates.append({'doctor_id':d.id,'doctor':d.name,'slot':slot,'duration':dur,'risk':risk,'predicted_delay':round(predicted_delay,1),'score':round(score,2)})
    return sorted(candidates,key=lambda c:(c['score'],c['slot'],c['doctor_id']))
class Booking(BaseModel):
    patient:str=Field(min_length=2,max_length=100)
    doctor_id:int
    day:str
    slot:str
    visit:str='New'
    missed:int=Field(default=0,ge=0,le=3)
@app.post('/api/appointments')
def book(b:Booking):
    dt=parse_day(b.day)
    if dt<date.today() or b.slot not in SLOTS or b.visit not in ['New','Follow-up']: raise HTTPException(400,'Choose a valid appointment')
    with Session(engine) as s:
        d=s.get(Doctor,b.doctor_id)
        if not d: raise HTTPException(404,'Doctor not found')
        lead=(dt-date.today()).days; dur,risk=ml.predict(vector(d,b.day,b.slot,b.visit,lead,b.missed)); a=Appointment(patient=b.patient.strip(),doctor_id=d.id,day=b.day,slot=b.slot,original_slot=b.slot,visit=b.visit,missed=b.missed,lead=lead,duration=dur,risk=risk,status='Booked')
        if len(a.patient)<2: raise HTTPException(400,'Enter a patient name')
        s.add(a)
        try: s.commit()
        except Exception: s.rollback(); raise HTTPException(409,'Slot unavailable; refresh recommendations')
        return serialize(a,d)
class Status(BaseModel): status:str
@app.patch('/api/appointments/{id}/status')
def change(id:int,b:Status):
    allowed={'Booked':['Checked in','Cancelled','No-show'],'Checked in':['In consultation','Cancelled'],'In consultation':['Completed'],'Completed':[],'Cancelled':[],'No-show':[]}
    with Session(engine) as s:
        a=s.get(Appointment,id)
        if not a: raise HTTPException(404,'Appointment not found')
        if b.status not in allowed.get(a.status,[]): raise HTTPException(400,'Invalid status transition')
        if b.status=='In consultation' and s.scalars(select(Appointment).where(Appointment.doctor_id==a.doctor_id,Appointment.day==a.day,Appointment.status=='In consultation')).first(): raise HTTPException(409,'Doctor is already consulting')
        a.status=b.status
        if b.status=='Checked in': a.checkin=datetime.now().isoformat(timespec='seconds')
        if b.status in ['Cancelled','No-show']: a.slot=None
        s.commit(); return {'ok':True}
class Move(BaseModel): doctor_id:int; day:str; slot:str
@app.patch('/api/appointments/{id}/reschedule')
def move(id:int,b:Move):
    dt=parse_day(b.day)
    if dt<date.today() or b.slot not in SLOTS: raise HTTPException(400,'Invalid date or slot')
    with Session(engine) as s:
        a=s.get(Appointment,id); d=s.get(Doctor,b.doctor_id)
        if not a or not d: raise HTTPException(404,'Not found')
        if a.status!='Booked' or d.department!=s.get(Doctor,a.doctor_id).department: raise HTTPException(400,'Only booked appointments in the same department may be moved')
        a.doctor_id=d.id; a.day=b.day; a.slot=b.slot; a.original_slot=b.slot; a.lead=(dt-date.today()).days; a.duration,a.risk=ml.predict(vector(d,b.day,b.slot,a.visit,a.lead,a.missed))
        try: s.commit()
        except Exception: s.rollback(); raise HTTPException(409,'Slot unavailable')
        return {'ok':True}
@app.get('/api/forecast')
def forecast(department:str,day:str):
    if department not in DEPTS: raise HTTPException(400,'Invalid department')
    return ml.forecast(department,parse_day(day).weekday())
class Message(BaseModel): text:str=Field(min_length=1,max_length=300)
@app.post('/api/assistant')
def assistant(m:Message):
    intent,confidence=ml.intent(m.text)
    messages={'book':'I can help you find an appointment. Choose your department and date in Smart booking, then confirm a recommended slot.','wait':'Open Live queue to see checked-in patients and their estimated waiting times.','cancel':'Open Appointments and select Cancel for a booked appointment.','reschedule':'Open Appointments, choose Reschedule, and select a new recommended slot.','rush':'Open AI insights to see the predicted demand by hour.','unknown':'I can help with booking, queue times, cancellation, rescheduling or busy hours. I cannot provide medical advice.'}
    return {'intent':intent,'confidence':confidence,'reply':messages[intent]}
