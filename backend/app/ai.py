TERMS={
 "ROAD_DAMAGE":["pothole","road damage","road crack","broken road"],
 "GARBAGE":["garbage","trash","waste","rubbish"],
 "WATER_LEAKAGE":["water leak","leakage","pipe burst"],
 "STREETLIGHT":["streetlight","street light","lamp not working"],
 "DRAINAGE":["drain","drainage","sewage","manhole overflow"]}
def classify(text):
    t=text.lower(); scores={k:sum(term in t for term in v) for k,v in TERMS.items()}
    best=max(scores,key=scores.get); total=sum(scores.values())
    return (best,round(scores[best]/total,2)) if scores[best] else ("OTHER",0.0)
def priority(text):
    t=text.lower()
    if any(w in t for w in ["danger","accident","electric wire","open manhole","contamination"]): return "CRITICAL"
    if any(w in t for w in ["overflow","urgent","major","blocked"]): return "HIGH"
    if any(w in t for w in ["minor","small","slight"]): return "LOW"
    return "MEDIUM"
