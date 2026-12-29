"""Build a deterministic, printable scouting report from existing model outputs.

This module never calculates a new pest or disease risk. It groups existing
reference-calendar crossings and weather-screen signals without losing dates,
status, source or host context. Missing model outputs remain unavailable.
"""
from datetime import timedelta
from html import escape
from urllib.parse import urlparse
import pandas as pd
from disease_models import MET, POSS, ADVICE, INCOMPLETE, REFERENCE, EXCLUDED, DORMANT, STAGE_CHECK, display_status
from crop_stage import ROOT_MODELS
from research_advisories import STAGE_REQUIRED
from forecasts import REFERENCE_STATUS

ACTION_COLS = ["When", "Finding", "Type / status", "Host plants", "What to scout / why", "Daily outlook", "Source"]
BLOOM_COLS = ["Date", "Bloom indicator", "Event", "GDD 50", "Timing", "Source"]
REGIONAL_COLS = ["Pest", "Hosts", "Advisory", "Timing / trigger", "Scouting action", "Applicability", "Source"]
SIGNALS = (MET, POSS, ADVICE)


def plain(value):
    """Normalize pandas missing values, without inventing data."""
    if value is None or pd.isna(value):
        return ""
    return str(value)


def fmt_day(day):
    return day.strftime("%a %b %d, %Y")


def fmt_dates(days):
    """Combine only contiguous local dates; keep distinct events distinct."""
    days = sorted(set(days))
    if not days:
        return ""
    spans = []
    start = end = days[0]
    for day in days[1:]:
        if day == end + timedelta(days=1):
            end = day
        else:
            spans.append((start, end))
            start = end = day
    spans.append((start, end))
    return "; ".join(fmt_day(a) if a == b else f"{fmt_day(a)} – {fmt_day(b)}" for a,b in spans)


def _pest_actions(pests, today):
    actions = []
    for r in pests.to_dict("records"):
        d = r["Milestone date"]
        check = plain(r.get("Local check")) or "Confirm host and local presence."
        reason = f"{plain(r['Event'])} • {float(r['Day']):g} GDD 50. {check}."
        actions.append({
            "When": fmt_day(d), "Finding": plain(r["Name"]),
            "Type / status": "Insect / mite — " + plain(r["Timing"]),
            "Host plants": plain(r.get("Host Plant")) or "Host list unavailable",
            "What to scout / why": reason, "Daily outlook":"", "Source": plain(r.get("Timing Source")),
            "_day": d, "_priority": 1,
        })
    return actions


def _disease_actions(screens, today, end, signals=SIGNALS):
    """One card per disease, with all seven date/status pairs.
    A disease active today is shown in Scout now, including its future outlook.
    Future-only diseases appear in Next six days. Stage verification and roots
    use the same grouping. No stronger status is assigned to another date.
    """
    if screens is None or screens.empty:
        return [], []
    scope=screens.loc[screens["Date"].between(today,end)]
    current,future=[],[]
    priority={MET:0,POSS:2,ADVICE:3,STAGE_CHECK:4}
    for mid,g in scope.groupby("Model ID",sort=False):
        g=g.sort_values("Date")
        hits=g[g["Weather screen"].isin(signals)]
        if hits.empty: continue
        daymap={r["Date"]:r for r in g.to_dict("records")}
        first=hits.iloc[0]
        days=hits["Date"].tolist()
        is_today=today in days
        peak=min(hits["Weather screen"],key=priority.get)
        primary=daymap[today]["Weather screen"] if is_today else peak
        name=plain(first["Disease"])
        details=[]
        outlook=[]
        for i in range(7):
            d=today+timedelta(days=i)
            r=daymap.get(d)
            label=display_status(mid,r["Weather screen"]) if r is not None else "Unavailable"
            outlook.append(f"{d:%a %b %d} — {label}")
            if r is None: continue
            if r["Weather screen"] in (*SIGNALS,STAGE_CHECK):
                reason=plain(r.get("Reason"))
                stamp=plain(r.get("First trigger (local)"))
                details.append(f"{fmt_day(d)} — {label}: "+(stamp+": " if stamp else "")+reason)
        kind="Root-zone check — " if mid in ROOT_MODELS else "Disease — "
        caption=("Today: " if is_today else "Peak forecast: ")+display_status(mid,primary)
        # Compact Today/Peak headlines; full daily outlook preserves each actual status.
        (current if is_today else future).append({
            "When":fmt_dates(days),"Finding":name,"Type / status":kind+caption,
            "Host plants":plain(first["Key hosts"]) or "Host list unavailable",
            "What to scout / why":(plain(first["Scouting action"])+" Weather: "+" | ".join(details)).strip(),
            "Daily outlook":"\n".join(outlook),
            "Source":plain(first.get("Research source")),"_day":days[0],"_priority":priority[primary],
        })
    return current,future

