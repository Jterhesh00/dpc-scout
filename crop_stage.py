"""Conservative stage gate for outdoor deciduous nursery stock.

The automatic cold-season/leafless inference is a transparent provisional DPC
screen, NOT a validated budbreak, chilling or leaf-drop model. A grower
can override it. No crop stage is inferred for evergreen or root zones.

Physiology sources:
https://extension.illinois.edu/blogs/over-garden-fence/2020-03-09-chilling-hours-help-break-spring-dormancy
https://hort.extension.wisc.edu/articles/maps/
https://extension.psu.edu/tree-fruit-disease-an-apple-scab-review
https://extension.oregonstate.edu/news/lilac-blight-disease-spoils-spring-blooms-can-be-managed
https://extension.psu.edu/pseudomonas-syringae-a-common-pathogen-on-woody-plants
https://ipm.ucanr.edu/agriculture/floriculture-and-ornamental-nurseries/pythium-root-rot/
"""
from datetime import timedelta
import math
import pandas as pd
from disease_models import DORMANT, EXCLUDED, REFERENCE, INCOMPLETE

AUTO="Automatic (local weather and phenology)"
LEAFLESS="Dormant / leafless (no susceptible green tissue)"
ACTIVE="Budbreak / green tissue present"
MIXED="Mixed / unsure (no automatic dormancy)"
OPTIONS=[AUTO,LEAFLESS,ACTIVE,MIXED]

LIKELY_DORMANT="Likely dormant (estimated)"
CONFIRMED_DORMANT="Dormant (grower-selected)"
ACTIVE_SELECTED="Green tissue present (grower-selected)"
UNCONFIRMED="Stage unconfirmed"
DORMANCY_STATES={LIKELY_DORMANT,CONFIRMED_DORMANT}

# Candidate thresholds for the stage-screen only; never change the disease
# model temperature, humidity or wetness curves. They are deliberately
# conservative: no automatic late-spring reversion to dormancy during frost.
HISTORY_DAYS=14
MIN_VALID_DAYS=12
MIN_DAILY_COVERAGE=.90
COLD_MEAN_MAX=42.0
FREEZING_MIN=32.0
MIN_FREEZE_DAYS=5
# Longer local temperature history provides a second way to establish a cold
# season. A warm afternoon alone does not undo established winter conditions.
# These are provisional DPC decision thresholds, not university-validated
# species-specific budbreak or measured leaf-drop models.
SEASON_HISTORY_DAYS=45
STAGE_HISTORY_DAYS=90
MILD_COOL_MEAN=50.0
MILD_SEASON_MAX=56.0
MILD_RECENT_MAX=58.0
MILD_COOLING_MIN=8.0
MILD_DAYLIGHT_MAX=11.25
MILD_SPRING_RELEASE=75.0
SEASON_MIN_VALID_DAYS=36
SEASON_MEAN_MAX=50.0
SEASON_MIN_FREEZE_DAYS=5
RECENT_WARM_MEAN_MAX=55.0
SPRING_GDD_RELEASE=25.0

# These rules screen susceptible deciduous tissue or young shoots only.
# Broader hosts, evergreen foliage, root/media and reference-only records
# are deliberately not automatically gated by deciduous phenology.
DECIDUOUS_TARGETS={
    "APPLE_SCAB":"The apple/crabapple green-tip, leaf and fruit infection screen is not actionable on completely dormant, leafless stock.",
    "ROSE_BLACK_SPOT":"The leaf infection screen is not actionable on leafless outdoor roses; check separately if roses retain green tissue.",
    "GYMNOSPORANGIUM_RUST":"The susceptible deciduous leaf/fruit/twig infection screen is withheld until suitable growth is present; overwintering juniper galls may still be inspected.",
    "BACTERIAL_BLIGHT":"The cool/wet young-shoot blight cue is withheld during dormancy. Pseudomonas can persist in buds and woody cankers and wound/canker risk is not assessed by this gate.",
}
ROOT_MODELS={"PYTHIUM_ROOT_ROT","PHYTOPHTHORA_ROOT_ROT"}

STAGE_COLS=["Date","Deciduous stage","Prior complete-enough days","Prior mean air temp (°F)",
            "Prior days with freezing air minimum","45-day complete-enough days",
            "45-day mean air temp (°F)","45-day days with freezing air minimum",
            "Today's high (°F)","Projected GDD 50","Daylight (h)","Previous 45-day mean (°F)","Seasonal cooling (°F)",
            "Stage reason"]


