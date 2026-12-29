"""Uncalibrated single-zone heat-balance prototype. Replace estimate() to swap models."""
import math
U={"concrete":3.0,"metal":5.5,"tiles":3.5,"asbestos":4.5,"unknown":3.5}  # W/m2K, assumed
WALL={"brick":2.1,"concrete":3.0,"hollow_block":1.8,"unknown":2.3}
ALPHA={"white":0.35,"light":0.5,"dark":0.85,"unknown":0.7}

def params(h):
    a=h["area_m2"]; top=h["top_floor"]
    x=h.get("extra",{}); walls=int(x.get("outer_walls",4))/4
    ach=4.0 if h["cross_vent"] else 1.5
    if x.get("opens")=="no": ach=0.7
    return dict(area=a, roof_u=U[h["roof"]] if top else 0.0,
      roof_alpha=ALPHA[h["roof_colour"]], wall_u=WALL[h["wall"]],
      wall_area=4*math.sqrt(a)*3*(0.6 if h["close_neighbours"] else 1)*walls,
      wall_sun=0.2 if h["close_neighbours"] else 0.35,
      win=h["windows"]*1.2, win_sun=0.15 if h["shading"] else 0.3,
      ach_day=ach, ach_night=ach)

def simulate(p,weather):
    cap=p["area"]*250_000  # J/K, assumed thermal mass
    def step(t,w):
        to,sun=w["temp"],w["solar"]
        night=sun<20
        ach=p["ach_night"] if night else p["ach_day"]
        cond_r=p["roof_u"]*p["area"]; cond_w=p["wall_u"]*p["wall_area"]
        g={"Roof":cond_r*p["roof_alpha"]*sun/20,
           "Walls":cond_w*0.6*sun*p["wall_sun"]/20,
           "Windows":p["win"]*sun*p["win_sun"]*0.7}
        k=cond_r+cond_w+p["win"]*5+0.33*ach*p["area"]*3
        eq=to+(sum(g.values())+p["area"]*4)/k
        return eq+(t-eq)*math.exp(-k*3600/cap), g
    t=weather[0]["temp"]
    for _ in range(3):  # warm-up so the start value matters less
        for w in weather[:24]: t,_g=step(t,w)
    out=[]; gains={"Roof":0,"Walls":0,"Windows":0}
    for w in weather:
        t,g=step(t,w)
        for n in gains: gains[n]+=g[n]/1000
        out.append({"time":w["time"],"outdoor":w["temp"],"indoor":round(t,1)})
    return out,gains

def estimate(h,weather):
    hourly,gains=simulate(params(h),weather)
    temps=[x["indoor"] for x in hourly]
    night=[x["indoor"]-x["outdoor"] for x in hourly if x["time"][11:13] in("00","01","02","03","04","05")]
    unknown=sum(h[k]=="unknown" for k in("roof","roof_colour","wall"))
    margin=3+unknown*0.5
    return {"hourly":hourly,"peak":max(temps),"range":[round(max(temps)-margin,1),round(max(temps)+margin,1)],
      "night_excess":round(sum(night)/len(night),1) if night else None,
      "solar_gain_kwh":{k:round(v,1) for k,v in gains.items()},
      "confidence":"Low: uncalibrated model, assumed ±%.1f °C, not a measurement. Humidity and wind are not modelled."%margin}
