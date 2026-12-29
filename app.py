from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import streamlit as st
import pandas as pd
from scouting import load_calendar, calendar_window
from weather import (WeatherError, lookup_zip, validate_point, nws_point,
                     nws_hourly, summarize_forecast, acis_history, nws_today_observations)
from gdd import historical_gdd, historical_total, project_gdd, forecast_hour_map, expected_hours

st.set_page_config(page_title="DPC Scout", page_icon="🌿", layout="wide")
st.title("DPC Scout")
st.caption("Nursery pest & phenology reference • Step 3: automatic growing degree days")
DATA_PATH = Path(__file__).resolve().parent / "scouting.xlsx"

@st.cache_data
def read_data(path: str, modified_ns: int):
    return load_calendar(path)

@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def get_zip_point(zip_code):
    return lookup_zip(zip_code)

@st.cache_data(ttl=24 * 3600, show_spinner=False)
def get_point_v3(lat, lon):
    return nws_point(lat, lon)

@st.cache_data(ttl=60 * 60, show_spinner=False)
def get_forecast(point):
    return nws_hourly(point)

@st.cache_data(ttl=3 * 3600, show_spinner=False)
def get_history(lat, lon, start, end):
    return acis_history(lat, lon, start, end)

@st.cache_data(ttl=15 * 60, show_spinner=False)
def get_today_station(point, local_day, forecast_hour_keys):
    return nws_today_observations(point, local_day, forecast_hour_keys)

def gdd_label(value):
    return "Unavailable" if pd.isna(value) else f"{float(value):,.1f}"

try:
    dataset = read_data(str(DATA_PATH), DATA_PATH.stat().st_mtime_ns)
except (OSError, ValueError, ImportError) as exc:
    st.error(f"The scouting workbook could not be loaded: {exc}")
    st.stop()
events = dataset["Phenology_Table"]

