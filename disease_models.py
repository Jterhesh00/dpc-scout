"""Conditional nursery disease screens, applied to Step 5A's estimated wetness.

No scores are diagnoses, probabilities, field-validated DPC models or spray
recommendations. Published temperature responses are retained where available;
adaptations are explicitly classified as advisory and unsupported thresholds
remain reference only. All dates refer to the location's local calendar.
"""
from datetime import timedelta
from math import isfinite
import numpy as np
import pandas as pd
from wetness import LIKELY, POSSIBLE, UNKNOWN, FROZEN, _rain_flags
from research_advisories import PROFILES, STAGE_REQUIRED, enrich_library, evaluate_profile

MET="Threshold met"
POSS="Possible threshold"
ADVICE="Weather advisory"
INCOMPLETE="Incomplete"
CLEAR="Not triggered"
REFERENCE="Reference only"
EXCLUDED="Excluded"
DORMANT="Dormant / stage not met"
STAGE_CHECK="Weather cue — verify stage"
ORDER={s:i for i,s in enumerate([MET,POSS,ADVICE,STAGE_CHECK,INCOMPLETE,CLEAR,DORMANT,STAGE_REQUIRED,REFERENCE,EXCLUDED])}

# Keep general model statuses for sorting/counting. Present Boxwood's
# cultivar-specific interpretation wherever users inspect the outlook.
BOXWOOD_LABELS={
    MET:"Elevated risk — susceptible cultivars",
    POSS:"Possible elevated risk — susceptible cultivars",
    ADVICE:"Watch — highly susceptible cultivars",
}
def display_status(model_id,status):
    return BOXWOOD_LABELS.get(status,status) if model_id=="BOXWOOD_BLIGHT" else status

MILLS=[(34,41),(36,35),(37,30),(39,28),(41,21),(43,18),(45,15),(46,13),
       (48,12),(50,11),(52,9),(54,8),(56,8),(57,7),(59,7),(61,6),(75,6),(77,8),(79,11)]
BOX_X=list(range(43,87))
BOX_Y=[round(.95*(t-43),2) for t in range(43,77)]+[27.96,24.63,21.29,17.96,14.63,11.29,7.96,4.63,1.29,0]
DIRECT={"APPLE_SCAB","BOXWOOD_BLIGHT","ROSE_BLACK_SPOT"}
REFERENCE_NOTES={
    "FIRE_BLIGHT":"Open blossoms, pathogen history and a published four-day temperature-risk calculation are required. Simple warm/wet alerts are not equivalent to CougarBlight or Maryblyt.",
    "ALTERNARIA":"TOMCAST is crop-specific. No validated ornamental DSV threshold is specified.",
    "SEPTORIA":"TOMCAST is crop-specific. No validated ornamental DSV threshold is specified.",
    "ANTHRACNOSE":"Different hosts and pathogen groups need different infection windows; check susceptible new growth and host-specific guidance.",
    "TAR_SPOT":"Susceptible expanding maple leaves and local spore availability are required; no general numerical threshold.",
    "SCLEROTINIA":"Flowering, canopy closure, substrate moisture and crop-specific conditions are not known. No Sporecaster score is calculated.",
    "BROWN_ROT":"Bloom or susceptible fruit and a species/stage-specific wetness response are required. The unverified 120 °F-hours value is not scored.",
    "FUNGAL_LEAF_SPOTS":"General reference; identify the host and pathogen before selecting a numerical threshold.",
}
PARAMS={
    "APPLE_SCAB":["Air temp min (°F)","Air temp max (°F)"],
    "BOXWOOD_BLIGHT":["Air temp min (°F)","Air temp max (°F)","Optimum air temp (°F)","Threshold 1","Threshold 2"],
    "ROSE_BLACK_SPOT":["Air temp min (°F)","Air temp max (°F)","Wet hours min"],
    "BOTRYTIS":["Air temp min (°F)","Air temp max (°F)","Wet hours min"],
    "POWDERY_MILDEW":["Air temp min (°F)","Air temp max (°F)","Favorable temp duration (h)"],
    "DOWNY_MILDEW":["Air temp min (°F)","Air temp max (°F)","RH min (%)","RH duration (h)"],
    "PHYTOPHTHORA_AERIAL":["Air temp min (°F)","Air temp max (°F)","RH min (%)","RH duration (h)","Rain window (h)"],
    "GYMNOSPORANGIUM_RUST":["Air temp min (°F)","Air temp max (°F)","Wet hours min","Rain threshold (in)"],
    "BACTERIAL_LEAF_SPOT":["Air temp min (°F)","Air temp max (°F)","Wind gust threshold (mph)"],
    "BACTERIAL_BLIGHT":["Air temp min (°F)","Air temp max (°F)","Frost below (°F)"],
    "PYTHIUM_ROOT_ROT":["VPD max (kPa)"],
    "PHYTOPHTHORA_ROOT_ROT":["Rain threshold (in)","Rain window (h)"],
    "RHIZOCTONIA_WEB_BLIGHT":["Air temp min (°F)","RH min (%)","RH duration (h)"],
}

