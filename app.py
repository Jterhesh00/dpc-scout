from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import streamlit as st
from scouting import load_calendar, calendar_window
from weather import (WeatherError, lookup_zip, validate_point, nws_point,
                     nws_hourly, summarize_forecast, acis_history)

st.set_page_config(page_title="DPC Scout", page_icon="🌿", layout="wide")
st.title("DPC Scout")
st.caption("Nursery pest & phenology reference • Step 2.1: live weather test")
DATA_PATH = Path(__file__).resolve().parent / "scouting.xlsx"

@st.cache_data
def read_data(path: str, modified_ns: int):
    return load_calendar(path)

@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def get_zip_point(zip_code):
    return lookup_zip(zip_code)

@st.cache_data(ttl=24 * 3600, show_spinner=False)
def get_point(lat, lon):
    return nws_point(lat, lon)

@st.cache_data(ttl=60 * 60, show_spinner=False)
def get_forecast(point):
    return nws_hourly(point)

@st.cache_data(ttl=3 * 3600, show_spinner=False)
def get_history(lat, lon, start, end):
    return acis_history(lat, lon, start, end)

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
    with st.form("scout_location_form_v2"):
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
        st.session_state.pop("_scout_loaded_location_v2", None)
        try:
            with st.spinner("Finding the weather location..."):
                if entry_mode == "ZIP code":
                    lat, lon, source = get_zip_point(zip_code)
                    location_label = f"ZIP {zip_code.strip()} (approximate point via {source})"
                else:
                    lat, lon = validate_point(lat, lon)
                    location_label = "Entered coordinates"
                point = get_point(lat, lon)
                st.session_state["_scout_loaded_location_v2"] = (point, location_label)
        except WeatherError as exc:
            st.error(str(exc))
    if "_scout_loaded_location_v2" in st.session_state:
        point, location_label = st.session_state["_scout_loaded_location_v2"]
        now = datetime.now(ZoneInfo(point["timezone"]))
        local_today = now.date()
        start = date(local_today.year, 1, 1)
        end = local_today - timedelta(days=1)
        place = ", ".join(x for x in [point["city"], point["state"]] if x)
        st.markdown(f"**{place or location_label}**")
        st.caption(f"{location_label} · {point['lat']:.4f}, {point['lon']:.4f} · {point['timezone']}")
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Hourly weather outlook")
            try:
                with st.spinner("Loading NWS hourly forecast..."):
                    hourly, updated = get_forecast(point)
                    daily = summarize_forecast(hourly, point["timezone"])
                st.caption("National Weather Service · up to seven days of forecast hours")
                if updated:
                    st.caption("Forecast updated: " + str(updated))
                st.line_chart(hourly.set_index("Time")[["Temperature (°F)", "Dew point (°F)"]])
                st.dataframe(daily, hide_index=True, use_container_width=True)
                st.caption("Partial first/last days are labeled. Their temperature extrema are not daily high/low values.")
                with st.expander("View all forecast hours"):
                    detail = hourly.drop(columns=["UTC", "Date"]).copy()
                    detail["Time"] = detail["Time"].map(lambda dt: dt.strftime("%Y-%m-%d %H:%M %Z"))
                    st.dataframe(detail, hide_index=True, use_container_width=True)
            except WeatherError as exc:
                st.error(str(exc))
        with c2:
            st.subheader("Year-to-date weather history")
            try:
                with st.spinner("Loading ACIS daily temperatures..."):
                    history = get_history(point["lat"], point["lon"], start, end)
                available = history["Temperature coverage"].eq("Available").sum()
                missing = len(history) - available
                p, q = st.columns(2)
                p.metric("Daily temperature records", f"{available} / {len(history)}")
                q.metric("Missing days", int(missing))
                st.caption(f"January 1 through yesterday · ACIS Grid 1, interpolated historical air temperatures (~5 km)")
                if missing:
                    st.warning(f"{missing} date(s) lack a complete high/low. GDD must not be calculated across missing dates without resolving them.")
                if available:
                    recent = history.tail(60)
                    st.line_chart(recent.set_index("Date")[["High (°F)", "Low (°F)"]])
                with st.expander("View all historical days"):
                    st.dataframe(history, hide_index=True, use_container_width=True)
                st.caption("Trace precipitation, where reported, is represented as 0 inches and separately flagged.")
            except WeatherError as exc:
                st.error(str(exc))
        st.info("This release verifies weather inputs only. Automatic GDD and disease risk calculations are not yet connected.")
    else:
        st.info("Enter a location and select Load local weather to verify the two weather sources.")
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
