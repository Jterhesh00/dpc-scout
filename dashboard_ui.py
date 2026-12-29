"""DPC cream-first dashboard presentation. No change to model calculations."""
from base64 import b64encode
from html import escape
from pathlib import Path
from urllib.parse import urlparse
import pandas as pd

CREAM="#DDD6C8"
CHARCOAL="#272727"
SAGE="#6B8F71"
ORANGE="#C96C02"
PAPER="#F4F0E8"  # lighter cream surface derived from the supplied palette
EDGE="#C6BCAC"
PALE_SAGE="#E5EBDF"
PALE_ORANGE="#F7E8D5"

CSS=r"""
<style>
.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"]{background-color:#DDD6C8!important;color:#272727;}
[data-testid="stBaseButton-primary"],button[kind="primary"],button[kind="primaryFormSubmit"]{background:#272727!important;color:#F4F0E8!important;border-color:#272727!important;}
.dpc-brand,.dpc-metric,.dpc-day,.dpc-card,.dpc-empty{
  color:#272727;box-sizing:border-box;
}
.dpc-brand {display:flex;align-items:center;gap:18px;padding:12px 0 17px;margin:0 0 4px;
  border-bottom:1px solid #BDB4A4;}
.dpc-brand img{width:78px;height:auto;max-height:80px;flex-shrink:0;object-fit:contain;}
.dpc-brand h1{margin:0;padding:0;font-size:clamp(27px,4vw,38px);line-height:1.05;font-weight:800;letter-spacing:-.045em;color:#272727;}
.dpc-brand p{margin:6px 0 0;font-size:14px;color:#514C43;line-height:1.35;}
.dpc-metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,155px),1fr));gap:10px;margin:4px 0 13px;}
.dpc-metric{background:#F4F0E8;border:1px solid #BDB4A4;border-radius:10px;padding:13px 14px;min-width:0;}
.dpc-metric.primary{background:#272727;border-color:#272727;color:#DDD6C8;}
.dpc-metric .dpc-label{font-size:12px;line-height:1.3;font-weight:650;display:block;}
.dpc-metric .dpc-number{display:block;font-size:clamp(23px,3vw,32px);font-weight:780;line-height:1.14;margin:6px 0 2px;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;}
.dpc-metric .dpc-sub{display:block;font-size:12px;line-height:1.35;opacity:.82;}
.dpc-forecast{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,110px),1fr));gap:8px;margin:3px 0 14px;}
.dpc-day{background:#F4F0E8;border:1px solid #BDB4A4;border-radius:10px;min-width:0;padding:11px 10px;}
.dpc-day.today{border:2px solid #272727;padding:10px 9px;}
.dpc-day .day-name{font-size:12px;font-weight:700;margin-bottom:4px;}
.dpc-day .day-temp{display:flex;align-items:baseline;flex-wrap:wrap;gap:5px;margin:4px 0 7px;font-variant-numeric:tabular-nums;}
.dpc-day .day-temp strong{font-size:22px;line-height:1;}
.dpc-day .day-temp span{font-size:13px;color:#514C43;}
.dpc-day .day-gdd{font-size:12px;line-height:1.35;font-variant-numeric:tabular-nums;}
.dpc-day .day-status{font-size:11px;color:#514C43;line-height:1.28;margin-top:6px;overflow-wrap:anywhere;}
.dpc-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,360px),1fr));gap:12px;margin:7px 0 14px;align-items:start;}
.dpc-card{background:#F4F0E8;border:1px solid #BDB4A4;border-radius:11px;padding:14px 16px;min-width:0;border-top:3px solid #81796B;overflow-wrap:anywhere;}
.dpc-card[data-tone="threshold"]{border-top-color:#C96C02;}
.dpc-card[data-tone="possible"]{border-top:3px dashed #C96C02;}
.dpc-card[data-tone="advisory"],.dpc-card[data-tone="root"],.dpc-card[data-tone="bloom"]{border-top-color:#6B8F71;}
.dpc-card[data-tone="insect"]{border-top-color:#272727;}
.dpc-card-head{display:flex;align-items:center;gap:7px 9px;flex-wrap:wrap;justify-content:space-between;margin-bottom:8px;}
.dpc-card .dpc-when{color:#514C43;font-weight:600;font-size:12px;line-height:1.28;}
.dpc-tag{display:inline-block;background:#DDD6C8;color:#272727;border:1px solid #BDB4A4;border-radius:5px;padding:3px 7px;font-weight:700;font-size:11px;line-height:1.25;max-width:100%;}
.dpc-tag.threshold{background:#F4E3CC;border-color:#C96C02;color:#58370D;}
.dpc-tag.possible{background:#F7E8D5;border:1px dashed #C96C02;color:#58370D;}
.dpc-tag.advisory,.dpc-tag.root,.dpc-tag.bloom{background:#E5EBDF;border-color:#A7B9A2;color:#272727;}
.dpc-tag.insect{background:#272727;border-color:#272727;color:#DDD6C8;}
.dpc-card h3{font-size:18px;line-height:1.3;font-weight:760;margin:0 0 9px;color:#272727;padding:0;}
.dpc-card p{font-size:14px;line-height:1.45;margin:6px 0;color:#272727;}
.dpc-card .dpc-host{font-size:13px;color:#514C43;}
.dpc-card .dpc-host b{color:#272727;}
.dpc-outlook{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:5px;margin:10px 0;}
.dpc-outlook-day{border:1px solid #BDB4A4;border-radius:5px;padding:5px 6px;font-size:11px;line-height:1.25;background:#EEE8DC;min-width:0;}
.dpc-outlook-day b{display:block;font-size:11px;margin-bottom:2px;}
.dpc-outlook-day.threshold{background:#F4E3CC;border-color:#C96C02;}
.dpc-outlook-day.possible{background:#F7E8D5;border:1px dashed #C96C02;}
.dpc-outlook-day.advisory{background:#E5EBDF;border-color:#A7B9A2;}
.dpc-card details{font-size:13px;line-height:1.45;margin-top:10px;padding:8px 0 0;border-top:1px solid #D1C9BA;}
.dpc-card summary{cursor:pointer;font-weight:650;color:#272727;}
.dpc-card details p{font-size:13px;line-height:1.45;}
.dpc-card a{display:inline-block;color:#272727!important;text-decoration:underline;text-underline-offset:3px;margin-top:9px;font-size:12px;font-weight:650;}
.dpc-empty{border:1px solid #BDB4A4;background:#F4F0E8;border-radius:9px;padding:12px 15px;font-size:14px;line-height:1.4;margin:6px 0 12px;}
@media(max-width:530px){
  .dpc-brand{gap:12px;padding:7px 0 12px;}
  .dpc-brand img{width:60px;max-height:60px;}
  .dpc-brand h1{font-size:28px;}
  .dpc-brand p{font-size:12px;}
  .dpc-metrics{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;}
  .dpc-metric{padding:10px 11px;}
  .dpc-metric .dpc-number{font-size:24px;}
  .dpc-forecast{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;}
  .dpc-cards{grid-template-columns:1fr;gap:9px;}
  .dpc-card{padding:12px 13px;}
}
</style>
"""

