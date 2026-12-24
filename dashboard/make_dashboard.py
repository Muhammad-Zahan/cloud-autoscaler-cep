"""
Builds dashboard/dashboard.html from the CSV and PNG files in data/.
Run from the repo root:   python dashboard/make_dashboard.py
It only displays your real results. The three headline numbers are plain
arithmetic on columns of your own CSV files and are skipped if a column is missing.
"""
import base64
import csv
import html
import math
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if HERE.name.lower() == "dashboard" else HERE
DATA = ROOT / "data"
OUT = ROOT / "dashboard" / "dashboard.html"

# Main part of the page: what the report needs.
MAIN_TABLES = [
    ("baseline_comparison.csv", "Predictive vs reactive: queue and completed requests"),
    ("cost_report.csv", "Cost: predictive vs reactive"),
    ("fault_campaign_summary.csv", "Fault tests (6 fault types, 5 runs each)"),
    ("forecast_slo_analysis.csv", "Forecast error vs SLO violations"),
    ("sizing_analysis.csv", "Sizing: M/M/c estimate vs measured"),
]
MAIN_IMAGES = [
    ("traffic_graph.png", "Traffic over 24 hours"),
    ("queue_comparison.png", "Queue during the flash sale"),
    ("total_completed_requests_comparison.png", "Total completed requests"),
]
# Collapsed at the bottom: extra material, not needed in the report.
EXTRA_TABLES = [
    ("hpa_replay_results.csv", "HPA replay"),
    ("keda_replay_results.csv", "KEDA replay"),
    ("live_replay_results.csv", "Live replay on the cluster"),
    ("forecast_results.csv", "Forecast results"),
    ("predictive_decisions.csv", "Predictive decisions (first rows)"),
    ("hpa_scaling_timeline.csv", "HPA scaling timeline (first rows)"),
    ("keda_scaling_timeline.csv", "KEDA scaling timeline (first rows)"),
]
EXTRA_IMAGES = [
    ("maximum_queue_comparison.png", "Maximum queue (CHECK: disagrees with the table)"),
    ("remaining_queue_comparison.png", "Remaining queue"),
    ("queue_graph.png", "Reactive queue over time"),
]
TARGETS = [
    ("p99 latency", "under 300 ms through the spike"),
    ("Dropped requests", "under 0.5%"),
    ("Cost", "at least 25% cheaper than the reactive baseline"),
    ("Fault tests", "6+ fault types, 5 runs each, 95% CIs"),
]


def read_rows(name):
    p = DATA / name
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def pair(rows, col):
    """Return (reactive, predictive) values of a column, or None."""
    vals = {}
    for r in rows:
        key = (r.get("approach") or "").strip().lower()
        vals[key] = num(r.get(col))
    a, b = vals.get("reactive"), vals.get("predictive")
    return (a, b) if a is not None and b is not None else None


def tiles():
    out = []
    p = pair(read_rows("cost_report.csv"), "worker_hours")
    if p and p[0] > 0:
        out.append((f"{(1 - p[1] / p[0]) * 100:.1f}%", "fewer worker-hours (predictive vs reactive, simulated)"))
        out.append((f"{p[0]:,.0f} / {p[1]:,.0f}", "worker-hours: reactive / predictive"))
    q = pair(read_rows("baseline_comparison.csv"), "maximum_queue")
    if q:
        out.append((f"{q[0]:,.0f} / {q[1]:,.0f}", "max queue: reactive / predictive"))
    return out


def fmt(cell):
    s = cell.strip()
    try:
        v = float(s)
    except ValueError:
        return html.escape(s), False
    if v != v:
        return "n/a", True
    if v in (float("inf"), float("-inf")):
        return ("&infin;" if v > 0 else "-&infin;"), True
    if v == int(v):
        return f"{int(v):,}", True
    return f"{v:,.2f}", True


def pretty(text):
    t = text.replace("_", " ").strip()
    return t[:1].upper() + t[1:]


