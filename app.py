from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import streamlit as st
import pandas as pd
from scouting import load_calendar, calendar_window
from weather import (WeatherError, lookup_zip, validate_point, nws_point,
                     nws_hourly, summarize_forecast, acis_history, nws_today_observations)
from gdd import historical_gdd, historical_total, project_gdd, forecast_hour_map, expected_hours
from forecasts import (calendar_crossings, host_filter, state_region_message,
                       regional_advisories, next_reference_threshold, infer_pnw_area, daily_regional)

from moisture_weather import iem_history, nws_precipitation
from wetness import windows, make_timeline, summarize_days, wet_episodes, UNKNOWN, LIKELY, DPD_SOURCE, SOLAR_SOURCE
from disease_library import validate_library
from disease_models import evaluate_diseases, ORDER, MET, POSS, ADVICE, INCOMPLETE, CLEAR, REFERENCE, EXCLUDED, DORMANT, STAGE_CHECK, display_status, BOXWOOD_LABELS
from research_advisories import PROFILES, STAGE_REQUIRED, enrich_library
from crop_stage import OPTIONS, AUTO, LEAFLESS, ACTIVE, MIXED, DORMANCY_STATES, estimate_stages, apply_stage_gate, ROOT_MODELS, SEASON_HISTORY_DAYS, STAGE_HISTORY_DAYS
from host_stage import (estimate_host_stages, apply_host_stages, STAGE_REQUIREMENTS, PRESENT)
from scout_report import build_report, printable_html, fmt_dates
from weather_batch import WeatherCache
from dashboard_ui import CSS, logo_uri, brand_header, metric_grid, forecast_grid, report_cards, empty_state, CHARCOAL, SAGE

BASE_PATH = Path(__file__).resolve().parent
LOGO_PATH = BASE_PATH / "dpc_logo.webp"
st.set_page_config(page_title="DPC Scout", page_icon=str(LOGO_PATH) if LOGO_PATH.is_file() else "🌿", layout="wide")
BRAND_LOGO = logo_uri(LOGO_PATH)
st.markdown(CSS, unsafe_allow_html=True)
st.markdown(brand_header(BRAND_LOGO), unsafe_allow_html=True)
st.markdown(
    """<div role="note" style="margin:8px 0 16px;padding:12px 16px;background:#F4F0E8;
    border:1px solid #BDB4A4;border-left:4px solid #C96C02;border-radius:8px;color:#272727;">
    <strong style="display:block;font-size:15px;margin-bottom:4px;">Public Beta</strong>
    <span style="font-size:14px;line-height:1.45;">DPC Scout is undergoing regional field validation.
    Forecasts are intended to guide scouting, not diagnose disease or determine pesticide applications.
    Verify actual plant development, pest presence, and symptoms locally.</span>
    </div>""", unsafe_allow_html=True
)
DATA_PATH = BASE_PATH / "scouting.xlsx"

@st.cache_data
def read_data(path: str, modified_ns: int):
    return load_calendar(path)

@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def get_zip_point(zip_code):
    return lookup_zip(zip_code)

@st.cache_data(ttl=24 * 3600, show_spinner=False)
def get_point_v3(lat, lon):
    return nws_point(lat, lon)

@st.cache_resource
def weather_cache():
    return WeatherCache(max_entries=160)

@st.cache_data(ttl=15 * 60, show_spinner=False, max_entries=128)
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

