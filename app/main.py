import io,os,json,time,secrets,hashlib,hmac,datetime as dt
from typing import Literal
import httpx,jwt
from fastapi import FastAPI,Depends,HTTPException,Request
from fastapi.responses import FileResponse
from pathlib import Path
from fastapi.security import HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,EmailStr
from sqlalchemy import create_engine,String,Text,ForeignKey,select
from sqlalchemy.orm import DeclarativeBase,Mapped,mapped_column,Session
from PIL import Image
from .engine import estimate
from .recommend import compare,fixes
from . import vision,report,summary
from fastapi.responses import Response

SECRET=os.getenv("SECRET_KEY") or secrets.token_hex(32)
db=create_engine(os.getenv("DATABASE_URL","sqlite:///insideheat.db"))
class Base(DeclarativeBase): pass
class User(Base):
    __tablename__="users"
    id:Mapped[int]=mapped_column(primary_key=True)
    email:Mapped[str]=mapped_column(String(254),unique=True)
    password:Mapped[str]=mapped_column(String(200))
class Home(Base):
    __tablename__="homes"
    id:Mapped[int]=mapped_column(primary_key=True)
    owner:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    data:Mapped[str]=mapped_column(Text)
class Assessment(Base):
    __tablename__="assessments"
    id:Mapped[int]=mapped_column(primary_key=True)
    home:Mapped[int]=mapped_column(ForeignKey("homes.id"),index=True)
    result:Mapped[str]=mapped_column(Text)
Base.metadata.create_all(db)
app=FastAPI(title="InsideHeat")
bearer=HTTPBearer()
def session():
    with Session(db) as s: yield s
class Creds(BaseModel):
    email:EmailStr
    password:str=Field(min_length=8,max_length=128)
class HomeIn(BaseModel):
    name:str=Field(min_length=1,max_length=60)
    city:str=Field(min_length=2,max_length=60)
    area_m2:float=Field(ge=5,le=2000)
    windows:int=Field(ge=0,le=60)
    roof:Literal["concrete","metal","tiles","asbestos","unknown"]="unknown"
    roof_colour:Literal["white","light","dark","unknown"]="unknown"
    wall:Literal["brick","concrete","hollow_block","unknown"]="unknown"
    top_floor:bool=True
    shading:bool=False
    cross_vent:bool=False
    close_neighbours:bool=False
    extra:dict[str,str]=Field(default_factory=dict,max_length=40)
def hashpw(p,salt=None):
    salt=salt or secrets.token_bytes(16)
    return salt.hex()+":"+hashlib.scrypt(p.encode(),salt=salt,n=2**14,r=8,p=1).hex()
def token(u): return {"token":jwt.encode({"sub":str(u.id),"exp":time.time()+86400},SECRET,"HS256")}
def current(c=Depends(bearer),s=Depends(session)):
    try: u=s.get(User,int(jwt.decode(c.credentials,SECRET,["HS256"])["sub"]))
    except jwt.PyJWTError: u=None
    if not u: raise HTTPException(401,"Please log in again")
    return u
def owned(i,u,s):
    h=s.get(Home,i)
    if not h or h.owner!=u.id: raise HTTPException(404,"Home not found")
    return h
@app.post("/api/register")
def register(c:Creds,s=Depends(session)):
    e=c.email.lower()
    if s.scalar(select(User).where(User.email==e)): raise HTTPException(409,"Email already registered")
    u=User(email=e,password=hashpw(c.password)); s.add(u); s.commit(); return token(u)
@app.post("/api/login")
def login(c:Creds,s=Depends(session)):
    u=s.scalar(select(User).where(User.email==c.email.lower()))
    if not u or not hmac.compare_digest(u.password,hashpw(c.password,bytes.fromhex(u.password.split(":")[0]))):
        raise HTTPException(401,"Wrong email or password")
    return token(u)
@app.get("/api/homes")
def homes(u=Depends(current),s=Depends(session)):
    out=[]
    for h in s.scalars(select(Home).where(Home.owner==u.id)):
        a=s.scalar(select(Assessment).where(Assessment.home==h.id).order_by(Assessment.id.desc()))
        out.append({"id":h.id,**json.loads(h.data),"inside":json.loads(a.result).get("summary",{}).get("inside") if a else None})
    return out
@app.post("/api/homes")
def add(h:HomeIn,u=Depends(current),s=Depends(session)):
    x=Home(owner=u.id,data=h.model_dump_json()); s.add(x); s.commit(); return {"id":x.id}
def fetch_weather(city):
    g=httpx.get("https://geocoding-api.open-meteo.com/v1/search",params={"name":city,"count":1,"countryCode":"IN"},timeout=10).raise_for_status().json()
    if not g.get("results"): raise HTTPException(404,"City not found. Check the spelling.")
    p=g["results"][0]
    y=dt.date.today().year-(dt.date.today().month<=5)
    d=httpx.get("https://archive-api.open-meteo.com/v1/archive",params={"latitude":p["latitude"],"longitude":p["longitude"],
      "start_date":f"{y}-05-01","end_date":f"{y}-05-31","hourly":"temperature_2m,shortwave_radiation","timezone":"auto"},timeout=20).raise_for_status().json()["hourly"]
    mean=lambda k,n:round(sum(d[k][n::24])/len(d[k][n::24]),1)
    return [{"time":f"{y}-05-{15+i//24}T{i%24:02}:00","temp":mean("temperature_2m",i%24),"solar":mean("shortwave_radiation",i%24)} for i in range(48)]
