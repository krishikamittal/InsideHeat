from itertools import combinations
from .engine import params,simulate
# name, why, upkeep, (low,high) rupees per unit, unit. Costs are unsourced rough assumptions.
OPTIONS={
 "cool_roof":("Reflective cool-roof coating","Lowers sun absorbed by the roof","Clean yearly; recoat every few years",(25,70),"area"),
 "insulation":("Roof or ceiling insulation","Slows heat passing through the roof","Check for damp and damage",(80,220),"area"),
 "shading":("External window shading","Blocks sun before it enters","Clean and check fixings",(1000,4000),"window"),
 "night_vent":("Night-time ventilation","Flushes stored heat when it is cooler outside. Keep windows shut if air quality or humidity is poor","Keep openings and screens clean",(500,3000),"window")}
def apply(p,k):
    p=dict(p)
    if k=="cool_roof": p["roof_alpha"]=min(p["roof_alpha"],0.35)
    if k=="insulation" and p["roof_u"]: p["roof_u"]=1/(1/p["roof_u"]+1.2)
    if k=="shading": p["win_sun"]=0.12
    if k=="night_vent": p["ach_night"]=max(p["ach_night"],6)
    return p
def compare(h,weather,budget=None):
    base=params(h); peak=lambda p:sum(x["indoor"] for x in simulate(p,weather)[0])/len(weather)
    before=peak(base); combos=[[k] for k in OPTIONS]+[["cool_roof","shading"],["insulation","night_vent"]]
    res=[]
    for c in combos:
        if not h["top_floor"] and {"cool_roof","insulation"}&set(c): continue
        if h["shading"] and "shading" in c: continue
        if not h["windows"] and {"shading","night_vent"}&set(c): continue
        p=base; lo=hi=0
        for k in c:
            p=apply(p,k); o=OPTIONS[k]; q=h["area_m2"] if o[4]=="area" else h["windows"]
            lo+=o[3][0]*q; hi+=o[3][1]*q
        gain=round(before-peak(p),2)
        res.append({"name":" + ".join(OPTIONS[k][0] for k in c),"why":". ".join(OPTIONS[k][1] for k in c),
          "upkeep":". ".join(OPTIONS[k][2] for k in c),"cost":[lo,hi],"cooling_c":gain,
          "cost_per_degree":round((lo+hi)/2/gain) if gain>=0.1 else None,
          "within_budget":None if budget is None else hi<=budget})
    return sorted(res,key=lambda r:(r["within_budget"] is False,r["cost_per_degree"] or 1e12))

def fixes(h,weather):
    ids=[k for k in OPTIONS if not(k in("cool_roof","insulation") and not h["top_floor"]) and not(k in("shading","night_vent") and not h["windows"]) and not(k=="shading" and h["shading"])]
    combos={}
    for n in range(len(ids)+1):
        for c in combinations(ids,n):
            p=params(h); lo=hi=0
            for k in c:
                p=apply(p,k); o=OPTIONS[k]; q=h["area_m2"] if o[4]=="area" else h["windows"]
                lo+=o[3][0]*q; hi+=o[3][1]*q
            combos[",".join(c)]=[round(max(x["indoor"] for x in simulate(p,weather)[0]),1),round(lo),round(hi)]
    return {"ids":ids,"combos":combos}
