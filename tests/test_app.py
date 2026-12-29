import os,uuid,math
os.environ["DATABASE_URL"]="sqlite:////tmp/ih_test.db"
from fastapi.testclient import TestClient
from app import main
W=[{"time":f"2026-05-0{1+i//24}T{i%24:02}:00","temp":33+7*math.sin((i%24-9)*math.pi/12),
    "solar":max(0,900*math.sin((i%24-6)*math.pi/12))} for i in range(48)]
def test_journey(monkeypatch):
    monkeypatch.setattr(main,"fetch_weather",lambda c:W)
    c=TestClient(main.app); cr={"email":f"{uuid.uuid4().hex}@example.com","password":"password123"}
    assert c.get("/api/homes").status_code in(401,403)
    a={"Authorization":"Bearer "+c.post("/api/register",json=cr).json()["token"]}
    assert c.post("/api/login",json={**cr,"password":"wrongpass1"}).status_code==401
    home={"name":"A","city":"Delhi","area_m2":40,"windows":3,"roof":"metal","roof_colour":"dark"}
    i=c.post("/api/homes",json=home,headers=a).json()["id"]
    r=c.post(f"/api/homes/{i}/assess?budget=5000",headers=a).json()
    assert len(r["estimate"]["hourly"])==48
    assert next(o for o in r["options"] if o["name"].startswith("Reflective"))["cooling_c"]>0
    b={"Authorization":"Bearer "+c.post("/api/register",json={**cr,"email":"x"+cr["email"]}).json()["token"]}
    assert c.post(f"/api/homes/{i}/assess",headers=b).status_code==404
    print(r["estimate"]["peak"],[(o["name"],o["cooling_c"]) for o in r["options"]])
def test_photos(tmp_path,monkeypatch):
    monkeypatch.setattr(main,"UPLOADS",tmp_path)
    c=TestClient(main.app)
    def user(): return {"Authorization":"Bearer "+c.post("/api/register",json={"email":f"{uuid.uuid4().hex}@example.com","password":"password123"}).json()["token"]}
    a,b=user(),user()
    i=c.post("/api/homes",json={"name":"A","city":"Delhi","area_m2":40,"windows":1},headers=a).json()["id"]
    assert c.post(f"/api/homes/{i}/photos",content=b"nope",headers=a).status_code==415
    p=c.post(f"/api/homes/{i}/photos",content=b"\xff\xd8\xff123",headers=a).json()["id"]
    assert c.get(f"/api/photos/{p}",headers=b).status_code==404
    assert c.get(f"/api/photos/{p}",headers=a).status_code==200
    assert c.delete(f"/api/photos/{p}",headers=a).status_code==200 and not list(tmp_path.iterdir())
def test_draft():
    c=TestClient(main.app)
    a={"Authorization":"Bearer "+c.post("/api/register",json={"email":f"{uuid.uuid4().hex}@example.com","password":"password123"}).json()["token"]}
    for n in("A","B"): assert c.put("/api/draft",json={"name":n,"top_floor":True},headers=a).status_code==200
    assert c.get("/api/draft",headers=a).json()["name"]=="B"
    c.delete("/api/draft",headers=a); assert c.get("/api/draft",headers=a).json()=={}
def test_vision(monkeypatch):
    import httpx,json
    monkeypatch.setenv("GEMINI_API_KEY","x")
    body=json.dumps([{"characteristic":"Metal roof","explanation":"Ribbed sheet","confidence":"high","field":"roof","value":"metal"},
      {"characteristic":"T","explanation":"t","confidence":"low","field":"bad","value":"z"}])
    monkeypatch.setattr(main.vision.httpx,"post",lambda url,**k:httpx.Response(200,request=httpx.Request("POST",url),
      json={"candidates":[{"content":{"parts":[{"text":body}]}}]}))
    out=main.vision.analyse(b"\xff\xd8\xff","roof")
    assert out[0]["value"]=="metal" and out[1]["field"] is None
def test_parse_loose_reply():
    o=main.vision.parse('```json\n{"observations":[{"characteristic":"Shade","confidence":"High","field":"shading","value":true}]}\n```')[0]
    assert (o.confidence,o.value)==("high","yes")
def test_room_report():
    from app import report,summary,engine,recommend
    h=main.HomeIn(name="R",city="Delhi",area_m2=12,windows=1,roof="metal",extra={"opens":"no","outer_walls":"1"}).model_dump()
    e=engine.estimate(h,W); f=recommend.fixes(h,W)
    assert f["combos"]["night_vent"][0]<f["combos"][""][0]
    assert engine.estimate({**h,"extra":{}},W)["peak"]!=e["peak"]
    m=summary.make(h,e,f,40)
    assert m["actions"] and report.build(h,{"summary":m},[]).startswith(b"%PDF")
