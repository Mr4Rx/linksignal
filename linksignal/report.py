"""Render a self-contained static report, with no scripts or remote assets."""

from collections import Counter
from html import escape

from .core import classify, summarize

STYLE = """
:root{color-scheme:dark;--bg:#101826;--card:#172235;--muted:#aebdd3;--line:#354863;--green:#63e1bd;--blue:#87acfc;--red:#ff9b9f}
*{box-sizing:border-box}body{background:var(--bg);color:#f4f7fc;font:16px/1.55 system-ui,sans-serif;margin:0}
main{max-width:1050px;margin:auto;padding:32px 18px 52px}header{margin-bottom:18px}
h1{font-size:clamp(2rem,8vw,4rem);line-height:1;letter-spacing:-.06em;margin:.25em 0}
h2{margin:0 0 12px;font-size:1.1rem}.eyebrow{letter-spacing:.14em;font-weight:750;color:var(--green)}
p,.muted{color:var(--muted)}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(235px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin:0 0 12px}
.number{font-weight:750;font-size:2rem;letter-spacing:-.04em}.stats{display:flex;flex-wrap:wrap;gap:14px;color:var(--muted);font-size:.9rem}
svg{display:block;width:100%;height:auto;min-height:150px}svg text{fill:var(--muted);font:13px system-ui,sans-serif}
.key span{margin-right:12px}.gateway{color:var(--green)}.remote{color:var(--blue)}.failed{color:var(--red)}
.tablewrap{overflow:auto}table{border-collapse:collapse;width:100%;font-size:.92rem}th,td{text-align:left;border-bottom:1px solid var(--line);padding:8px;white-space:nowrap}
footer{font-size:.87rem;padding-top:8px}.muted{font-size:.9rem}ul{margin:0;padding-left:21px}
"""


def number(value, suffix=""):
    return "—" if value is None else f"{value:.1f}{suffix}"


def chart(samples):
    bounds = 880, 175
    height_max = max([10.0] + [p.latency_ms for s in samples
                              for p in (s.gateway, s.remote) if p.latency_ms is not None])
    h = 112
    x = lambda i: 60 + i * 790 / max(1, len(samples) - 1)
    y = lambda ms: 22 + h * (1 - ms / height_max)
    marks = []
    for l in (0, .5, 1):
        yy = y(height_max * l)
        marks.append(f'<line x1="60" y1="{yy}" x2="850" y2="{yy}" stroke="#354863"/>'
                     f'<text x="4" y="{yy + 4}">{height_max*l:.0f} ms</text>')
    for name, color, strip_y in (("gateway", "#63e1bd", 150), ("remote", "#87acfc", 161)):
        last = None
        for i, sample in enumerate(samples):
            p = getattr(sample, name)
            xx = x(i)
            if not p.reachable:
                marks.append(f'<circle cx="{xx:.1f}" cy="{strip_y}" r="4" fill="#ff9b9f"/>')
            if p.latency_ms is None:
                last = None
                continue
            yy = y(p.latency_ms)
            if last is not None:
                marks.append(f'<line x1="{last[0]:.1f}" y1="{last[1]:.1f}" x2="{xx:.1f}" '
                             f'y2="{yy:.1f}" stroke="{color}" stroke-width="1.8"/>')
            marks.append(f'<circle cx="{xx:.1f}" cy="{yy:.1f}" r="2" fill="{color}"/>')
            last = (xx, yy)
    marks += ['<text x="4" y="154">GW</text>', '<text x="4" y="170">Remote</text>']
    return (f'<svg viewBox="0 0 {bounds[0]} {bounds[1]}" role="img" '
            f'aria-label="Paired latency over time and lines of unanswered probes">{"".join(marks)}</svg>')


def render(samples):
    counts = Counter(map(classify, samples))
    cards = []
    for name, label in (("gateway", "Local gateway"), ("remote", "Internet endpoint")):
        s = summarize(samples, name)
        cards.append(f'<section class="card"><h2>{label}</h2>'
                     f'<div class="number">{number(s["unanswered_pct"], "%")}</div>'
                     f'<div class="muted">Unanswered · {s["successes"]}/{s["total"]} replied</div>'
                     f'<div class="stats"><span>p50 {number(s["p50"], " ms")}</span>'
                     f'<span>p95 {number(s["p95"], " ms")}</span></div></section>')
    outcomes = "".join(f"<li>{label}: <strong>{counts[label]}</strong></li>" for label in
                       ("Both responding", "Remote only failed", "Gateway only failed", "Both failed"))
    rows = []
    for s in samples:
        def cell(probe):
            if not probe.reachable:
                return "No reply"
            return number(probe.latency_ms, " ms") if probe.latency_ms is not None else "Reply"
        rows.append(f"<tr><td>{escape(s.utc)}</td><td>{cell(s.gateway)}</td>"
                    f"<td>{cell(s.remote)}</td><td>{classify(s)}</td></tr>")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LinkSignal · Connection Report</title><style>{STYLE}</style>
<main><header><div class="eyebrow">NETWORK FIELD NOTES</div><h1>LinkSignal</h1>
<p>{len(samples)} paired checks · UTC · No endpoint addresses recorded</p></header>
<div class="grid">{''.join(cards)}<section class="card"><h2>Paired outcomes</h2>
<ul>{outcomes}</ul></section></div>
<section class="card"><h2>Latency across samples</h2>{chart(samples)}
<div class="key"><span class="gateway">● Gateway</span><span class="remote">● Internet endpoint</span>
<span class="failed">● No reply</span></div></section>
<section class="card"><h2>Read the signals carefully</h2><ul>
<li><strong>Both failed:</strong> a local path issue is possible. Check the cable, Wi-Fi, or gateway.</li>
<li><strong>Only remote failed:</strong> the local gateway answered; the remote path or endpoint may be at fault.</li>
<li><strong>Only gateway failed:</strong> the gateway may ignore or deprioritize ICMP despite forwarding traffic.</li>
</ul></section>
<section class="card tablewrap"><h2>Pair log</h2><table><thead><tr>
<th scope="col">Time (UTC)</th><th scope="col">Gateway</th><th scope="col">Remote</th>
<th scope="col">Outcome</th></tr></thead><tbody>{''.join(rows)}</tbody></table></section>
<footer><p>These are ICMP probe results, not measured game packet loss. The paired checks are sequential, not simultaneous.</p></footer>
</main></html>"""