weather_tab, test_tab, regional_tab = st.tabs(["Live weather", "GDD calendar test", "Regional reference"])
with weather_tab:
    st.subheader("Your growing location")
    st.caption("Use a ZIP-area representative point or exact nursery coordinates. Weather history currently covers the contiguous U.S.")
    entry_mode = st.radio("Location method", ["ZIP code", "Latitude & longitude"], horizontal=True)
    with st.form("scout_location_form_v3"):
        if entry_mode == "ZIP code":
            zip_code = st.text_input("ZIP code", max_chars=5, placeholder="Enter a five-digit ZIP code")
            lat = lon = None
        else:
            a, b = st.columns(2)
            lat = a.number_input("Latitude", min_value=-90.0, max_value=90.0, value=42.55, format="%.4f")
            lon = b.number_input("Longitude", min_value=-180.0, max_value=180.0, value=-88.10, format="%.4f")
            zip_code = ""
        submitted = st.form_submit_button("Load local weather", type="primary")
    if submitted:
        # Clear previous location so a failed lookup cannot display stale weather under a new location.
        st.session_state.pop("_scout_loaded_location_v3", None)
        try:
            with st.spinner("Finding the weather location..."):
                if entry_mode == "ZIP code":
                    lat, lon, source = get_zip_point(zip_code)
                    location_label = f"ZIP {zip_code.strip()} (approximate point via {source})"
                else:
                    lat, lon = validate_point(lat, lon)
                    location_label = "Entered coordinates"
                point = get_point_v3(lat, lon)
                st.session_state["_scout_loaded_location_v3"] = (point, location_label)
        except WeatherError as exc:
            st.error(str(exc))
    if "_scout_loaded_location_v3" in st.session_state:
        point, location_label = st.session_state["_scout_loaded_location_v3"]
        now = datetime.now(ZoneInfo(point["timezone"]))
        local_today = now.date()
        start = date(local_today.year, 1, 1)
        end = local_today - timedelta(days=1)
        place = ", ".join(x for x in [point["city"], point["state"]] if x)
        st.markdown(f"**{place or location_label}**")
        st.caption(f"{location_label} · {point['lat']:.4f}, {point['lon']:.4f} · {point['timezone']}")
        hourly = history = None
        updated = None
        forecast_error = history_error = station_error = None
        try:
            with st.spinner("Loading NWS hourly forecast..."):
                hourly, updated = get_forecast(point)
        except WeatherError as exc:
            forecast_error = str(exc)
        try:
            with st.spinner("Loading ACIS daily temperatures..."):
                history = get_history(point["lat"], point["lon"], start, end)
        except WeatherError as exc:
            history_error = str(exc)

        completed = historical_gdd(history) if history is not None else None
        total = historical_total(completed)
        if local_today == start:
            total = 0.0  # A genuinely empty newly started annual calendar.
        observed, station = [], None
        forecast_keys = forecast_hour_map(hourly, local_today, point["timezone"])
        if len(forecast_keys) < len(expected_hours(local_today, point["timezone"])):
            try:
                with st.spinner("Checking nearby NWS station observations for today's estimate..."):
                    observed, station = get_today_station(point, local_today, tuple(sorted(forecast_keys)))
            except WeatherError as exc:
                station_error = str(exc)
        projection = project_gdd(total, hourly, local_today, point["timezone"], observed, station)
        st.subheader("Growing degree days — Modified GDD 50")
        st.caption("Base 50°F · Ohio State single-sine calculation · no upper cap · annual total resets January 1")
        x, y, z = st.columns(3)
        x.metric(f"Through {end:%b %d, %Y}", gdd_label(total))
        if local_today == start:
            # No completed days in the new calendar year.
            x.caption("0 represents the new calendar year's starting total.")
        y.metric("Today's estimated cumulative GDD", gdd_label(projection.iloc[0]["Projected cumulative GDD 50"]))
        last_day = projection.iloc[-1]["Date"]
        z.metric(f"Projected total · {last_day:%b %d, %Y}", gdd_label(projection.iloc[-1]["Projected cumulative GDD 50"]))
        if station_error:
            st.warning(station_error)
        if total is None:
            st.warning("Historical temperature gaps prevent a complete year-to-date GDD total. Daily values can still be shown.")
        if projection.iloc[0]["Status"] == "Estimated • partial hour coverage":
            st.warning("Today's projected high/low uses at least 90% of the day's hours; missing hours may change the estimate.")
        elif pd.isna(projection.iloc[0]["Daily GDD 50"]):
            st.warning("Today's complete temperature range is not available. Same-year projected totals remain unknown until today can be estimated.")
        if local_today.year != last_day.year:
            st.info("The seven-day window crosses January 1. The cumulative GDD total restarts at zero for the new year, before adding January 1 heat.")
        st.dataframe(projection, hide_index=True, use_container_width=True,
                     column_config={"Daily GDD 50": st.column_config.NumberColumn(format="%.2f"),
                                    "Projected cumulative GDD 50": st.column_config.NumberColumn(format="%.1f")})
        st.caption("Today plus the next six calendar days. Today's estimate uses available nearby station observations and NWS forecast hours. Future partial days are not assigned a daily GDD. Full precision is retained internally.")
        if completed is not None and not completed.empty:
            with st.expander("View all completed historical GDD calculations"):
                st.dataframe(completed, hide_index=True, use_container_width=True,
                             column_config={"Daily GDD 50": st.column_config.NumberColumn(format="%.2f"),
                                            "Cumulative GDD 50": st.column_config.NumberColumn(format="%.1f")})
        st.markdown("[Ohio State GDD calculation method](https://weather.cfaes.osu.edu/gdd/glossary.asp)")
        st.divider()
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Hourly weather outlook")
            if forecast_error:
                st.error(forecast_error)
            elif hourly is not None:
                daily = summarize_forecast(hourly, point["timezone"])
                st.caption("National Weather Service · up to seven days of forecast hours")
                if updated:
                    st.caption("Forecast updated: " + str(updated))
                st.line_chart(hourly.set_index("Time")[["Temperature (°F)", "Dew point (°F)"]])
                st.dataframe(daily, hide_index=True, use_container_width=True)
                st.caption("Partial first/last days are labeled. Their temperature extrema are not full-day values.")
                with st.expander("View all forecast hours"):
                    detail = hourly.drop(columns=["UTC", "Date"]).copy()
                    detail["Time"] = detail["Time"].map(lambda dt: dt.strftime("%Y-%m-%d %H:%M %Z"))
                    st.dataframe(detail, hide_index=True, use_container_width=True)
        with c2:
            st.subheader("Year-to-date weather history")
            if history_error:
                st.error(history_error)
            elif history is not None:
                available = int(history["Temperature coverage"].eq("Available").sum())
                missing = len(history) - available
                p, q = st.columns(2)
                p.metric("Daily temperature records", f"{available} / {len(history)}")
                q.metric("Missing days", missing)
                st.caption("January 1 through yesterday · ACIS Grid 1 (~5 km)")
                if missing:
                    st.warning(f"{missing} date(s) lack a complete high/low.")
                if available:
                    st.line_chart(history.tail(60).set_index("Date")[["High (°F)", "Low (°F)"]])
                with st.expander("View all historical days"):
                    st.dataframe(history, hide_index=True, use_container_width=True)
                st.caption("Trace precipitation is shown as 0 inches and separately flagged.")
        st.info("Automatic GDD is now connected. Regional insect and disease models remain advisory until the next development stages.")
    else:
        st.info("Enter a location and select Load local weather to calculate GDD.")
    st.markdown("[NWS forecast documentation](https://www.weather.gov/documentation/services-web-api) · "
                "[ACIS historical climate data](https://www.drought.gov/data-maps-tools/gridded-climate-datasets-applied-climate-information-system-acis-nrcc-interpolated) · "
                "[Census TIGERweb](https://tigerweb.geo.census.gov/tigerwebmain/TIGERweb_geography_details.html) · [Zippopotam.us / GeoNames](https://api.zippopotam.us/)")