def number(v):
    try:
        n=float(v)
        return n if isfinite(n) else None
    except (ValueError,TypeError):
        return None

def mills_hours(temp):
    """Linear interpolation of revised Mills table, not extrapolated."""
    if temp is None or not MILLS[0][0]<=temp<=MILLS[-1][0]:
        return None
    return float(np.interp(temp,*zip(*MILLS)))

def boxwood_units(temp):
    if temp is None or not 44<=temp<86:
        return 0.0
    return float(np.interp(temp,BOX_X,BOX_Y))

def _run(flags):
    run=0
    out=[]
    for flag in flags:
        run=run+1 if flag else 0
        out.append(run)
    return out

def _episodes(temps,cues,model,possible=False):
    """Only accrue while wet; short known dry gaps may bridge episodes.
    Missing or frozen hour breaks both scenarios rather than assuming wet/dry.
    Return score and threshold at each currently wet hour, not stale alerts.
    """
    selected={LIKELY,POSSIBLE} if possible else {LIKELY}
    max_gap=8 if model=="APPLE_SCAB" else 5
    wet_t=[]; dry=0; units=0.0; out=[]
    for t,c in zip(temps,cues):
        if t is None or c in {UNKNOWN,FROZEN}:
            dry=0; wet_t=[]; units=0.0
        elif c in selected:
            dry=0; wet_t.append(t)
            if model=="BOXWOOD_BLIGHT":
                units+=boxwood_units(t)
                out.append((units,None))
                continue
            avg=(min(wet_t)+max(wet_t))/2
            out.append((len(wet_t),mills_hours(avg)))
            continue
        else:
            dry+=1
            if dry>max_gap:
                wet_t=[]; units=0.0
        out.append((0,None))
    return out

def _rain_window(rows,intervals,i,hours):
    """Conservative rolling precip bounds: observed sample assigned once
    to its represented hour; native intervals counted at most once, never
    prorated. Partial overlapping intervals contribute upper only.
    """
    end=rows[i]["UTC"]+timedelta(hours=1)
    start=end-timedelta(hours=hours)
    recent=[r for r in rows[max(0,i-int(hours)-1):i+1] if r["UTC"]<end and r["UTC"]+timedelta(hours=1)>start]
    lo=hi=0.0
    complete=len(recent)==hours
    forecast=[r for r in recent if r["Period"]=="Forecast"]
    for r in recent:
        if r["Period"]=="History":
            x=number(r.get("Station rain (in)"))
            if x is None:
                complete=False
            else:
                lo+=x; hi+=x
    if forecast:
        fs=max(start,forecast[0]["UTC"])
        raw=sorted([v for v in intervals if v["end"]>fs and v["start"]<end],key=lambda v:v["start"])
        # Reject overlapping intervals: totals then cannot be combined safely.
        if any(b["start"]<a["end"] for a,b in zip(raw,raw[1:])):
            return lo,None,False
        covered=0.0
        for v in raw:
            x=number(v.get("inches"))
            if x is None:
                complete=False
                continue
            a=max(fs,v["start"]); b=min(end,v["end"])
            covered+=(b-a).total_seconds()/3600
            hi+=x
            if v["start"]>=fs and v["end"]<=end:
                lo+=x
        if covered<(end-fs).total_seconds()/3600-1e-6:
            complete=False
    return lo,hi if complete else None,complete

def _filled(rec,key,default=None):
    n=number(rec.get(key))
    return n if n is not None else default

