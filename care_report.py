"""Render this dated research brief from preserved benchmark and browser runs."""

import csv, json
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parent
runs = root / "runs"
first, second = [
    json.loads((runs / f"20261216-{i}-care.json").read_text())
    for i in ["183203", "183504"]
]
cases = first["tests"]
for trial in (first, second):
    assert [t["voice"] for t in trial["tests"]] == [
        "Help requested",
        "No response",
        "Reports okay",
    ]
    assert trial["unavailable_mic_blocked"] and trial["evidence_and_usage"]
    assert all(t["audience_redaction"] and t["review_open"] for t in trial["tests"])
ramp = runs / "20261216-173125-quick-B"
stages = list(csv.DictReader((ramp / "stages.csv").open()))
rooms = list(csv.DictReader((ramp / "4-2/streams.csv").open()))
waves = json.loads((runs / "20261216-174227-burst-D/run.json").read_text())["waves"]
assert len(rooms) == 4 and all(
    int(x["decoded"]) == 1800 and int(x["completed"]) == 600 and not int(x["drops"])
    for x in rooms
)
assert "17 passed" in (runs / "care-unit.txt").read_text()
assert "viewer and layout checks complete" in (runs / "care-regression.txt").read_text()


def stamp(case, key):
    return next(t for t, label in case["times"] if label == key)


help_s, silent_s, okay_s = [stamp(c, c["voice"]) for c in cases]
inp, out = [sum(t["usage"][k] for t in cases) for k in ["prompt", "completion"]]
pdf = root / "Fury-Vision-Fall-Review.pdf"
html = root / "state/care-report.html"
css = """
@page{size:letter;margin:0}
@font-face{font-family:Inter;src:url(../public/inter.woff2);font-weight:100 900}
*{box-sizing:border-box}body,h1,h2,h3,p{margin:0}body{font:16px/1.48 Inter,sans-serif;color:#122f48;font-variant-numeric:tabular-nums}
article{position:relative;width:816px;height:1056px;break-after:page;padding:38px 54px 0;border-top:8px solid #0096d6;background:linear-gradient(145deg,#edf8ff 0%,white 34%)}
article:last-child{break-after:auto}header,footer,.line,.grid,.bar,.stack{display:flex;align-items:center}
header{gap:13px;font-size:19px;font-weight:650;letter-spacing:-.7px;margin-bottom:34px}
img{width:42px;height:42px}header span{margin-left:auto;font-size:13px;letter-spacing:0;font-weight:500;color:#405d73}
footer{position:absolute;bottom:25px;left:54px;right:54px;border-top:1px solid #cadbe8;padding-top:12px;font-size:12px;color:#415e70;justify-content:space-between}
small,.cap{display:block;color:#006caa;text-transform:uppercase;font-weight:720;letter-spacing:1.8px;font-size:12px}
h1,h2,h3{line-height:1.12;letter-spacing:-1.9px}h1{font-size:55px;margin:12px 0 18px;font-weight:690}h2{font-size:39px;margin:9px 0 14px;font-weight:670}h3{font-size:21px;letter-spacing:-.6px;margin:24px 0 9px}
p{color:#345065}p.intro{font-size:19px;line-height:1.45}strong{font-weight:670;color:#103353}
.grid{align-items:stretch;gap:15px;margin:22px 0}.box,.dark,.band{border-radius:13px;padding:20px 23px}.box,.band{background:#eaf5fd}.grid>div{flex:1}
.dark{background:#07375f;color:white;margin:24px 0;padding:27px 28px}.dark p{color:#e2f3ff;font-size:15px}
.dark small{color:#88ddff}.dark h2{font-size:34px;letter-spacing:-1px;margin:10px 0 14px}
.stat{font-size:34px;font-weight:680;letter-spacing:-1.4px;color:#006cb4;line-height:1.25;margin:0 0 6px}.box p,.band p{font-size:15px}
.line{align-items:start;gap:18px;border-bottom:1px solid #d8e3eb;padding:15px 0}.line b{min-width:33px;color:#007aca;font-size:19px}
.line span{display:block;font-weight:700;letter-spacing:-.2px;margin-bottom:3px}.line p{font-size:15px}
.note{font-size:13px;line-height:1.5;color:#4b687d;margin-top:16px}.warn{background:#fff1df;border-left:4px solid #b15205;border-radius:0 10px 10px 0;padding:15px 20px;margin:20px 0}.warn strong{color:#893800}
table{border-collapse:collapse;width:100%;font-size:15px;margin:20px 0 13px}th,td{padding:11px 9px;text-align:right;border-bottom:1px solid #d6e3ec}td:first-child,th:first-child{text-align:left}th{background:#eaf4fc;color:#234863;font-size:13px}
.band{margin:20px 0}.band h3,.box h3{margin-top:0}.bar{gap:15px;margin:13px 0;font-size:15px}.bar span{width:82px}.bar b{width:100px;text-align:right}.track{flex:1;background:#d8e6f1;height:16px;border-radius:5px}.track i{display:block;border-radius:5px;background:#007ac5;height:100%}
.stack{height:13px;width:100%;border-radius:6px;background:#16a096;overflow:hidden;margin:12px 0}.stack i{background:#0875c1;height:100%}.blue{color:#006db5}.green{color:#007368}
a{color:#006baa}.smallrow{display:flex;justify-content:space-between;gap:25px;font-size:15px}.smallrow b{font-size:16px}
"""
css += """
body{font-size:15px;line-height:1.42}header{margin-bottom:25px}
article{padding:31px 50px 0}h1{font-size:52px}h2{font-size:37px}h3{margin-top:18px}
p.intro{font-size:18px;line-height:1.38}.dark{padding:23px 25px;margin:19px 0}
.band,.box{padding:17px 19px}.band,.grid{margin:17px 0}.band p,.box p,.line p{font-size:14.5px}
table{margin:16px 0 10px}th,td{padding:9px}.note{font-size:12.5px;line-height:1.4;margin-top:13px}
.warn{padding:12px 17px;margin:16px 0}.line{padding:10px 0}
"""
css += """article:not(:first-child) main{zoom:0.95}article:first-child .dark{margin:27px 0;padding:27px}article:first-child .grid{margin:24px 0}article:first-child .note{font-size:13.5px}"""
pages = []


