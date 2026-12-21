"""Self-contained, escaped HTML; no scripts, CDN requests, or executed evidence."""

from collections import Counter
from html import escape


def render(state: dict) -> str:
    def e(value):
        return escape(str(value), quote=True)

    trajectory = state["trajectory"]
    positions = {s["step"]: n for n, s in enumerate(trajectory["steps"])}
    decisions = [d for group in state["submissions"].values() for d in group]
    decisions.sort(key=lambda d: min(positions[x["step"]] for x in d["evidence"]))
    complete = len(state["submissions"]) == len(state["chunks"])
    counts = Counter(d["category"] for d in decisions)
    vis = Counter(d["visibility"] for d in decisions)
    labels = {
        "D1": "Diagnosis", "D2": "Algorithm", "D3": "Architecture",
        "D4": "Configuration", "D5": "Implementation", "D6": "Revision",
        "D7": "Verification", "D8": "Submission",
    }
    total = len(decisions)
    rows = "".join(
        f'<tr><td><strong>{code}</strong><span class="category-name">{label}</span>'
        f'<div class="track"><span style="width:{counts[code] / max(total, 1) * 100:.1f}%"></span></div></td>'
        f'<td class="count">{counts[code]}</td></tr>'
        for code, label in labels.items())
    metadata = " · ".join(e(value) for value in
                          (trajectory.get("harness"), trajectory.get("model"))
                          if value and str(value).strip().lower() not in
                          {"unknown", "host-provided", "host-selected (unverified)", "saved-trajectory"})
    metadata = f'<p class="muted">{metadata}</p>' if metadata else ""
    cards = []
    for n, decision in enumerate(decisions, 1):
        excerpts = "".join(
            f'<p><a href="#step-{item["step"]}">Step {item["step"]}</a> · {e(item["field"])}</p><pre>{e(item["quote"])}</pre>'
            for item in decision["evidence"])
        links = " · ".join(f'<a href="#step-{number}">{number}</a>'
                           for number in sorted({x["step"] for x in decision["evidence"]}, key=positions.get))
        category = decision["category"]
        cards.append(f'<article><div class="card-meta"><span class="badge">{e(category)} · {e(labels.get(category, category))}</span>'
                     f'<span class="visibility">{e(decision["visibility"])}</span><span class="ordinal">{n:02d}</span></div>'
                     f'<p class="decision-text">{e(decision["summary"])}</p>'
                     f'<div class="step-links">Steps {links}</div>'
                     f'<details class="evidence"><summary>Supporting evidence</summary>{excerpts}</details></article>')
    steps = "".join(
        f'<details id="step-{step["step"]}"><summary>Step {step["step"]}</summary>'
        + "".join(f'<h4>{field.capitalize()}</h4><pre>{e(step[field])}</pre>'
                  for field in ("thought", "action", "observation") if step[field]) + '</details>'
        for step in trajectory["steps"])
    status = "Analysis complete" if complete else "Partial — analysis in progress"
    empty = ("No qualifying decisions were submitted." if complete else
             "No validated decisions yet. Incomplete extraction is not evidence that no decisions occurred.")
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>DX · Decision analysis</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f9;color:#202d40;font:15px/1.6 system-ui,sans-serif}}
main{{max-width:1180px;margin:auto;padding:44px 32px}}header{{border-top:4px solid #183d70;padding-top:22px;margin-bottom:24px}}
.eyebrow{{color:#52657e;font-size:12px;font-weight:700;letter-spacing:.16em;text-transform:uppercase}}
h1{{margin:6px 0;font-size:34px;line-height:1.2;letter-spacing:-.025em}}h2{{margin:0 0 18px;font-size:19px}}
.muted,.step-links{{color:#647286;font-size:13px}}.status{{display:inline-block;margin-top:12px;padding:4px 12px;border-radius:20px;background:#e6edf7;color:#204a80;font-size:12px;font-weight:650}}
.metrics{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:24px 0}}
.metric{{background:white;border:1px solid #dfe5ed;border-radius:10px;padding:18px 22px}}
.metric strong{{display:block;font-size:28px;line-height:1.25;font-variant-numeric:tabular-nums}}.metric span{{color:#647286;font-size:13px}}
.layout{{display:grid;grid-template-columns:280px minmax(0,1fr);gap:26px;margin-top:28px}}
aside,article,.task,.wide{{background:white;border:1px solid #dfe5ed;border-radius:10px}}
aside{{padding:22px;align-self:start}}article{{padding:22px;margin-bottom:14px}}
.card-meta{{display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:12px}}.badge{{background:#eaf0f8;color:#244c7e;padding:4px 9px;border-radius:5px;font-weight:650}}
.visibility{{color:#647286}}.ordinal{{margin-left:auto;color:#8895a6;font-variant-numeric:tabular-nums}}
.decision-text{{font-size:16px;margin:14px 0 9px;overflow-wrap:anywhere}}.step-links{{margin-bottom:12px}}
details{{padding:12px 0}}summary{{cursor:pointer;font-weight:600}}.task,.wide{{padding:16px 22px}}
.evidence{{border-top:1px solid #edf0f4;padding-bottom:0;font-size:13px}}.evidence summary{{color:#52657e;font-weight:500}}
table{{width:100%;border-collapse:collapse}}th{{font-size:11px;color:#647286;text-transform:uppercase;letter-spacing:.06em;text-align:left;padding-bottom:8px}}
td{{padding:12px 0;border-top:1px solid #edf0f4;vertical-align:top;font-size:13px}}.count{{text-align:right;font-weight:650;font-variant-numeric:tabular-nums}}
.category-name{{color:#647286;margin-left:9px}}.track{{height:3px;background:#edf1f6;border-radius:3px;margin-top:8px;margin-right:14px;overflow:hidden}}.track span{{display:block;height:100%;background:#7895bc}}
a{{color:#245b99;text-decoration:none}}a:hover{{text-decoration:underline}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#f7f9fc;border-radius:6px;padding:14px;font:12px/1.65 ui-monospace,monospace}}
.wide{{margin-top:28px}}.wide details{{border-top:1px solid #edf0f4}}h4{{margin:14px 0 6px;font-size:13px}}:target{{outline:2px solid #7895bc;outline-offset:3px}}
footer{{margin-top:28px;color:#7c8899;font-size:12px}}@media(max-width:760px){{main{{padding:24px 16px}}.layout{{grid-template-columns:1fr}}.metrics{{grid-template-columns:repeat(2,1fr)}}h1{{font-size:28px}}}}
@media print{{body{{background:white}}main{{padding:0}}article,.metric{{break-inside:avoid}}}}
</style></head><body><main><header><div class="eyebrow">DX · Coding agent trajectories</div><h1>Decision analysis</h1>
{metadata}<span class="status">{status}</span></header>
<div class="metrics"><div class="metric"><strong>{len(trajectory["steps"])}</strong><span>Recorded steps</span></div>
<div class="metric"><strong>{total}</strong><span>Decisions</span></div>
<div class="metric"><strong>{vis["Explicit"]}</strong><span>Explicit · {vis["Explicit"] / max(total, 1) * 100:.1f}%</span></div>
<div class="metric"><strong>{vis["Contextual"]}</strong><span>Contextual · {vis["Contextual"] / max(total, 1) * 100:.1f}%</span></div></div>
<details class="task"><summary>Task description</summary><pre>{e(trajectory["task"])}</pre></details>
<div class="layout"><aside><h2>Category distribution</h2><table><thead><tr><th>Category</th><th class="count">Count</th></tr></thead><tbody>{rows}</tbody></table></aside>
<section><h2>Decisions in recorded order</h2>{''.join(cards) or '<p>' + empty + '</p>'}</section></div>
<details class="wide"><summary>Recorded trajectory · {len(trajectory["steps"])} steps</summary>{steps}</details>
<footer>DX · Decision patterns in coding agents</footer>
</main></body></html>'''
