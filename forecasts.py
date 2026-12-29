"""Date-based scouting milestones and regional advisory routing.

All Ohio phenology thresholds use the same annual GDD 50 timeline. The
regional research models are deliberately not evaluated against this timeline.
"""
from datetime import timedelta
import math
import pandas as pd

MIDWEST = {"OH","IN","IL","MI","WI","IA","MN","MO"}
SOUTHEAST = {"AL","AR","FL","GA","KY","LA","MS","NC","SC","TN","VA","WV","TX","OK"}
GULF = {"FL","AL","MS","LA","TX"}
APPALACHIA = {"AL","GA","KY","NC","SC","TN","VA","WV"}
GEOGRAPHIC_CHECK = {"spotted lanternfly","asian longhorned beetle","emerald ash borer",
                    "spongy moth (formerly gypsy moth)","japanese beetle","potato leafhopper"}

# Broad, deliberately conservative month windows derived from the workbook
# wording. The original timing/trigger and applicability are always displayed.
# Month buckets are advisory scheduling aids, not calibrated phenology.
SEASONAL_MONTHS = {
    ("Pacific Northwest","Azalea Lace Bug"): {5,6,7,8,9},
    ("Pacific Northwest","Black Vine Weevil"): {3,4,5,6,9,10,11},
    ("Pacific Northwest","Strawberry Root Weevil"): {6,7},
    ("Pacific Northwest","Obscure Root Weevil"): {5,6,7,8,9},
    ("Pacific Northwest","Rough Strawberry Root Weevil"): {5,6,7,8,9},
    ("Pacific Northwest","Pacific Flatheaded Borer"): {5,6,7,8},
    ("Pacific Northwest","Cypress Tip Moth"): {2,3,4,5,6},
    ("Pacific Northwest","Spruce Aphid"): {2,3,4},
    ("Pacific Northwest","Silverspotted Tiger Moth"): {9,10,11,12,1,2,3,4,5,6},
    ("Pacific Northwest","Rhododendron Bud Moth"): {3,4,5,6,7,8,9,10,11},
    ("Pacific Northwest","San Jose Scale"): {12,1,2,3,4,5,6,7,8},
    ("South / Southeast","Flatheaded Appletree Borer"): {3,4,5,6,7,8},
    ("South / Southeast","Redheaded Flea Beetle"): {3,4,5,6,7,8,9},
    ("South / Southeast","Crapemyrtle Bark Scale"): {3,4,5,6,7,8,9,10,11},
    ("South / Southeast","Southern Red Mite"): {3,4,5,9,10,11},
    ("South / Southeast","Gloomy Scale"): {5,6},
    ("South / Southeast","Oak Lecanium"): {4,5},
    ("South / Southeast","Cottony Camellia Scale"): {5,6},
    ("South / Southeast","Indian Wax Scale"): {6},
    ("South / Southeast","Florida Wax Scale"): {5,6},
    ("South / Southeast","False Oleander Scale"): {4,5},
    ("South / Southeast","Obscure Scale"): {7,12,1,2},
    ("South / Southeast","Calico Scale"): {4,5},
    ("South / Southeast","Magnolia Scale"): {8,9},
    ("South / Southeast","Azalea Bark Scale"): {6,7},
    ("South / Southeast","Cottony Maple Scale"): {6,7},
    ("South / Southeast","Euonymus Scale"): {5,6,7,8,9},
}

