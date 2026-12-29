"""Automatic, disease-specific eligibility for outdoor nursery stock.

No measured budbreak, leaf expansion, petal fall, inoculum or crop inventory.
The shared GDD calendar supplies reference bloom windows, not leaf-out dates.
Temperature evidence supports an estimated growing season; a freeze date is
never a switch. Automatic estimates and operational buffers are provisional.
"""
from datetime import date, timedelta
import pandas as pd
from crop_stage import (AUTO, LEAFLESS, ACTIVE, MIXED, DORMANCY_STATES,
                        DECIDUOUS_TARGETS, _daily, _historical_daily, _finite)
from forecasts import yearly_timeline
from research_advisories import PROFILES
from disease_models import DORMANT, EXCLUDED, REFERENCE, INCOMPLETE, CLEAR, MET, POSS, ADVICE, STAGE_CHECK

STAGE_REQUIREMENTS = {
    "APPLE_SCAB": "Apple / crabapple — green tip or susceptible foliage",
    "ROSE_BLACK_SPOT": "Rose — green susceptible foliage",
    "GYMNOSPORANGIUM_RUST": "Susceptible deciduous rust hosts — green tissue",
    "BACTERIAL_BLIGHT": "Susceptible woody hosts — young green shoots",
    "DOWNY_MILDEW": "Downy-mildew-susceptible host — actual active green foliage",
    **{mid: p["stage"] for mid,p in PROFILES.items()},
}
BLOOM_HOSTS = {"FIRE_BLIGHT": ("malus", "pyrus"), "BROWN_ROT": ("prunus",)}
EARLY_LEAVES = {"ANTHRACNOSE", "TAR_SPOT"}
HERBACEOUS = {"ALTERNARIA", "SEPTORIA"}
WOODY = set(DECIDUOUS_TARGETS) | set(BLOOM_HOSTS) | EARLY_LEAVES
# DPC operational scouting buffer; NOT a published bloom-end model.
BLOOM_LEAD_GDD = 25
BLOOM_TRAIL_DAYS = 14
COLS = ["Date", "Model ID", "Required stage", "Crop stage", "Stage eligibility",
        "Stage evidence", "Air freeze cue"]
PRESENT, ABSENT, UNCERTAIN = "Eligible", "Likely not in stage", "Verify stage"
MANUAL_PRESENT = "Grower-confirmed susceptible stage"
MANUAL_ABSENT = "Grower-selected leafless woody stock"
DORMANT_EST = "Likely dormant outdoor stock"
BLOOM_EST = "Reference bloom window"
OUTSIDE_BLOOM = "Outside estimated reference bloom window"
ACTIVE_EST = "Likely growing season"
EARLY_EST = "Spring development cue; verify new leaves"
UNKNOWN_EST = "Stage uncertain"


def _cold_anchor(daily, year, today):
    """Evidence of a cool season preceding spring, not a last freeze date.

    Only completed observed days; use a rolling 45-day window whose dates
    fall in Nov of previous year through April of the current year.
    No hard requirement for a last frost before the growing season starts.
    """
    start = date(year-1,11,1)
    end = min(date(year,4,30),today-timedelta(days=1))
    d = start
    while d <= end:
        window=[daily[x] for i in range(45) if (x:=d-timedelta(days=i)) in daily and x>=start]
        if len(window)>=36:
            mean=sum(v["mean"] for v in window)/len(window)
            freezes=sum(v["low"]<=32 for v in window)
            # Sustained cool air can support an estimate without any freeze.
            # Freezing minima are evidence, not a prerequisite or start date.
            if mean<=45 or (mean<=50 and freezes>=5):
                return True
        d+=timedelta(days=1)
    return False


def _bloom_bounds(events, genera):
    if events is None or events.empty:
        return None
    subset=events[(events["Event Type"]=="Bloom") &
                  events["Latin"].fillna("").astype(str).str.lower().str.split().str[0].isin(genera)]
    first=pd.to_numeric(subset.loc[subset["Event"].str.lower().str.strip()=="first bloom","Day"],errors="coerce").dropna()
    full=pd.to_numeric(subset.loc[subset["Event"].str.lower().str.strip()=="full bloom","Day"],errors="coerce").dropna()
    if first.empty or full.empty or full.max()<first.max():
        return None
    return float(first.min()),float(max(first.max(),full.max()))


def _crossing(heat,year,threshold,d):
    """Return first known consecutive crossing. Do not infer from gaps."""
    prior=None
    current=date(year,1,1)
    while current<=d:
        value=heat.get(current)
        baseline=0 if current==date(year,1,1) else prior
        if value is not None and baseline is not None and baseline<threshold<=value:
            return current
        prior=value
        current+=timedelta(days=1)
    return None


