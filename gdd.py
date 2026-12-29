"""Ohio State phenology-calendar single-sine GDD, Fahrenheit, base 50, no cap."""
from datetime import date, datetime, time, timedelta, timezone
import math
from zoneinfo import ZoneInfo
import pandas as pd

BASE = 50.0
SOURCE = "https://weather.cfaes.osu.edu/gdd/glossary.asp"

def _finite(value):
    try:
        v = float(value)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError):
        return None

def daily_gdd(high, low, base=BASE):
    """Integrate the positive part of a sine wave between daily high and low.

    No upper cutoff. A missing or inverted high/low is unknown, not zero.
    Ohio State example: low 40°F, high 80°F -> 12.18 GDD.
    """
    high, low, base = _finite(high), _finite(low), _finite(base)
    if high is None or low is None or base is None or low > high:
        return None
    avg = (high + low) / 2
    if high <= base:
        return 0.0
    if low >= base:
        return avg - base
    amplitude = (high - low) / 2
    theta = math.asin(max(-1.0, min(1.0, (base - avg) / amplitude)))
    return max(0.0, ((avg - base) * (math.pi / 2 - theta) + amplitude * math.cos(theta)) / math.pi)

def historical_gdd(history):
    """Calculate sequential cumulative totals; unknown days invalidate same-year totals."""
    output = history.copy().sort_values("Date").reset_index(drop=True)
    adds, totals = [], []
    running = 0.0
    previous = None
    for row in output.itertuples(index=False, name=None):
        idx = output.columns
        d = row[idx.get_loc("Date")]
        if previous is None or d.year != previous.year:
            running = 0.0 if (d.month, d.day) == (1, 1) else None
        elif d != previous + timedelta(days=1):
            running = None
        valid = row[idx.get_loc("Temperature coverage")] == "Available"
        add = daily_gdd(row[idx.get_loc("High (°F)")], row[idx.get_loc("Low (°F)")]) if valid else None
        running = running + add if running is not None and add is not None else None
        adds.append(add)
        totals.append(running)
        previous = d
    output["Daily GDD 50"] = pd.Series(adds, dtype=float)
    output["Cumulative GDD 50"] = pd.Series(totals, dtype=float)
    return output

def historical_total(history_gdd):
    if history_gdd is None:
        return None
    if history_gdd.empty:
        return 0.0  # Jan 1; no completed days in current year.
    return _finite(history_gdd.iloc[-1]["Cumulative GDD 50"])

def hour_key(value):
    """UTC hour key; preserves both fall-DST repeated local hours."""
    return pd.Timestamp(value).tz_convert("UTC").floor("h").to_pydatetime()

def expected_hours(day, tz_name):
    tz = ZoneInfo(tz_name)
    start = datetime.combine(day, time.min, tzinfo=tz).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)
    return {start + timedelta(hours=i) for i in range(int((end - start).total_seconds() / 3600))}

def forecast_hour_map(hourly, day, tz_name):
    result = {}
    if hourly is None or hourly.empty:
        return result
    expected = expected_hours(day, tz_name)
    for _, r in hourly.iterrows():
        h = hour_key(r["UTC"])
        v = _finite(r["Temperature (°F)"])
        if h in expected and v is not None:
            result[h] = [v]
    return result

def today_weather(hourly, observations, day, tz_name, station=None):
    """Estimate today's extrema from current NWS hourly forecast + nearby observations.

    Past-hour station samples override the matching forecast hour. The estimate
    is permitted only when at least 90% of local-day hours are represented.
    Never fill missing hours with fabricated temperatures.
    """
    expected = expected_hours(day, tz_name)
    data = forecast_hour_map(hourly, day, tz_name)
    obs = {}
    for record in observations or []:
        h = hour_key(record["utc"])
        v = _finite(record["temperature_f"])
        if h in expected and v is not None:
            obs.setdefault(h, []).append(v)
    data.update(obs)
    coverage = len(data)
    threshold = math.ceil(0.90 * len(expected))
    ready = coverage >= threshold
    values = [v for group in data.values() for v in group]
    source = f"NWS forecast + {station} station observations" if obs else "NWS hourly forecast"
    status = ("Estimated • full hour coverage" if coverage == len(expected) else
              "Estimated • partial hour coverage" if ready else
              "Unavailable • insufficient hour coverage")
    return {
        "high": max(values) if ready and values else None,
        "low": min(values) if ready and values else None,
        "hours": coverage, "expected": len(expected), "source": source, "status": status,
    }

def project_gdd(history_total, hourly, today, tz_name, observations=None, station=None, days=7):
    """Project today + six local calendar days; restart annual cumulative on Jan 1."""
    current_total = _finite(history_total)
    rows = []
    previous_year = today.year
    for i in range(days):
        d = today + timedelta(days=i)
        if d.year != previous_year:
            current_total = 0.0
            previous_year = d.year
        if i == 0:
            weather = today_weather(hourly, observations, d, tz_name, station)
        else:
            expected = expected_hours(d, tz_name)
            data = forecast_hour_map(hourly, d, tz_name)
            coverage = len(data)
            values = [v for group in data.values() for v in group]
            complete = coverage == len(expected)
            weather = {"high": max(values) if complete else None,
                       "low": min(values) if complete else None,
                       "hours": coverage, "expected": len(expected),
                       "source": "NWS hourly forecast",
                       "status": "Forecast • full day" if complete else "Unavailable • partial forecast day"}
        add = daily_gdd(weather["high"], weather["low"])
        current_total = current_total + add if current_total is not None and add is not None else None
        rows.append({"Date": d, "Forecast high (°F)": weather["high"], "Forecast low (°F)": weather["low"],
                     "Daily GDD 50": add, "Projected cumulative GDD 50": current_total,
                     "Hours represented": f"{weather['hours']} / {weather['expected']}",
                     "Status": weather["status"], "Weather source": weather["source"]})
    return pd.DataFrame(rows)
