import { Capacity } from "./capacity";
import { Care, Brand, useCare, Inbox } from "./care";
import React, { useState as S, useEffect as E, useRef as R } from "react";
import { createRoot } from "react-dom/client";
const $ = (v: any) => v ?? "—",
  num = (v: number) => String(v).padStart(2, "0"),
  room = (v: number) => "Room " + num(v);
const hash = location.hash.slice(1);
if (hash) {
  sessionStorage.fury = hash;
  history.replaceState(null, "", location.pathname + location.search);
}
const token = sessionStorage.fury,
  endpoint = Number(new URLSearchParams(location.search).get("endpoint"));
const ws = () => new WebSocket("ws://" + location.host + "/ws");
async function api(path, opts = {}) {
  let r = await fetch("/api/" + path, {
    ...opts,
    headers: { Authorization: "Bearer " + token, ...opts.headers },
  });
  if (!r.ok) throw Error("Request failed · " + r.status);
  return r;
}
const post = async (path, obj) =>
  (
    await api(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(obj),
    })
  ).json();
function Feed({
  id,
  pose = true,
  mini = false,
  preview = false,
  eid = "",
  idx = -1,
  freeze = false,
}) {
  const ref = R(null),
    pos = R(idx),
    opt = R(pose);
  pos.current = idx;
  opt.current = pose;
  const [lag, set] = S("");
  E(() => {
    let dead = false,
      last = 0,
      tm,
      prev = -2;
    async function draw() {
      let t = performance.now();
      try {
        if (!freeze && (!eid || prev !== pos.current)) {
          let cur = pos.current,
            r = await api(
              "frame/" +
                id +
                "?idx=" +
                cur +
                "&id=" +
                eid +
                "&thumb=" +
                mini +
                "&preview=" +
                preview,
            ),
            bmp = await createImageBitmap(await r.blob());
          if (dead) {
            bmp.close();
            return;
          }
          let canvas = ref.current,
            ctx = canvas.getContext("2d");
          canvas.width = bmp.width;
          canvas.height = bmp.height;
          ctx.drawImage(bmp, 0, 0);
          bmp.close();
          if (opt.current && !mini)
            for (let p of JSON.parse(r.headers.get("X-Pose"))) {
              const [x, y, w, h] = p.box;
              ctx.strokeStyle = "#7de4fc";
              ctx.lineWidth = 2;
              ctx.strokeRect(x * 960, y * 540, (w - x) * 960, (h - y) * 540);
              ctx.font = "bold 17px monospace";
              ctx.fillStyle = "#87eaff";
              ctx.fillText("T" + p.id, x * 960 + 6, y * 540 + 22);
              for (let [a, b] of [
                [0, 1],
                [0, 2],
                [2, 4],
                [1, 3],
                [3, 5],
                [0, 6],
                [1, 7],
                [6, 7],
                [6, 8],
                [8, 10],
                [7, 9],
                [9, 11],
              ]) {
                let [u, v] = [p.kp[a], p.kp[b]];
                if (Math.min(u[2], v[2]) < 0.26) continue;
                ctx.lineWidth = 4;
                ctx.beginPath();
                ctx.moveTo(u[0] * 960, u[1] * 540);
                ctx.lineTo(v[0] * 960, v[1] * 540);
                ctx.stroke();
                for (let k of [u, v]) {
                  ctx.beginPath();
                  ctx.arc(k[0] * 960, k[1] * 540, 5, 0, 7);
                  ctx.fillStyle = "#fff";
                  ctx.fill();
                }
              }
            }
          prev = cur;
          last = performance.now();
          set(
            eid
              ? "#" + r.headers.get("X-Frame")
              : Math.round(+r.headers.get("X-Lag") + last - t) + " ms",
          );
        }
      } catch {}
      if (performance.now() - last > 1200 && !eid && pos.current < 0)
        set("STALE");
      if (!dead)
        tm = setTimeout(
          draw,
          eid
            ? 22
            : Math.max(
                10,
                (preview ? 205 : mini ? 500 : 98) - performance.now() + t,
              ),
        );
    }
    draw();
    return () => {
      dead = true;
      clearTimeout(tm);
    };
  }, [id, eid, mini, preview, freeze, pose]);
  return (
    <div className="feed">
      <canvas ref={ref} width="960" height="540" />
      {!mini && (
        <small className={"lag " + (lag === "STALE" ? "red" : "")}>
          {lag || "Connecting"}
        </small>
      )}
    </div>
  );
}
function Ranks({ s, r, portrait = false }) {
  let order = r.scores
    .map((v, i) => i)
    .sort((a, b) => (r.scores[b] ?? -1) - (r.scores[a] ?? -1));
  let [open, set] = S(-1);
  return (
    <div className="ranks">
      {s.names.map((n, i) => {
        let rank = order.indexOf(i),
          v = r.scores[i];
        return (
          <button
            key={i}
            style={{ transform: "translateY(" + rank * 100 + "%)" }}
            onClick={() => set(i === open ? -1 : i)}
            title={r.facts[i]}
            className={
              "rank " +
              (!rank ? "leader " : "") +
              (i == 7 && v > 40 ? "alarm" : "")
            }
          >
            <i style={{ width: (v || 0) + "%" }} />
            <span>
              {open == i ? r.facts[i] : (i == 7 ? "⚠ " : "") + n}
              {!portrait && open != i && <small>{r.facts[i]}</small>}
            </span>
            <b>{v == null ? "N/A" : v.toFixed(1)}</b>
          </button>
        );
      })}
    </div>
  );
}
function Chart({ s }) {
  let a = s.chart.slice(-90),
    max = Math.max(800, ...a.map((x) => x[1])),
    n = Math.max(4, ...a.map((x) => x[0]));
  return (
    <div className="chart">
      <div className="line">
        <strong>Live load</strong>
        <small>
          ● Feeds {a.at(-1)?.[0]}　<span>● Oldest {a.at(-1)?.[1]} ms</span>　┄
          500 ms
        </small>
      </div>
      <svg
        width="100%"
        height="82"
        viewBox="0 0 600 90"
        preserveAspectRatio="none"
      >
        {[0, 30, 60, 89].map((y) => (
          <path key={y} d={"M0 " + y + "H600"} stroke="#243346" />
        ))}
        <path
          d={"M0 " + (88 - 42000 / max) + "H600"}
          stroke="#f7bf61"
          strokeDasharray="5 5"
        />
        {[0, 1].map((k) => (
          <polyline
            key={k}
            points={a
              .map((p, i) =>
                [
                  600 - (a.length - i - 1) * 6.7,
                  88 - (p[k] * 84) / (k ? max : n),
                ].join(","),
              )
              .join(" ")}
            stroke={k ? "#53dfc7" : "#389bff"}
            strokeWidth="2.4"
            fill="none"
          />
        ))}
      </svg>
      <small>
        ← {a.length}s history　/　scales {n} feeds · {max} ms
      </small>
    </div>
  );
}
function History({ frames, idx, seek }) {
  if (!frames.length) return null;
  const first = frames[0].t,
    time = frames.at(-1).t - first || 1;
  const X = (t) => Math.min(600, Math.max(0, ((t - first) / time) * 600));
  return (
    <div className="history">
      <div className="line">
        <small>Image height　/　down ↓</small>
        <small>
          <em>● Hip</em>　<span className="mint">● Shoulder</span>　┆ Trigger
        </small>
      </div>
      <svg
        viewBox="0 0 600 112"
        onClick={(e) => {
          let b = e.currentTarget.getBoundingClientRect(),
            pct = (e.clientX - b.left) / b.width;
          seek(
            Math.max(
              0,
              frames.findIndex((f) => f.t >= first + pct * time),
            ),
          );
        }}
      >
        {[25, 50, 75, 100].map((y) => (
          <path key={y} d={"M0 " + y + "H600"} stroke="#283444" />
        ))}
        <line
          stroke="#efbb60"
          x1={X(0)}
          x2={X(0)}
          y1="0"
          y2="110"
          strokeDasharray="4 4"
        />
        {["hip", "shoulder"].map((k, j) => (
          <path
            key={k}
            d={frames
              .map((f, i) =>
                f.features[k] == null
                  ? ""
                  : (i && frames[i - 1].features[k] != null ? "L" : "M") +
                    X(f.t) +
                    " " +
                    f.features[k] * 100,
              )
              .join(" ")}
            fill="none"
            stroke={j ? "#56dec7" : "#4cabff"}
            strokeWidth="2.5"
          />
        ))}
        <line
          x1={X(frames[idx]?.t || 0)}
          x2={X(frames[idx]?.t || 0)}
          y1="0"
          y2="112"
          stroke="white"
        />
      </svg>
      <div className="line">
        <small>{first} s</small>
        <small>0 = trigger</small>
        <small>+{frames.at(-1).t} s</small>
      </div>
    </div>
  );
}
function conflict(e) {
  return e.models?.some(
    (m) =>
      m.result &&
      (m.result.descent === "rapid") !== (e.kind === "Rapid descent"),
  );
}
function Evidence({ e, act, close, edit }) {
  let [frames, F] = S([]),
    [idx, I] = S(0),
    [speed, P] = S(0),
    [both, B] = S(false),
    [text, T] = S("");
  E(() => {
    api("clip/" + e.id)
      .then((r) => r.json())
      .then((a) => {
        F(a);
        I(
          Math.max(
            0,
            a.findIndex((f) => f.t >= -1.5),
          ),
        );
      });
  }, [e.id]);
  E(() => {
    if (!speed) return;
    let start = performance.now(),
      at = frames[idx]?.t || 0;
    let tm = setInterval(() => {
      let j = frames.findIndex(
        (f) => f.t >= at + ((performance.now() - start) * speed) / 1000,
      );
      if (j < 0) P(0);
      else I(j);
    }, 25);
    return () => clearInterval(tm);
  }, [speed, frames]);
  const f = frames[idx],
    ctl = (op, value = "") => act(op, value, e.id);
  return (
    <div className="shade" onClick={close}>
      <section className="modal" onClick={(ev) => ev.stopPropagation()}>
        <div className="line">
          <h2>
            Evidence　/　{room(e.room)} · T{e.track}
          </h2>
          <button onClick={close}>Close ×</button>
        </div>
        <div className="review">
          <div>
            <div className="duo">
              {both && <Feed id={e.room} eid={e.id} idx={idx} pose={false} />}
              <Feed id={e.room} eid={e.id} idx={idx} />
            </div>
            <input
              aria-label="Seek"
              type="range"
              min={0}
              max={frames.length - 1}
              value={idx}
              onChange={(ev) => {
                I(+ev.target.value);
                P(0);
              }}
            />
            <div className="tools">
              {[1, 4].map((n) => (
                <button key={n} onClick={() => P(n)}>
                  ▶ {n}×
                </button>
              ))}
              <button onClick={() => P(0)}>Pause</button>
              <button onClick={() => B(!both)}>Raw + pose</button>
              <b>{f?.t}s from trigger</b>
            </div>
            <History
              frames={frames}
              idx={idx}
              seek={(i) => {
                P(0);
                I(i);
              }}
            />
            <h3>{f?.caption}</h3>
            <div className="facts">
              {Object.entries(f?.features || {}).map(([k, v]) => (
                <span key={k}>
                  {k} <b>{String(v)}</b>
                </span>
              ))}
            </div>
            <h4>Append-only timeline　/　{e.wall}</h4>
            {e.log.map(([t, m], i) => (
              <div key={i} className="entry">
                <b>+{t}s</b> {m}
              </div>
            ))}
          </div>
          <div>
            <h3 className={e.kind.startsWith("Rapid") ? "red" : ""}>
              {e.kind}
            </h3>
            {conflict(e) && (
              <p className="amber">
                ⚠ Disagreement · compare the motion trace and model reading
                before disposition.
              </p>
            )}
            <p>
              Physical recovery ·{" "}
              {e.recovery ? "Upright at +" + e.recovery + "s" : "Unknown"}
            </p>
            {e.models.map((m, i) => (
              <div className="model" key={i}>
                <small>
                  {m.model.split("/")[1]} · {m.fps} FPS ·{" "}
                  {m.follow ? "follow-up" : "initial"}
                </small>
                <h4>
                  {m.status} {m.late && "· LATE "}{" "}
                  {m.elapsed && m.elapsed + "s"}
                </h4>
                {m.usage && (
                  <p>
                    Local tokens · {m.usage.prompt} input + {m.usage.completion}{" "}
                    output
                  </p>
                )}
                {m.result && (
                  <>
                    <p>{m.result.brief}</p>
                    <small>
                      {m.result.visibility} view · recovery {m.result.recovery}{" "}
                      · {m.offset}s relative start
                    </small>
                    <strong>
                      {m.result.descent} · {m.result.support} support ·{" "}
                      {m.result.posture}
                    </strong>
                    <p>{m.result.uncertainty}</p>
                    <div className="tools">
                      {m.result.timestamps.map((t, j) => (
                        <button
                          key={j}
                          onClick={() =>
                            I(
                              Math.max(
                                0,
                                frames.findIndex((f) => f.t >= t + m.offset),
                              ),
                            )
                          }
                        >
                          {t}s
                        </button>
                      ))}
                    </div>
                  </>
                )}
                <details>
                  <summary>Provenance & fields</summary>
                  <pre>{JSON.stringify(m, null, 2)}</pre>
                </details>
              </div>
            ))}
            <h4>
              {e.voice} · {e.source || "No reply source"}
            </h4>
            {e.details && <p>Initial reply · {e.details}</p>}
            <p>{e.transcript}</p>
            {e.dispatch && (
              <div className="simnotice">
                <b>Reviewer alert · simulation only</b>
                <p>
                  {e.dispatch.reason} · {e.dispatch.time} · {e.dispatch.id}
                </p>
                No emergency call or message was sent.
              </div>
            )}

            {edit && (
              <>
                <form
                  onSubmit={(ev) => {
                    ev.preventDefault();
                    ctl("reply", text);
                    T("");
                  }}
                >
                  <input
                    placeholder="Simulated keyboard reply"
                    value={text}
                    onChange={(ev) => T(ev.target.value)}
                  />
                  <button>Record</button>
                </form>
                <div className="tools">
                  <button onClick={() => ctl("ack")}>Acknowledge</button>
                  <button
                    disabled={!!e.receipt && !e.ack}
                    onClick={() => ctl("resolve")}
                  >
                    Resolve
                  </button>
                  <button
                    onClick={() => {
                      ctl("purge");
                      close();
                    }}
                  >
                    Purge
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
function Pair({ s, r }) {
  const [status, U] = S("Disconnected"),
    [level, L] = S(0),
    [linked, H] = S(false),
    vid = R(null),
    chan = R(null),
    audio = R(null);
  const e = s.events.find(
    (a) => a.room === endpoint && a.prompt != null && !a.resolved,
  );
  E(() => {
    if (!e || !linked) return;
    let j = e.prompt,
      id = e.id;
    api("audio/" + j)
      .then((r) => r.arrayBuffer())
      .then((b) => audio.current.decodeAudioData(b))
      .then((buf) => {
        let a = audio.current.createBufferSource();
        a.buffer = buf;
        a.connect(audio.current.destination);
        a.onended = () => chan.current?.send(JSON.stringify({ id, prompt: j }));
        a.start();
      })
      .catch(() => U("Audio unavailable"));
  }, [e?.id, e?.prompt, linked]);
  // A permanently paired room responds to each newly detected incident.
  const ongoing = R(null);
  const latest = s.events.find(
    (x) => x.room === endpoint && x.kind === "Rapid descent" && !x.resolved,
  );
  const listening = R(false);
  listening.current = latest?.voice === "Waiting";
  E(() => {
    if (!linked || !latest) return;
    if (latest.voice === "Asking") ongoing.current = latest.id;
    if (
      ongoing.current !== latest.id ||
      ![
        "No response",
        "Help requested",
        "Reports okay",
        "Declined help",
        "Unclear",
      ].includes(latest.voice)
    )
      return;
    ongoing.current = null;
    const ctx = audio.current;
    const j = latest.voice === "Help requested" ? 6 : latest.receipt ? 2 : 7;
    api("audio/" + j)
      .then((r) => r.arrayBuffer())
      .then((b) => ctx.decodeAudioData(b))
      .then((buf) => {
        if (ctx.state !== "running") return;
        const src = ctx.createBufferSource();
        src.buffer = buf;
        src.connect(ctx.destination);
        src.start();
      })
      .catch(() => U("Closing audio unavailable"));
  }, [linked, latest?.id, latest?.voice]);
  async function pair() {
    const ctx = (audio.current = new AudioContext({ sampleRate: 16000 }));
    await ctx.resume();
    let mic, cam;
    try {
      mic = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
    } catch {}
    if (r.source == "Browser")
      try {
        cam = await navigator.mediaDevices.getUserMedia({
          video: { width: 960, height: 540 },
        });
        vid.current.srcObject = cam;
      } catch {}
    const w = (chan.current = ws());
    w.onopen = () => {
      w.send(JSON.stringify({ token, pair: endpoint, mic: !!mic }));
      H(true);
      U(
        (mic ? "Mic active" : "Audio unavailable") +
          " · " +
          (cam
            ? "Webcam active"
            : r.source === "Browser"
              ? "Camera denied"
              : "Test endpoint"),
      );
      if (mic) {
        let src = ctx.createMediaStreamSource(mic),
          proc = ctx.createScriptProcessor(2048, 1, 1);
        src.connect(proc);
        proc.connect(ctx.destination);
        proc.onaudioprocess = (ev) => {
          let data = ev.inputBuffer.getChannelData(0),
            v = new Uint8Array(1 + data.length * 2);
          v[0] = 65;
          let samples = Int16Array.from(
            data,
            (x) => Math.max(-1, Math.min(x, 1)) * 32767,
          );
          v.set(new Uint8Array(samples.buffer), 1);
          L(Math.max(...samples) / 32767);
          if (
            listening.current &&
            w.readyState == 1 &&
            w.bufferedAmount < 65536
          )
            w.send(v);
        };
      }
      if (cam) {
        let canvas = document.createElement("canvas");
        canvas.width = 960;
        canvas.height = 540;
        let t = setInterval(() => {
          if (w.readyState != 1) return clearInterval(t);
          canvas.getContext("2d").drawImage(vid.current, 0, 0, 960, 540);
          if (w.bufferedAmount < 300000)
            canvas.toBlob(
              (b) => w.send(new Blob(["V", b])),
              "image/jpeg",
              0.78,
            );
        }, 100);
      }
    };
    w.onclose = () => {
      for (let stream of [mic, cam])
        stream?.getTracks().forEach((t) => t.stop());
      ctx.close();
      H(false);
      U("Disconnected · check exclusive pairing");
    };
  }
  return (
    <section className="endpoint">
      <h1>{room(endpoint)}　/　Device pairing</h1>
      <p>
        Consenting adults only. Microphone data stays on Fury. Do not stage a
        fall.
      </p>
      <button
        className="blue"
        onClick={() => (linked ? chan.current.close() : pair())}
      >
        {linked ? "Disconnect" : "Enable audio & authorized camera"}
      </button>
      <h3>{status}</h3>
      <meter min="0" max="1" value={level} />
      <h2>
        {e
          ? s.prompts[e.prompt]
          : s.events.find((a) => a.room == endpoint)?.voice}
      </h2>
      <p>{s.events.find((a) => a.room == endpoint)?.transcript}</p>
      <video ref={vid} muted autoPlay playsInline />
    </section>
  );
}
function App() {
  const [recent, Recent] = S(false),
    [s, D] = S(null),
    [focus, F] = S(1),
    [view, V] = S(
      new URLSearchParams(location.search).get("view") === "console"
        ? "Console"
        : "Care",
    ),
    [pose, P] = S(true),
    [count, C] = S(4),
    [page, G] = S(0),
    [eid, O] = S(""),
    [msg, M] = S(""),
    [stale, W] = S(true),
    [answer, Q] = S(null),
    [compare, B] = S(0),
    [file, A] = S(null);
  E(() => {
    let last = 0,
      tm = setInterval(() => W(Date.now() - last > 1800), 400);
    function connect() {
      let sock = ws();
      sock.onopen = () => sock.send(JSON.stringify({ token }));
      sock.onmessage = (m) => {
        D(JSON.parse(m.data));
        last = Date.now();
        W(false);
      };
      sock.onclose = () => setTimeout(connect, 1800);
    }
    if (token) connect();
    return () => clearInterval(tm);
  }, []);
  const voice = useCare(s, api, ws, token);
  if (!s)
    return (
      <div className="endpoint">
        <img src="/ui/hp.svg" alt="HP" width="62" />
        <h1>
          Fury Vision <em>/</em> Fall Review
        </h1>
        <p>
          {token
            ? "Connecting to local gateway…"
            : "Run ./fury links in the SSH session to open your authenticated console."}
        </p>
      </div>
    );
  let rs = s.rooms,
    r = rs.find((x) => x.id == focus) || rs[0],
    edit = s.role == "presenter",
    stats = s.stats,
    ev = s.events.find((e) => e.id === eid),
    inc = s.events.find(
      (e) =>
        e.room === r?.id &&
        (e.clientSession ?? null) === (r?.clientSession ?? null) &&
        !e.resolved,
    ),
    busy = s.events.reduce(
      (n, e) =>
        n + e.models.filter((m) => m.status.match(/Queued|Reviewing/)).length,
      0,
    );
  const action = async (op, value = 0, id = "") => {
    try {
      await post("control", { op, value, i: r?.id, id });
      M("");
    } catch (e) {
      M(e.message);
    }
  };
  const pin = (i) => {
    F(i);
    V("Console");
    B(0);
  };
  let bad = (x) => x.age == null || x.age > 1 || x.error,
    meet = (x) =>
      !bad(x) && x.p95 <= 500 && x.fps >= s.hz * 0.99 && x.decode >= 29.7;
  let cost =
    stats.kwh != null && s.rate != null
      ? "$" + (stats.kwh * s.rate).toFixed(6)
      : "N/A";
  if (!r) return <p>Reconfiguring rooms…</p>;
  let worst = rs.slice().sort((a, b) => (b.age ?? 999) - (a.age ?? 999))[0];
  const alert = inc && (
    <button
      className={"incident " + (inc.kind.startsWith("Rapid") ? "danger" : "")}
      onClick={() => O(inc.id)}
    >
      ⚠ {inc.kind}　·　{inc.voice}　↗
    </button>
  );
  let controls = edit && (
    <div className="tools">
      <button onClick={() => action("add", 1)}>+1</button>
      <button onClick={() => action("add", 4)}>+4</button>
      <button onClick={() => action("double")}>Double</button>
      <button onClick={() => action("remove")}>−1</button>
      <button onClick={() => action("ramp")}>
        {s.ramp ? "Ramping…" : "Ramp"}
      </button>
      <button onClick={() => action("hold")}>Hold</button>
      <button onClick={() => action("stop")}>Stop load</button>
      <button onClick={() => action("restore")} disabled={!s.validated}>
        Restore validated
      </button>
      <button className="blue" onClick={() => action("pair")}>
        ▶ Staged pair
      </button>
      <button onClick={() => action("wave")}>Wave</button>
    </div>
  );
  const label = (
    <footer>
      Research prototype | Simulated notifications | No emergency service
    </footer>
  );
  if (endpoint)
    return (
      <>
        {label}
        {edit && rs.some((x) => x.id === endpoint) ? (
          <Pair s={s} r={rs.find((x) => x.id === endpoint)} />
        ) : (
          <p>Presenter pairing unavailable</p>
        )}
      </>
    );
  const counters = (
    <div className="counters">
      {[
        [
          "Time / s",
          String(Math.max(0, Math.floor(r.pts || 0))).padStart(4, "0"),
        ],
        ["Frames", r.frames],
        ["Est. cost / USD", cost],
      ].map(([l, v]) => (
        <div key={l}>
          <small>{l}</small>
          {v}
        </div>
      ))}
    </div>
  );
  const modal = ev && (
    <Evidence key={ev.id} e={ev} edit={edit} act={action} close={() => O("")} />
  );
  if (view === "Portrait" && !voice.active?.live)
    return (
      <>
        {stale && <div className="danger">STALE</div>}
        <div className="portrait" onDoubleClick={() => V("Console")}>
          <div className="stage">
            <Feed id={r.id} pose={pose} />
            <strong>{r.caption}</strong>
          </div>
          <div className="observe">
            {bad(r) ? "STALE · " : ""}
            {room(r.id)} · {r.caption}
          </div>
          {counters}
          <small>
            GPU only · {r.buffer}s roll · age {r.video}s · PTS {r.pts}s
          </small>
          {alert}
          <Ranks s={s} r={r} portrait />
          <small>
            {r.change}　/　{r.ms} ms batch
          </small>
          <button onClick={() => V("Console")}>Exit portrait</button>
        </div>
        {label}
        {modal}
      </>
    );
  return (
    <>
      <Brand
        s={s}
        view={view}
        V={(v) => V(voice.active?.live && v === "Portrait" ? "Care" : v)}
        stale={stale}
      />
      {voice.active?.live && view !== "Care" && (
        <div className="onAir">
          Camera and microphone active{" "}
          <button onClick={() => V("Care")}>Return to Care</button>
          <button onClick={() => voice.end()}>Stop camera</button>
        </div>
      )}
      <Inbox s={s} stale={stale} act={action} open={O} />
      {view === "Capacity" ? (
        <Capacity
          s={s}
          act={action}
          stale={stale}
          edit={edit}
          Feed={Feed}
          msg={msg}
        />
      ) : view === "Care" ? (
        <>
          <Care
            api={api}
            s={s}
            r={r}
            pin={F}
            pose={pose}
            P={P}
            Feed={Feed}
            edit={edit}
            open={O}
            act={action}
            voice={voice}
            openScale={() => {
              V("Capacity");
              if (edit && !s.capacity.active) action("capacity", 3);
            }}
            stale={stale}
          />
          {msg && <p>{msg}</p>}
        </>
      ) : (
        <main>
          {stale && (
            <div className="danger">Gateway stale · last values frozen</div>
          )}
          <div className="strip">
            {[
              ["Requested", rs.length],
              ["Connected", rs.filter((x) => !bad(x)).length],
              ["On target · 3s", rs.filter(meet).length],
              ["Last validated", s.validated ?? "None"],
              ["In review", busy],
              ["Oldest state", num(worst.id) + " / " + $(worst.age) + "s"],
              [
                "Worst p95",
                rs.some((x) => x.p95)
                  ? Math.max(...rs.map((x) => x.p95)) + " ms"
                  : "N/A",
              ],
              ["Queue drops", rs.reduce((n, x) => n + x.drops, 0)],
            ].map(([l, v], j) => (
              <div key={l} className={j === 5 && bad(worst) ? "red" : ""}>
                <small>{l}</small>
                <b>{v}</b>
              </div>
            ))}
          </div>
          <div className="line toolbar">
            <div className="tools">
              <b className="mint">● {s.mode.toUpperCase()}</b>
              <small>{s.hz} Hz analysis　/　4 Hz UI</small>
            </div>
            {controls}
          </div>
          {msg && <p className="red">{msg}</p>}
          {view === "Wall" ? (
            <>
              <div className="line">
                <div className="tools">
                  {[1, 4, 9, 16, 36].map((n) => (
                    <button
                      className={n === count ? "sel" : ""}
                      key={n}
                      onClick={() => {
                        C(n);
                        G(0);
                      }}
                    >
                      {n}
                    </button>
                  ))}
                  <button
                    onClick={() => document.documentElement.requestFullscreen()}
                  >
                    Fullscreen
                  </button>
                </div>
                <div>
                  <button disabled={!page} onClick={() => G(page - 1)}>
                    ‹
                  </button>{" "}
                  {page + 1}{" "}
                  <button
                    disabled={(page + 1) * count >= rs.length}
                    onClick={() => G(page + 1)}
                  >
                    ›
                  </button>
                </div>
              </div>
              <div
                className="wall"
                style={{ "--cols": Math.sqrt(count) } as any}
              >
                {rs.slice(page * count, (page + 1) * count).map((x) => (
                  <button
                    key={x.id}
                    className={bad(x) ? "tile failed" : "tile"}
                    onClick={() => pin(x.id)}
                  >
                    <Feed id={x.id} mini={count > 1} />
                    <span>
                      {num(x.id)}　{bad(x) ? "STALE" : x.age + " s"}　
                      {count <= 16 && x.fps + " fps"}
                    </span>
                  </button>
                ))}
              </div>
            </>
          ) : view === "Sources" ? (
            <section className="sources">
              <h2>Approved sources</h2>
              <p>
                GMDCSA-24 · E. Alam et al. · CC BY 4.0 · 720p originals upscaled
                for replay
              </p>
              <p>
                Use staged or consented adults only. Never ask anyone to fall.
              </p>
              {edit && (
                <>
                  <div className="tools">
                    <button onClick={() => action("browser")}>
                      Add browser room
                    </button>
                    {s.sources.map((src) => (
                      <button key={src} onClick={() => action("rtsp", src)}>
                        Enable {src}
                      </button>
                    ))}
                    {rs.map((x) => (
                      <button
                        key={x.id}
                        onClick={() =>
                          window.open(
                            "?endpoint=" + x.id + "#" + token,
                            "_blank",
                            "noopener",
                          )
                        }
                      >
                        Pair {num(x.id)} {x.source}
                      </button>
                    ))}
                  </div>
                  <h3>Play on {room(r.id)}</h3>
                  <p>
                    Use Care for a voiced fall scenario. These clips test
                    detection on the selected feed.
                  </p>
                  <div className="tools">
                    {[
                      "AI · Walking",
                      "CAUCA · Walk",
                      "CAUCA · Pickup",
                      "CAUCA · Sit",
                      "AI · Seated",
                      "AI · Older adult fall",
                      "CAUCA · Chair",
                      "CAUCA · Walk & turn",
                      "CAUCA · Reach",
                      "CAUCA · Walking",
                    ].map((name, i) => (
                      <button key={i} onClick={() => action("play", 40 + i)}>
                        {name}
                      </button>
                    ))}
                  </div>
                  <p>
                    CAUCAFall v5 · Eraso, Muñoz, Muñoz &amp; Pinto · doi
                    10.17632/7w7fccy7ky.5 · CC BY 4.0 · resized, muted. AI
                    scenes generated locally with Wan 2.2.
                  </p>
                  <h3>GMDCSA-24 · Alam et al. · CC BY 4.0</h3>
                  <div className="tools">
                    {[
                      "Side descent",
                      "Floor sit",
                      "Phone",
                      "Pickup",
                      "Exercise A",
                      "Exercise B",
                      "Forward descent",
                      "Rise",
                    ].map((l, i) => (
                      <button key={i} onClick={() => action("play", i)}>
                        {l}
                      </button>
                    ))}
                  </div>
                  <form
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={(e) => {
                      e.preventDefault();
                      A(e.dataTransfer.files[0]);
                    }}
                    onSubmit={async (e) => {
                      e.preventDefault();
                      let p = new URLSearchParams(
                        new FormData(e.target) as any,
                      );
                      try {
                        let d = await (
                          await api("import?" + p, {
                            method: "POST",
                            body: file,
                          })
                        ).json();
                        action("play", d.value);
                      } catch {
                        M("Import failed · check MP4, consent and trim");
                      }
                    }}
                  >
                    <h3>Drop approved MP4 here</h3>
                    <input
                      type="file"
                      accept="video/mp4"
                      onChange={(e) => A(e.target.files[0])}
                    />
                    {file?.name}
                    <input name="label" required placeholder="Label" />
                    <label>
                      Start s
                      <input name="start" type="number" defaultValue="0" />
                    </label>
                    <label>
                      End s<input name="end" type="number" defaultValue="15" />
                    </label>
                    <label>
                      <input
                        type="checkbox"
                        name="consent"
                        value="true"
                        required
                      />
                      Approved adult footage
                    </label>
                    <button disabled={!file}>Import & play</button>
                  </form>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      action("floor", e.target.zone.value);
                    }}
                  >
                    Floor threshold · {room(r.id)} · normalized image y{" "}
                    <input
                      key={r.id}
                      type="number"
                      min=".35"
                      max=".98"
                      step=".01"
                      name="zone"
                      defaultValue={r.floor}
                    />
                    <button>Calibrate</button>
                  </form>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      action("rate", e.target.rate.value);
                      action("timeout", e.target.wait.value);
                    }}
                  >
                    USD/kWh{" "}
                    <input
                      name="rate"
                      type="number"
                      required
                      min="0"
                      step=".001"
                      defaultValue={s.rate}
                    />
                    Demo listening seconds{" "}
                    <input
                      name="wait"
                      type="number"
                      defaultValue={s.timeout}
                      min="2"
                      max="30"
                    />
                    <button>Apply</button>
                  </form>
                </>
              )}
            </section>
          ) : (
            <div className="grid">
              <div className="col">
                <section className="focus">
                  <div className="line">
                    <div className="tools">
                      <select
                        aria-label="Pinned room"
                        value={r.id}
                        onChange={(e) => pin(+e.target.value)}
                      >
                        {rs.map((x) => (
                          <option key={x.id} value={x.id}>
                            {room(x.id)}
                          </option>
                        ))}
                      </select>
                      <small className={bad(r) ? "red" : "mint"}>
                        ● {bad(r) ? "STALE" : r.source}　{r.age}s
                      </small>
                    </div>
                    <div className="tools">
                      <button
                        className={pose ? "sel" : ""}
                        onClick={() => P(!pose)}
                      >
                        Pose
                      </button>
                      <select
                        aria-label="Compare"
                        value={compare}
                        onChange={(e) => B(+e.target.value)}
                      >
                        <option value="0">Compare</option>
                        {rs
                          .filter((x) => x.id !== r.id)
                          .map((x) => (
                            <option key={x.id} value={x.id}>
                              {room(x.id)}
                            </option>
                          ))}
                      </select>
                    </div>
                  </div>
                  <div className="duo">
                    <div className="stage">
                      <Feed id={r.id} pose={pose} />
                      {bad(r) && <b className="flag">INPUT STALE</b>}
                      <strong>{r.caption}</strong>
                    </div>
                    {compare && rs[compare - 1] ? (
                      <div className="stage">
                        <Feed id={compare} pose={pose} />
                        <strong>
                          {room(compare)} · {rs[compare - 1].caption}
                        </strong>
                      </div>
                    ) : null}
                  </div>
                  <div className="buffer">
                    <span style={{ width: r.buffer * 5 + "%" }} />
                  </div>
                  <div className="line">
                    <small>
                      {r.buffer}s / 20s　·　video {$(r.video)}s　·　PTS{" "}
                      {$(r.pts)}s
                    </small>
                    <small>
                      {r.decode} → {r.fps} fps
                    </small>
                  </div>
                  {alert}
                  <div className="line foot">
                    <small>{r.decoder}　/　preview ≤8 fps</small>
                    <small>Queue {$(r.queue)} ms</small>
                  </div>
                </section>
                <section>
                  <Chart s={s} />
                  <details onToggle={(ev) => Recent(ev.currentTarget.open)}>
                    <summary>Recent frames · {room(r.id)}</summary>
                    <div className="duo">
                      {recent &&
                        [0.25, 0.5, 0.75].map((v) => (
                          <div key={v}>
                            <Feed
                              id={r.id}
                              idx={Math.floor(v * r.buffer * s.hz)}
                              mini={true}
                            />
                            <small>
                              ≈ −{(r.buffer * (1 - v)).toFixed(1)} s
                            </small>
                          </div>
                        ))}
                    </div>
                  </details>
                </section>
              </div>
              <div className="col">
                <section>
                  <div className="line">
                    <h3>Movement</h3>
                    <small>T{r.track || "—"}　/　live</small>
                  </div>
                  {counters}
                  <small>Relative activity score　/　select for evidence</small>
                  <Ranks s={s} r={r} />
                  <div className="line">
                    <small>{r.change}</small>
                    <small>{r.ms} ms batch</small>
                  </div>
                </section>
                <section>
                  <div className="line">
                    <h3>Rooms</h3>
                    {edit && (
                      <button onClick={() => action("stall")}>
                        Stall pinned · 5s
                      </button>
                    )}
                  </div>
                  <div className="rooms">
                    {rs.map((x) => (
                      <button
                        key={x.id}
                        className={
                          "line " +
                          (x.id === r.id ? "sel " : "") +
                          (bad(x) ? "failed" : "")
                        }
                        onClick={() => pin(x.id)}
                      >
                        <b>{num(x.id)}</b>
                        <span>
                          {x.stall
                            ? "FAULT"
                            : bad(x)
                              ? "STALE"
                              : x.fps + " fps"}
                        </span>
                        <span>{x.age}s</span>
                        <span>{$(x.p95)} ms</span>
                      </button>
                    ))}
                  </div>
                </section>
              </div>
              <div className="col">
                <section>
                  <div className="line">
                    <h3>Review queue</h3>
                    <small>{s.events.length} events</small>
                  </div>
                  <p className="sub">
                    Nemotron 3.5 Super VL · {stats.vl} · {s.depth[0]} queued
                    <br />
                    <span className="amber">
                      Cosmos Reason2 ·{" "}
                      {s.cosmos ? "configured" : "gated / unavailable"}
                    </span>
                    <br />
                    Parakeet · {s.asr ? "local" : "unavailable"}　/　
                    {r.paired ? "paired" : "audio unpaired"}
                  </p>
                  <div className="events">
                    {!s.events.length && (
                      <div className="empty">
                        No incidents in memory
                        <br />
                        <small>Watching for posture changes</small>
                      </div>
                    )}
                    {s.events.map((e) => (
                      <button
                        key={e.id}
                        className="event"
                        onClick={() => O(e.id)}
                      >
                        <div className="line">
                          <small>
                            {room(e.room)} · T{e.track}
                          </small>
                          <small>{e.wall} ↗</small>
                        </div>
                        <h3
                          className={
                            e.resolved
                              ? ""
                              : e.kind.startsWith("Rapid")
                                ? "red"
                                : "amber"
                          }
                        >
                          {e.resolved ? "Resolved · " : ""}
                          {e.kind}
                        </h3>
                        {e.voice}　{e.receipt}
                        {conflict(e) && (
                          <div className="amber">
                            ⚠ Model disagreement · human review
                          </div>
                        )}
                        <p>
                          {e.models[0]?.result?.brief || e.models[0]?.status}
                        </p>
                      </button>
                    ))}
                  </div>
                  {edit && (
                    <form
                      onSubmit={async (e) => {
                        e.preventDefault();
                        Q({ answer: "Retrieving records…" });
                        Q(await post("ask", { question: e.target.q.value }));
                      }}
                    >
                      <input
                        name="q"
                        defaultValue="Which rooms showed a rapid descent and who got back up?"
                      />
                      <button>Ask</button>
                    </form>
                  )}
                  {answer && (
                    <div>
                      <p>{answer.answer}</p>
                      {answer.records?.map((x) => (
                        <button key={x.id} onClick={() => O(x.id)}>
                          {num(x.room)} · {x.time}
                        </button>
                      ))}
                    </div>
                  )}
                  <button
                    onClick={async () => {
                      let a = document.createElement("a");
                      a.href = URL.createObjectURL(
                        await (await api("export")).blob(),
                      );
                      a.download = "evidence.json";
                      a.click();
                      URL.revokeObjectURL(a.href);
                    }}
                  >
                    Export event report ↓
                  </button>
                </section>
                <section>
                  <div className="line">
                    <h3>GB300</h3>
                    <small>{stats.sample}</small>
                  </div>
                  <div className="facts">
                    {[
                      ["Compute", stats.gpu, "%"],
                      ["Decode", stats.dec, "%"],
                      ["Encode", stats.enc, "%"],
                      ["Memory", stats.vram, " GiB"],
                      ["Power", stats.watts, " W"],
                      ["Thermal", stats.temp, "°C"],
                      ["CPU", stats.cpu, "%"],
                      ["RAM", stats.ram, "%"],
                      ["RX", stats.net, " Mb/s"],
                    ].map(([l, v, u]) => (
                      <span key={l}>
                        {l}
                        <b>
                          {$(v)}
                          {u}
                        </b>
                      </span>
                    ))}
                  </div>
                  <p className="sub">
                    GPU only　{stats.kwh?.toFixed(5)} kWh ·{" "}
                    {s.rate == null
                      ? "Set tariff in Sources"
                      : "$" + s.rate + "/kWh"}
                    <br />
                    Current cost / camera hour　
                    {s.rate != null && stats.watts
                      ? "$" +
                        ((stats.watts * s.rate) / 1000 / rs.length).toFixed(5)
                      : "N/A"}
                  </p>
                  <small>Last failure　{s.fault || r.error || "None"}</small>
                </section>
              </div>
            </div>
          )}
        </main>
      )}
      {label}
      {modal}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