def _finite(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (TypeError,ValueError):
        return None


def _daily(timeline):
    """Timeline represents each expected local hour (including DST).
    Exclude days below 90% valid present temperatures, without imputing.
    """
    result={}
    if timeline is None or timeline.empty:
        return result
    for day,g in timeline.groupby("Date"):
        valid=pd.to_numeric(g["Temperature (°F)"],errors="coerce")
        valid=valid.where(g["Data present"].astype(bool)).dropna()
        valid=valid[valid.between(-150,160)]
        # make_timeline represents exactly the expected 23/24/25-hour day.
        if len(g) not in {23,24,25} or len(valid)/len(g)<MIN_DAILY_COVERAGE:
            continue
        result[day]={"mean":float(valid.mean()),"low":float(valid.min()),"high":float(valid.max())}
    return result


def _historical_daily(history, today):
    """Use completed ACIS daily extrema, never fill an absent day as cold.
    The mean is the midpoint of high and low, rather than an hourly mean.
    """
    result={}
    if history is None or history.empty:
        return result
    for row in history.to_dict("records"):
        d=row.get("Date")
        if d is None or d>=today or row.get("Temperature coverage")!="Available":
            continue
        lo=_finite(row.get("Low (°F)"))
        hi=_finite(row.get("High (°F)"))
        if lo is not None and hi is not None and -150<=lo<=hi<=160:
            result[d]={"mean":(hi+lo)/2,"low":lo,"high":hi}
    return result


def daylight_hours(day,latitude):
    """Approximate astronomical day length; no observed plant response."""
    lat=_finite(latitude)
    if lat is None or not -60<=lat<=60: return None
    dec=math.radians(23.44)*math.sin(2*math.pi*(day.timetuple().tm_yday-81)/365.2422)
    angle=-math.tan(math.radians(lat))*math.tan(dec)
    return 24*math.acos(max(-1,min(1,angle)))/math.pi


def estimate_stages(timeline,projection,today,mode=AUTO,history=None,latitude=None):
    """One crop-stage context per local date: 14-day and 45-day temperature
    histories plus the projected annual spring heat safeguard. Recent days
    prefer complete-enough hourly temperatures; older days use ACIS extrema.
    Forecast days can contribute to the recent warm-spell release check,
    but the longer cold-season evidence must come from completed local dates
    prior to today. Missing data never count as cold or freezing.
    """
    if mode not in OPTIONS:
        raise ValueError("Unrecognized crop stage choice.")
    daily=_historical_daily(history,today)
    daily.update(_daily(timeline))
    # Do not let forecast cold days establish past dormancy.
    observed_daily={d:v for d,v in daily.items() if d<today}
    season=[observed_daily[x] for j in range(1,SEASON_HISTORY_DAYS+1)
            if (x:=today-timedelta(days=j)) in observed_daily]
    season_n=len(season)
    season_mean=sum(x["mean"] for x in season)/season_n if season_n else None
    season_freezes=sum(x["low"]<=FREEZING_MIN for x in season)
    observed_recent=[observed_daily[x] for j in range(1,HISTORY_DAYS+1)
                     if (x:=today-timedelta(days=j)) in observed_daily]
    recent_cold=(len(observed_recent)>=MIN_VALID_DAYS
                 and sum(x["mean"] for x in observed_recent)/len(observed_recent)<=COLD_MEAN_MAX
                 and sum(x["low"]<=FREEZING_MIN for x in observed_recent)>=MIN_FREEZE_DAYS)
    seasonal_cold=(season_n>=SEASON_MIN_VALID_DAYS
                   and season_mean<=SEASON_MEAN_MAX
                   and season_freezes>=SEASON_MIN_FREEZE_DAYS)
    previous_season=[observed_daily[x] for j in range(46,91)
                     if (x:=today-timedelta(days=j)) in observed_daily]
    prior_mean=sum(x["mean"] for x in previous_season)/len(previous_season) if len(previous_season)>=36 else None
    cooling=prior_mean-season_mean if prior_mean is not None and season_mean is not None else None
    # Sustained local cool air or observed autumn cooling support a provisional
    # mild-winter estimate without requiring frost. Short days alone never gate.
    mild_evidence=(season_n>=SEASON_MIN_VALID_DAYS and
        (season_mean<=MILD_COOL_MEAN or
         (season_mean<=MILD_SEASON_MAX and cooling is not None and cooling>=MILD_COOLING_MIN)))
    gdd={}
    if projection is not None and not projection.empty:
        gdd={r["Date"]:_finite(r["Projected cumulative GDD 50"]) for r in projection.to_dict("records")}
    results=[]
    for i in range(7):
        d=today+timedelta(days=i)
        prior=[daily[x] for j in range(1,HISTORY_DAYS+1) if (x:=d-timedelta(days=j)) in daily]
        n=len(prior)
        mean=sum(x["mean"] for x in prior)/n if n else None
        freezes=sum(x["low"]<=FREEZING_MIN for x in prior)
        # To prevent an isolated unavailable day from being interpreted as a
        # temperature check, require the represented day itself to be adequate.
        high=daily.get(d,{}).get("high")
        heat=gdd.get(d)
        daylength=daylight_hours(d,latitude)
        mild=(mild_evidence and daylength is not None and daylength<=MILD_DAYLIGHT_MAX
              and d.month in {11,12,1,2} and mean is not None and mean<=MILD_RECENT_MAX
              and (d.month in {11,12} or (heat is not None and heat<=MILD_SPRING_RELEASE)))
        stage=UNCONFIRMED
        if mode==LEAFLESS:
            stage=CONFIRMED_DORMANT
            reason="Grower selected dormant, leafless deciduous stock. Recheck if green tissue emerges."
        elif mode==ACTIVE:
            stage=ACTIVE_SELECTED
            reason="Grower reports budbreak or green tissue; stage gate is open."
        elif mode==MIXED:
            reason="Mixed or uncertain crop stages; active weather screens remain visible."
        elif d.month not in {11,12,1,2,3}:
            reason="Outside the provisional November–March automatic dormancy window; confirm actual crop stage."
        elif n<MIN_VALID_DAYS or high is None:
            reason="Insufficient recent or target-day air-temperature coverage to infer dormancy; check crop stage."
        elif mild and not (recent_cold or seasonal_cold):
            stage=LIKELY_DORMANT
            reason=(f"Provisional mild-winter cue: {season_n} completed days averaged {season_mean:.1f}°F; "
                    f"recent {n} days averaged {mean:.1f}°F; daylight {daylength:.1f} h; "
                    +(f"previous 45-day mean {prior_mean:.1f}°F, seasonal cooling {cooling:.1f}°F. " if cooling is not None else "")
                    +f"{season_freezes} freezing minima (no freeze required). Applies to typical dormant-season outdoor deciduous stock; not measured leaf drop. "
                    +"Growth-stage estimates release with sustained warmth, longer days or early spring heat; override based on actual tissue.")
        elif d.month in {1,2,3} and (heat is None or heat>SPRING_GDD_RELEASE):
            reason="Spring heat accumulation is unavailable or above the conservative 25 GDD 50 release safeguard; confirm actual crop stage."
        elif mean>RECENT_WARM_MEAN_MAX:
            reason="The recent 14-day mean exceeds 55°F; check actual budbreak before treating stock as dormant."
        else:
            # Short-term evidence is retained for areas with genuinely cold
            # weather. The 45-day alternative accommodates mild winter
            # regions and warm spells after leaf drop, without a one-day
            # maximum-temperature veto.
            if recent_cold or seasonal_cold:
                stage=LIKELY_DORMANT
                evidence=(f"45-day cold-season evidence: {season_n} valid completed days, "
                          f"mean {season_mean:.1f}°F, {season_freezes} freezing minima. "
                          if seasonal_cold else "Observed recent cold-season cue. ")
                reason=(evidence+f"Recent 14-day mean {mean:.1f}°F ({n} valid days), "
                        f"{freezes} freezing minima; target-day high {high:.1f}°F does not by itself end dormancy."
                        + (f" Projected spring heat {heat:.1f} GDD 50." if d.month in {1,2,3} else "")
                        + " This is not measured budbreak or leaf drop.")
            else:
                reason=("Neither the recent nor longer cold-season evidence supports automatic dormancy; "
                        "check actual crop stage.")
        results.append({"Date":d,"Deciduous stage":stage,"Prior complete-enough days":n,
                        "Prior mean air temp (°F)":round(mean,1) if mean is not None else None,
                        "Prior days with freezing air minimum":freezes,
                        "45-day complete-enough days":season_n,
                        "45-day mean air temp (°F)":round(season_mean,1) if season_mean is not None else None,
                        "45-day days with freezing air minimum":season_freezes,
                        "Today's high (°F)":round(high,1) if high is not None else None,
                        "Projected GDD 50":heat,"Daylight (h)":round(daylength,2) if daylength is not None else None,
                        "Previous 45-day mean (°F)":round(prior_mean,1) if prior_mean is not None else None,
                        "Seasonal cooling (°F)":round(cooling,1) if cooling is not None else None,"Stage reason":reason})
    return pd.DataFrame(results,columns=STAGE_COLS)


def apply_stage_gate(screens, stages):
    """Preserve raw weather results and gate only the explicitly listed
    deciduous infection screens. Exclusions and unimplemented reference
    rows retain their original status. Other diseases are not reassigned.
    """
    if screens is None or screens.empty:
        return screens
    out=screens.copy()
    out["Weather-only result"]=out["Weather screen"]
    out["Weather-only reason"]=out["Reason"]
    out["Weather-only trigger (local)"]=out["First trigger (local)"]
    out["Crop stage"]="Not gated by deciduous stage"
    stage_map=stages.set_index("Date").to_dict("index") if stages is not None and not stages.empty else {}
    for i,r in out.iterrows():
        mid=r["Model ID"]
        if mid not in DECIDUOUS_TARGETS: continue
        stage_data=stage_map.get(r["Date"],{})
        stage=stage_data.get("Deciduous stage",UNCONFIRMED)
        out.at[i,"Crop stage"]=stage
        if stage not in DORMANCY_STATES or r["Weather screen"] in {EXCLUDED,REFERENCE}:
            continue
        # Preserve workbook structural errors rather than obscure them.
        if r["Weather screen"]==INCOMPLETE and str(r["Reason"]).startswith("Check model parameters:"):
            continue
        out.at[i,"Weather screen"]=DORMANT
        out.at[i,"First trigger (local)"]=None
        out.at[i,"Reason"]=DECIDUOUS_TARGETS[mid]+" "+stage_data.get("Stage reason","")
    return out
