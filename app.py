from pathlib import Path
import streamlit as st
from scouting import load_calendar, calendar_window

st.set_page_config(page_title="DPC Scout", page_icon="🌿", layout="wide")
st.title("DPC Scout")
st.caption("Nursery pest & phenology reference • Step 1: calendar test")
st.info("Enter test GDD values below. This is a reference-calendar preview, not a local weather forecast. "
        "The Ohio-based calendar is not validated for every U.S. region.")

DATA_PATH = Path(__file__).resolve().parent / "scouting.xlsx"

@st.cache_data
def read_data(path: str, modified_ns: int):
    # The modified timestamp makes workbook updates invalidate the cache.
    return load_calendar(path)

try:
    dataset = read_data(str(DATA_PATH), DATA_PATH.stat().st_mtime_ns)
except (OSError, ValueError, ImportError) as exc:
    st.error(f"The scouting workbook could not be loaded: {exc}")
    st.stop()

events = dataset["Phenology_Table"]
left, middle, right = st.columns(3)
with left:
    current = st.number_input("Current test GDD", min_value=0, max_value=10000,
                              value=300, step=10, help="Accumulated base-50°F modified-sine GDD.")
with middle:
    additional = st.number_input("Additional test GDD", min_value=0, max_value=10000,
                                 value=100, step=10, help="A test range, not a seven-day weather prediction.")
with right:
    lookback = st.number_input("Look back (GDD)", min_value=0, max_value=1000, value=50, step=10)

window = calendar_window(events, current, additional, lookback)
pests = window[window["Event Type"] == "Insect / mite"]
blooms = window[window["Event Type"] == "Bloom"]
a, b, c = st.columns(3)
a.metric("Test GDD range", f"{current:,} → {current + additional:,}")
b.metric("Insect / mite milestones", len(pests))
c.metric("Bloom milestones", len(blooms))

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

tab_pest, tab_bloom, tab_regional = st.tabs(["Insects & mites", "Bloom indicators", "Regional reference"])
with tab_pest:
    st.subheader("Scouting milestones")
    st.caption("GDD thresholds identify when to look; they do not confirm a pest is present. Inspect host plants.")
    show_calendar(pests, include_hosts=True)

with tab_bloom:
    st.subheader("Bloom indicators")
    st.caption("Bloom milestones use exactly the same GDD window as the insect calendar. Observe actual blooms to check local fit.")
    show_calendar(blooms)

with tab_regional:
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
    st.caption("Weather history, live forecasts, location handling, disease calculations and automated alerts are not connected yet.")
