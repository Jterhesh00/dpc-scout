"""Load DPC Scout's workbook and apply the shared reference calendar window.

This module deliberately does not calculate weather or offer treatment advice.
Regional models have different methods and are never evaluated here.
"""
from pathlib import Path
import pandas as pd

SHEETS = {
    "Phenology_Table": ["Name", "Latin", "Event", "Day", "Host Plant", "Event Type",
                        "Timing Source", "Host / Guidance Source"],
    "Regional Models": ["Pest", "Scientific Name", "GDD Start", "Units", "Base Temp",
                        "GDD Method", "Model Origin", "Release Status"],
    "Regional Scouting": ["Region", "Applicability / Model Area", "Pest", "Scientific Name",
                          "Key Host Plants", "Forecast Mode", "Timing / Trigger",
                          "Target Stage", "Scouting Action", "Research Source", "Release Status"],
    "Disease Model Plan": ["Disease", "Pathogen", "Key hosts", "Forecast approach",
                           "Development status", "Research source"],
    "Model Notes": ["Topic", "Guidance", "Reference"],
}

def load_calendar(path: str | Path) -> dict[str, pd.DataFrame]:
    """Read and validate the source workbook; fail visibly rather than dropping bad rows."""
    data = pd.read_excel(path, sheet_name=list(SHEETS), engine="openpyxl")
    for name, columns in SHEETS.items():
        missing = set(columns) - set(data[name].columns)
        if missing:
            raise ValueError(f"{name}: missing required columns: {', '.join(sorted(missing))}")
    events = data["Phenology_Table"].copy()
    events["Day"] = pd.to_numeric(events["Day"], errors="coerce")
    if events["Day"].isna().any() or (events["Day"] < 0).any():
        raise ValueError("Phenology_Table contains a missing or invalid GDD value.")
    expected = {"Bloom", "Insect / mite", "Weed"}
    if not set(events["Event Type"]).issubset(expected):
        raise ValueError("Phenology_Table contains an unknown event type.")
    if events[["Name", "Event"]].isna().any().any():
        raise ValueError("Phenology_Table has an unnamed event.")
    data["Phenology_Table"] = events.sort_values("Day", kind="stable").reset_index(drop=True)
    return data

def calendar_window(events: pd.DataFrame, current: float, additional: float,
                    lookback: float = 50) -> pd.DataFrame:
    """Return milestones recently crossed and within a user-defined GDD test range.

    These are heat-accumulation reference milestones, not pest presence predictions.
    """
    if min(current, additional, lookback) < 0:
        raise ValueError("All GDD inputs must be nonnegative.")
    start = max(0, current - lookback)
    end = current + additional
    selected = events.loc[events["Day"].between(start, end)].copy()
    selected["Window"] = selected["Day"].map(
        lambda threshold: "Reference milestone reached" if threshold <= current else "Upcoming reference milestone"
    )
    return selected.sort_values("Day", kind="stable").reset_index(drop=True)