def _text(value):
    return "" if value is None or pd.isna(value) else str(value)

def _e(value):
    return escape(_text(value),quote=True)

def logo_uri(path):
    """Use the exact supplied WEBP; fall back to the text header if missing."""
    try:
        raw=Path(path).read_bytes()
        if len(raw)<12 or raw[:4]!=b"RIFF" or raw[8:12]!=b"WEBP":
            return ""
        return "data:image/webp;base64,"+b64encode(raw).decode("ascii")
    except OSError:
        return ""

def brand_header(uri):
    logo=f'<img src="{escape(uri,quote=True)}" alt="DPC Horticulture logo">' if uri.startswith("data:image/webp;base64,") else ""
    return '<header class="dpc-brand">'+logo+'<div><h1>DPC Scout</h1><p>Daily nursery scouting forecast</p></div></header>'

def metric_grid(items):
    """(label, value, subtext, primary) records. Wrapping is responsive."""
    sections=[]
    for label,value,sub,primary in items:
        style="dpc-metric primary" if primary else "dpc-metric"
        extra=f'<span class="dpc-sub">{_e(sub)}</span>' if sub else ""
        sections.append(f'<div class="{style}"><span class="dpc-label">{_e(label)}</span><strong class="dpc-number">{_e(value)}</strong>{extra}</div>')
    return '<div class="dpc-metrics">'+"".join(sections)+"</div>"

def _num(value,digits=0):
    if value is None or pd.isna(value):
        return "—"
    return f"{float(value):,.{digits}f}"