def estimate_host_stages(events, completed, projection, history, timeline,
                         season_stages, today, mode=AUTO, confirmed=()):
    """One transparent eligibility estimate per local date and disease."""
    confirmed=set(confirmed)
    ht=yearly_timeline(completed,projection)
    heat={r["Date"]:_finite(r["Annual GDD"]) for r in ht.to_dict("records")}
    daily=_historical_daily(history,today)
    daily.update({d:v for d,v in _daily(timeline).items() if d<today})
    actual_and_forecast={**daily,**_daily(timeline)}
    anchors={y:_cold_anchor(daily,y,today) for y in {today.year,(today+timedelta(days=6)).year}}
    base=season_stages.set_index("Date").to_dict("index")
    bounds={mid:_bloom_bounds(events,genera) for mid,genera in BLOOM_HOSTS.items()}
    spring_bounds=_bloom_bounds(events,("acer","malus","pyrus"))
    maple_bounds=_bloom_bounds(events,("acer",))
    rows=[]
    for i in range(7):
        d=today+timedelta(days=i)
        season=base.get(d,{})
        h=heat.get(d)
        mean=_finite(season.get("Prior mean air temp (°F)"))
        days=_finite(season.get("Prior complete-enough days")) or 0
        # A local warming/heat cue, not a species-specific leaf-out model.
        growing=(days>=12 and mean is not None and h is not None and
                 mean>=50 and h>=34 and (anchors[d.year] or mean>=55))
        cold=season.get("Deciduous stage") in DORMANCY_STATES
        mild_cold=cold and str(season.get("Stage reason","")).startswith("Provisional mild-winter")
        low=actual_and_forecast.get(d,{}).get("low")
        freeze=("Air minimum ≤32°F; check exposed sensitive growth" if low is not None and low<=32
                else "No freeze cue in represented daily temperatures" if low is not None else "Daily minimum unavailable")
        for mid,requirement in STAGE_REQUIREMENTS.items():
            label,eligibility=UNKNOWN_EST,UNCERTAIN
            reason="Actual susceptible tissue is not observed; check this host if the weather cue is reached."
            if mid in confirmed:
                label,eligibility,reason=MANUAL_PRESENT,PRESENT,"Grower selected this specific susceptible host stage for this report window."
            elif mode==LEAFLESS and mid in WOODY:
                label,eligibility,reason=MANUAL_ABSENT,ABSENT,"Grower selected leafless outdoor deciduous woody stock; specific stage confirmation overrides this setting."
            elif mode==ACTIVE and mid in DECIDUOUS_TARGETS:
                label,eligibility,reason="Grower-selected green woody tissue",PRESENT,"Grower reports green deciduous tissue; confirm the particular host and vulnerable stage."
            elif mode==AUTO and cold and mid not in {"SCLEROTINIA","DOWNY_MILDEW"} and not (mild_cold and mid in HERBACEOUS) and not (
                    mid in BLOOM_HOSTS and d.month in {1,2,3,4,5,6} and h is not None
                    and bounds[mid] is not None and h>=max(0,bounds[mid][0]-BLOOM_LEAD_GDD)):
                label,eligibility,reason=DORMANT_EST,ABSENT,season.get("Stage reason","Strong local cold-season evidence.")+" Applies to typical unprotected outdoor stock; verify retained foliage, forced crops or unusual cultivars."
            elif mid in BLOOM_HOSTS:
                b=bounds[mid]
                if b is not None and h is not None:
                    first,full=b
                    crossed=_crossing(heat,d.year,full,d)
                    in_window=(h>=max(0,first-BLOOM_LEAD_GDD) and
                               (h<=full or (crossed is not None and (d-crossed).days<=BLOOM_TRAIL_DAYS)))
                    context=f"Shared GDD calendar: first bloom starts at {first:g}, latest full bloom {full:g}; local cumulative GDD {h:.1f}. DPC buffer: {BLOOM_LEAD_GDD} GDD before first to {BLOOM_TRAIL_DAYS} days after latest full bloom. Not a measured petal-fall date."
                    if mode==AUTO and anchors[d.year] and in_window:
                        label,eligibility,reason=BLOOM_EST,PRESENT,context+" Open bloom is plausible; confirm actual blossoms and cultivars."
                    elif (mode==AUTO and anchors[d.year] and
                          ((h<max(0,first-BLOOM_LEAD_GDD) and not growing) or
                           (crossed is not None and (d-crossed).days>BLOOM_TRAIL_DAYS))):
                        # Only suppress outside a reference window where a
                        # seasonal anchor exists. Earlier cultivars, late bloom
                        # and rebloom remain possible. Grower can always override.
                        label,eligibility,reason=OUTSIDE_BLOOM,ABSENT,context+" No reference bloom expected now; inspect and override if actual susceptible blossoms exist."
                    else:
                        reason=context+" Bloom timing not sufficiently established; verify actual open blossoms."
                else:
                    reason="Host bloom thresholds or complete GDD history unavailable; verify actual open blossoms."
            elif mid in EARLY_LEAVES:
                # No leaf-out dates in workbook; bloom and warmth are supporting
                # cues only. Never equate red maple flowering with leaf-out.
                support_bounds=maple_bounds if mid=="TAR_SPOT" else spring_bounds
                if growing and support_bounds is not None:
                    first,last=support_bounds
                    crossed=_crossing(heat,d.year,last,d)
                    if h>=first and (h<=last or (crossed is not None and (d-crossed).days<=30)):
                        label=EARLY_EST
                    reason=f"Local heat {h:.1f} GDD and 14-day mean {mean:.1f}°F. {'Maple' if mid=='TAR_SPOT' else 'Early tree'} bloom reference {first:g}–{last:g} GDD, plus provisional 30-day spring context. There is no {('sycamore' if mid=='ANTHRACNOSE' else 'maple')} leaf-out date in the calendar; inspect actual expanding leaves."
                else:
                    reason="New leaf expansion is not established from local heat/bloom history. Inspect actual young leaves before acting."
            elif mid=="DOWNY_MILDEW":
                reason=("Cool humid-night weather cue only. Rose, impatiens, coleus and other downy mildews are host/pathogen-specific; "
                        "verify actual susceptible green foliage and leaf wetting. No common infection threshold or ornamental DOWNCAST score.")
            elif mid=="SCLEROTINIA":
                reason="Canopy density, flowers, irrigation and media moisture cannot be inferred from ZIP weather. Check actual dense or flowering canopy only when the weather cue is reached."
            elif mode!=MIXED and growing and not (mild_cold and mid in HERBACEOUS) and (mid in HERBACEOUS or mid in DECIDUOUS_TARGETS):
                label,eligibility,reason=ACTIVE_EST,PRESENT,f"Local 14-day mean {mean:.1f}°F and {h:.1f} GDD 50 support seasonal growth. Not a host-specific budbreak observation; verify susceptible green tissue."
            rows.append(dict(zip(COLS,(d,mid,requirement,label,eligibility,reason,freeze))))
    return pd.DataFrame(rows,columns=COLS)


