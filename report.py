from pathlib import Path
import html, json, sys


def report(root):
    d = json.loads((root / "run.json").read_text())
    p = d["profile"]
    s = d["stages"]
    esc = lambda a: html.escape(str(a))
    rows = ""
    bars = ""
    largest = max([500] + [j["p95"] or 0 for j in s])
    for j in s:
        color = "#e26064" if j["issues"] else "#328ce7"
        ms = j["p95"] or 0
        bars += f'<div class="bar">{j["n"]} <i style="background:{color};width:{ms / largest * 75}%"></i> {ms} ms</div>'
        rows += (
            "<tr>"
            + "".join(
                "<td>" + esc(x) + "</td>"
                for x in [
                    j["n"],
                    j["seconds"],
                    j["worst"],
                    ms,
                    j["events"],
                    j["renders"],
                    j["peak_gpu"],
                    j["peak_decode"],
                    j["peak_cpu"],
                    j["mean_publisher_cpu"],
                    ", ".join(j["issues"]) or "provisional",
                ]
            )
            + "</tr>"
        )
    special = ""
    if d.get("waves"):
        special = (
            "<h2>Simultaneous review opportunities</h2><table><tr><th>Planned</th><th>Triggered</th><th>Spread s</th><th>Nemotron returned</th><th>Clear s</th><th>Other age max s</th><th>Failure</th></tr>"
            + "".join(
                "<tr>"
                + "".join(
                    "<td>" + esc(x) + "</td>"
                    for x in [
                        w["planned"],
                        w["observed"],
                        w["spread"],
                        w["primary_completed"],
                        w["primary_clear"],
                        w["other_age_max"],
                        ", ".join(w["issues"]),
                    ]
                )
                + "</tr>"
                for w in d["waves"]
            )
            + "</table>"
        )
    if root.name in ["20261216-174402-quick-B", "20261216-174512-quick-B"]:
        special = "<section>Invalid preview measurement. Historical thumbnails entered the preview population. Retained as a failure example, excluded from comparisons.</section>"
    out = f"""<!doctype html><html><head><meta charset=utf-8><title>Fury Vision | {esc(d["id"])}</title><style>body{{margin:5% auto;width:92%;max-width:1200px;color:#142338;font:16px/1.55 system-ui}}header{{background:#0c2038;color:white;padding:32px;border-radius:12px;border-top:6px solid #1a98ff}}h1{{margin:8px 0}}h2{{margin-top:32px}}small{{letter-spacing:2px;color:#8ed5ff}}table{{border-collapse:collapse;width:100%}}td,th{{padding:12px;border-bottom:1px solid #d3dde7;text-align:left}}th{{font-size:13px;background:#e9f1f7}}pre{{padding:20px;background:#eef4fa;white-space:pre-wrap;overflow-wrap:anywhere}}.bar{{display:flex;align-items:center;gap:14px;margin:14px 0}}i{{height:20px;border-radius:4px}}section{{border-left:4px solid #eaa544;padding:12px 20px;background:#fff8ed}}</style></head><body><header><small>HP ZGX FURY　 /　 ENGINEERING RUN　 /　{esc(d["id"])}</small><h1>Fury Vision | Fall Review</h1>{esc(d["status"])}</header>
 <p>{esc(p["device"])}<br>{esc(p["source"])} · {p["hz"]} Hz target · {esc(p["vision"])}</p>
 <section>Validation pending. Quality unverified. No human-checked timing labels, independent Cosmos review or full voice / query stress validation. No physical cameras or physical network measured. B includes the rendered wall and focused headless Chromium view. The flagship service was starting separately during the first quick ramp. A measures decode only.</section>
 <h2>Worst room p95 · scheduled to {"decode" if p["mode"] == "A" else "state"}</h2>{bars}<p>Latency gate 500 ms · completion ≥99% · gap ≤1 s. Deliberate fault: {p["deliberate"]}.</p>
 <table><tr>{"".join("<th>" + v + "</th>" for v in ["Feeds", "s", "Room", "p95 ms", "Events", "Previews", "GPU % peak", "DEC % peak", "CPU % peak", "Publisher % of core", "Outcome"])}</tr>{rows}</table>
 {special}<h2>Reproduce</h2><pre>{esc(d["command"])}</pre><p>See each stage directory for streams.csv, per-room timing traces, events.json and resources.csv. Timebase is host monotonic seconds. Measured bitrate includes clock SEI. No images, voices or transcripts included.</p><details><summary>Profile · SHA-256 {d["hash"]}</summary><pre>{esc(json.dumps(p, indent=2))}</pre></details><details><summary>Raw room measurements</summary><pre>{esc(json.dumps(s, indent=2))}</pre></details><p>Research prototype | Simulated notifications | No emergency service</p></body></html>"""
    path = root / "report.html"
    path.write_text(out)
    return path


if __name__ == "__main__":
    roots = (
        [Path(sys.argv[1])]
        if len(sys.argv) > 1 and sys.argv[1]
        else sorted(i.parent for i in Path("runs").glob("*/run.json"))
    )
    for r in roots:
        print(report(r))