def forecast_grid(projection,today):
    cards=[]
    for r in projection.to_dict("records"):
        d=r["Date"]
        # Missing weather and cumulative values remain missing, not zero.
        cls="dpc-day today" if d==today else "dpc-day"
        date_label=("Today · " if d==today else d.strftime("%a")+" · ")+d.strftime("%b %d")
        high=_num(r.get("Forecast high (°F)"))
        low=_num(r.get("Forecast low (°F)"))
        high+=( "°" if high!="—" else "")
        low+=( "°" if low!="—" else "")
        daily=_num(r.get("Daily GDD 50"),1)
        annual=_num(r.get("Projected cumulative GDD 50"),1)
        status=_text(r.get("Status"))
        cards.append(f'<div class="{cls}"><div class="day-name">{_e(date_label)}</div><div class="day-temp"><strong>{_e(high)}</strong><span>/ {_e(low)} F</span></div><div class="day-gdd">Daily GDD <b>{_e(daily)}</b></div><div class="day-gdd">Total GDD <b>{_e(annual)}</b></div><div class="day-status">{_e(status)}</div></div>')
    return '<div class="dpc-forecast">'+''.join(cards)+"</div>"

def _source_link(value):
    url=_text(value)
    p=urlparse(url)
    if p.scheme in {"http","https"} and p.netloc:
        return f'<a href="{_e(url)}" target="_blank" rel="noopener noreferrer">Research source</a>'
    return ""

def _tone(key,status):
    if key=="roots":return "root"
    if key=="blooms":return "bloom"
    if status.startswith("Insect / mite"):return "insect"
    if "Possible threshold" in status or "Possible elevated risk" in status:return "possible"
    if "Threshold met" in status or "Elevated risk" in status:return "threshold"
    if "verify stage" in status.lower():return "possible"
    if "Weather advisory" in status or "Watch — highly susceptible cultivars" in status or key=="regional":return "advisory"
    return "neutral"

def _outlook(value):
    if not value:return ""
    abbreviations={
        "Elevated risk — susceptible cultivars":"Elevated",
        "Possible elevated risk — susceptible cultivars":"Poss. elevated",
        "Watch — highly susceptible cultivars":"Watch",
        "Weather advisory":"Advisory",
        "Threshold met":"Threshold",
        "Possible threshold":"Possible",
        "Dormant / stage not met":"Stage not met",
        "Weather cue — verify stage":"Verify stage",
        "Not triggered":"No cue",
    }
    cells=[]
    for line in value.splitlines():
        day,sep,status=line.partition(" — ")
        if not sep:continue
        tone=_tone("",status)
        cells.append(f'<div class="dpc-outlook-day {tone}" title="{_e(status)}"><b>{_e(day)}</b>{_e(abbreviations.get(status,status))}</div>')
    return '<div class="dpc-outlook" aria-label="Seven-day weather scouting outlook">'+"".join(cells)+"</div>"


def _card(title,when,status,host,action,detail,source,key,outlook=""):
    tone=_tone(key,status)
    head=f'<div class="dpc-card-head"><span class="dpc-when">{_e(when)}</span><span class="dpc-tag {tone}">{_e(status)}</span></div>'
    host_line=f'<p class="dpc-host"><b>Hosts:</b> {_e(host)}</p>' if host else ""
    action_line=f'<p>{_e(action)}</p>' if action else ""
    detail_line=f'<details><summary>Weather trigger</summary><p>{_e(detail)}</p></details>' if detail else ""
    return f'<article class="dpc-card" data-tone="{tone}">'+head+f'<h3>{_e(title)}</h3>'+host_line+action_line+_outlook(outlook)+detail_line+_source_link(source)+"</article>"

def report_cards(frame,key):
    """All rows are presented; no silent truncation or re-ranking."""
    out=[]
    for r in frame.to_dict("records"):
        if key in {"now","future","roots","stage_checks"}:
            action=_text(r["What to scout / why"])
            detail=""
            if " Weather: " in action:
                action,detail=action.split(" Weather: ",1)
            out.append(_card(_text(r["Finding"]),_text(r["When"]),_text(r["Type / status"]),
                             _text(r["Host plants"]),action,detail,r.get("Source"),key,_text(r.get("Daily outlook"))))
        elif key=="blooms":
            status=_text(r["Timing"])
            action=f"{_text(r['Event'])} · {_num(r['GDD 50'])} GDD 50"
            out.append(_card(_text(r["Bloom indicator"]),_text(r["Date"]),status,"",action,"",r.get("Source"),key))
        elif key=="regional":
            action=" · ".join(x for x in [_text(r["Timing / trigger"]),_text(r["Scouting action"])] if x)
            out.append(_card(_text(r["Pest"]),_text(r["Applicability"]),_text(r["Advisory"]),_text(r["Hosts"]),
                             action,"",r.get("Source"),key))
        else:
            raise ValueError("Unknown scouting report section.")
    return '<div class="dpc-cards">'+"".join(out)+"</div>"

def empty_state(message):
    return f'<p class="dpc-empty">{_e(message)}</p>'