def page(tag, body):
    i = len(pages) + 1
    pages.append(f"""<article><header><img src="../public/hp.svg"/>Fury Vision &nbsp;|&nbsp; Fall Review <span>HP ZGX Fury &nbsp; / &nbsp; 16 December 2026</span></header>
    <main><small>0{i} &nbsp; / &nbsp; {tag}</small>{body}</main>
    <footer>Research prototype &nbsp; | &nbsp; Simulated notifications &nbsp; | &nbsp; No emergency service <b>0{i} &nbsp; / &nbsp; 04</b></footer></article>""")


page(
    "The care experience",
    f"""
<h1>After a possible fall,<br>ask the person first.</h1>
<p class="intro">An older adult who reaches the floor may be unable to reach a call button. A spoken question gives them another way to ask for help. A caregiver still needs to see what happened and decide how to respond.</p>
<div class="dark"><small>What the room hears</small><h2>“Are you okay? Did you fall?<br>Do you need help?”</h2>
<p>In a staged browser test, the assistant recognized a synthetic request for help {help_s:.2f} seconds after detection. The video model finished at {cases[0]["seconds"]:.2f} seconds. The voice check could begin while the longer review was still running.</p></div>
<h3>Why a second look matters</h3>
<p>Two people reach the floor within seconds. One appears to lose support. The other sits down deliberately. In the paired test, the video model described both as losing support. A caregiver can replay the descent, compare the two movement histories and challenge the model’s reading.</p>
<div class="grid"><div class="box"><div class="stat">20 seconds</div><p>Rolling video history in memory. The system pins the transition so a reviewer can revisit it after a long check-in.</p></div>
<div class="box"><div class="stat">4 rooms</div><p>Largest provisional continuous-vision test. All four used staged replay. Full voice and dual-model capacity remains unknown.</p></div></div>
<p class="note">This engineering study used staged research footage and synthetic replies. It did not evaluate real residents, emergency response times, care outcomes or clinical effectiveness. No calls or messages were sent to emergency services.</p>
""",
)
rows = "".join(
    f"""<tr><td>{label}</td><td>{stamp(c, c["voice"]):.2f} s</td><td>{c["seconds"]:.2f} s</td><td>{c["usage"]["total"]:,}</td><td>{"Simulated" if c["receipt"] else "None"}</td></tr>"""
    for label, c in zip(["Help requested", "Silence", "Reports okay"], cases)
)
page(
    "Voice and token usage",
    f"""
<h2>One question, three outcomes</h2>
<p class="intro">The same staged descent ran three times with a presenter and a read-only viewer. Each time, movement analysis triggered the check. The response source changed between runs.</p>
<table><tr><th>Test case</th><th>Voice outcome</th><th>Video review</th><th>Tokens</th><th>Notification</th></tr>{rows}</table>
<p class="note">First series. Seconds start at the incident trigger. Video review includes queueing and preparation. A notification is a local receipt only. A repeat produced the same outcomes at +6.21 s, +30.65 s and +5.94 s, respectively.</p>
<h3>What happened in the silence test</h3>
<p>The browser played the first question and started listening at +{stamp(cases[1], "Waiting"):.2f} s. A second prompt followed at +{[t for t, k in cases[1]["times"] if k == "Asking"][1]:.2f} s. After two full eight-second listening periods and the closing message, the simulated receipt appeared at +{silent_s:.2f} s.</p>
<div class="band"><h3>Tokenomics &nbsp;·&nbsp; {inp + out:,} tokens in three video reviews</h3>
<div class="smallrow"><b class="blue">{inp:,} input &nbsp;·&nbsp; video and text</b><b class="green">{out:,} output &nbsp;·&nbsp; generated text</b></div>
<div class="stack"><i style="width:{100 * inp / (inp + out):.3f}%"></i></div>
<p>Local vLLM reported these counts. Speech and pose processing are separate. The console integrates sampled GPU board power and accepts a local electricity rate. No per-token fee or whole-system cost was assumed.</p></div>
<h3>What the reviewer could verify</h3>
<p>All incidents stayed open for human review, including the “okay” response. The audience saw the result without the transcript. A missing microphone blocked the test. The reviewer could open pinned evidence and inspect usage by call.</p>
<p class="note">Headless Chromium played stock Kokoro prompts and paced synthetic replies over the room connection. NVIDIA Parakeet TDT 0.6B v3 processed speech locally. Silence used timed zero audio. Laptop audio, room acoustics, background speakers and accessibility with intended users remain untested.</p>
<p class="note">Browser records &nbsp; / &nbsp; 20261216-183203-care &nbsp; · &nbsp; 20261216-183504-care</p>
""",
)
bars = "".join(
    f"""<div class="bar"><span>{r["n"]} room{"s" if r["n"] != "1" else ""}</span><div class="track"><i style="width:{float(r["p95"])}%"></i></div><b>{r["p95"]} ms</b></div>"""
    for r in stages
)
page(
    "Continuous vision benchmark",
    f"""
<h2>Four independent replay streams</h2>
<p class="intro">The HP ZGX Fury kept all four rooms within the provisional latency target over a one-minute stage. The test stopped at the configured cap. A larger count was never challenged.</p>
<div class="band"><h3>Slowest room at each stage &nbsp;·&nbsp; p95 latency</h3>{bars}
<p class="note">Bars span 0–100 ms. The target was 500 ms. Latency starts at scheduled presentation and ends at the motion state update. At four rooms, 95% of updates in the slowest room finished within 77.514 ms. Its p99 was 79.493 ms.</p></div>
<h3>What the workstation processed</h3>
<p>One NVIDIA GB300 used NVDEC for H.264 decode and TensorRT FP16 for RTMDet-s at 640 × 640 and RTMPose-m at 256 × 192. Each independent RTSP/TCP receiver decoded 1080p at 30 fps, sampled 10 frames per second for analysis and refreshed scores at 4 Hz.</p>
<div class="grid"><div class="box"><div class="stat">7,200</div><p>Frames decoded across four rooms. Each room decoded all 1,800 scheduled frames.</p></div>
<div class="box"><div class="stat">2,400</div><p>Analysis samples completed. Each room processed all 600 scheduled samples with zero reported drops.</p></div></div>
<h3>How to read this result</h3>
<p>Each stage had seven seconds of warm-up and 60 measured seconds with two headless Chromium views. The replay files were converted from 720p to 1080p with a two-second GOP and measured 4.10–4.11 Mbit/s per stream. The publisher and broker used 5.07% of one CPU core on average at four streams.</p>
<p class="note">Stage B included tracking, pose, scoring, buffers and rendering. It excluded speech, video review requests and Q&amp;A. The model server was starting separately. Loopback transport tested zero physical cameras and no external network. Throughput cannot establish detection quality.</p>
<p class="note">Run &nbsp; / &nbsp; 20261216-173125-quick-B &nbsp; · &nbsp; Profile SHA-256 prefix &nbsp; {(ramp / "profile.sha256").read_text()[:16]}</p>
""",
)
rows = "".join(
    f"""<tr><td>{w["planned"]} room{"s" if w["planned"] != 1 else ""}</td><td>{w["primary_completed"]} / {w["planned"]}</td><td>{w["primary_clear"]:.2f} s</td><td>Failed</td></tr>"""
    for w in waves
)
page(
    "Limits and next decisions",
    f"""
<h2>Video review missed the deadline</h2>
<p class="intro">At four active rooms, even a single review opportunity exceeded the ten-second target. All seven Nemotron reviews returned across three waves. No wave met the full two-model requirement.</p>
<table><tr><th>Simultaneous cases</th><th>Nemotron returns</th><th>Backlog cleared</th><th>Full gate</th></tr>{rows}</table>
<p class="note">Stage D measured the primary review queue. Other rooms reached a maximum sampled age of 0.17 s in the first two waves. All four rooms had an opportunity in the last wave.</p>
<div class="warn"><strong>Full-pipeline capacity remains unverified.</strong> Access to Cosmos-Reason2 8B and 2B returned HTTP 401. Human-checked onset and floor-contact timings were missing. Stage C stopped at preflight. No 15-minute validation run took place.</div>
<h3>Checks that changed the interpretation</h3>
<div class="line"><b>01</b><div><span>The benchmark caught a broken feed.</span><p>A five-second interruption lost 150 frames and 50 samples. The 5.098-second analysis gap failed the gate. The browser showed the stale room and recovery.</p></div></div>
<div class="line"><b>02</b><div><span>Shorter batch waits gave no clear advantage.</span><p>At four rooms, a 3 ms batch wait gave 76.408 ms p95 versus 77.549 ms with zero wait. One trial per setting cannot establish a repeatable gain.</p></div></div>
<div class="line"><b>03</b><div><span>Check real rooms and hard cases before deployment.</span><p>All 17 automated checks passed. Next, test real microphones with consent, verify labeled controlled sits and falls, secure model access and measure queueing and generation before repeating the full benchmark.</p></div></div>
<p class="note">Primary &nbsp; / &nbsp; NVIDIA Nemotron 3.5 Super VL 120B A12B NVFP4. Earlier decode-only diagnostic A measured 35.832 ms p95 at one stream during model startup. Selected records on 16 Dec 2026 &nbsp; / &nbsp; 173718 A, 173457 fault, 174629 and 174738 B, 174627 C, 174227 D.</p>
<p class="note">Staged footage &nbsp; / &nbsp; E. Alam et al., <a href="https://doi.org/10.1016/j.dib.2024.110892">GMDCSA-24</a>, <a href="https://doi.org/10.5281/zenodo.12921216">dataset v2</a>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Audio removed, clips resized and retimed for replay. No footage, recordings, transcripts or credentials are included.</p>
""",
)
html.write_text(
    '<!doctype html><meta charset="utf-8"><title>Fury Vision | Fall Review — engineering results on HP ZGX Fury</title><style>'
    + css
    + "</style>"
    + "".join(pages)
)
with sync_playwright() as pw:
    b = pw.chromium.launch()
    p = b.new_page()
    p.goto(html.as_uri())
    p.emulate_media(media="print")
    p.evaluate("document.fonts.ready")
    gaps = p.evaluate(
        """Array.from(document.querySelectorAll('article'), a=> Math.round(a.querySelector('footer').getBoundingClientRect().top-a.querySelector('main').getBoundingClientRect().bottom))"""
    )
    print("Clearance above footers", gaps)
    temp = html.with_suffix(".pdf")
    p.pdf(path=str(temp), print_background=True, prefer_css_page_size=True)
    b.close()
    assert min(gaps) > 7
    temp.replace(pdf)