def _table(actions, current):
    if current:
        # Strongest weather screens, current/recent GDD events, then tentative cues.
        key = lambda r: (r["_priority"], -r["_day"].toordinal(), r["Finding"])
    else:
        key = lambda r: (r["_day"], r["_priority"], r["Finding"])
    return pd.DataFrame(sorted(actions, key=key), columns=ACTION_COLS)


def build_report(*, pests, blooms, screens, regional, today, projection, completed,
                 host_query="", state_note="", disease_note="", additional_warnings=(), stage_note=""):
    """Use the exact same input frames as the detailed scouting tabs."""
    end = today + timedelta(days=6)
    recent_start = today - timedelta(days=7)
    pests = pests[pests["Milestone date"].between(recent_start, end)]
    blooms = blooms[blooms["Milestone date"].between(recent_start, end)]
    now_pests = pests[pests["Milestone date"] <= today]
    upcoming_pests = pests[pests["Milestone date"] > today]
    # Keep root/mycelial moisture checks separate from foliar/shoot/canopy
    # scouting alerts. Their media conditions cannot be inferred from air.
    roots = nonroots = screens
    if screens is not None and not screens.empty:
        roots=screens[screens["Model ID"].isin(ROOT_MODELS)]
        nonroots=screens[~screens["Model ID"].isin(ROOT_MODELS)]
    now_disease, future_disease = _disease_actions(nonroots, today, end)
    root_now, root_future = _disease_actions(roots,today,end)
    # Diseases with active signals already have a complete weekly card, which
    # includes uncertain dates. Only verification-only diseases need a separate card.
    active_ids=set()
    verify_only=nonroots
    if nonroots is not None and not nonroots.empty:
        active_ids=set(nonroots.loc[nonroots["Date"].between(today,end)&nonroots["Weather screen"].isin(SIGNALS),"Model ID"])
        verify_only=nonroots[~nonroots["Model ID"].isin(active_ids)]
    verify_now, verify_future = _disease_actions(verify_only,today,end,(STAGE_CHECK,))
    stage_checks = _table(verify_now+verify_future,False)
    now_table = _table(_pest_actions(now_pests, today) + now_disease, True)
    future_table = _table(_pest_actions(upcoming_pests, today) + future_disease, False)
    root_table = _table(root_now+root_future,False)
    bloom_rows = []
    for r in blooms.sort_values(["Milestone date","Day","Name"]).to_dict("records"):
        bloom_rows.append({"Date":fmt_day(r["Milestone date"]), "Bloom indicator":plain(r["Name"]),
                           "Event":plain(r["Event"]), "GDD 50":float(r["Day"]),
                           "Timing":plain(r["Timing"]), "Source":plain(r.get("Timing Source"))})
    bloom_table = pd.DataFrame(bloom_rows, columns=BLOOM_COLS)
    region_rows=[]
    if regional is not None and not regional.empty:
        for r in regional.to_dict("records"):
            if r["Advisory status"] in REFERENCE_STATUS:
                continue
            region_rows.append({"Pest":plain(r["Pest"]), "Hosts":plain(r["Key Host Plants"]),
                                "Advisory":plain(r["Advisory status"]), "Timing / trigger":plain(r["Timing / Trigger"]),
                                "Scouting action":plain(r["Scouting Action"]),
                                "Applicability":plain(r["Applicability / Model Area"]),
                                "Source":plain(r.get("Research Source"))})
    region_table = pd.DataFrame(region_rows, columns=REGIONAL_COLS)
    model_notes = [state_note] if state_note else []
    warnings = []
    warnings.extend(w for w in additional_warnings if w)
    if projection is None or projection.empty:
        warnings.append("GDD projection unavailable; no complete forecast can be inferred.")
        gdd_today = gdd_end = None
        gdd_end_day = end
    else:
        missing = projection.loc[projection["Projected cumulative GDD 50"].isna(), "Date"].tolist()
        if missing:
            warnings.append("Projected GDD incomplete: " + fmt_dates(missing) +
                            ". An empty pest/bloom list on those dates does not indicate no activity.")
        gdd_today = projection.iloc[0]["Projected cumulative GDD 50"]
        gdd_end = projection.iloc[-1]["Projected cumulative GDD 50"]
        gdd_end_day = projection.iloc[-1]["Date"]
        if today.year != gdd_end_day.year:
            model_notes.append("January 1 is the normal annual GDD reset; disease wetness and winter-stage history carry across the date.")
        if projection.iloc[0].get("Status") == "Estimated • partial hour coverage":
            warnings.append("Today's GDD is estimated from partial hourly temperature coverage.")
    # A prior-year history is not available during the first seven days of January.
    if recent_start.year != today.year:
        warnings.append("Recent insect/bloom crossings from the previous calendar year are not included.")
    else:
        if completed is None or completed.empty:
            warnings.append("Recent historical GDD crossings are unavailable.")
        else:
            expected = {recent_start - timedelta(days=1) + timedelta(days=i) for i in range(8)}
            # Jan 1 has a known zero baseline; no prior-year Dec 31 required.
            expected = {d for d in expected if d.year == today.year}
            valid = set(completed.loc[completed["Cumulative GDD 50"].notna(), "Date"])
            if expected - valid:
                warnings.append("Some recent historical GDD crossings may be missing because the preceding totals are unavailable.")
    if disease_note:
        warnings.append(disease_note)
    screened_count=reference_names=withheld_count=stage_required_count=stage_check_count=None
    if screens is None:
        warnings.append("Disease outlook unavailable. No disease alert count can be inferred.")
        disease_count = root_count = None
        incomplete_count = reference_count = excluded_count = dormant_count = None
    elif screens.empty:
        warnings.append("No disease library records match the selected host filter.")
        disease_count = root_count = incomplete_count = reference_count = excluded_count = dormant_count = screened_count = withheld_count = stage_required_count = stage_check_count = 0
        reference_names=[]
    else:
        scoped = screens[screens["Date"].between(today,end)]
        root_mask=scoped["Model ID"].isin(ROOT_MODELS)
        signal_mask=scoped["Weather screen"].isin(SIGNALS)
        disease_count = int(scoped.loc[signal_mask & ~root_mask,"Model ID"].nunique())
        root_count = int(scoped.loc[signal_mask & root_mask,"Model ID"].nunique())
        raw_status=scoped["Weather-only result"] if "Weather-only result" in scoped else scoped["Weather screen"]
        incomplete_count = int(scoped.loc[(scoped["Weather screen"]==INCOMPLETE)|(raw_status==INCOMPLETE),"Model ID"].nunique())
        dormant_count=int(scoped.loc[scoped["Weather screen"]==DORMANT,"Model ID"].nunique())
        withheld_count=int(scoped.loc[(scoped["Weather screen"]==DORMANT)&raw_status.isin(SIGNALS),"Model ID"].nunique())
        if dormant_count:
            model_notes.append(f"{dormant_count} disease screens have at least one date with estimated absent susceptible tissue; {withheld_count} had weather-only alerts withheld. Evergreen, woody and root diseases are not ruled out. Original results remain in Diseases.")
        reference_count = int(scoped.loc[scoped["Weather screen"]==REFERENCE,"Model ID"].nunique())
        excluded_count = int(scoped.loc[scoped["Weather screen"]==EXCLUDED,"Model ID"].nunique())
        if incomplete_count:
            warnings.append(f"{incomplete_count} disease screen(s) have at least one day with incomplete inputs.")
        reference_names=sorted(scoped.loc[scoped["Weather screen"]==REFERENCE,"Disease"].dropna().astype(str).unique())
        stage_required_count=int(scoped.loc[scoped["Weather screen"]==STAGE_REQUIRED,"Model ID"].nunique())
        screened_count=int(scoped.loc[~scoped["Weather screen"].isin([REFERENCE,EXCLUDED,STAGE_REQUIRED]),"Model ID"].nunique())
        stage_check_count=len(stage_checks)
        if stage_check_count:
            model_notes.append(f"{stage_check_count} disease(s) have weather cues with uncertain susceptible tissue; see Verify host stage. These are not counted as active canopy disease signals.")
        if stage_required_count:
            stage_names=sorted(scoped.loc[scoped["Weather screen"]==STAGE_REQUIRED,"Disease"].dropna().astype(str).unique())
            model_notes.append(f"{stage_required_count} additional disease advisories await confirmation of susceptible host stage: "+", ".join(stage_names)+". Select actual stages in Host filter and crop stage; these diseases have not been evaluated or cleared.")
        if reference_count:
            model_notes.append(f"{reference_count} reference-only diseases are not weather forecasted: "+", ".join(reference_names)+". Consult their host-stage and research guidance in Diseases.")
        if excluded_count:
            model_notes.append(f"{excluded_count} diseases excluded by the grower because host or susceptible tissue was marked absent.")
    captions = {
        "now": "Insect milestones crossed during the preceding seven days or estimated today; disease screens triggered today, including completed observation hours. Each disease triggering today has its full seven-day outlook here. Inspect susceptible plants and confirm actual presence.",
        "future": "Projected insect milestones and diseases first triggering in the following six days. Diseases triggering today have a complete seven-day outlook under Scout now.",
        "stage_checks": "Weather cues reached, but susceptible host stage is uncertain. Inspect actual tissue; these verification-only diseases are separate from active canopy disease signals. Uncertain dates for an active disease appear on its weekly card.",
        "roots": "Separate outdoor precipitation/slow dry-down checks only. Root-zone temperature, drainage, irrigation and substrate wetness are not measured. Inspect affected containers or unfrozen substrate when appropriate; this is not an infection forecast.",
        "blooms": "Bloom milestones use the identical GDD timeline as insect milestones. Compare dates with actual local flowering; this is a visual cross-check.",
        "regional": "Seasonally relevant regional checks, including routine inspections on susceptible hosts. Not precise GDD dates or confirmed pest activity.",
    }
    return {"today":today,"end":end,"host_query":host_query,"now":now_table,"future":future_table,
            "roots":root_table,"stage_checks":stage_checks,"stage_check_count":stage_check_count,"stage_note":stage_note,"blooms":bloom_table,"regional":region_table,"warnings":list(dict.fromkeys(warnings)),
            "model_notes":list(dict.fromkeys(model_notes)),"screened_count":screened_count,"reference_names":reference_names,"withheld_count":withheld_count,"stage_required_count":stage_required_count,
            "gdd_today":gdd_today,"gdd_end":gdd_end,"gdd_end_day":gdd_end_day,
            "now_pest_count":len(now_pests),"future_pest_count":len(upcoming_pests),
            "disease_count":disease_count,"root_count":root_count,"dormant_count":dormant_count,
            "reference_count":reference_count,"incomplete_count":incomplete_count,
            "excluded_count":excluded_count,"captions":captions}


