"""Portable, escaped HTML reports with no scripts or remote resources."""

from __future__ import annotations

from collections import defaultdict
from html import escape
import json

from .explorer import Analysis


def render_html(analysis: Analysis) -> str:
    report = analysis.to_dict()
    graph = report["graph"]
    nodes = graph["nodes"][:60]
    levels: dict[int, list[dict]] = defaultdict(list)
    for node in nodes:
        levels[len(node["completed"])].append(node)
    positions = {}
    for depth, group in levels.items():
        for row, node in enumerate(group):
            positions[node["id"]] = (35 + depth * 255, 40 + row * 100)
    width = max(700, 280 + max(levels, default=0) * 255)
    height = max(200, 70 + max((len(group) for group in levels.values()), default=1) * 100)
    edges = []
    for edge in graph["edges"]:
        if edge["source"] not in positions or edge["target"] not in positions:
            continue
        x1, y1 = positions[edge["source"]]
        x2, y2 = positions[edge["target"]]
        edges.append(f'<path d="M{x1+190},{y1+25} C{x1+220},{y1+25} {x2-30},{y2+25} {x2},{y2+25}" '
                     'fill="none" stroke="#536376" stroke-width="1.5" marker-end="url(#arrow)"/>'
                     f'<text x="{x1+197}" y="{(y1+y2)/2+17}" class="edge-label">{escape(edge["quest"])}</text>')
    boxes = []
    for node in nodes:
        x, y = positions[node["id"]]
        color = "goal" if node["goal"] else ("unknown" if node["can_reach_goal"] is None else
                                               ("safe" if node["can_reach_goal"] else "dead"))
        quantity = ", ".join(f"{key}: {value}" for key, value in node["items"].items()) or "no inventory"
        boxes.append(f'<a href="#state-{node["id"]}"><g class="{color}">'
                     f'<rect x="{x}" y="{y}" width="190" height="62" rx="10"/>'
                     f'<text x="{x+12}" y="{y+23}">S{node["id"]} · {"ending" if node["goal"] else str(len(node["completed"])) + " completed"}</text>'
                     f'<text x="{x+12}" y="{y+45}" class="inventory">{escape(quantity[:28])}</text></g></a>')
    findings = []
    for finding in report["findings"]:
        witness = " → ".join(finding["witness"]) or "initial state / no witness required"
        blockers = finding.get("blocked_quests", finding.get("initial_blockers", {}))
        details = "".join(f'<li><strong>{escape(name)}</strong>: {escape("; ".join(reasons))}</li>'
                          for name, reasons in blockers.items())
        findings.append(f'<article class="finding"><span class="badge {finding["severity"]}">{escape(finding["code"])}</span>'
                        f'<h3>{escape(finding["message"])}</h3><p class="label">SHORTEST REPRODUCTION</p>'
                        f'<code class="witness">{escape(witness)}</code>'
                        f'{"<ul>" + details + "</ul>" if details else ""}</article>')
    state_details = "".join(
        f'<details id="state-{node["id"]}"><summary>State S{node["id"]} · {escape(", ".join(node["completed"]) or "start")}</summary>'
        f'<pre>{escape(json.dumps(node, ensure_ascii=False, indent=2))}</pre></details>' for node in graph["nodes"]
    )
    status = report["status"]
    if status == "passed":
        headline = "The paths hold together."
    elif status == "inconclusive":
        headline = "The search needs more room."
    else:
        headline = "A thread needs attention."
    goal_path = " → ".join(report["goal_witness"] or []) or "No ending found in explored states"
    graph_note = "Showing the first 60 states. The JSON report contains the full explored graph." if len(graph["nodes"]) > 60 else "Select a state to inspect its facts and inventory."
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Asterloom · {escape(analysis.world.title)}</title>
<style>
:root{{color-scheme:dark;--bg:#10171d;--panel:#19232c;--ink:#e8ede8;--muted:#a0b1b7;--gold:#d3bc83;--line:#33434e}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 system-ui,sans-serif}}
main{{max-width:1160px;margin:auto;padding:40px 28px 70px}}header{{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);padding-bottom:22px}}
.brand{{font-size:24px;letter-spacing:3px;color:var(--gold)}}.tagline,.muted{{color:var(--muted)}}.eyebrow,.label{{font-size:11px;letter-spacing:2px;color:var(--gold)}}
h1{{font:clamp(32px,5vw,54px)/1.12 Georgia,serif;max-width:760px;margin:16px 0}}h2{{font-size:21px;margin-top:34px}}h3{{font-size:16px;font-weight:500}}
.hero{{padding:35px 0 25px}}.hero p{{max-width:780px}}.metrics{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}
.metric,.finding{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:20px}}.metric b{{display:block;font-size:27px;font-weight:500}}
.metric span{{font-size:12px;color:var(--muted)}}.badge{{display:inline-block;padding:4px 9px;border-radius:5px;font:11px ui-monospace,monospace;background:#243b36;color:#a3dfbc}}
.error,.issues{{background:#402a2e;color:#ffb2ac}}.warning,.inconclusive{{background:#403922;color:#f4d88c}}
.finding{{margin:14px 0}}.witness{{display:block;padding:12px 15px;background:#10181f;border-radius:8px;overflow-wrap:anywhere;color:#e1cfa1}}
code,pre{{font-family:ui-monospace,Consolas,monospace}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;color:#c3d1d7}}li{{margin:7px 0;color:var(--muted)}}
.graph{{overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:12px}}svg text{{fill:var(--ink);font:13px system-ui,sans-serif}}svg .inventory{{fill:#b7c6cd;font-size:11px}}
svg .edge-label{{font-size:9px;fill:#a5b6c1}}svg rect{{fill:#223b36;stroke:#53786a}}svg .dead rect{{fill:#412a30;stroke:#a26060}}svg .goal rect{{fill:#343b2b;stroke:#bca66e}}svg .unknown rect{{fill:#35332a;stroke:#90876b}}
details{{border-bottom:1px solid var(--line);padding:13px 0}}summary{{cursor:pointer}}a{{color:var(--gold)}}footer{{margin-top:36px;color:var(--muted);font-size:12px}}
@media(max-width:650px){{main{{padding:24px 16px}}.metrics{{grid-template-columns:repeat(2,1fr)}}header{{align-items:flex-start;gap:15px}}.tagline{{font-size:12px}}}}
</style></head><body><main>
<header><div class="brand">✦ ASTERLOOM</div><div class="tagline">Trace the story. Mend the path.</div></header>
<section class="hero"><p class="eyebrow">QUEST VERIFICATION / ALPHA 0.1</p><h1>{headline}</h1>
<p>{escape(analysis.world.title)} <span class="badge {status}">{status.upper()}</span></p>
<p class="muted">{("Exhaustive search completed within the supplied finite model." if analysis.complete else "Search stopped early. Unreachability and softlock conclusions are withheld.")} This report does not verify an external game engine or the author's narrative intent.</p></section>
<section class="metrics" aria-label="Search metrics"><div class="metric"><b>{len(analysis.states)}</b><span>reachable states explored</span></div>
<div class="metric"><b>{len(analysis.edges)}</b><span>legal transitions</span></div><div class="metric"><b>{len(analysis.findings)}</b><span>findings</span></div>
<div class="metric"><b>{"Yes" if report["goal_reachable"] else ("No" if analysis.complete else "Unknown")}</b><span>ending reachable</span></div></section>
<h2>Evidence & findings</h2>{"".join(findings) or '<p class="muted">No supported violations found. Every reachable pre-ending state has a path to the declared goals.</p>'}
<p class="label">ONE VALID ENDING PATH</p><code class="witness">{escape(goal_path)}</code>
<h2>The reachable world</h2><p class="muted">Green: can reach an ending. Red: cannot reach an ending. Gold: declared ending. Grey: unknown.</p>
<div class="graph"><svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" role="img" aria-label="Reachable state graph">
<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L0,6 L8,3 z" fill="#536376"/></marker></defs>{"".join(edges)}{"".join(boxes)}</svg></div>
<p class="muted">{graph_note}</p><h2>State evidence</h2>{state_details}
<footer>Asterloom / finite-model verification / no model or API was used to produce the verdict.</footer>
</main></body></html>'''
