"""Generate a zero-backend demo with the very same audit engine as the CLI."""
from html import escape
from pathlib import Path
import json
from sentinel import audit, benchmark, FAULTS

ROOT = Path(__file__).parent
RUNS = {name: audit(11, name) for name in FAULTS}
SCORE = benchmark()


def pct(value):
    return "—" if value is None else f"{value:.0%}"


def panel(key, data):
    hold = data["status"] == "hold"
    rows = []
    for step in data["trace"]:
        if step["tool"].startswith("slice:"):
            label = escape(step["tool"].split(":")[1].title())
            cols = "".join(f"<td>{value['flagged']}/{value['rows']}</td>" for value in step["result"].values())
            rows.append(f"<tr><th scope='row'>{label}</th>{cols}</tr>")
    table = ("<table><caption>Site-level evidence · flagged rows / total</caption><thead>"
             "<tr><th scope='col'>Check</th><th scope='col'>North</th><th scope='col'>South</th></tr></thead>"
             f"<tbody>{''.join(rows)}</tbody></table>") if rows else "<p>No site checks triggered. All four screens ran.</p>"
    before = data["study"]["reference"]["South"]
    after = data["study"]["current"]["South"]
    trace = escape(json.dumps(data["trace"], indent=2))
    return (f'<section id="run-{key}" {"hidden" if key != "compound" else ""}>'
            f'<h2>{escape(key.replace("-", " ").title())}</h2>'
            '<div class="metrics"><div><small>ROW-COUNT BASELINE</small><b>PASS</b><span>200 → 200 rows</span></div>'
            f'<div><small>AUDIT GATE</small><b class="{"warn" if hold else ""}">{"HOLD" if hold else "CLEAR*"}</b>'
            f'<span>{len(data["hold_reasons"])} reasons to hold</span></div>'
            f'<div><small>SOUTH · COMPLETE CASES</small><b>{pct(before["rate"])} → {pct(after["rate"])}</b>'
            f'<span>{before["positive"]}/{before["eligible"]} → {after["positive"]}/{after["eligible"]}</span></div></div>'
            f'{table}<details><summary>Inspect tool trace</summary><pre>{trace}</pre></details></section>')


def build():
    options = "".join(f'<option value="{s}" {"selected" if s == "compound" else ""}>'
                      f'{escape(s.replace("-", " ").title())}</option>' for s in FAULTS)
    head = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Cohort Sentinel • Audit Console</title>
<style>
:root{color-scheme:dark;--ink:#deecec;--muted:#a5babb;--mint:#78f3ce;--panel:#102121;--edge:#2d4547}
*{box-sizing:border-box}body{margin:auto;max-width:980px;padding:clamp(1rem,5vw,4rem);background:#071414;color:var(--ink);font:1rem/1.55 system-ui,sans-serif}
.eyebrow,small{font-family:ui-monospace,monospace;letter-spacing:.09em;color:var(--mint)}h1{font-size:clamp(2.8rem,8vw,6.3rem);letter-spacing:-.075em;line-height:.97;margin:.25em 0}
.intro{max-width:58ch;color:var(--muted);font-size:1.14rem}label{display:block;margin:2rem 0 .3rem;font-weight:700}select,summary{font:inherit}select{max-width:100%;background:var(--panel);padding:.65rem;border:1px solid var(--edge);border-radius:.45rem;color:var(--ink)}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:.65rem}.metrics div,details{background:var(--panel);padding:1rem;border:1px solid var(--edge);border-radius:.65rem}.metrics b,.metrics span{display:block}.metrics b{font-size:clamp(1.65rem,4vw,2.3rem);color:var(--mint)}.metrics .warn{color:#ffc083}.metrics span,footer{color:var(--muted)}
table{width:100%;text-align:left;border-collapse:collapse;margin:1.1rem 0}caption{text-align:left;font-weight:bold}th,td{padding:.5rem .2rem;border-bottom:1px solid var(--edge)}details{margin:1rem 0}summary{cursor:pointer}pre{overflow:auto;font-size:.82rem}footer{border-top:1px solid var(--edge);padding-top:1rem;margin-top:2rem}a{color:var(--mint)}[hidden]{display:none}
</style>
<main><p class="eyebrow">RESEARCH METHODS / SYNTHETIC DATA</p><h1>Cohort Sentinel</h1>
<p class="intro">Same number of rows. A different conclusion. Replay an audit of two simulated hospital feeds to see what a row-count check misses.</p>
<label for="scenario">Replay a scenario</label>
"""
    end = """<footer>*Clear means the fixture cleared these four checks, not that it is fit for clinical use. This browser view replays precomputed offline traces. No uploads, patient data, AI calls, or server required. <a href="https://github.com/nathannunes/cohort-sentinel">Source and methods</a></footer>
</main><script>
const select = document.querySelector('#scenario');
function show(){for(const panel of document.querySelectorAll('section[id^="run-"]')) panel.hidden=panel.id!=='run-'+select.value;}
select.addEventListener('change',show); show();
</script></html>
"""
    return (head + f'<select id="scenario">{options}</select>' +
            "".join(panel(k, v) for k, v in RUNS.items()) +
            f'<p><strong>Fixture benchmark:</strong> agent held {SCORE["offline_agent"]["TP"]} of 25 planted-fault runs; row counting held {SCORE["row_count_baseline"]["TP"]} of 25. Both cleared 5 of 5 clean runs.</p>' + end)


if __name__ == "__main__":
    (ROOT / "demo.html").write_text(build(), encoding="utf-8")