def evaluate_diseases(timeline,library,today,intervals=(),excluded=(),confirmed_stages=(),weather_only_profiles=False):
    """Return one record per disease per day for today + six days.
    Timeline must include contiguous UTC hours from 14-day history.
    """
    if timeline.empty: raise ValueError("No hourly disease weather.")
    rows=timeline.sort_values("UTC").to_dict("records")
    if any(b["UTC"]-a["UTC"]!=timedelta(hours=1) for a,b in zip(rows,rows[1:])):
        raise ValueError("Disease timeline must contain successive UTC hours.")
    dates=[today+timedelta(days=i) for i in range(7)]
    groups={d:[i for i,r in enumerate(rows) if r["Date"]==d] for d in dates}
    temps=[number(r.get("Temperature (°F)")) for r in rows]
    rh=[number(r.get("RH (%)")) for r in rows]
    cues=[r["Wetness cue"] for r in rows]
    dew=[bool(r["Dew window"]) for r in rows]
    rain=[_rain_flags(r)[:2] if t is not None and t>32 and r["Data present"] else (False,False) for r,t in zip(rows,temps)]
    result=[]
    library=enrich_library(library)
    for rec in library.to_dict("records"):
        mid=rec["Model ID"]; name=rec["Disease"]
        mode="Temperature + estimated wetness" if mid in DIRECT else "Provisional weather advisory" if mid in PARAMS else "Host-stage-dependent weather advisory" if mid in PROFILES else "Research / host-stage reference"
        ref=REFERENCE_NOTES.get(mid,"No implemented model for this ID.")
        def put(d,status,reason,stamp=None):
            result.append({"Model ID":mid,"Disease":name,"Key hosts":rec["Key hosts"],"Date":d,
                           "Weather screen":status,"First trigger (local)":stamp,"Reason":reason,
                           "Approach":mode,"Scouting action":rec["Scouting action"],
                           "Research source":rec["Research source"]})
        if mid in PROFILES:
            if mid in excluded:
                for d in dates: put(d,EXCLUDED,"User indicated absent host or non-susceptible stage.")
            else:
                for d,status,reason,stamp in evaluate_profile(mid,rows,temps,cues,rain,dates,set(PROFILES) if weather_only_profiles else set(confirmed_stages)):
                    put(d,status,reason,stamp)
            continue
        invalid=[k for k in PARAMS.get(mid,[]) if _filled(rec,k) is None]
        # A threshold of zero hours would trigger without any event.
        invalid += [k for k in PARAMS.get(mid,[]) if ("duration (h)" in k or k in {"Wet hours min","Rain window (h)","Threshold 1","Threshold 2"}) and (_filled(rec,k,0)<=0 or (k=="Rain window (h)" and _filled(rec,k,0)%1))]
        if mid=="APPLE_SCAB" and [_filled(rec,k) for k in PARAMS[mid]]!=[34,79]:
            invalid.append("Mills table temperature limits must remain 34 and 79°F")
        if mid=="BOXWOOD_BLIGHT" and [_filled(rec,k) for k in PARAMS[mid][:3]]!=[44,86,76]:
            invalid.append("published boxwood response must retain 44/76/86°F")
        if mid=="BOXWOOD_BLIGHT" and _filled(rec,"Threshold 1",0)>_filled(rec,"Threshold 2",0):
            invalid.append("Threshold 1 exceeds Threshold 2")
        if mid in excluded or mid not in PARAMS or invalid:
            for d in dates:
                if mid in excluded: put(d,EXCLUDED,"User indicated absent host or non-susceptible stage.")
                elif invalid: put(d,INCOMPLETE,"Check model parameters: "+", ".join(dict.fromkeys(invalid)))
                else: put(d,REFERENCE,ref)
            continue
        low=_filled(rec,"Air temp min (°F)",-100); high=_filled(rec,"Air temp max (°F)",150)
        favorable=[t is not None and low<=t<=high and t>32 for t in temps]
        known=[t is not None and bool(r["Data present"]) for t,r in zip(temps,rows)]
        wet_known=[k and c!=UNKNOWN for k,c in zip(known,cues)]
        likely=[ok and c==LIKELY for ok,c in zip(favorable,cues)]
        possible=[ok and c in {LIKELY,POSSIBLE} for ok,c in zip(favorable,cues)]
        lrun=_run(likely); prun=_run(possible)
        n=len(rows)
        signals=[None]*n; required=wet_known; default_note="Temperature and estimated wetness did not reach the working threshold during represented hours."
        if mid in {"APPLE_SCAB","BOXWOOD_BLIGHT"}:
            l=_episodes(temps,cues,mid); p=_episodes(temps,cues,mid,possible=True)
            for i,((a,b),(c,e)) in enumerate(zip(l,p)):
                if mid=="APPLE_SCAB":
                    if b is not None and a>=b:
                        signals[i]=(MET,f"{a:g} likely wet hours vs {b:.1f} required by revised Mills temperature table.")
                    elif e is not None and c>=e:
                        signals[i]=(POSS,f"Up to {c:g} wet/possible hours vs {e:.1f} required by revised Mills table.")
                else:
                    x=_filled(rec,"Threshold 1"); y=_filled(rec,"Threshold 2")
                    if a>=y:
                        signals[i]=(MET,f"{a:.1f} estimated wet degree-hours; susceptible cultivar threshold ({y:g} DH) reached. Both cultivar thresholds are met if susceptible hosts and inoculum are present.")
                    elif c>=y:
                        known_watch=(f" Likely wetting alone reaches the highly susceptible watch threshold ({a:.1f}/{x:g} DH)." if a>=x else "")
                        signals[i]=(POSS,f"Up to {c:.1f} wet degree-hours including possible wetting; the susceptible cultivar threshold ({y:g} DH) is possible, not established."+known_watch)
                    elif a>=x:
                        signals[i]=(ADVICE,f"{a:.1f} estimated wet degree-hours; highly susceptible cultivar watch threshold ({x:g} DH) reached, but the susceptible cultivar threshold ({y:g} DH) is not reached.")
                    elif c>=x:
                        signals[i]=(ADVICE,f"Up to {c:.1f} wet degree-hours including possible wetting; highly susceptible cultivar watch threshold ({x:g} DH) is possible only. The susceptible cultivar threshold ({y:g} DH) is not reached.")
        elif mid in {"ROSE_BLACK_SPOT","BOTRYTIS"}:
            h=_filled(rec,"Wet hours min")
            for i,(l,p) in enumerate(zip(lrun,prun)):
                if l>=h: signals[i]=(MET if mid=="ROSE_BLACK_SPOT" else ADVICE,f"{l} consecutive likely wet hours at {low:g}–{high:g}°F (working threshold {h:g} h).")
                elif p>=h: signals[i]=(POSS if mid=="ROSE_BLACK_SPOT" else ADVICE,f"Up to {p} likely/possible wet hours at {low:g}–{high:g}°F; wetness uncertain.")
        elif mid=="POWDERY_MILDEW":
            required=known
            h=_filled(rec,"Favorable temp duration (h)")
            for i,r in enumerate(_run(favorable)):
                if r>=h: signals[i]=(ADVICE,f"{r} consecutive hourly temperatures in {low:g}–{high:g}°F; provisional grape-derived temperature cue, not an ornamental index.")
            default_note="Favorable-temperature duration not reached; wet leaves are not required for powdery mildew."
        elif mid in {"DOWNY_MILDEW","RHIZOCTONIA_WEB_BLIGHT","PHYTOPHTHORA_AERIAL"}:
            h=_filled(rec,"RH duration (h)"); rmin=_filled(rec,"RH min (%)")
            night=mid!="PHYTOPHTHORA_AERIAL"
            required=[k and (v is not None or (night and not d)) for k,v,d in zip(known,rh,dew)]
            humid=_run([ok and v is not None and v>=rmin and (d or not night) for ok,v,d in zip(favorable,rh,dew)])
            window=int(_filled(rec,"Rain window (h)",24))
            for i,r in enumerate(humid):
                if r>=h:
                    if mid=="PHYTOPHTHORA_AERIAL" and not any(a or b for a,b in rain[max(0,i-window+1):i+1]): continue
                    signals[i]=(ADVICE,f"{r} consecutive {'evening/night ' if night else ''}hours at favorable air temperature and RH ≥{rmin:g}%"+(" with a recent rain cue." if not night else "."))
            default_note="Working temperature/humidity-duration cue not reached; not a validated ornamental infection model."
        elif mid=="GYMNOSPORANGIUM_RUST":
            h=_filled(rec,"Wet hours min"); threshold=_filled(rec,"Rain threshold (in)")
            window=int(_filled(rec,"Rain window (h)",24))
            for i,r in enumerate(prun):
                if r>=h:
                    a,b,complete=_rain_window(rows,intervals,i,window)
                    if a>=threshold or (b is not None and b>=threshold):
                        signals[i]=(ADVICE,f"{r} likely/possible wet hours in favorable band and {window} h precipitation {'at least '+format(a,'.2f') if a>=threshold else 'possibly '+format(b,'.2f')} in (working {threshold:g} in cue); inspect active juniper galls and susceptible host tissue.")
                    elif not complete:
                        signals[i]=(INCOMPLETE,"Favorable wetness cue; precipitation amount unavailable for comparison.")
        elif mid=="BACTERIAL_LEAF_SPOT":
            for i,(ok,(a,b)) in enumerate(zip(favorable,rain)):
                if ok and (a or b):
                    signals[i]=(ADVICE,f"Warm {'likely' if a else 'possible'} rain/splash cue; { _filled(rec,'Wind gust threshold (mph)'):g} mph gust criterion not assessed. Irrigation splash also matters.")
            default_note="Warm rain/splash cue not detected; no forecast gust or irrigation measurement."
        elif mid=="BACTERIAL_BLIGHT":
            frost=_filled(rec,"Frost below (°F)"); window=max(1,int(_filled(rec,"Lookback (days)",2)*24))
            for i,ok in enumerate(possible):
                if ok:
                    recent=temps[max(0,i-window):i]
                    hit=any(t is not None and t<frost for t in recent)
                    signals[i]=(ADVICE,"Cool wet/possible-wet conditions"+(f" after air temperature below {frost:g}°F in prior {window} h." if hit else "; frost injury not established."))
        elif mid=="PYTHIUM_ROOT_ROT":
            vpd=[number(r.get("VPD (kPa)")) for r in rows]; limit=_filled(rec,"VPD max (kPa)")
            required=[k and v is not None for k,v in zip(known,vpd)]
            for i,(v,(a,b),t) in enumerate(zip(vpd,rain,temps)):
                if t is not None and t>32 and v is not None and v<limit and (a or b):
                    signals[i]=(ADVICE,f"Rain cue with air VPD {v:.2f} kPa (<{limit:g}); check substrate dry-down. Media temperature and moisture unknown.")
            default_note="Low-VPD rain cue not detected; media moisture, temperature and irrigation remain unmeasured."
        elif mid=="PHYTOPHTHORA_ROOT_ROT":
            threshold=_filled(rec,"Rain threshold (in)"); window=int(_filled(rec,"Rain window (h)"))
            required=[True]*n
            for i in range(n):
                a,b,complete=_rain_window(rows,intervals,i,window)
                required[i]=complete
                if temps[i] is not None and temps[i]>32 and (a>threshold or (b is not None and b>threshold)):
                    signals[i]=(ADVICE,f"{window} h precipitation {'at least '+format(a,'.2f') if a>threshold else 'possibly '+format(b,'.2f')} in; inspect drainage and pot saturation. Soil temperature and moisture unknown; totals may include frozen precipitation.")
            default_note="Rolling precipitation cue not reached; cannot establish substrate moisture or root-rot risk."
        for d,idx in groups.items():
            if not idx:
                put(d,INCOMPLETE,"No hours in this local date."); continue
            hits=[(i,signals[i]) for i in idx if signals[i] is not None]
            incomplete=sum(not required[i] for i in idx)
            if hits:
                rank=min(ORDER[s[0]] for _,s in hits)
                i,s=next((i,s) for i,s in hits if ORDER[s[0]]==rank)
                reason=s[1]+(f" ({incomplete} hour(s) with incomplete relevant inputs.)" if incomplete else "")
                put(d,s[0],reason,rows[i]["Time"].strftime("%H:%M %Z"))
            elif incomplete:
                put(d,INCOMPLETE,f"No trigger found in available data; {incomplete} hour(s) with incomplete relevant inputs.")
            else:
                put(d,CLEAR,default_note)
    return pd.DataFrame(result)
