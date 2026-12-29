"""24-hour weather-based wetness screening. Provisional, not measured wetness.

Published DPD onset/dry-off concepts (2.0/3.8 C) are used as cues with
explicit provisional DPC humidity/wind/time rules. This is not the
published CART/FLLW algorithm. Daytime rain is retained and wet episodes
can cross midnight/sunrise. Uncertain and missing hours never count as
confirmed dry or likely wet.
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
import calendar
import math
import re
import pandas as pd
from moisture_weather import qpf_at, utc_stamp, hour_key
from weather import _number

SOLAR_SOURCE="https://gml.noaa.gov/grad/solcalc/solareqns.PDF"
DPD_SOURCE="https://www.scielo.br/scielo.php?pid=S0103-90162008000700004&script=sci_arttext"
WETNESS_PUBLISHED="https://pubmed.ncbi.nlm.nih.gov/30823317/"
DP_ONSET=3.6   # F difference = 2.0 C
DP_DRYOFF=6.84 # F difference = 3.8 C
DEW_RH=90.0
DEW_WIND=6.0
CARRY_RH=80.0
CARRY_WIND=8.0
CARRY_HOURS=2
RAIN_POP=60.0
RAIN_CUE_IN=0.01
HISTORY_DAYS=14
FORECAST_DAYS=7
LIKELY="Likely wetting"
POSSIBLE="Possible wetting / drying"
NO_CUE="No strong wetting cue"
UNKNOWN="Unknown"
FROZEN="Frozen / no liquid cue"

def solar_times(day,lat,lon,tz_name):
    tz=ZoneInfo(tz_name)
    g=2*math.pi/(366 if calendar.isleap(day.year) else 365)*(day.timetuple().tm_yday-1)
    eq=229.18*(.000075+.001868*math.cos(g)-.032077*math.sin(g)-.014615*math.cos(2*g)-.040849*math.sin(2*g))
    decl=.006918-.399912*math.cos(g)+.070257*math.sin(g)-.006758*math.cos(2*g)+.000907*math.sin(2*g)-.002697*math.cos(3*g)+.00148*math.sin(3*g)
    phi=math.radians(lat)
    a=math.cos(math.radians(90.833))/(math.cos(phi)*math.cos(decl))-math.tan(phi)*math.tan(decl)
    if not -1<=a<=1:
        raise ValueError("No ordinary sunrise/sunset for location.")
    ha=math.degrees(math.acos(a))
    noon=720-4*lon-eq
    base=datetime.combine(day,time.min,tzinfo=timezone.utc)
    return tuple((base+timedelta(minutes=noon+sign*4*ha)).astimezone(tz) for sign in (-1,1))

def windows(point, now, history_days=HISTORY_DAYS, forecast_days=FORECAST_DAYS):
    tz=ZoneInfo(point["timezone"])
    local_day=now.astimezone(tz).date()
    start=datetime.combine(local_day-timedelta(days=history_days),time.min,tzinfo=tz).astimezone(timezone.utc)
    end=datetime.combine(local_day+timedelta(days=forecast_days),time.min,tzinfo=tz).astimezone(timezone.utc)
    current=hour_key(now.astimezone(timezone.utc))
    return start,current,end

def rh_from_dew(t,dew):
    if t is None or dew is None or dew>t+1:
        return None
    tc=(t-32)*5/9; dc=(dew-32)*5/9
    if tc<=-230 or dc<=-230:
        return None
    return min(100.0,max(0.0,100*math.exp(17.27*dc/(dc+237.3)-17.27*tc/(tc+237.3))))

def vapor_pressure_deficit(t,rh):
    if t is None or rh is None or not 0<=rh<=100:
        return None
    tc=(t-32)*5/9
    if tc<=-230:
        return None
    return .6108*math.exp(17.27*tc/(tc+237.3))*(1-rh/100)

def wind_upper(text):
    if not isinstance(text,str):
        return None
    if text.strip().lower()=="calm":
        return 0.0
    if "mph" not in text.lower():
        return None
    vals=re.findall(r"\d+(?:\.\d+)?",text)
    return max(map(float,vals)) if vals else None

def _rowmap(table):
    if table is None or table.empty:
        return {}
    result={}
    for _,r in table.iterrows():
        stamp=utc_stamp(r.get("UTC"))
        if stamp is not None:
            result[hour_key(stamp)]=r
    return result

def _finite(val,lower=None,upper=None):
    n=_number(val)
    if n is None or (lower is not None and n<lower) or (upper is not None and n>upper):
        return None
    return n

def _rain_flags(r):
    """Liquid candidates from forecast wording or observed station code."""
    source=r["Source"]
    text=r["Conditions"].lower()
    if source=="Observed station":
        raw=text.upper()
        # METAR rain/drizzle codes can be prefixed by intensity and descriptors.
        frozen=any(x in raw for x in ("FZ","SN","PL","SG","IC","GR","GS"))
        liquid=("RA" in raw or "DZ" in raw) and not frozen
        precip=_finite(r["Station rain (in)"],0)
        if liquid:
            return True,False,"Station reports rain/drizzle"
        if frozen:
            return False,False,"Station reports frozen/mixed precipitation"
        if precip is not None and precip>=RAIN_CUE_IN:
            return True,False,"Measurable station precipitation; liquid inferred"
        if precip is not None and precip>0:
            return False,True,"Trace station precipitation"
        if precip is None:
            return False,False,"Station rainfall unreported"
        return False,False,"No reported rain cue"
    frozen=bool(re.search(r"\b(snow|sleet|freezing|ice|wintry|hail)\b",text))
    liquid=bool(re.search(r"\b(rain|showers?|drizzle|thunderstorms?)\b",text)) and not frozen
    pop=_finite(r["POP (%)"],0,100)
    qpf=_finite(r["QPF interval (in)"],0)
    duration=_finite(r["QPF interval (h)"],0)
    if frozen:
        return False,False,"Frozen/mixed precipitation forecast"
    if liquid and pop is not None and pop>=RAIN_POP:
        return True,False,"Likely forecast rain/drizzle"
    if qpf is not None and qpf>=RAIN_CUE_IN and duration==1 and (liquid or (pop is not None and pop>=50)):
        return True,False,"One-hour QPF and rain cue"
    if liquid or (pop is not None and pop>=RAIN_POP) or (qpf is not None and qpf>=RAIN_CUE_IN):
        return False,True,"Rain possible; timing/phase not established"
    return False,False,"No forecast rain cue"

def make_timeline(hourly, observations, qpf, point, now, history_days=HISTORY_DAYS, forecast_days=FORECAST_DAYS):
    """UTC timeline across midnight and DST, with no fill for missing hours."""
    start,cut,end=windows(point,now,history_days,forecast_days)
    tz=ZoneInfo(point["timezone"])
    hist,fcst=_rowmap(observations),_rowmap(hourly)
    sun={}
    rows=[]
    for i in range(int((end-start).total_seconds()//3600)):
        h=start+timedelta(hours=i)
        midpoint=(h+timedelta(minutes=30)).astimezone(tz)
        local=h.astimezone(tz)
        day=midpoint.date()
        if day not in sun:
            rise,set_=solar_times(day,point["lat"],point["lon"],point["timezone"])
            sun[day]=(rise,set_)
        rise,set_=sun[day]
        evening=midpoint<rise or midpoint>=set_-timedelta(hours=2)
        morning=rise<=midpoint<rise+timedelta(hours=2)
        past=h<cut
        raw=(hist if past else fcst).get(h)
        source=("Observed station" if past else "NWS forecast") if raw is not None else ("Missing history" if past else "Missing forecast")
        amount,duration=qpf_at(qpf or [],h) if not past else (None,None)
        t=_finite(raw.get("Temperature (°F)"),-150,160) if raw is not None else None
        dew=_finite(raw.get("Dew point (°F)"),-150,160) if raw is not None else None
        rh=_finite(raw.get("Relative humidity (%)"),0,100) if raw is not None else None
        rh_source="Reported"
        if rh is None:
            rh=rh_from_dew(t,dew)
            rh_source="Calculated" if rh is not None else "Unavailable"
        wind=(_finite(raw.get("Wind (mph)"),0) if past else wind_upper(raw.get("Wind"))) if raw is not None else None
        spread=t-dew if t is not None and dew is not None and dew<=t+1 else None
        condition=raw.get("Weather code" if past else "Conditions") if raw is not None else None
        rows.append({"UTC":h,"Time":local,"Date":local.date(),"Source":source,"Period":"History" if past else "Forecast",
                     "Data present":raw is not None,"Dew window":evening,"Morning transition":morning,
                     "Temperature (°F)":t,"Dew point (°F)":dew,"Dew spread (°F)":spread,
                     "RH (%)":rh,"RH source":rh_source,"Wind (mph)":wind,"VPD (kPa)":vapor_pressure_deficit(t,rh),
                     "Station rain (in)":_finite(raw.get("Station rain (in)"),0) if past and raw is not None else None,
                     "POP (%)":_finite(raw.get("Chance of precipitation (%)"),0,100) if not past and raw is not None else None,
                     "QPF interval (in)":amount,"QPF interval (h)":duration,
                     "Conditions":condition if isinstance(condition,str) else "",
                     "Sunrise":rise.strftime("%H:%M"),"Sunset":set_.strftime("%H:%M")})
    return classify_timeline(pd.DataFrame(rows))

def classify_timeline(data):
    """Stateful estimate: rain all day; two consecutive dew cues to start;
    short possible carry-over after wetting, including sunrise/day changes."""
    result=data.copy()
    preliminary=[]
    for _,row in result.iterrows():
        r=row.to_dict()
        t=_finite(r["Temperature (°F)"])
        rh=_finite(r["RH (%)"],0,100); dp=_finite(r["Dew spread (°F)"]); w=_finite(r["Wind (mph)"],0)
        if not r["Data present"] or t is None:
            preliminary.append((UNKNOWN,"Weather hour missing/incomplete",False))
            continue
        if t<=32:
            preliminary.append((FROZEN,"Air temperature at/below freezing",False))
            continue
        rain,possible_rain,reason=_rain_flags(r)
        dew_candidate=bool(r["Dew window"] and rh is not None and dp is not None and w is not None
                          and rh>=DEW_RH and -1<=dp<=DP_ONSET and w<=DEW_WIND)
        if rain:
            preliminary.append((LIKELY,reason,dew_candidate))
        elif dew_candidate:
            preliminary.append((POSSIBLE,"Isolated possible dew",True))
        elif possible_rain:
            preliminary.append((POSSIBLE,reason,False))
        elif rh is None or dp is None or w is None:
            preliminary.append((UNKNOWN,"Humidity/dew-point/wind input missing",False))
        elif r["Source"]=="Observed station" and _finite(r["Station rain (in)"],0) is None and not r["Conditions"]:
            preliminary.append((UNKNOWN,"Station rainfall/weather code unavailable",False))
        elif r["Source"]=="NWS forecast" and not r["Conditions"] and _finite(r["POP (%)"],0,100) is None:
            preliminary.append((UNKNOWN,"Forecast precipitation fields unavailable",False))
        elif (rh>=90 or (-1<=dp<=DP_ONSET)) and (r["Dew window"] or r["Morning transition"]):
            preliminary.append((POSSIBLE,"Near saturation; dew not established",False))
        else:
            preliminary.append((NO_CUE,"No strong rain/dew signal",False))
    cues=[]
    for i,(state,reason,dew) in enumerate(preliminary):
        if dew and (i>0 and preliminary[i-1][2] or i+1<len(preliminary) and preliminary[i+1][2]):
            if state!=LIKELY:
                state,reason=LIKELY,"Persistent evening/overnight dew cue"
        cues.append((state,reason))
    out=[]
    carry=0
    run=0
    for i,(state,reason) in enumerate(cues):
        row=result.iloc[i]
        rh=_finite(row["RH (%)"],0,100); dp=_finite(row["Dew spread (°F)"]); w=_finite(row["Wind (mph)"],0)
        if state==LIKELY:
            carry=CARRY_HOURS
            run+=1
        elif state in {UNKNOWN,FROZEN}:
            carry=0
            run=0
        else:
            run=0
            # Slow drying after a wet cue remains POSSIBLE, not confirmed wet.
            if carry>0 and rh is not None and dp is not None and w is not None and rh>=CARRY_RH and -1<=dp<=DP_DRYOFF and w<=CARRY_WIND:
                if state!=POSSIBLE:
                    state,reason=POSSIBLE,"Possible lingering wetness / slow drying"
                carry-=1
            else:
                carry=0
        out.append((state,reason,run))
    result["Wetness cue"]=[x[0] for x in out]
    result["Reason"]=[x[1] for x in out]
    result["Likely wet run (h)"]=[x[2] for x in out]
    return result

def summarize_days(timeline,today):
    rows=[]
    for d,g in timeline.groupby("Date",sort=True):
        present=int(g["Data present"].sum())
        unknown=int(g["Wetness cue"].eq(UNKNOWN).sum())
        likely=int(g["Wetness cue"].eq(LIKELY).sum())
        possible=int(g["Wetness cue"].eq(POSSIBLE).sum())
        evening=int((g["Wetness cue"].eq(LIKELY)&g["Dew window"]).sum())
        daylight=likely-evening
        status=("Likely wetting cue" if likely else "Incomplete moisture picture" if unknown
                else "Possible wetting cue" if possible else "No strong wetting cue")
        obs=g[g["Period"]=="History"]
        rain=obs["Station rain (in)"].dropna()
        rows.append({"Date":d,"Period":"History" if d<today else "Today (mixed)" if d==today else "Forecast",
                     "Weather hours":f"{present}/{len(g)}","Assessable hours":f"{len(g)-unknown}/{len(g)}",
                     "Est. likely wet hours":likely if unknown<len(g) else None,
                     "Possible wet hours":possible if unknown<len(g) else None,
                     "Unknown hours":unknown,"Evening/night likely hours":evening if unknown<len(g) else None,
                     "Daytime likely hours":daylight if unknown<len(g) else None,
                     "Longest ongoing likely run (h)":int(g["Likely wet run (h)"].max()) if unknown<len(g) else None,
                     "Station rain (in; reported hours)":round(float(rain.sum()),3) if len(rain) else None,
                     "Station rain hours":f"{len(rain)}/{len(obs)}" if len(obs) else "—",
                     "Cue":status})
    return pd.DataFrame(rows)

def wet_episodes(timeline):
    """One period per consecutive likely wet run, independent of date/sunrise."""
    rows=[]
    begin=None
    current=[]
    for _,r in timeline.iterrows():
        if r["Wetness cue"]==LIKELY:
            if begin is None:
                begin=r["UTC"]
            current.append(r)
        elif begin is not None:
            rows.append(_episode(current))
            begin=None
            current=[]
    if current:
        rows.append(_episode(current))
    return pd.DataFrame(rows,columns=["Start (local)","End (local)","Likely wet hours","Mean temperature (°F)","Daytime hours","Station hours","Forecast hours"])
def _episode(current):
    temps=[float(r["Temperature (°F)"]) for r in current]
    last=current[-1]["UTC"]+timedelta(hours=1)
    return {"Start (local)":current[0]["Time"],"End (local)":last.astimezone(current[-1]["Time"].tzinfo),
            "Likely wet hours":len(current),"Mean temperature (°F)":round(sum(temps)/len(temps),1),
            "Daytime hours":sum(not r["Dew window"] for r in current),
            "Station hours":sum(r["Source"]=="Observed station" for r in current),
            "Forecast hours":sum(r["Source"]=="NWS forecast" for r in current)}