weather_tab, test_tab, regional_tab = st.tabs(["Scout", "GDD test", "Regional reference"])
with weather_tab:
    with st.expander("Growing location",expanded="_scout_loaded_location_v3" not in st.session_state):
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
            submitted = st.form_submit_button("Generate scouting report", type="primary", use_container_width=True)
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
        st.subheader(place or location_label)
        st.caption(f"{location_label} · {point['lat']:.4f}, {point['lon']:.4f} · {point['timezone']}")
        progress=st.empty()
        progress.info("Loading local forecast and seasonal temperature history…")
        loc_key=(point["lat"],point["lon"],point["timezone"],point.get("hourly_url"),point.get("stations_url"))
        cache=weather_cache()
        # Current year history remains separate from previous-year context.
        prior_start=local_today-timedelta(days=STAGE_HISTORY_DAYS)
        jobs={
            "forecast":(("forecast",loc_key),3600,nws_hourly,(point,)),
            "history":(("history",loc_key,start,end),10800,acis_history,(point["lat"],point["lon"],start,end)),
        }
        if prior_start<start:
            jobs["previous"]=(("history",loc_key,prior_start,start-timedelta(days=1)),10800,acis_history,
                              (point["lat"],point["lon"],prior_start,start-timedelta(days=1)))
        weather_values,weather_errors=cache.batch(jobs)
        hourly,updated=weather_values.get("forecast",(None,None))
        history=weather_values.get("history")
        forecast_error=weather_errors.get("forecast")
        history_error=weather_errors.get("history")
        station_error=None
        previous=weather_values.get("previous")
        stage_history=(pd.concat([previous,history],ignore_index=True) if previous is not None and history is not None
                       else previous if previous is not None else history)
        if "previous" in weather_errors:
            st.caption("Previous-year seasonal context unavailable; actual crop stage may need confirmation.")
        progress.info("Local weather received. Calculating degree days and checking today's observations…")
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
        last_day = projection.iloc[-1]["Date"]
        st.markdown(metric_grid([
            ("Today's estimated GDD 50",gdd_label(projection.iloc[0]["Projected cumulative GDD 50"]),"Modified GDD 50",True),
            ("Completed annual GDD 50",gdd_label(total),"New year starting total" if local_today==start else f"Through {end:%b %d, %Y}",False),
            ("Projected GDD 50",gdd_label(projection.iloc[-1]["Projected cumulative GDD 50"]),f"Through {last_day:%b %d, %Y}",False)
        ]),unsafe_allow_html=True)
        st.caption("Ohio State single-sine method • base 50°F • no upper cap • annual reset January 1")
        if station_error:
            st.warning(station_error)
        if total is None:
            st.warning("Historical temperature gaps prevent a complete year-to-date GDD total. Daily values can still be shown.")
        if projection.iloc[0]["Status"] == "Estimated • partial hour coverage":
            st.warning("Today's projected high/low uses at least 90% of the day's hours; missing hours may change the estimate.")
        elif pd.isna(projection.iloc[0]["Daily GDD 50"]):
            st.warning("Today's complete temperature range is not available. Same-year projected totals remain unknown until today can be estimated.")
        if local_today.year != last_day.year:
            st.caption("The seven-day window crosses the normal January 1 annual GDD reset; disease and dormancy history continue across it.")
        week_end = local_today + timedelta(days=6)
        st.caption(state_region_message(point.get("state", "")))
        milestones = calendar_crossings(events, completed, projection, local_today)
        pests = milestones[milestones["Event Type"] == "Insect / mite"]
        blooms = milestones[milestones["Event Type"] == "Bloom"]
        gaps = projection.loc[projection["Projected cumulative GDD 50"].isna(), "Date"]
        if len(gaps):
            st.warning("GDD-based milestone coverage is incomplete for " + ", ".join(d.strftime("%b %d") for d in gaps) +
                       ". An empty list does not establish low risk on those days.")
        if completed is None or (completed is not None and not completed.empty and
                                 completed.tail(8)["Cumulative GDD 50"].isna().any()):
            st.caption("Some recent historical GDD totals are unavailable; recent milestone coverage may be incomplete.")
        with st.expander("Host filter and crop stage",expanded=False):
            host_query = st.text_input("Optional host plant filter", placeholder="e.g. maple, Acer, boxwood", key="scout_host_filter",
                                       help="Literal text match to workbook host lists; not a complete host or taxonomy lookup.")
            stage_mode=st.selectbox("Outdoor deciduous crop stage",OPTIONS,
                                    key="crop_stage_"+str(point["lat"])+"_"+str(point["lon"])+"_"+local_today.isoformat(),
                                    help="Automatic uses observed cold-season history, local warmth, GDD and host-specific bloom references. No last-frost cutoff. Override based on actual tissue; evergreen and root-zone screens remain separate.")
            st.caption("Automatic is the default. The deciduous setting does not change evergreen, root-zone or insect GDD screens.")
            stage_confirmed=st.multiselect("Override with observed susceptible host stages (optional)",
                                           options=list(STAGE_REQUIREMENTS),format_func=lambda mid:STAGE_REQUIREMENTS[mid],
                                           key="additional_stage_"+str(point["lat"])+"_"+str(point["lon"])+"_"+local_today.isoformat(),
                                           help="Select only crops actually present in these stages. Specific confirmation overrides the automatic or general deciduous estimate for this report window. Overrides reset on the next local date; explicit disease exclusion takes precedence.")
            st.caption("No daily confirmation is required. Where actual tissue cannot be inferred, weather-triggered checks are listed separately under Verify host stage. To suppress an absent host or stage, use Exclude diseases in Diseases.")

        pests_filtered = host_filter(pests,host_query,"Host Plant")
        report_view, pest_view, bloom_view, disease_view, region_view, weather_detail_view = st.tabs(
            ["Daily report", "Insects & mites", "Blooms", "Diseases", "Regional", "Weather & GDD"])
        # Streamlit evaluates all tabs. Render the first tab after the shared
        # disease and regional inputs have been prepared so all views agree.
        screens = None
        timeline = None
        archive_station = None
        disease_warnings = [message for message in (forecast_error,history_error) if message]
        progress.info("GDD and calendar ready. Loading recent moisture and rainfall weather for disease scouting…")
        with report_view:
            report_pending=st.empty()
            with report_pending.container():
                st.info(f"Insect milestones identified: {len(pests_filtered)} · Bloom milestones: {len(blooms)}. Disease weather is still loading.")
                if not pests_filtered.empty:
                    st.dataframe(pests_filtered[["Milestone date","Name","Event","Day","Host Plant"]],
                                 hide_index=True,use_container_width=True)
                if not blooms.empty:
                    st.dataframe(blooms[["Milestone date","Name","Event","Day"]],
                                 hide_index=True,use_container_width=True)
        stages=estimate_stages(None,projection,local_today,stage_mode,history=stage_history,latitude=point["lat"])
        host_stages=None
        with pest_view:
            st.caption("Inspect susceptible stock near each reference milestone. These are forecasts of developmental timing, not confirmed pests or treatment recommendations.")
            if pests_filtered.empty:
                st.write("No insect or mite reference milestone matches the selected date range and host filter.")
                if not host_query and not len(gaps):
                    next_pest = next_reference_threshold(events,projection,"Insect / mite")
                    if not next_pest.empty:
                        st.caption("Next reference threshold beyond the forecast: " +
                                   ", ".join(next_pest["Name"].astype(str).unique()) +
                                   f" at {next_pest.iloc[0]['Day']:g} GDD. No date predicted.")
            else:
                view=pests_filtered[["Milestone date","Timing","Name","Latin","Event","Day","Host Plant","Local check","Timing Source","Host / Guidance Source"]].rename(
                    columns={"Name":"Pest","Latin":"Scientific name","Day":"GDD","Host Plant":"Host plants"})
                st.dataframe(view,hide_index=True,use_container_width=True,
                             column_config={"Timing Source":st.column_config.LinkColumn(display_text="Timing source"),
                                            "Host / Guidance Source":st.column_config.LinkColumn(display_text="Host source")})
        with bloom_view:
            st.caption("These bloom stages use exactly the same daily GDD totals and dates as the insect calendar. Confirm actual flowers in your growing area.")
            if blooms.empty:
                st.write("No bloom reference threshold is reached in the shown date window.")
                if not len(gaps):
                    next_bloom = next_reference_threshold(events,projection,"Bloom")
                    if not next_bloom.empty:
                        st.caption("Next reference threshold beyond the forecast: " +
                                   ", ".join(next_bloom["Name"].astype(str).unique()) +
                                   f" at {next_bloom.iloc[0]['Day']:g} GDD. No date predicted.")
            else:
                view=blooms[["Milestone date","Timing","Name","Latin","Event","Day","Timing Source"]].rename(
                    columns={"Name":"Bloom indicator","Latin":"Scientific name","Day":"GDD"})
                st.dataframe(view,hide_index=True,use_container_width=True,
                             column_config={"Timing Source":st.column_config.LinkColumn(display_text="Timing source")})
        with disease_view:
            st.subheader("Disease scouting outlook")
            st.caption("Seven-day weather-driven scouting screens. Thresholds assume susceptible hosts and pathogen presence; estimated wetness is not a leaf sensor measurement.")
            library, library_issues = validate_library(dataset["Disease Model Plan"])
            if library_issues:
                disease_warnings.append("Disease-library validation failed; no disease-specific forecast was calculated.")
                st.warning("Disease library needs review before models can be activated.")
                with st.expander("Show library validation issues"):
                    for issue in library_issues:
                        st.write(issue)
            else:
                library=enrich_library(library)
                st.success(f"{len(library)} disease library records loaded. Editable parameters passed the current structural checks.")
            hist_start, obs_end, _ = windows(point,now)
            disease_obs=None
            archive_station=None
            intervals=[]
            qpf_updated=None
            disease_jobs={
                "recent hourly history":(("iem",loc_key,hist_start,obs_end),3600,iem_history,(point,hist_start,obs_end)),
                "precipitation forecast":(("qpf",loc_key),3600,nws_precipitation,(point,)),
            }
            disease_values,disease_errors=cache.batch(disease_jobs)
            disease_obs,archive_station=disease_values.get("recent hourly history",(None,None))
            intervals,qpf_updated=disease_values.get("precipitation forecast",([],None))
            if "recent hourly history" in disease_errors:
                disease_warnings.append("Recent disease-weather history unavailable; missing hours are not treated as dry. "+disease_errors["recent hourly history"])
                st.warning(disease_errors["recent hourly history"]+" Missing history is marked unknown; the forecast remains usable.")
            if "precipitation forecast" in disease_errors:
                disease_warnings.append("Quantitative precipitation forecast unavailable; rain-based screens may be incomplete. "+disease_errors["precipitation forecast"])
                st.warning(disease_errors["precipitation forecast"]+" Only the hourly rain wording and probability are available.")
            progress.info("Weather checks complete. Evaluating host stages and building the seven-day report…")
            try:
                timeline=make_timeline(hourly,disease_obs,intervals,point,now)
            except ValueError as exc:
                timeline=None
                disease_warnings.append("Hourly disease-weather timeline could not be prepared.")
                st.warning("Disease weather could not be prepared: "+str(exc))
            if timeline is not None:
                stages=estimate_stages(timeline,projection,local_today,stage_mode,history=stage_history,latitude=point["lat"])
                host_stages=estimate_host_stages(events,completed,projection,stage_history,timeline,stages,
                                                local_today,stage_mode,stage_confirmed)
                with st.expander("Estimated host stages and supporting weather",expanded=False):
                    st.caption("Local 14-/45-/90-day temperature trends and approximate daylight support dormant or growing-season cues, including sustained cool winters with no freeze. First/full bloom use the same GDD calendar as the insect and bloom tabs. There is no measured budbreak, petal fall, leaf-drop or last-frost cutoff. Any provisional DPC buffer is identified in the evidence; use actual host stages when available.")
                    display_stages=host_stages.copy()
                    st.dataframe(display_stages,hide_index=True,use_container_width=True,
                                 column_config={"Stage evidence":st.column_config.TextColumn(width="large")})
                    st.markdown("[Dormancy physiology](https://extension.illinois.edu/blogs/over-garden-fence/2020-03-09-chilling-hours-help-break-spring-dormancy) · [Red maple flowering vs leaf-out](https://research.fs.usda.gov/silvics/red-maple) · [Apple scab host stage](https://extension.psu.edu/tree-fruit-disease-an-apple-scab-review)")
                    st.markdown("**Supporting temperature history**")
                    st.dataframe(stages,hide_index=True,use_container_width=True)
                past=timeline[timeline["Period"]=="History"]
                future=timeline[timeline["Period"]=="Forecast"]
                m1,m2,m3=st.columns(3)
                m1.metric("Recent weather hours",f"{int(past['Data present'].sum())} / {len(past)}")
                m2.metric("Forecast weather hours",f"{int(future['Data present'].sum())} / {len(future)}")
                m3.metric("Forecast hours with likely wetting",int(future["Wetness cue"].eq(LIKELY).sum()))
                if archive_station:
                    st.caption(f"History: nearby airport {archive_station['id']} ({archive_station['miles']:.1f} miles from location) via IEM routine station reports. Forecast: local NWS grid. These are not on-site nursery measurements.")
                st.caption("History covers the previous 14 calendar days and completed hours today. Forecast covers the remaining hours today and the next six local calendar dates, as available.")
                if timeline["Wetness cue"].eq(UNKNOWN).any():
                    st.caption("Unknown hours are shown separately, not treated as dry. Partial final days or recent station gaps are expected sometimes.")
                if not library_issues:
                    candidates = host_filter(library,host_query,"Key hosts")
                    if candidates.empty:
                        screens=pd.DataFrame()
                        st.info("No disease library rows match the host filter.")
                    else:
                        names = dict(zip(candidates["Model ID"],candidates["Disease"]))
                        excluded = st.multiselect("Exclude diseases (optional: host absent or no susceptible tissue)",
                                                   list(names),format_func=lambda mid:names[mid],
                                                   key="disease_excluded_"+str(point["lat"])+"_"+str(point["lon"])+"_"+str(host_query)+"_"+local_today.isoformat())
                        st.caption("Exclude only if the host or susceptible tissue is absent. Exclusions reset on the next local date. Susceptible-stage estimates are evaluated separately.")
                        raw_screens=evaluate_diseases(timeline,candidates,local_today,intervals,excluded,weather_only_profiles=True)
                        screens=apply_host_stages(raw_screens,host_stages)
                        peak=screens.groupby("Disease")["Weather screen"].agg(lambda a:min(a,key=ORDER.get))
                        a,b,c,d=st.columns(4)
                        a.metric("Threshold met this week",int((peak==MET).sum()))
                        b.metric("Possible threshold",int((peak==POSS).sum()))
                        c.metric("Watch / weather advisory",int((peak==ADVICE).sum()))
                        d.metric("Verify host stage",int((peak==STAGE_CHECK).sum()))
                        st.markdown("**Seven-day disease scouting outlook**")
                        st.caption("Threshold met = conditional weather cue, not confirmed infection. Possible threshold includes uncertain wetness. Watch / weather advisory is a scouting cue. Boxwood blight uses cultivar-specific watch and elevated-risk thresholds (defaults 56 and 160 wet degree-hours), with possible wetting distinguished. Root-zone cues are substrate-check advisories. Dormant / stage not met = susceptible tissue is estimated absent; alerts are withheld, not proof that no disease exists. Verify stage = favorable weather but uncertain crop stage. Reference only = additional model/host inputs needed.")
                        dates=sorted(screens["Date"].unique())
                        matrix=screens.pivot(index="Disease",columns="Date",values="Weather screen")
                        matrix=matrix.loc[sorted(matrix.index,key=lambda name:(ORDER[peak[name]],name))]
                        matrix=matrix.rename(columns={d:d.strftime("%a %b %d") for d in dates})
                        colors={MET:"background-color: #E7BA80; color: #272727; font-weight: 700",
                                POSS:"background-color: #F7E8D5; color: #58370D",
                                ADVICE:"background-color: #D9E3D5; color: #272727",
                                CLEAR:"background-color: #F4F0E8; color: #272727",
                                DORMANT:"background-color: #DDD6C8; color: #514C43",
                                STAGE_REQUIRED:"background-color: #F4F0E8; color: #514C43",
                                STAGE_CHECK:"background-color: #EEE4D3; color: #514C43"}
                        # Display the cultivar-specific labels, keeping peak sorting
                        # and counts tied to the same internal model statuses.
                        matrix_display=matrix.copy()
                        names_to_ids={v:k for k,v in names.items()}
                        for disease_name in matrix_display.index:
                            mid=names_to_ids[disease_name]
                            matrix_display.loc[disease_name]=matrix_display.loc[disease_name].map(lambda status:display_status(mid,status))
                        colors.update({label:colors[status] for status,label in BOXWOOD_LABELS.items()})
                        st.dataframe(matrix_display.style.map(lambda x:colors.get(x,"")),use_container_width=True)
                        st.caption("Counts show each disease’s strongest status in the seven-day window, not the number of days. Verify stage means weather reached a cue but susceptible tissue is not established. The raw weather result remains available. Today's result includes completed nearby-station hours plus the remaining forecast.")
                        with st.expander("Disease-specific trigger, host, and scouting details",expanded=True):
                            pick=st.selectbox("Disease",list(matrix.index),key="disease_detail_pick")
                            selected=screens[screens["Disease"]==pick]
                            item=candidates.loc[candidates["Disease"]==pick].iloc[0]
                            st.write("**Hosts:** "+str(item["Key hosts"]))
                            st.write("**Scouting:** "+str(item["Scouting action"]))
                            st.write("**Model limitations:** "+str(item["Model-specific rule / limitations"]))
                            st.write("**Host/environment requirements:** "+str(item["Environmental / host requirements"]))
                            st.markdown("[Research source]("+str(item["Research source"])+")")
                            if item["Model ID"]=="DOWNY_MILDEW":
                                st.markdown("[Host-specific downy mildew guidance](https://ipm.ucanr.edu/agriculture/floriculture-and-ornamental-nurseries/downy-mildew/)")
                            selected_display=selected.copy()
                            for status_col in ("Weather screen","Weather-only result"):
                                selected_display[status_col]=selected_display[status_col].map(lambda status:display_status(item["Model ID"],status))
                            st.dataframe(selected_display[["Date","Weather screen","Crop stage","First trigger (local)","Reason",
                                                   "Stage evidence","Weather-only result","Weather-only trigger (local)","Weather-only reason"]].rename(columns={"Weather screen":"Scouting status"}),
                                         hide_index=True,use_container_width=True)
                            st.caption("Weather-only result is retained for review; scouting status includes the crop-stage gate. Dormancy does not rule out cankers, bud injury, evergreen diseases, or root rot.")
                        st.caption("Apple scab uses the revised Mills wet-hour response; boxwood uses the published v3 temperature response; rose black spot uses the simplified workbook wetness band. None uses a measured leaf-wetness sensor. The remaining active cues and automated growth-stage estimates are provisional. Actual canopy density and early leaf expansion require field verification. General fungal leaf spots remain reference only.")
                st.divider()
                st.markdown("**Weather supporting the disease outlook**")
                outlook=summarize_days(timeline,local_today)
                st.markdown("**Seven-day moisture outlook**")
                cols=["Date","Period","Weather hours","Assessable hours","Est. likely wet hours","Possible wet hours",
                      "Unknown hours","Evening/night likely hours","Daytime likely hours","Longest ongoing likely run (h)","Cue"]
                st.dataframe(outlook[outlook["Date"]>=local_today][cols],hide_index=True,use_container_width=True)
                st.caption("Continuous likely wet runs carry across midnight and sunrise. The run length may include hours before the date shown. Possible wetting or slow drying is not counted as likely wet.")
                with st.expander("Recent 14 days of moisture and station rainfall"):
                    st.dataframe(outlook[outlook["Date"]<local_today],hide_index=True,use_container_width=True)
                    st.caption("Station rain sums only reported routine hourly samples; missing values stay unknown. Airport rain is not nursery rainfall and exact station accumulation intervals may differ.")
                st.markdown("**Estimated likely wet periods (history and forecast)**")
                events_wet=wet_episodes(timeline)
                if events_wet.empty:
                    st.write("No continuous likely wetting period in represented hours. Possible and missing hours remain in the daily table.")
                else:
                    st.dataframe(events_wet.tail(30),hide_index=True,use_container_width=True)
                with st.expander("NWS precipitation forecast amounts"):
                    if not intervals:
                        st.info("Quantitative precipitation forecast amounts are unavailable.")
                    else:
                        if qpf_updated:
                            st.caption("NWS grid updated: "+str(qpf_updated))
                        qpf_rows=[{"Starts (local)":v["start"].astimezone(ZoneInfo(point["timezone"])).strftime("%Y-%m-%d %H:%M %Z"),
                                   "Ends (local)":v["end"].astimezone(ZoneInfo(point["timezone"])).strftime("%Y-%m-%d %H:%M %Z"),
                                   "Duration (h)":(v["end"]-v["start"]).total_seconds()/3600,
                                   "Total forecast precipitation (in)":v["inches"]} for v in intervals if v["end"]>obs_end]
                        st.dataframe(pd.DataFrame(qpf_rows),hide_index=True,use_container_width=True,
                                     column_config={"Total forecast precipitation (in)":st.column_config.NumberColumn(format="%.3f")})
                        st.caption("Forecast accumulation amounts retain the original time interval. A 6-hour total is not six observed hourly rain values or proof of wet leaves. Precipitation may include frozen forms.")
                with st.expander("Inspect every hourly weather and wetness cue"):
                    detail=timeline.drop(columns=["UTC","Date"]).copy()
                    detail["Time"]=detail["Time"].map(lambda t:t.strftime("%Y-%m-%d %H:%M %Z"))
                    st.dataframe(detail,hide_index=True,use_container_width=True)
            with st.expander("Disease library and editable parameters"):
                st.caption("All library rows are available for review. Active rules read supported numerical parameters from scouting.xlsx. Published response tables remain fixed; reference-only values are not scored. Update the Disease Model Plan tab, retaining model IDs and column headers.")
                visible=library
                if host_query and "Key hosts" in library.columns:
                    visible=host_filter(library,host_query,"Key hosts")
                cols=[c for c in ["Disease","Key hosts","Evidence tier","Forecast approach","Development status","Research source"] if c in visible.columns]
                st.dataframe(visible[cols],hide_index=True,use_container_width=True,
                             column_config={"Research source":st.column_config.LinkColumn(display_text="Research source")})
                st.dataframe(visible,hide_index=True,use_container_width=True)
            with st.expander("Moisture estimation rules and sources"):
                st.markdown("""The evening dew window starts two hours before local sunset and ends at sunrise. The provisional dew cue requires air/dew-point separation within 3.6°F, RH ≥90%, wind ≤6 mph, and two consecutive candidate hours. Likely rain can occur at any hour; the hourly forecast rain wording and probability are used, and a single-hour measurable precipitation forecast can support the cue. Longer rainfall intervals remain uncertain about exact wetting time.

After a likely wet period, near-saturated air and limited wind may sustain a **possible** drying extension for up to two hours. These hours do not count as likely wet. Daytime rain and overnight events are never reset merely because a day changes. The published dew-point depression approach informs the starting and drying cues, but this simpler DPC screen is not the published fuzzy-logic model and is not field validated. The app cannot observe irrigation, sheltered canopy conditions, or substrate moisture.""")
                st.markdown(f"[IEM public airport weather archive](https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?help) · [NWS forecast API](https://www.weather.gov/documentation/services-web-api) · [Dew-point depression research]({DPD_SOURCE}) · [NOAA solar calculations]({SOLAR_SOURCE})")
        with region_view:
            st.caption("Regional advice is routed by state and broad season or crop stage. Source applicability remains visible; these are not GDD alerts.")
            pnw_area="Any / not specified"
            if point.get("state") in {"OR","WA","ID"}:
                automatic_area=infer_pnw_area(point.get("state",""),point.get("lon"))
                choice=st.selectbox("Pacific Northwest production area",["Automatic (approximate)","West of Cascades","Inland / east of Cascades","Any / not specified"],
                                    key="regional_pnw_area_"+str(point["lat"])+"_"+str(point["lon"]))
                pnw_area=automatic_area if choice=="Automatic (approximate)" else choice
                st.caption("Production area: "+pnw_area+". Automatic routing uses a broad coordinate band, not the precise Cascade crest; override in transition areas.")
            local=regional_advisories(dataset["Regional Scouting"],point.get("state",""),local_today,pnw_area,
                                      season_stages=stages,projection=projection)
            local=host_filter(local,host_query,"Key Host Plants")
            if local.empty:
                st.write("No regional reference rows match this state and host filter. The separate Regional reference tab contains all regional research.")
            else:
                show_all=st.checkbox("Include reference entries outside this week’s season, stage or verified production area",key="regional_show_all")
                visible=local if show_all else daily_regional(local)
                st.caption("Broad pest-specific season windows and crop-stage cues are used; routine inspections stay separate from developmental forecasts.")
                if visible.empty:
                    st.write("No regional advisory rows match this week. Expand the seasonal view to see all state-matched records.")
                else:
                    cols=["Pest","Key Host Plants","Advisory status","Timing / Trigger","Target Stage","Scouting Action","Applicability / Model Area","Research Source","Notes / Limitations"]
                    st.dataframe(visible[cols],hide_index=True,use_container_width=True,
                                 column_config={"Research Source":st.column_config.LinkColumn(display_text="Source")})
            st.caption("The 27 alternate regional GDD model records remain in research/validation status. They are not compared with the Ohio GDD 50 accumulation.")
        with report_view:
            report_pending.empty()
            progress.empty()
            if timeline is not None:
                report_hours=timeline[timeline["Date"]>=local_today]
                unknown_count=int(report_hours["Wetness cue"].eq(UNKNOWN).sum())
                if unknown_count:
                    disease_warnings.append(f"{unknown_count} hours in the seven-day window have unknown wetness cues.")
            dormant_days=stages.loc[stages["Deciduous stage"].isin(DORMANCY_STATES),"Date"].tolist()
            if dormant_days:
                stage_note="Likely dormant outdoor deciduous stock" if stage_mode==AUTO else "Grower-selected dormant woody stock"
                stage_note+=" — "+fmt_dates(dormant_days)+". Susceptible-stage gates vary by host; evergreen and root-zone checks remain separate."
            elif stage_mode==ACTIVE:
                stage_note="Grower reports green woody tissue. Blossom and early leaf-stage requirements still apply."
            elif stage_mode==MIXED:
                stage_note="Mixed or uncertain stages. Weather cues needing stage verification are shown separately."
            else:
                stage_note="Automatic host-specific growth estimates are based on local weather and the shared phenology calendar. Verify actual host development."
            if host_stages is not None:
                frozen=host_stages.loc[(host_stages["Stage eligibility"]==PRESENT) &
                    host_stages["Air freeze cue"].str.startswith("Air minimum"),"Date"].unique()
                if len(frozen):
                    stage_note+=" Air-freeze cue during estimated or confirmed susceptible growth: "+fmt_dates(frozen)+". Inspect for injury; a freeze does not reset phenology."
            report=build_report(pests=pests_filtered,blooms=blooms,screens=screens,regional=local,
                                today=local_today,projection=projection,completed=completed,
                                host_query=host_query,state_note=state_region_message(point.get("state","")),
                                additional_warnings=disease_warnings,stage_note=stage_note)
            st.caption(f"Local report • {now:%b %d, %Y %I:%M %p %Z} • {local_today:%b %d}–{week_end:%b %d, %Y}")
            st.markdown(metric_grid([
                ("Insect milestones · check now",report["now_pest_count"],"",False),
                ("Upcoming insect milestones",report["future_pest_count"],"",False),
                ("Canopy disease signals","Unavailable" if report["disease_count"] is None else report["disease_count"],"",False),
                ("Root-zone checks","Unavailable" if report["root_count"] is None else report["root_count"],"",False),
                ("Verify host stage","Unavailable" if report["stage_check_count"] is None else report["stage_check_count"],"Verification-only diseases",False),
                ("Bloom milestones",len(report["blooms"]),"",False),
            ]),unsafe_allow_html=True)
            if dormant_days:
                st.info(stage_note)
            else:
                st.caption(stage_note)
            if host_query:
                st.caption("Host filter applies to insect, disease, and regional guidance. Bloom indicators remain unfiltered as a local phenology cross-check.")
            st.caption("Weather screens are conditional on susceptible hosts and pathogen presence. Threshold met does not confirm infection; possible threshold includes uncertain wetting, and weather advisory is provisional.")
            warning_rows=report["warnings"]
            if report["screened_count"] is not None:
                st.caption(f'Model coverage: {report["screened_count"]} weather-screened · {report["stage_check_count"]} weather cues to verify host stage · {report["reference_count"]} reference only.')
            if report["model_notes"]:
                with st.expander("Model coverage and seasonal notes",expanded=False):
                    for note in report["model_notes"]:
                        st.caption(note)
            if report["disease_count"] is None:
                st.warning("Disease outlook unavailable. The report does not establish a low disease risk.")
            elif report["incomplete_count"]:
                st.caption(f"{report['incomplete_count']} disease screen(s) have incomplete weather inputs on at least one day.")
            if warning_rows:
                with st.expander("Data coverage issues",expanded=False):
                    for warning in warning_rows:
                        st.write("• "+warning)
            source_note="Daily temperatures: ACIS gridded history. Forecast: NWS hourly grid."
            if updated:
                source_note += " NWS forecast update: "+str(updated)+"."
            if archive_station:
                source_note += f" Recent hourly history: {archive_station['id']} airport ({archive_station['miles']:.1f} miles) via IEM; not on-site nursery readings."
            elif screens is not None:
                source_note += " No recent airport history confirmed."
            report_location=f"{place} · {location_label}" if place else location_label
            report_location+=f" · {point['lat']:.4f}, {point['lon']:.4f}"
            html_report=printable_html(report,report_location,now.strftime("%b %d, %Y %I:%M %p %Z"),source_note,logo_data_uri=BRAND_LOGO)
            st.download_button("Download printable scouting report",data=html_report.encode("utf-8"),
                               file_name=f"DPC_Scout_{local_today.isoformat()}.html",mime="text/html",
                               key="download_daily_report",help="Open the downloaded HTML report in your browser and print or save to PDF.")
            view_mode=st.radio("Report layout",["Scouting cards", "Table"],horizontal=True,key="scout_report_layout",
                               help="Cards wrap on narrow screens. Tables retain the full source data and can be scrolled.")
            with st.expander("Seven-day weather and GDD",expanded=False):
                st.markdown(forecast_grid(projection,local_today),unsafe_allow_html=True)
                st.caption("High/low temperatures are derived from available forecast and station hours. Missing values are shown as —. Day and annual GDD use the same underlying projection as the scouting calendar.")
            sections=[
                ("Scout now","now","No qualifying recent/estimated-today insect milestones or disease signals in the represented data."),
                ("Next six days","future","No new disease outlooks or projected insect milestones in the represented data."),
                ("Verify host stage","stage_checks","Disease outlook unavailable." if report["stage_check_count"] is None else "No weather-triggered stage verification cues in represented data."),
                ("Root-zone checks","roots","Root-zone weather checks unavailable." if report["root_count"] is None else "No root-zone weather cue in represented data."),
                ("Bloom indicators","blooms","No reference bloom threshold crossed in the represented window."),
                ("Regional guidance","regional","No matching regional guidance in this view."),
            ]
            def render_report_section(key,empty_msg):
                st.caption(report["captions"][key])
                table=report[key]
                if table.empty:
                    st.markdown(empty_state(empty_msg),unsafe_allow_html=True)
                elif view_mode=="Scouting cards":
                    st.markdown(report_cards(table,key),unsafe_allow_html=True)
                else:
                    report_columns={"Source":st.column_config.LinkColumn(display_text="Research source")}
                    for col in ("What to scout / why","Scouting action","Daily outlook"):
                        if col in table.columns:
                            report_columns[col]=st.column_config.TextColumn(width="large")
                    st.dataframe(table,hide_index=True,use_container_width=True,column_config=report_columns)
            for title,key,empty_msg in sections:
                if key=="stage_checks":
                    count=report["stage_check_count"]
                    label="Verify host stage" if count is None else f"Verify host stage ({count})"
                    with st.expander(label,expanded=False):
                        render_report_section(key,empty_msg)
                else:
                    st.subheader(title)
                    render_report_section(key,empty_msg)
            st.caption(source_note)
        with weather_detail_view:
            st.subheader("Seven-day degree-day projection")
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
                    st.line_chart(hourly.set_index("Time")[["Temperature (°F)", "Dew point (°F)"]],color=[CHARCOAL,SAGE])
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
                        st.line_chart(history.tail(60).set_index("Date")[["High (°F)", "Low (°F)"]],color=[CHARCOAL,SAGE])
                    with st.expander("View all historical days"):
                        st.dataframe(history, hide_index=True, use_container_width=True)
                    st.caption("Trace precipitation is shown as 0 inches and separately flagged.")
            st.info("Scouting forecasts are connected. Disease screens are experimental and conditional on host susceptibility, local inoculum, and estimated weather; alternate regional GDD models remain under development.")
    else:
        st.info("Enter a location and select Generate scouting report to load local weather and calculate the outlook.")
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
    st.info("Manual GDD reference check only. Compare predicted milestones with local bloom and actual pest development.")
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
    st.caption("Research guidance only. Alternate regional models are not evaluated against the shared GDD 50 calendar.")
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
