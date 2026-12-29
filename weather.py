"""Weather inputs for DPC Scout. No API key, subscriptions, or GDD calculation."""
from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO
import json, math, re, zipfile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
import pandas as pd

CENSUS_ZCTA = ("https://www2.census.gov/geo/docs/maps-data/data/gazetteer/"
               "2025_Gazetteer/2025_Gaz_zcta_national.zip")
TIGER_ZCTA = ("https://tigerweb.geo.census.gov/arcgis/rest/services/"
              "TIGERweb/PUMA_TAD_TAZ_UGA_ZCTA/MapServer/1/query")
ZIP_FALLBACK = "https://api.zippopotam.us/us/"
ACIS = "https://data.rcc-acis.org/GridData"
NWS = "https://api.weather.gov"
# Owner can supply a contact address via environment later. Identifies this application.
USER_AGENT = "DPC-Scout/0.2 (nursery weather reference)"
TIMEOUT = 25

class WeatherError(Exception):
    """Actionable source or data error, suitable for display."""

def _fetch(url, source, *, data=None, accept="application/json"):
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = Request(url, data=data, headers=headers)
    try:
        with urlopen(req, timeout=TIMEOUT) as response:
            return response.read()
    except HTTPError as exc:
        raise WeatherError(f"{source} returned HTTP {exc.code}. Try again later.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise WeatherError(f"{source} did not respond. Try again later.") from exc

def _json(url, source, *, data=None):
    try:
        value = json.loads(_fetch(url, source, data=data))
    except (UnicodeError, ValueError) as exc:
        raise WeatherError(f"{source} returned an unreadable response.") from exc
    if not isinstance(value, dict):
        raise WeatherError(f"{source} returned an unexpected response format.")
    if value.get("error"):
        raise WeatherError(f"{source}: {value['error']}")
    return value

def _number(value):
    try:
        f = float(value)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None

def _temperature(value):
    f = _number(value)
    return f if f is not None and -150 <= f <= 160 else None

def validate_point(lat, lon):
    lat, lon = _number(lat), _number(lon)
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise WeatherError("Enter valid latitude and longitude.")
    # ACIS grid 1 historical product is contiguous US. This fast bounding
    # box is not a country/geofence test; points outside grid will return no data.
    if not (24 <= lat <= 50 and -125 <= lon <= -66):
        raise WeatherError("The initial history integration supports the contiguous United States.")
    return round(lat, 4), round(lon, 4)

def parse_gazetteer(raw):
    """Parse official Census national ZCTA Gazetteer ZIP; preserve leading zeros."""
    try:
        with zipfile.ZipFile(BytesIO(raw)) as z:
            member = next(n for n in z.namelist() if n.lower().endswith(".txt"))
            with z.open(member) as f:
                table = pd.read_csv(f, sep="\t", dtype=str, encoding="latin-1")
        table.columns = table.columns.str.strip()
        required = ["GEOID", "INTPTLAT", "INTPTLONG"]
        table = table[required].copy()
        table["GEOID"] = table["GEOID"].str.strip().str.zfill(5)
        for col in ["INTPTLAT", "INTPTLONG"]:
            table[col] = pd.to_numeric(table[col].str.strip(), errors="coerce")
        return table.dropna().drop_duplicates("GEOID").set_index("GEOID")
    except (zipfile.BadZipFile, StopIteration, ValueError, KeyError, UnicodeError) as exc:
        raise WeatherError("Census ZIP-area file could not be read. Use coordinates instead.") from exc

def download_gazetteer():
    return parse_gazetteer(_fetch(CENSUS_ZCTA, "U.S. Census Gazetteer", accept="application/zip"))

def zip_point(table, zip_code):
    code = zip_code.strip()
    if not re.fullmatch(r"\d{5}", code):
        raise WeatherError("Enter a five-digit ZIP code.")
    if code not in table.index:
        raise WeatherError("This ZIP has no Census ZIP-area match. Use latitude and longitude instead.")
    row = table.loc[code]
    return validate_point(row["INTPTLAT"], row["INTPTLONG"])

def lookup_zip(zip_code):
    """Look up a single ZIP area rather than downloading an entire Census ZIP file.

    Use the Census TIGERweb internal point; fall back to Zippopotam.us if
    the Census endpoint returns no result or is unavailable. Both are approximate
    postal-area coordinates, not property geocodes.
    """
    code = str(zip_code).strip()
    if not re.fullmatch(r"\d{5}", code):
        raise WeatherError("Enter a five-digit ZIP code.")
    params = urlencode({"where": f"GEOID='{code}'",
                        "outFields": "GEOID,INTPTLAT,INTPTLON",
                        "returnGeometry": "false", "f": "json"})
    try:
        result = _json(f"{TIGER_ZCTA}?{params}", "Census TIGERweb ZIP lookup")
        features = result.get("features") or []
        if features:
            attrs = features[0].get("attributes") or {}
            if str(attrs.get("GEOID", "")) == code:
                lat, lon = validate_point(attrs.get("INTPTLAT"), attrs.get("INTPTLON"))
                return lat, lon, "Census TIGERweb"
    except WeatherError:
        pass
    try:
        result = _json(ZIP_FALLBACK + code, "Zippopotam.us ZIP lookup")
        if str(result.get("post code", "")) == code and result.get("country abbreviation") == "US":
            for place in result.get("places") or []:
                try:
                    lat, lon = validate_point(place.get("latitude"), place.get("longitude"))
                    return lat, lon, "Zippopotam.us / GeoNames"
                except WeatherError:
                    continue
    except WeatherError:
        pass
    raise WeatherError("Neither ZIP lookup could resolve this ZIP code. Use nursery latitude and longitude instead.")

def nws_point(lat, lon):
    lat, lon = validate_point(lat, lon)
    result = _json(f"{NWS}/points/{lat:.4f},{lon:.4f}", "National Weather Service")
    props = result.get("properties", {})
    hourly_url = props.get("forecastHourly")
    parsed = urlparse(hourly_url or "")
    if parsed.scheme != "https" or parsed.hostname != "api.weather.gov":
        raise WeatherError("NWS did not provide a valid land-based hourly forecast for this point.")
    tz = props.get("timeZone")
    try:
        ZoneInfo(tz)
    except (TypeError, KeyError, ValueError) as exc:
        raise WeatherError("NWS did not provide a usable local time zone.") from exc
    rel = props.get("relativeLocation", {}).get("properties", {})
    return {"lat": lat, "lon": lon, "city": rel.get("city", ""),
            "state": rel.get("state", ""), "timezone": tz,
            "hourly_url": hourly_url, "grid": props.get("gridId", ""),
            "stations_url": props.get("observationStations")}

def _quantity(obj):
    return _number(obj.get("value")) if isinstance(obj, dict) else None

def _fahrenheit(value, unit):
    value = _number(value)
    if value is None:
        return None
    if unit in ("F", "wmoUnit:degF", "unit:degF"):
        return _temperature(value)
    if unit in ("C", "wmoUnit:degC", "unit:degC"):
        return _temperature(value * 9 / 5 + 32)
    return None

def parse_hourly(result, tz_name):
    """Parse hourly data in local time, preserving missing values and DST hours."""
    tz = ZoneInfo(tz_name)
    records = []
    for period in result.get("properties", {}).get("periods", []):
        try:
            start = datetime.fromisoformat(period["startTime"])
            if start.tzinfo is None:
                continue
            start = start.astimezone(tz)
        except (KeyError, ValueError, TypeError):
            continue
        dew = period.get("dewpoint") or {}
        rh = _quantity(period.get("relativeHumidity"))
        pop = _quantity(period.get("probabilityOfPrecipitation"))
        if rh is not None and not 0 <= rh <= 100:
            rh = None
        if pop is not None and not 0 <= pop <= 100:
            pop = None
        records.append({
            "Time": start, "Date": start.date(),
            "Temperature (°F)": _fahrenheit(period.get("temperature"), period.get("temperatureUnit")),
            "Dew point (°F)": _fahrenheit(dew.get("value"), dew.get("unitCode")),
            "Relative humidity (%)": rh, "Chance of precipitation (%)": pop,
            "Wind": period.get("windSpeed"), "Conditions": period.get("shortForecast"),
            "UTC": start.astimezone(timezone.utc)
        })
    if not records:
        raise WeatherError("NWS returned no usable hourly forecasts.")
    table = pd.DataFrame(records).drop_duplicates("UTC").sort_values("UTC").reset_index(drop=True)
    return table

def nws_hourly(point):
    data = _json(point["hourly_url"], "NWS hourly forecast")
    return parse_hourly(data, point["timezone"]), data.get("properties", {}).get("updated")

def summarize_forecast(hourly, tz_name):
    """Daily extrema from available forecast hours; mark incomplete days."""
    tz = ZoneInfo(tz_name)
    rows = []
    for d, group in hourly.groupby("Date", sort=True):
        start = datetime.combine(d, time.min, tzinfo=tz).astimezone(timezone.utc)
        end = datetime.combine(d + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)
        expected = int((end - start).total_seconds() / 3600)
        valid = group["Temperature (°F)"].dropna()
        # Require complete unique hour coverage and valid values for true daily extrema.
        complete = len(group) == expected and len(valid) == expected
        rows.append({"Date": d, "High from forecast hours (°F)": valid.max() if len(valid) else None,
                     "Low from forecast hours (°F)": valid.min() if len(valid) else None,
                     "Forecast hours": len(group), "Expected hours": expected,
                     "Coverage": "Full day" if complete else "Partial day / incomplete"})
    return pd.DataFrame(rows)

def parse_history(result, start, end):
    """Return one row for every requested date; do not fill unknown temperatures."""
    if "data" not in result or not isinstance(result["data"], list):
        raise WeatherError("ACIS did not return daily historical data.")
    parsed = {}
    for row in result["data"]:
        if not isinstance(row, list) or len(row) < 3:
            continue
        try:
            d = date.fromisoformat(row[0])
        except (ValueError, TypeError):
            continue
        high, low = _temperature(row[1]), _temperature(row[2])
        if high is not None and low is not None and low > high:
            high = low = None
        precipitation = row[3] if len(row) > 3 else None
        trace = isinstance(precipitation, str) and precipitation.strip().upper() == "T"
        prcp = 0.0 if trace else _number(precipitation)
        if prcp is not None and prcp < 0:
            prcp = None
        parsed[d] = (high, low, prcp, trace)
    rows = []
    day = start
    while day <= end:
        high, low, prcp, trace = parsed.get(day, (None, None, None, False))
        rows.append({"Date": day, "High (°F)": high, "Low (°F)": low,
                     "Precipitation (in)": prcp, "Trace precipitation": trace,
                     "Temperature coverage": "Available" if high is not None and low is not None else "Missing / incomplete"})
        day += timedelta(days=1)
    return pd.DataFrame(rows, columns=["Date", "High (°F)", "Low (°F)", "Precipitation (in)",
                                       "Trace precipitation", "Temperature coverage"])

def acis_history(lat, lon, start, end):
    lat, lon = validate_point(lat, lon)
    if start > end:
        return parse_history({"data": []}, start, end)
    params = {"loc": f"{lon:.4f},{lat:.4f}", "grid": "1",
              "sdate": start.isoformat(), "edate": end.isoformat(),
              "elems": [{"name": "maxt", "units": "degreeF"},
                        {"name": "mint", "units": "degreeF"},
                        {"name": "pcpn", "units": "inch"}]}
    encoded = urlencode({"params": json.dumps(params)}).encode("utf-8")
    result = _json(ACIS, "ACIS historical climate data", data=encoded)
    return parse_history(result, start, end)


def parse_observations(response, start, end):
    """Parse valid hourly/subhourly observations within requested UTC interval."""
    out = []
    for feature in response.get("features") or []:
        properties = feature.get("properties") or {}
        q = properties.get("temperature") or {}
        temp = _fahrenheit(q.get("value"), q.get("unitCode"))
        if temp is None:
            continue
        try:
            stamp = datetime.fromisoformat(properties["timestamp"])
            if stamp.tzinfo is None:
                continue
            stamp = stamp.astimezone(timezone.utc)
        except (KeyError, ValueError, TypeError):
            continue
        if start <= stamp <= end:
            out.append({"utc": stamp, "temperature_f": temp})
    return out

def nws_today_observations(point, local_day, forecast_hour_keys):
    """Try nearest stations, selecting one station with best missing-hour coverage.

    Do not stitch measurements from multiple sites together. NWS data is public
    but station temperature quality and coverage vary by location.
    """
    tz = ZoneInfo(point["timezone"])
    start = datetime.combine(local_day, time.min, tzinfo=tz).astimezone(timezone.utc)
    end = min(datetime.now(timezone.utc),
              datetime.combine(local_day + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc))
    if end <= start:
        return [], None
    endpoint = point.get("stations_url")
    parsed = urlparse(endpoint or "")
    if parsed.scheme != "https" or parsed.hostname != "api.weather.gov":
        raise WeatherError("NWS did not supply a nearby-station lookup for this location.")
    result = _json(endpoint, "NWS nearby stations")
    station_ids = []
    for entry in result.get("features") or []:
        props = entry.get("properties") or {}
        station = props.get("stationIdentifier")
        if not station:
            station = str(entry.get("id", "")).rstrip("/").split("/")[-1]
        if station and re.fullmatch(r"[A-Za-z0-9_-]+", station):
            station_ids.append(station)
    if not station_ids:
        for item in result.get("observationStations") or []:
            sid = str(item).rstrip("/").split("/")[-1]
            if re.fullmatch(r"[A-Za-z0-9_-]+", sid):
                station_ids.append(sid)
    params = urlencode({"start": start.isoformat(), "end": end.isoformat(), "limit": 500})
    best, best_id, best_count = [], None, -1
    had_response = False
    forecast_keys = set(forecast_hour_keys)
    needed = {start + timedelta(hours=i) for i in range(math.ceil((end-start).total_seconds()/3600))}
    needed -= forecast_keys
    for sid in list(dict.fromkeys(station_ids))[:3]:
        try:
            obs = parse_observations(_json(f"{NWS}/stations/{sid}/observations?{params}",
                                           "NWS station " + sid), start, end)
            had_response = True
        except WeatherError:
            continue
        observed_keys = {r["utc"].replace(minute=0, second=0, microsecond=0) for r in obs}
        count = len(observed_keys & needed)
        if count > best_count:
            best, best_id, best_count = obs, sid, count
        if needed <= observed_keys:
            break
    if not had_response:
        raise WeatherError("No nearby NWS station observation feed responded. Today's GDD may remain unavailable.")
    return best, best_id
