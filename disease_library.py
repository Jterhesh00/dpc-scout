"""Read/validate editable disease library without asserting model activation."""
import math
import pandas as pd

REQUIRED_TEXT=["Disease","Model ID","Pathogen","Key hosts","Evidence tier","Forecast approach",
               "Environmental / host requirements","Model-specific rule / limitations",
               "Submitted parameters (reference)","Parameter basis","Development status",
               "Scouting action","Research source"]
NUMERIC_BOUNDS={
    "Air temp min (°F)":(-100,150),"Air temp max (°F)":(-100,150),"Optimum air temp (°F)":(-100,150),
    "Wet hours min":(0,336),"Wet hours upper ref":(0,336),"RH min (%)":(0,100),
    "RH duration (h)":(0,336),"Favorable temp duration (h)":(0,336),
    "Rain threshold (in)":(0,100),"Rain window (h)":(0,336),
    "Wind gust threshold (mph)":(0,300),"Frost below (°F)":(-100,150),
    "Lookback (days)":(0,365),"Threshold 1":(0,100000),"Threshold 2":(0,100000),
    "Media temp threshold (°F)":(-100,150),"VPD max (kPa)":(0,30),
}
EXPECTED_IDS={"APPLE_SCAB","FIRE_BLIGHT","BOTRYTIS","BOXWOOD_BLIGHT","ALTERNARIA","ANTHRACNOSE",
              "POWDERY_MILDEW","DOWNY_MILDEW","PHYTOPHTHORA_AERIAL","GYMNOSPORANGIUM_RUST",
              "SCLEROTINIA","BROWN_ROT","ROSE_BLACK_SPOT","SEPTORIA","BACTERIAL_LEAF_SPOT",
              "BACTERIAL_BLIGHT","TAR_SPOT","PYTHIUM_ROOT_ROT","PHYTOPHTHORA_ROOT_ROT",
              "RHIZOCTONIA_WEB_BLIGHT","FUNGAL_LEAF_SPOTS"}

def validate_library(table):
    """Return (normalized table, list of validation errors); the original stays intact."""
    needed=set(REQUIRED_TEXT)|set(NUMERIC_BOUNDS)|{"Threshold unit / meaning"}
    missing=needed-set(table.columns)
    if missing:
        return table.copy(),["Missing columns: "+", ".join(sorted(missing))+
                             ". Install the updated scouting.xlsx disease library."]
    out=table.copy()
    issues=[]
    for c in REQUIRED_TEXT:
        bad=out[c].isna()|out[c].astype(str).str.strip().eq("")
        if bad.any():
            issues.append(f"{c}: missing in {int(bad.sum())} row(s).")
    ids=out["Model ID"].astype(str).str.strip()
    if ids.duplicated().any():
        issues.append("Duplicate Model ID entries: "+", ".join(sorted(set(ids[ids.duplicated(keep=False)]))))
    absent=EXPECTED_IDS-set(ids)
    if absent:
        issues.append("Expected model IDs absent: "+", ".join(sorted(absent)))
    for col,(lo,hi) in NUMERIC_BOUNDS.items():
        raw=out[col]
        num=pd.to_numeric(raw,errors="coerce")
        blank=raw.isna()|raw.astype(str).str.strip().eq("")
        for i in out.index[(~blank)&(num.isna()|~num.between(lo,hi))]:
            issues.append(f"{out.loc[i,'Model ID']}: {col} must be a number between {lo} and {hi}, or blank.")
        out[col]=num.where(num.between(lo,hi))
    for a,b in [("Air temp min (°F)","Air temp max (°F)"),("Wet hours min","Wet hours upper ref")]:
        inverted=out[a].notna()&out[b].notna()&(out[a]>out[b])
        for i in out.index[inverted]:
            issues.append(f"{out.loc[i,'Model ID']}: {a} exceeds {b}.")
    return out,issues
