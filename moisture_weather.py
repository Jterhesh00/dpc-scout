"""Additional public weather inputs; no subscription or on-site instruments.

The NWS precipitation accumulation intervals are preserved. IEM routine
ASOS/METAR samples from one nearby station approximate past hourly weather;
these are not on-site measurements or measured canopy wetness.
"""
from datetime import datetime, timedelta, timezone
from io import StringIO
import csv
import math
import re
from urllib.parse import urlencode, urlparse
import pandas as pd
from weather import WeatherError, _json, _fetch, _number, _temperature

IEM = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
MAX_STATION_MILES = 50.0

def utc_stamp(value):
    try:
        t = pd.Timestamp(value)
        if pd.isna(t) or t.tzinfo is None:
            return None
        return t.tz_convert("UTC").to_pydatetime()
    except (ValueError,TypeError,OverflowError):
        return None

def hour_key(t):
    return t.replace(minute=0,second=0,microsecond=0)

def grid_endpoint(point):
    url = urlparse(point.get("hourly_url") or "")
    if url.scheme != "https" or url.hostname != "api.weather.gov":
        raise WeatherError("NWS raw forecast grid is not available for this location.")
    match = re.fullmatch(r"/gridpoints/([A-Z]{3})/(\d+,\d+)/forecast/hourly/?",url.path)
    if not match:
        raise WeatherError("NWS did not return a recognizable forecast grid identifier.")
    return f"https://api.weather.gov/gridpoints/{match[1]}/{match[2]}"

def parse_duration(token):
    # NWS validTime is ISO-8601 with fixed day/hour/minute/second duration.
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?",token)
    if not m:
        return None
    d,h,mi,s = (float(x or 0) for x in m.groups())
    delta = timedelta(days=d,hours=h,minutes=mi,seconds=s)
    return delta if delta.total_seconds()>0 else None

def parse_qpf(payload):
    """Return raw intervals (not disaggregated). Null amounts stay missing."""
    prop = (payload.get("properties") or {}).get("quantitativePrecipitation") or {}
    unit = str(prop.get("uom") or prop.get("unitCode") or "").lower()
    multiplier = {"wmounit:mm":1/25.4,"unit:mm":1/25.4,"mm":1/25.4,
                  "wmounit:in":1,"unit:in":1,"in":1}.get(unit)
    if multiplier is None:
        raise WeatherError("NWS quantitative precipitation units were missing or unrecognized.")
    intervals = []
    for row in prop.get("values") or []:
        if not isinstance(row,dict):
            continue
        parts = str(row.get("validTime") or "").split("/")
        if len(parts)!=2:
            continue
        start = utc_stamp(parts[0])
        duration = parse_duration(parts[1])
        if start is None or duration is None:
            continue
        value = _number(row.get("value"))
        amount = value*multiplier if value is not None and value>=0 else None
        intervals.append({"start":start,"end":start+duration,"inches":amount})
    if not intervals:
        raise WeatherError("NWS returned no quantitative precipitation forecast intervals.")
    return sorted(intervals,key=lambda x:x["start"])

def nws_precipitation(point):
    payload = _json(grid_endpoint(point),"NWS quantitative precipitation forecast")
    return parse_qpf(payload), (payload.get("properties") or {}).get("updateTime")

def qpf_at(intervals,hour):
    """Only use a single interval covering the full hour; never divide rainfall."""
    matches=[v for v in intervals if v["start"]<=hour and v["end"]>=hour+timedelta(hours=1)]
    if len(matches)!=1:
        return None,None
    v=matches[0]
    return v["inches"],(v["end"]-v["start"]).total_seconds()/3600

def miles_between(lat,lon,lat2,lon2):
    p1,p2=math.radians(lat),math.radians(lat2)
    dlat=p2-p1; dlon=math.radians(lon2-lon)
    a=math.sin(dlat/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dlon/2)**2
    return 3958.76*2*math.asin(min(1,math.sqrt(a)))

def station_candidates(payload,point):
    """Nearest CONUS ICAO airport stations only. Verify coordinates in archive."""
    out=[]
    for feature in payload.get("features") or []:
        if not isinstance(feature,dict):
            continue
        props=feature.get("properties") or {}
        sid=str(props.get("stationIdentifier") or str(feature.get("id","")).rstrip("/").split("/")[-1]).upper()
        if not re.fullmatch(r"K[A-Z0-9]{3}",sid):
            continue
        coords=(feature.get("geometry") or {}).get("coordinates") or []
        if len(coords)<2:
            continue
        lon,lat=_number(coords[0]),_number(coords[1])
        if lat is None or lon is None or not (-90<=lat<=90 and -180<=lon<=180):
            continue
        distance=miles_between(point["lat"],point["lon"],lat,lon)
        if distance>MAX_STATION_MILES:
            continue
        if any(x["id"]==sid for x in out):
            continue
        out.append({"id":sid,"iem":sid[1:],"lat":lat,"lon":lon,"miles":distance})
    return sorted(out,key=lambda s:s["miles"])[:3]