def _gdd(v):
    return "Unavailable" if v is None or pd.isna(v) else f"{float(v):,.1f}"


def _cell(value, column):
    text = plain(value)
    if column == "Source" and text:
        parsed = urlparse(text)
        if parsed.scheme in {"https","http"} and parsed.netloc:
            return f'<a href="{escape(text,quote=True)}">Source</a>'
    return escape(text).replace("\n","<br>")


def printable_html(report, location, generated, source_note="", logo_data_uri=""):
    """Self-contained HTML with no scripts, remote assets or private API calls."""
    e = escape
    sections = [
        ("Scout now","now","No qualifying recent/estimated-today pest milestones or disease signals in the represented data."),
        ("Next six days","future","No new disease outlooks or projected pest milestones in the represented data."),
        ("Verify host stage","stage_checks","Disease outlook unavailable." if report["stage_check_count"] is None else "No weather-triggered stage verification cues in represented data."),
        ("Root-zone checks","roots","Root-zone weather checks unavailable." if report["root_count"] is None else "No root-zone weather cue in represented data."),
        ("Bloom indicators","blooms","No reference bloom crossings in the represented window."),
        ("Regional guidance","regional","No matching regional advisory rows in this view."),
    ]
    def section(title,key,empty):
        frame=report[key]
        if frame.empty:
            content="<p>"+e(empty)+"</p>"
        else:
            thead="<tr>"+"".join("<th>"+e(c)+"</th>" for c in frame.columns)+"</tr>"
            body="".join("<tr>"+"".join("<td>"+_cell(v,c)+"</td>" for c,v in zip(frame.columns,row))+"</tr>"
                         for row in frame.itertuples(index=False,name=None))
            content="<table><thead>"+thead+"</thead><tbody>"+body+"</tbody></table>"
        return "<section><h2>"+e(title)+"</h2><p class='note'>"+e(report["captions"][key])+"</p>"+content+"</section>"
    source = "<p class='note'>"+e(source_note)+"</p>" if source_note else ""
    logo = f'<img class="brand-logo" alt="DPC Horticulture logo" src="{e(logo_data_uri,quote=True)}">' if logo_data_uri.startswith("data:image/webp;base64,") else ""
    warnings = "".join("<li>"+e(x)+"</li>" for x in report["warnings"])
    notes = "".join("<li>"+e(x)+"</li>" for x in report.get("model_notes",[]))
    notes += "<li>Weather-only screens assume susceptible hosts and pathogen presence. Estimated leaf wetness is not measured on site; irrigation, canopy and substrate conditions are not observed.</li>"
    notes += "<li>Threshold met is a conditional scouting cue, not confirmed disease. Possible thresholds include uncertain wetness; weather advisories are provisional. Not triggered does not rule out disease. No treatment recommendation is made.</li>"
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DPC Scout | Daily scouting report</title><style>
*{box-sizing:border-box}html{background:#DDD6C8}body{font:14px/1.45 system-ui,Arial,sans-serif;color:#272727;max-width:1230px;margin:24px auto;padding:22px;background:#F4F0E8;border-radius:12px}h1{font-size:31px;margin:0;color:#272727;letter-spacing:-.04em}.brand{display:flex;align-items:center;gap:13px;margin-bottom:10px;border-bottom:1px solid #BDB4A4;padding-bottom:12px}.brand-logo{width:74px;height:auto;object-fit:contain}h2{font-size:20px;color:#272727;border-bottom:2px solid #DDD6C8;padding-bottom:5px}p{margin:7px 0}section{margin:22px 0}.note{font-size:12px;color:#514C43}.metrics{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}.metric{flex:1;min-width:145px;border:1px solid #BDB4A4;border-left:4px solid #272727;border-radius:7px;padding:10px;background:#F4F0E8}.metric strong{font-size:22px;display:block}table{width:100%;border-collapse:collapse;font-size:12px;table-layout:auto}th{background:#DDD6C8;text-align:left;color:#272727}td,th{border-bottom:1px solid #D4CBBA;padding:8px;vertical-align:top;overflow-wrap:anywhere}tr:nth-child(even) td{background:#F0EBE0}a{color:#272727;text-decoration:underline}li{margin:5px 0}@media(max-width:600px){body{margin:8px;padding:12px}table{display:block;overflow-x:auto}}@media print{html,body{background:white}body{margin:0;padding:0;font-size:11pt;max-width:none;border-radius:0}thead{display:table-header-group}tr,.metric{break-inside:avoid}h2{break-after:avoid}table{font-size:9pt}a{color:inherit}}
</style></head><body>""" + (
        "<header class='brand'>"+logo+"<div><h1>DPC Scout</h1><p><strong>Daily nursery scouting report</strong> — "+e(location)+"</p></div></header><p>"+
        e(fmt_day(report["today"]))+" – "+e(fmt_day(report["end"]))+" · Generated "+e(generated)+"</p>"+
        "<p class='note'>Host filter: "+e(report["host_query"] or "All workbook hosts")+"</p>"+
        ("<p><strong>Growing stage:</strong> "+e(report["stage_note"])+"</p>" if report["stage_note"] else "")+
        "<div class='metrics'><div class='metric'>Today's estimated GDD 50<strong>"+_gdd(report["gdd_today"])+"</strong></div>"+
        "<div class='metric'>Projected GDD 50 • "+e(report["gdd_end_day"].strftime("%b %d"))+"<strong>"+_gdd(report["gdd_end"])+"</strong></div>"+
        "<div class='metric'>Insect milestones to check now<strong>"+str(report["now_pest_count"])+"</strong></div>"+
        "<div class='metric'>Upcoming insect milestones<strong>"+str(report["future_pest_count"])+"</strong></div>"+
        "<div class='metric'>Canopy disease weather signals<strong>"+("Unavailable" if report["disease_count"] is None else str(report["disease_count"]))+"</strong></div>"+
        "<div class='metric'>Root-zone checks<strong>"+("Unavailable" if report["root_count"] is None else str(report["root_count"]))+"</strong></div></div>"+source+
        ("<section><h2>Data coverage issues</h2><ul>"+warnings+"</ul></section>" if warnings else "")+
        "<section><h2>Coverage and limitations</h2><ul>"+notes+"</ul></section>"+
        "".join(section(*s) for s in sections)+"</body></html>"
    )
