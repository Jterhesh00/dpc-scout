"""Conservative stage gate for outdoor deciduous nursery stock.

The automatic dry/leafless inference is a transparent provisional DPC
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

AUTO="Automatic (local cold-season estimate)"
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
TARGET_HIGH_MAX=55.0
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
            "Prior days with freezing air minimum","Today's high (°F)","Projected GDD 50",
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


def estimate_stages(timeline,projection,today,mode=AUTO):
    """One crop-stage context per local date, using preceding 14 local days
    and that day's projected temperature/GDD. Future days can use modeled
    prior-day temps. No automatically inferred stage outside cold season or
    after appreciable spring heat; missing data are never evidence of dormancy.
    """
    if mode not in OPTIONS:
        raise ValueError("Unrecognized crop stage choice.")
    daily=_daily(timeline)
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
        elif d.month in {1,2,3} and (heat is None or heat>SPRING_GDD_RELEASE):
            reason="Spring heat accumulation is unavailable or above the conservative 25 GDD 50 release safeguard; confirm actual crop stage."
        elif mean>COLD_MEAN_MAX or freezes<MIN_FREEZE_DAYS or high>TARGET_HIGH_MAX:
            reason="Recent or projected temperatures do not meet the conservative cold-season cue; check crop stage."
        else:
            stage=LIKELY_DORMANT
            reason=(f"Cold-season estimate: {n} of 14 prior local days represented, "
                    f"mean air temperature {mean:.1f}°F, {freezes} days with a freezing air minimum, "
                    f"target-day high {high:.1f}°F."
                    + (f" Projected spring heat {heat:.1f} GDD 50." if d.month in {1,2,3} else "")
                    + " This is not measured budbreak or leaf drop.")
        results.append({"Date":d,"Deciduous stage":stage,"Prior complete-enough days":n,
                        "Prior mean air temp (°F)":round(mean,1) if mean is not None else None,
                        "Prior days with freezing air minimum":freezes,
                        "Today's high (°F)":round(high,1) if high is not None else None,
                        "Projected GDD 50":heat,"Stage reason":reason})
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