def nearby_stations(point):
    url=urlparse(point.get("stations_url") or "")
    if url.scheme!="https" or url.hostname!="api.weather.gov":
        raise WeatherError("NWS nearby stations are unavailable.")
    stations=station_candidates(_json(url.geturl(),"NWS nearby airport stations"),point)
    if not stations:
        raise WeatherError("No verified airport station within 50 miles was found for recent hourly history.")
    return stations

def _valid_rh(value):
    n=_number(value)
    return n if n is not None and 0<=n<=100 else None

def _nonnegative(value):
    n=_number(value)
    return n if n is not None and n>=0 else None

def _iem_time(text):
    try:
        t=pd.Timestamp(text)
        if pd.isna(t):
            return None
        return (t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")).to_pydatetime()
    except (ValueError,TypeError,OverflowError):
        return None

def parse_iem(raw,stations,start,end):
    """Select one station; keep the most recent routine sample per UTC hour.

    Timestamp is observation time, not an exact wetness-period duration.
    One-hour rain refers to station reporting interval ending near observation.
    Missing rain is unknown; trace stays distinct from zero.
    """
    lines=[line for line in raw.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if not lines:
        raise WeatherError("IEM returned an empty airport observation archive.")
    reader=csv.DictReader(StringIO("\n".join(lines)))
    required={"station","valid","tmpf","dwpf","relh","sknt","p01i","lat","lon"}
    if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
        raise WeatherError("IEM returned an unexpected hourly archive format.")
    by_id={s["iem"]:s for s in stations}
    grouped={s["iem"]:{} for s in stations}
    for r in reader:
        sid=str(r.get("station") or "").strip().upper()
        if sid.startswith("K") and len(sid)==4:
            sid=sid[1:]
        info=by_id.get(sid)
        if info is None:
            continue
        lat,lon=_number(r.get("lat")),_number(r.get("lon"))
        # Reject an identically named station in a different network/country.
        if lat is None or lon is None or miles_between(info["lat"],info["lon"],lat,lon)>10:
            continue
        stamp=_iem_time(r.get("valid"))
        if stamp is None or not start<=stamp<end:
            continue
        h=hour_key(stamp)
        rain_text=str(r.get("p01i") or "").strip()
        rain=0.0001 if rain_text.upper()=="T" else _nonnegative(rain_text)
        wind=_nonnegative(r.get("sknt"))
        gust=_nonnegative(r.get("gust"))
        code=str(r.get("wxcodes") or "").strip().upper()
        if code in {"M","NULL","NAN","NONE","-"}:
            code=""
        entry={"UTC":h,"Observation time":stamp,"Temperature (°F)":_temperature(r.get("tmpf")),
               "Dew point (°F)":_temperature(r.get("dwpf")),"Relative humidity (%)":_valid_rh(r.get("relh")),
               "Wind (mph)":wind*1.15077945 if wind is not None else None,
               "Gust (mph)":gust*1.15077945 if gust is not None else None,
               "Station rain (in)":rain,"Weather code":code}
        prev=grouped[sid].get(h)
        if prev is None or stamp>prev["Observation time"]:
            grouped[sid][h]=entry
    def quality(st):
        return sum(all(row[k] is not None for k in ["Temperature (°F)","Dew point (°F)","Wind (mph)"])
                   for row in grouped[st["iem"]].values())
    # Favor high coverage across the requested period, then distance.
    expected=math.ceil((end-start).total_seconds()/3600)
    good=[st for st in stations if quality(st)>=.9*expected]
    best=min(good,key=lambda st:st["miles"]) if good else max(stations,key=lambda st:(quality(st),len(grouped[st["iem"]]),-st["miles"]))
    vals=grouped[best["iem"]]
    if not vals:
        raise WeatherError("No recent verified IEM observations for the nearby airports; forecast-only wetness is still available.")
    data=pd.DataFrame(sorted(vals.values(),key=lambda r:r["UTC"]))
    return data,best

def iem_history(point,start,end,stations=None):
    stations=stations or nearby_stations(point)
    params=[("station",s["iem"]) for s in stations]
    params += [("data",v) for v in ("tmpf","dwpf","relh","sknt","gust","p01i","wxcodes")]
    params += [("sts",start.isoformat()),("ets",end.isoformat()),("tz","Etc/UTC"),
               ("format","onlycomma"),("latlon","yes"),("missing","M"),("report_type","3")]
    raw=_fetch(IEM+"?"+urlencode(params),"IEM recent airport observation archive",accept="text/csv")
    try:
        decoded=raw.decode("utf-8-sig")
    except UnicodeError as exc:
        raise WeatherError("IEM returned unreadable weather observations.") from exc
    return parse_iem(decoded,stations,start,end)