def table(name, limit=100):
    p = DATA / name
    with open(p, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if not rows:
        return "<p class='muted'>File is empty.</p>"
    head, body = rows[0], rows[1:]
    h = "<div class='scroll'><table><thead><tr>"
    h += "".join(f"<th>{html.escape(pretty(c))}</th>" for c in head) + "</tr></thead><tbody>"
    for r in body[:limit]:
        h += "<tr>"
        for c in r:
            t, n = fmt(c)
            h += f"<td class='{'n' if n else ''}'>{t}</td>"
        h += "</tr>"
    h += "</tbody></table></div>"
    if len(body) > limit:
        h += f"<p class='muted'>Showing {limit} of {len(body)} rows.</p>"
    return h


def image(name, title):
    b64 = base64.b64encode((DATA / name).read_bytes()).decode()
    return (f"<figure><img alt='{html.escape(title)}' src='data:image/png;base64,{b64}' onclick='zoom(this)'>"
            f"<figcaption>{html.escape(title)}</figcaption></figure>")


def main():
    missing = []

    def tables(items):
        s = ""
        for name, title in items:
            if (DATA / name).exists():
                s += (f"<section><h2>{html.escape(title)}</h2>"
                      f"<p class='muted'>data/{name}</p>{table(name)}</section>")
            else:
                missing.append(name)
        return s

    def images(items):
        s = ""
        for name, title in items:
            if (DATA / name).exists():
                s += image(name, title)
            else:
                missing.append(name)
        return f"<div class='grid'>{s}</div>" if s else ""

    tl = "".join(f"<div class='tile'><div class='v'>{html.escape(v)}</div><div class='k'>{html.escape(k)}</div></div>"
                 for v, k in tiles())
    tg = "".join(f"<li><b>{html.escape(a)}:</b> {html.escape(b)}</li>" for a, b in TARGETS)

    main_html = (
        (f"<div class='tiles'>{tl}</div>" if tl else "")
        + f"<section><h2>Targets from the brief</h2><ul>{tg}</ul>"
          "<p class='muted'>The tables below do not contain p99 latency or drop rate for every approach. "
          "Check those numbers in your own results before saying a target is met.</p></section>"
        + tables(MAIN_TABLES[:2])
        + f"<section><h2>Graphs</h2><p class='muted'>Click to enlarge.</p>{images(MAIN_IMAGES)}</section>"
        + tables(MAIN_TABLES[2:])
    )
    extra = tables(EXTRA_TABLES)
    ex_img = images(EXTRA_IMAGES)
    if ex_img:
        extra += f"<section><h2>Other graphs</h2>{ex_img}</section>"
    extra_html = (f"<details class='extra'><summary>Extra material, not needed for the report</summary>{extra}</details>"
                  if extra else "")
    miss = ("<p class='muted'>Not found in data/: " + ", ".join(map(html.escape, missing)) + "</p>") if missing else ""

    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Flash Sale Autoscaler Results</title>
<style>
:root{{--bg:#f4f6fa;--card:#fff;--text:#14181f;--muted:#667085;--line:#e4e7ec;--accent:#2563eb;--soft:#eef3ff}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0d1117;--card:#151b23;--text:#e6edf3;--muted:#8b949e;--line:#2b333d;--accent:#6ea8ff;--soft:#1b2433}}}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}}
.wrap{{max-width:1100px;margin:auto;padding:0 16px}}
header{{background:var(--accent);color:#fff;padding:24px 0}}
header h1{{margin:0;font-size:26px}} header p{{margin:4px 0 0;opacity:.9;font-size:14px}}
main{{padding:20px 0 40px}}
h2{{font-size:17px;margin:0 0 4px}}
section,.extra{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin-bottom:14px}}
.muted{{color:var(--muted);font-size:13px;margin:4px 0 10px}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px;margin-bottom:14px}}
.tile{{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:10px;padding:12px 14px}}
.tile .v{{font-size:22px;font-weight:700}} .tile .k{{font-size:13px;color:var(--muted)}}
.scroll{{overflow:auto;max-height:400px;border:1px solid var(--line);border-radius:8px}}
table{{border-collapse:collapse;width:100%;font-size:13px}}
th,td{{padding:8px 12px;text-align:left;white-space:nowrap;border-bottom:1px solid var(--line)}}
th{{position:sticky;top:0;background:var(--soft);color:var(--accent)}}
td.n{{text-align:right;font-variant-numeric:tabular-nums}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px}}
figure{{margin:0}} img{{width:100%;border:1px solid var(--line);border-radius:8px;background:#fff;cursor:zoom-in;display:block}}
figcaption{{font-size:13px;color:var(--muted);margin-top:4px;text-align:center}}
.extra summary{{cursor:pointer;font-weight:600}} .extra section{{margin-top:12px;box-shadow:none}}
#lb{{display:none;position:fixed;inset:0;background:rgba(0,0,0,.85);z-index:20;align-items:center;justify-content:center;cursor:zoom-out}}
#lb img{{max-width:95vw;max-height:95vh;width:auto;cursor:zoom-out}}
</style></head><body>
<header><div class="wrap"><h1>Predictive Autoscaler for Flash Sales</h1>
<p>CE-439 Cloud and Distributed Computing &middot; Generated {datetime.now():%d %b %Y, %H:%M}</p></div></header>
<main><div class="wrap">
{main_html}
{extra_html}
{miss}
</div></main>
<div id="lb" onclick="this.style.display='none'"><img id="lbi" alt=""></div>
<script>function zoom(i){{document.getElementById('lbi').src=i.src;document.getElementById('lb').style.display='flex'}}</script>
</body></html>"""
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(page, encoding="utf-8")
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()