def apply_host_stages(screens, stages):
    """Apply host eligibility after evaluating weather independently.
    Preserve every weather-only result, missing-data issue and exclusion.
    Uncertain stage + weather signal becomes a distinct verification cue,
    not an active disease threshold or weather-only confirmation.
    """
    if screens is None or screens.empty:
        return screens
    out=screens.copy()
    out["Weather-only result"]=out["Weather screen"]
    out["Weather-only reason"]=out["Reason"]
    out["Weather-only trigger (local)"]=out["First trigger (local)"]
    out["Crop stage"]="No automatic susceptible-stage gate"
    out["Stage evidence"]=""
    lookup=stages.set_index(["Date","Model ID"]).to_dict("index")
    for i,r in out.iterrows():
        s=lookup.get((r["Date"],r["Model ID"]))
        if s is None:
            continue
        out.at[i,"Crop stage"]=s["Crop stage"]
        out.at[i,"Stage evidence"]=s["Stage evidence"]
        raw=r["Weather screen"]
        if raw in {EXCLUDED,REFERENCE} or (raw==INCOMPLETE and str(r["Reason"]).startswith("Check model parameters:")):
            continue
        if s["Stage eligibility"]==ABSENT:
            out.at[i,"Weather screen"]=DORMANT
            out.at[i,"First trigger (local)"]=None
            out.at[i,"Reason"]=s["Stage evidence"]
        elif s["Stage eligibility"]==UNCERTAIN and raw in {MET,POSS,ADVICE}:
            out.at[i,"Weather screen"]=STAGE_CHECK
            out.at[i,"Reason"]="Verify "+s["Required stage"]+". "+str(r["Reason"])+" Stage: "+s["Stage evidence"]
        elif raw in {MET,POSS,ADVICE}:
            out.at[i,"Reason"]=str(r["Reason"])+" Stage: "+s["Crop stage"]+" (check actual host tissue)."
    return out
