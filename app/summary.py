import math
from .recommend import OPTIONS
NAMES={k:o[0] for k,o in OPTIONS.items()}
HOT=[{"time":f"2026-05-{15+i//24}T{i%24:02}:00","temp":34+6*math.sin((i%24-9)*math.pi/12),
  "solar":max(0,900*math.sin((i%24-6)*math.pi/12))} for i in range(48)]  # assumed summer days
ACTIONS={"Reflective cool-roof coating":"Paint the roof with white heat-reflecting paint",
 "Roof or ceiling insulation":"Add a heat-blocking layer under or over the roof",
 "External window shading":"Put a shade or awning outside your windows",
 "Night-time ventilation":"Open windows at night when it is cooler and the air is clean"}
def make(h,est,fx,outside):
    p=est["peak"]; level="Dangerously hot" if p>=40 else "Very hot" if p>=35 else "Warm" if p>=30 else "Comfortable"
    why=[]
    top=max(est["solar_gain_kwh"],key=est["solar_gain_kwh"].get)
    why.append({"Roof":"Your roof soaks up sun and passes the heat inside.","Walls":"Your walls take in heat from the sun.","Windows":"Sun comes in through your windows."}[top])
    if h.get("extra",{}).get("opens")=="no": why.append("The window is mostly closed, so heat stays inside.")
    if not h["cross_vent"]: why.append("Hot air gets trapped because air cannot pass through.")
    if not h["shading"] and h["windows"] and top!="Windows": why.append("Your windows have no shade outside.")
    base=fx["combos"][""][0]
    acts=sorted(((base-fx["combos"][k][0],k) for k in fx["ids"]),reverse=True)
    return {"level":level,"inside":round(p),"outside":round(outside),"why":why,"basis":f"An average May day in {h['city']}",
      "actions":[{"id":k,"title":ACTIONS[NAMES[k]],"cooler":round(d),"cost":f"₹{fx['combos'][k][1]:,} to ₹{fx['combos'][k][2]:,}"} for d,k in acts if d>=0.5]}