@app.post("/api/homes/{i}/assess")
def assess(i:int,budget:float|None=None,u=Depends(current),s=Depends(session)):
    h=json.loads(owned(i,u,s).data)
    try: w=fetch_weather(h["city"])
    except httpx.HTTPError: raise HTTPException(503,"Weather data is unavailable, so no estimate was made. Try again shortly.")
    r={"fetched_at":dt.datetime.now(dt.timezone.utc).isoformat(),"source":"Open-Meteo May averages","weather":w,
       "estimate":estimate(h,w),"options":compare(h,w,budget),"fixes":fixes(h,w)}
    r["summary"]=summary.make(h,r["estimate"],r["fixes"],max(x["temp"] for x in w))
    s.add(Assessment(home=i,result=json.dumps(r))); s.commit(); return r
UPLOADS=Path(os.getenv("UPLOAD_DIR","uploads"))
class Photo(Base):
    __tablename__="photos"
    id:Mapped[int]=mapped_column(primary_key=True)
    home:Mapped[int]=mapped_column(ForeignKey("homes.id"),index=True)
    note:Mapped[str]=mapped_column(String(120))
    file:Mapped[str]=mapped_column(String(60))
Base.metadata.create_all(db)
def myphoto(i,u,s):
    p=s.get(Photo,i)
    if not p: raise HTTPException(404,"Photo not found")
    owned(p.home,u,s); return p
@app.post("/api/homes/{i}/photos")
async def upload(i:int,req:Request,note:str="",u=Depends(current),s=Depends(session)):
    owned(i,u,s); data=bytearray()
    async for chunk in req.stream():
        data+=chunk
        if len(data)>5_000_000: raise HTTPException(413,"Photo is too large")
    if not data.startswith(b"\xff\xd8\xff"): raise HTTPException(415,"Only JPEG photos are accepted")
    UPLOADS.mkdir(exist_ok=True); name=secrets.token_hex(16)+".jpg"; (UPLOADS/name).write_bytes(data)
    p=Photo(home=i,note=note[:120],file=name); s.add(p); s.commit(); return {"id":p.id}
@app.get("/api/homes/{i}/photos")
def photos(i:int,u=Depends(current),s=Depends(session)):
    owned(i,u,s); return [{"id":p.id,"note":p.note} for p in s.scalars(select(Photo).where(Photo.home==i))]
@app.get("/api/photos/{i}")
def photo(i:int,u=Depends(current),s=Depends(session)):
    return FileResponse(UPLOADS/myphoto(i,u,s).file,media_type="image/jpeg")
@app.delete("/api/photos/{i}")
def remove(i:int,u=Depends(current),s=Depends(session)):
    p=myphoto(i,u,s); (UPLOADS/p.file).unlink(missing_ok=True); s.delete(p); s.commit(); return {}
class Draft(Base):
    __tablename__="drafts"
    owner:Mapped[int]=mapped_column(ForeignKey("users.id"),primary_key=True)
    data:Mapped[str]=mapped_column(Text)
Base.metadata.create_all(db)
@app.get("/api/draft")
def get_draft(u=Depends(current),s=Depends(session)):
    d=s.get(Draft,u.id); return json.loads(d.data) if d else {}
@app.put("/api/draft")
def put_draft(data:dict[str,str|bool],u=Depends(current),s=Depends(session)):
    t=json.dumps(data)
    if len(t)>5000: raise HTTPException(413,"Draft is too large")
    s.merge(Draft(owner=u.id,data=t)); s.commit(); return {}
@app.delete("/api/draft")
def del_draft(u=Depends(current),s=Depends(session)):
    d=s.get(Draft,u.id)
    if d: s.delete(d); s.commit()
    return {}
def shrink(path):
    img=Image.open(path).convert("RGB"); img.thumbnail((1024,1024)); out=io.BytesIO(); img.save(out,"JPEG",quality=80); return out.getvalue()
@app.post("/api/photos/{i}/analyse")
def analyse(i:int,u=Depends(current),s=Depends(session)):
    p=myphoto(i,u,s); return vision.analyse(shrink(UPLOADS/p.file),p.note)
@app.post("/api/homes/{i}/confirm")
def confirm_fields(i:int,changes:dict[str,str],u=Depends(current),s=Depends(session)):
    h=owned(i,u,s); d=json.loads(h.data)
    for k,v in changes.items():
        if v not in vision.ALLOWED.get(k,[]): raise HTTPException(422,"Unsupported value")
        d[k]=v=="yes" if v in("yes","no") else v
    h.data=HomeIn(**d).model_dump_json(); s.commit(); return {}
@app.get("/api/homes/{i}/report")
def pdf(i:int,u=Depends(current),s=Depends(session)):
    h=json.loads(owned(i,u,s).data)
    a=s.scalar(select(Assessment).where(Assessment.home==i).order_by(Assessment.id.desc()))
    if not a or "summary" not in json.loads(a.result): raise HTTPException(409,"Tap See result first, then download the report")
    pics=[(UPLOADS/p.file,p.note) for p in s.scalars(select(Photo).where(Photo.home==i)) if (UPLOADS/p.file).exists()]
    return Response(report.build(h,json.loads(a.result),pics),media_type="application/pdf")
@app.delete("/api/homes/{i}")
def del_home(i:int,u=Depends(current),s=Depends(session)):
    h=owned(i,u,s)
    for p in s.scalars(select(Photo).where(Photo.home==i)): (UPLOADS/p.file).unlink(missing_ok=True); s.delete(p)
    for a in s.scalars(select(Assessment).where(Assessment.home==i)): s.delete(a)
    s.flush(); s.delete(h); s.commit(); return {}
app.mount("/",StaticFiles(directory="static",html=True))