def show_calendar(table, include_hosts=False):
    if table.empty:
        st.info("No reference milestones fall within the selected GDD range.")
        return
    columns = ["Day", "Name", "Latin", "Event"]
    if include_hosts:
        columns.append("Host Plant")
    columns += ["Window", "Timing Source", "Host / Guidance Source"]
    display = table[columns].rename(columns={"Day": "GDD", "Name": "Common name",
                                             "Latin": "Scientific name", "Host Plant": "Host plants"})
    if not include_hosts:
        display = display.drop(columns=["Host / Guidance Source"])
    st.dataframe(display, hide_index=True, use_container_width=True,
                 column_config={"GDD": st.column_config.NumberColumn(format="%d"),
                                "Timing Source": st.column_config.LinkColumn(display_text="Timing source"),
                                "Host / Guidance Source": st.column_config.LinkColumn(display_text="Host source")})

with test_tab:
    st.info("Manual GDD reference check only. The Ohio-based calendar is not yet a locally validated forecast.")
    left, middle, right = st.columns(3)
    current = left.number_input("Current test GDD", min_value=0, max_value=10000, value=300, step=10)
    additional = middle.number_input("Additional test GDD", min_value=0, max_value=10000, value=100, step=10)
    lookback = right.number_input("Look back (GDD)", min_value=0, max_value=1000, value=50, step=10)
    window = calendar_window(events, current, additional, lookback)
    pests = window[window["Event Type"] == "Insect / mite"]
    blooms = window[window["Event Type"] == "Bloom"]
    a, b, c = st.columns(3)
    a.metric("Test GDD range", f"{current:,} → {current + additional:,}")
    b.metric("Insect / mite milestones", len(pests))
    c.metric("Bloom milestones", len(blooms))
    pest_tab, bloom_tab = st.tabs(["Insects & mites", "Bloom indicators"])
    with pest_tab:
        st.caption("Reference thresholds indicate when to scout, not that a pest is present.")
        show_calendar(pests, include_hosts=True)
    with bloom_tab:
        st.caption("Bloom milestones use the same GDD window as insects. Confirm actual local bloom.")
        show_calendar(blooms)

with regional_tab:
    st.subheader("Regional scouting reference")
    st.caption("Research guidance only. These records are not evaluated with the Ohio GDD test.")
    regional = dataset["Regional Scouting"]
    selected = st.selectbox("Browse region", ["All regions", *sorted(regional["Region"].unique())])
    if selected != "All regions":
        regional = regional[regional["Region"] == selected]
    st.dataframe(regional[["Pest", "Scientific Name", "Key Host Plants", "Applicability / Model Area",
                           "Forecast Mode", "Timing / Trigger", "Scouting Action", "Research Source"]],
                 hide_index=True, use_container_width=True,
                 column_config={"Research Source": st.column_config.LinkColumn(display_text="Research source")})
    with st.expander("Regional degree-day research (not activated)"):
        st.dataframe(dataset["Regional Models"], hide_index=True, use_container_width=True)

with st.expander("Workbook validation and model notes"):
    st.write({
        "Insect / mite milestones": int((events["Event Type"] == "Insect / mite").sum()),
        "Bloom milestones": int((events["Event Type"] == "Bloom").sum()),
        "Weed milestones": int((events["Event Type"] == "Weed").sum()),
        "Regional model records": len(dataset["Regional Models"]),
        "Regional scouting records": len(dataset["Regional Scouting"]),
        "Disease plan records": len(dataset["Disease Model Plan"]),
    })
    st.dataframe(dataset["Model Notes"], hide_index=True, use_container_width=True)