def _v(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None

def yearly_timeline(completed, projection):
    """Combine completed history and forecast using the same GDD calculation."""
    parts=[]
    if completed is not None and not completed.empty:
        past = completed[["Date","Cumulative GDD 50"]].rename(columns={"Cumulative GDD 50":"Annual GDD"})
        past = past.assign(Kind="Completed")
        parts.append(past)
    if projection is not None and not projection.empty:
        future = projection[["Date","Projected cumulative GDD 50"]].rename(columns={"Projected cumulative GDD 50":"Annual GDD"})
        future = future.assign(Kind="Projected")
        parts.append(future)
    if not parts:
        return pd.DataFrame(columns=["Date","Annual GDD","Kind"])
    return pd.concat(parts, ignore_index=True).drop_duplicates("Date",keep="first").sort_values("Date").reset_index(drop=True)

def calendar_crossings(events, completed, projection, today, lookback=7):
    """Find genuine first threshold crossings on known, consecutive annual totals.

    Missing totals never trigger a milestone. A January 1 total has a known
    zero previous base, independent of the preceding year. No stale alerts if
    cold weather stalls GDD after a milestone was crossed months earlier.
    """
    timeline = yearly_timeline(completed, projection)
    out=[]
    last_date=None
    previous=None
    first = today-timedelta(days=lookback)
    last = today+timedelta(days=6)
    fields=["Name","Latin","Event","Day","Host Plant","Event Type","Timing Source","Host / Guidance Source"]
    relevant = events[events["Event Type"].isin(["Bloom","Insect / mite"])]
    for _, row in timeline.iterrows():
        d = row["Date"]
        total = _v(row["Annual GDD"])
        initial = d.month == 1 and d.day == 1
        baseline=0.0 if initial else previous if last_date==d-timedelta(days=1) else None
        if baseline is not None and total is not None and first<=d<=last:
            crossed=relevant[(relevant["Day"]>baseline)&(relevant["Day"]<=total)]
            for _, event in crossed.iterrows():
                r={k:event.get(k) for k in fields}
                r["Milestone date"]=d
                r["Timing"] = ("Recently crossed" if d<today else
                               "Estimated today" if d==today else "Projected")
                r["Local check"] = ("Check local distribution or arrival before scouting"
                                    if str(r["Name"]).casefold() in GEOGRAPHIC_CHECK else
                                    "Confirm host and local presence" if r["Event Type"]=="Insect / mite" else
                                    "Compare with actual local bloom")
                out.append(r)
        previous=total
        last_date=d
    cols=["Milestone date","Timing",*fields,"Local check"]
    result=pd.DataFrame(out,columns=cols)
    return result.sort_values(["Milestone date","Day","Name"],kind="stable").reset_index(drop=True)

def host_filter(table, query, column):
    """Literal host-list text filter; not a taxonomic host matcher."""
    query = query.strip()
    if not query:
        return table.copy()
    return table[table[column].fillna("").astype(str).str.contains(query,case=False,regex=False)].copy()

def state_region_message(state):
    return ("Growing degree days are calculated using local weather conditions. "
            "Scouting predictions are based on established phenology calendars and regional pest research. "
            "Use local bloom indicators to verify developmental timing.")

def applies_state(row,state, pnw_area="Any / not specified"):
    """Conservative state-level routing. Keep source subregion predicates visible."""
    region = row["Region"]
    area = str(row["Applicability / Model Area"])
    if region=="Pacific Northwest":
        if "Inland Northwest" in area:
            return state in {"OR","WA","ID"} and pnw_area!="West of Cascades"
        if state not in {"OR","WA"}:
            return False
        if "west of Cascades" in area:
            return pnw_area!="Inland / east of Cascades"
        return True
    if region=="South / Southeast":
        if area.startswith("Georgia / Carolinas"):
            return state in {"GA","NC","SC"}
        if area.startswith("Georgia ("):
            return state=="GA"
        if area.startswith("North Carolina"):
            return state=="NC"
        if area.startswith("Florida / warm Gulf Coast"):
            return state in GULF
        if area.startswith("Southern Appalachians"):
            return state in APPALACHIA
        if area.startswith("Southeastern US"):
            return state in SOUTHEAST
    return False

# Approximate schedules for growth-stage pests from the workbook source timing.
# These are not calibrated dates and do not infer conifer budbreak from deciduous leaves.
HOST_STAGE_MONTHS={
    "Balsam Twig Aphid":{2,3,4,5,6},
    "Douglas-fir Needle Midge":{3,4,5,6,7,8},
    "Obliquebanded Leafroller":{3,4,5,6,7,8,9,10},
    "Peach Twig Borer":{2,3,4,5,6,7,8,9},
    "Pandemis Leafroller":{3,4,5,6,7,8,9},
    "Western Cherry Fruit Fly":{4,5,6,7,8},
}
WOODY_FLUSH_PESTS={"Peach Twig Borer","Pandemis Leafroller","Western Cherry Fruit Fly"}
OUTSIDE_SEASON="Outside approximate seasonal window"
SUBREGION_UNCERTAIN="Subregion not verified • reference"
STAGE_NOT_EXPECTED="Susceptible growth unlikely • reference"
WEATHER_NOT_MET="Weather cue not reached / unavailable • reference"
REFERENCE_STATUS={OUTSIDE_SEASON,SUBREGION_UNCERTAIN,STAGE_NOT_EXPECTED,WEATHER_NOT_MET}

def infer_pnw_area(state,lon):
    """Conservative broad coordinate screen, not an exact Cascade crest map.
    Require explicit choice in the transition band. Idaho is inland.
    """
    if state=="ID": return "Inland / east of Cascades"
    x=_v(lon)
    if state in {"OR","WA"} and x is not None:
        if x<=-122.2: return "West of Cascades"
        if x>=-120.2: return "Inland / east of Cascades"
    return "Any / not specified"

def daily_regional(records):
    if records is None or records.empty: return records
    return records[~records["Advisory status"].isin(REFERENCE_STATUS)].copy()

def regional_advisories(records,state,today,pnw_area="Any / not specified",
                         season_stages=None, projection=None):
    """Broad region, approximate season and relevant observed crop-stage cues.
    Keep screened-out guidance in Regional so not shown as a current warning.
    """
    state = (state or "").upper()
    months={ (today+timedelta(days=i)).month for i in range(7) }
    fully_dormant=(season_stages is not None and not season_stages.empty and
                   season_stages["Deciduous stage"].str.lower().str.startswith(("likely dormant","dormant (")).all())
    warm_flight=False
    if projection is not None and not projection.empty and "Forecast high (°F)" in projection:
        run=0
        for x in projection["Forecast high (°F)"]:
            n=_v(x)
            run=run+1 if n is not None and n>=68 else 0
            if run>=2: warm_flight=True
    rows=[]
    for _, row in records.iterrows():
        if not applies_state(row,state,pnw_area):
            continue
        r=row.to_dict()
        mode = row["Forecast Mode"]
        name=row["Pest"]
        area=str(row["Applicability / Model Area"])
        if row["Region"]=="Pacific Northwest" and pnw_area=="Any / not specified" and (
                    "Inland Northwest" in area or "west of Cascades" in area):
            status=SUBREGION_UNCERTAIN
        elif mode=="Seasonal window":
            window=SEASONAL_MONTHS.get((row["Region"],name))
            status=("Seasonal watch • approximate month" if window and window&months else
                    OUTSIDE_SEASON if window else "Seasonal timing • check source")
            # Retain dormant-scale bark monitoring; don't present spring crawlers now.
            if name=="San Jose Scale" and months<={12,1,2}:
                status="Dormant bark inspection"
                r["Timing / Trigger"]="Dormant scale check; crawler surveillance resumes in season."
                r["Target Stage"]="Overwintering nymph / scale"
            if name=="Obscure Scale" and months<={12,1,2}:
                status="Dormant branch inspection"
                r["Timing / Trigger"]="Dormant-season branch check; mid-July crawler timing remains reference."
        elif mode=="Routine inspection":
            status="Routine inspection • when host is present"
        elif mode=="Host growth stage":
            window=HOST_STAGE_MONTHS.get(name)
            if window and not window&months:
                status=OUTSIDE_SEASON
            elif name in WOODY_FLUSH_PESTS and fully_dormant:
                status=STAGE_NOT_EXPECTED
            else:
                status="Host-stage check • observe crop"
        elif name=="Granulate Ambrosia Beetle":
            # Workbook early-spring observation cue, not a flight model.
            status=("Warm-spell watch • verify local flight" if warm_flight and months&{1,2,3,4,5}
                    else WEATHER_NOT_MET)
        else:
            status="Weather cue • manual verification"
        r["Advisory status"]=status
        rows.append(r)
    return pd.DataFrame(rows,columns=[*records.columns,"Advisory status"])

def next_reference_threshold(events,projection,event_type):
    """Next threshold after the last known projected total, without invented date."""
    if projection is None or projection.empty:
        return pd.DataFrame()
    end_total=_v(projection.iloc[-1]["Projected cumulative GDD 50"])
    if end_total is None:
        return pd.DataFrame()
    eligible=events[(events["Event Type"]==event_type)&(events["Day"]>end_total)]
    if eligible.empty:
        return eligible
    threshold=eligible["Day"].min()
    return eligible[eligible["Day"]==threshold].copy()
