import { CameraSetup, CameraPanel, capture } from "./camera";
import React, { useEffect, useState, useRef } from "react";
import {
  Play,
  Square,
  Mic,
  MicOff,
  AudioLines,
  Volume2,
  Video,
  CircleCheck,
  Activity,
  Radio,
  ShieldCheck,
  ChevronRight,
  ScanLine,
  PhoneOutgoing,
  UserRound,
  Clock3,
  ArrowUpRight,
  Layers,
  ChartNoAxesColumn,
  FileSearch,
  PersonStanding,
  Cpu,
  Maximize2,
  Eye,
  Siren,
  Bell,
  History,
  TriangleAlert,
  Coins,
  ChartPie,
} from "lucide-react";

const formats = {
  help: "Fall + request for help",
  silent: "No reply test",
  mic: "Live microphone",
  okay: "Okay sample",
};
const n = (v) => (v == null ? "—" : v.toLocaleString("en-US"));
const roomName = (id) => "Room " + String(id).padStart(2, "0");

// One presenter-initiated audio connection owns one room. A live camera can handle successive incidents.
// Synthetic reply audio follows the same transport and recognition path as the mic.
export function useCare(s, api, ws, token) {
  const session = useRef(null),
    cached = useRef(new Map()),
    actual = useRef(s);
  actual.current = s;
  const [active, setActive] = useState(null),
    [error, setError] = useState(""),
    [level, setLevel] = useState(0);
  const end = (why = "") => {
    let a = session.current;
    if (!a) return;
    session.current = null;
    clearTimeout(a.timer);
    clearTimeout(a.alarm);
    clearInterval(a.capture);
    if (a.video) {
      a.video.pause();
      a.video.srcObject = null;
    }
    a.w?.close();
    a.stream?.getTracks().forEach((t) => t.stop());
    if (a.proc) a.proc.onaudioprocess = null;
    a.ctx?.close();
    setActive(null);
    setLevel(0);
    setError(why);
  };
  useEffect(() => {
    const leave = () => end();
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      end();
    };
  }, []);
  function resume(a) {
    if (!a.live) return end();
    if (session.current !== a) return;
    a.prior.add(a.event);
    if (a.prior.size > 64) a.prior.delete(a.prior.values().next().value);
    a.event = null;
    a.attempt = 0;
    a.finishing = false;
    a.listening = false;
    a.heard.clear();
    setActive({
      id: a.id,
      mode: a.mode,
      live: true,
      session: a.session,
      status: "Monitoring movement",
    });
  }
  function practice() {
    const a = session.current;
    if (a?.live && !a.event && a.w?.readyState === 1)
      a.w.send(JSON.stringify({ op: "practice" }));
  }
  function packet(a, samples) {
    if (a.w?.readyState !== 1 || a.w.bufferedAmount > (a.live ? 260000 : 48000))
      return;
    const bytes = new Uint8Array(1 + samples.length * 2);
    bytes[0] = 65;
    bytes.set(
      new Uint8Array(
        Int16Array.from(
          samples,
          (x) => Math.min(1, Math.max(-1, x)) * 32767,
        ).buffer,
      ),
      1,
    );
    a.w.send(bytes);
  }
  // Cache bytes only. Each click owns a fresh, gesture-unlocked audio context.
  function loadClip(idx) {
    if (!cached.current.has(idx)) {
      const get = async () => {
        for (let attempt = 0; attempt < 2; attempt++) {
          try {
            const r = await api("audio/" + idx, {
              signal: AbortSignal.timeout(7000),
            });
            const bytes = await r.arrayBuffer();
            if (bytes.byteLength < 44) throw Error();
            return bytes;
          } catch {
            if (attempt) {
              cached.current.delete(idx);
              throw Error(
                "Audio clip " +
                  idx +
                  " could not be loaded. Retry the demo or choose another response.",
              );
            }
          }
        }
      };
      cached.current.set(idx, get());
    }
    return cached.current.get(idx);
  }
  useEffect(() => {
    if (s?.role === "presenter")
      [0, 1, 2, 3, 4, 6, 7, 8].forEach((i) => loadClip(i).catch(() => {}));
  }, [s?.role]);
  async function sound(a, idx) {
    if (a.sounds[idx]) return a.sounds[idx];
    const bytes = await loadClip(idx);
    if (session.current !== a) return;
    try {
      return (a.sounds[idx] = await a.ctx.decodeAudioData(bytes.slice(0)));
    } catch {
      cached.current.delete(idx);
      throw Error(
        "Could not decode voice clip " + idx + ". Reload the tab and retry.",
      );
    }
  }
  function play(a, buf, finished) {
    if (!buf || session.current !== a) return;
    const src = a.ctx.createBufferSource();
    src.buffer = buf;
    src.connect(a.ctx.destination);
    src.onended = () => {
      if (session.current === a) finished();
    };
    src.start();
  }
  async function begin(id, mode, scene, stream = null) {
    if (session.current) {
      stream?.getTracks().forEach((t) => t.stop());
      return;
    }
    const a: any = {
      id,
      mode,
      stream,
      live: !!stream,
      sounds: {},
      prior: new Set(actual.current.events.map((e) => e.id)),

      heard: new Set(),
    };
    session.current = a;
    setError("");
    setActive({ id, mode, live: a.live, status: "Preparing voice check" });
    try {
      a.ctx = new AudioContext({ sampleRate: 16000 });
      a.alarm = setTimeout(() => {
        if (session.current === a && !a.armed)
          end(
            "Audio setup timed out. Check the tab’s sound permission and retry.",
          );
      }, 22000);
      await a.ctx.resume();
      if (mode === "mic") {
        a.stream =
          a.stream ||
          (await navigator.mediaDevices.getUserMedia({
            audio: { echoCancellation: true, noiseSuppression: true },
          }));
        if (session.current !== a) {
          a.stream.getTracks().forEach((t) => t.stop());
          return;
        }
        let source = a.ctx.createMediaStreamSource(a.stream),
          proc = (a.proc = a.ctx.createScriptProcessor(2048, 1, 1));
        source.connect(proc);
        proc.connect(a.ctx.destination);
        proc.onaudioprocess = (ev) => {
          if (session.current !== a) return;
          let x = ev.inputBuffer.getChannelData(0);
          if (a.listening) packet(a, x);
          setLevel(Math.min(1, Math.max(...x) * 3));
        };
        if (a.live)
          a.stream.getVideoTracks()[0].onended = () => {
            if (session.current === a)
              end("Camera disconnected. Monitoring stopped.");
          };
        a.stream.getAudioTracks()[0].onended = () => {
          if (session.current === a)
            end("Microphone disconnected. Check the room in person.");
        };
      }
      if (session.current !== a) return;
      // Fetch audio before cueing the replay, including the confirmation turn.
      await Promise.all(
        [0, 1, ...(mode === "help" ? [3] : mode === "okay" ? [4] : [])].map(
          (j) => sound(a, j),
        ),
      );
      if (session.current !== a) return;
      if (mode === "help") {
        try {
          await sound(a, 8);
        } catch {
          // A missing description must not prevent a genuine spoken help request.
          a.direct = true;
          setError(
            "Description unavailable. Playing the direct help request instead.",
          );
        }
      }
      if (session.current !== a) return;
      let w = (a.w = ws());
      w.onopen = () =>
        w.send(
          JSON.stringify(
            a.live
              ? { token, pair: 0, mic: true, liveCamera: true }
              : { token, pair: id, mic: true, care: mode, scene },
          ),
        );
      w.onmessage = (message) => {
        if (session.current !== a) return;
        clearTimeout(a.alarm);
        a.armed = true;
        if (a.live) {
          const result = JSON.parse(message.data);
          a.id = result.armed;
          a.session = result.session;
          setActive({
            id: a.id,
            mode,
            live: true,
            session: a.session,
            status: "Monitoring movement",
          });
          capture(a, end, () => session.current === a);
          return;
        }
        setActive({ id, mode, status: "Watching staged clip" });
        a.alarm = setTimeout(() => {
          if (session.current === a && !a.event)
            end(
              "No rapid descent detected. Check the live feed and replay the clip.",
            );
        }, 18500);
      };
      w.onclose = () => {
        if (session.current === a)
          end(
            a.live
              ? "Camera session ended. Check for an active test or another connected camera."
              : "Audio unavailable. Check that this room has no other paired device.",
          );
      };
    } catch (err) {
      if (session.current === a)
        end(
          err.message?.includes("clip ")
            ? err.message
            : mode === "mic"
              ? "Microphone unavailable. Allow access or choose a labeled test sample."
              : "Browser audio could not start. Allow sound in this tab and retry.",
        );
    }
  }
  useEffect(() => {
    const a = session.current;
    if (!s || !a?.armed) return;
    const e = s.events.find((e) =>
      a.event
        ? e.id === a.event
        : e.room === a.id &&
          !a.prior.has(e.id) &&
          (!a.live || e.clientSession === a.session) &&
          ["Rapid descent", "Practice check"].includes(e.kind),
    );
    if (!e) {
      if (a.event) resume(a);
      return;
    }
    if (!a.event) {
      a.event = e.id;
      setActive({
        id: a.id,
        mode: a.mode,
        event: e.id,
        live: a.live,
        session: a.session,
        status: "Voice check",
      });
    }
    if (e.resolved) {
      resume(a);
      return;
    }
    if (e.voice !== "Waiting" || a.attempt !== e.attempt) {
      a.listening = false;
      clearTimeout(a.timer);
    }
    if (e.voice === "Asking" && e.prompt != null && !a.heard.has(e.prompt)) {
      const j = e.prompt;
      a.heard.add(j);
      sound(a, j)
        .then((buf) =>
          play(a, buf, () => {
            if (a.event === e.id && a.w.readyState === 1)
              a.w.send(JSON.stringify({ id: e.id, prompt: j }));
          }),
        )
        .catch(() => end("Prompt playback failed. Check the room in person."));
    }
    if (e.voice === "Waiting" && a.attempt !== e.attempt) {
      a.attempt = e.attempt;
      a.listening = true;
      if (a.mode !== "mic") {
        const sample =
            a.mode === "help"
              ? a.sounds[e.attempt === 1 && !a.direct ? 8 : 3]
              : a.mode === "okay" && e.attempt === 1
                ? a.sounds[4]
                : null,
          pcm = sample?.getChannelData(0);
        const base = a.ctx.currentTime;
        let sent = 0;
        if (sample) play(a, sample, () => {});
        function pump() {
          if (session.current !== a || !a.listening || a.attempt !== e.attempt)
            return;
          const to = Math.floor((a.ctx.currentTime - base) * 10);
          if (to - sent > 12) {
            end("Audio timing interrupted. Please try the check again.");
            return;
          }
          while (sent < to) {
            const x = new Float32Array(1600);
            if (pcm) x.set(pcm.subarray(sent * 1600, (sent + 1) * 1600));
            packet(a, x);
            setLevel(Math.min(1, Math.max(...x) * 2));
            sent++;
          }
          a.timer = setTimeout(pump, 40);
        }
        pump();
      }
    }
    if (
      [
        "Audio unavailable",
        "Help requested",
        "Reports okay",
        "Declined help",
        "Unclear",
        "No response",
      ].includes(e.voice) &&
      !a.finishing
    ) {
      a.finishing = true;
      setLevel(0);
      if (!a.live) a.stream?.getTracks().forEach((t) => t.stop());
      if (e.voice !== "Audio unavailable")
        sound(a, e.voice === "Help requested" ? 6 : e.receipt ? 2 : 7)
          .then((buf) =>
            play(a, buf, () => {
              if (a.event === e.id) resume(a);
            }),
          )
          .catch(() => {
            if (session.current === a) {
              resume(a);
              setError("Check-in complete. Confirmation audio unavailable.");
            }
          });
      else resume(a);
    }
  }, [s]);
  return { active, begin, end, level, error, practice };
}

export function Brand({ s, view, V, stale }) {
  return (
    <header className="hpbar">
      <div className="identity">
        <img src="/ui/hp.svg" alt="HP" />
        <span>Fury Vision</span>
        <b>Fall Review</b>
      </div>
      <nav>
        {["Care", "Capacity", "Console", "Wall", "Portrait", "Sources"].map(
          (v) => (
            <button
              aria-current={view === v ? "page" : undefined}
              onClick={() => V(v)}
              key={v}
            >
              {v === "Capacity" ? "Stress test" : v}
            </button>
          ),
        )}
      </nav>
      <div className="machine">
        <i className={stale ? "lost" : ""} />
        <div>
          <b>HP ZGX Fury</b>
          <span>
            {stale
              ? "Connection lost"
              : s.role + " · " + s.viewers + " viewers"}
          </span>
        </div>
      </div>
    </header>
  );
}
function Economics({ s, open }) {
  const u = s.usage || {},
    last = u.recent?.at(-1),
    q = u.total ? (u.prompt / u.total) * 100 : 0,
    cost = s.rate != null && s.stats.kwh != null ? s.stats.kwh * s.rate : null;
  return (
    <article className="economics">
      <div className="cardtitle">
        <h2>
          <ChartPie />
          Tokenomics
        </h2>
        <span>Local vLLM · session</span>
      </div>
      <div className="ecoContent">
        <div className="total">
          <b>{n(u.total)}</b>
          <span>Total tokens</span>
        </div>
        <div className="breakdown">
          <div className="twonums">
            <span>
              <i />
              {n(u.prompt)} input
            </span>
            <span>
              <i />
              {n(u.completion)} output
            </span>
          </div>
          <div className="tokenbar">
            <i style={{ width: q + "%" }} />
            <i style={{ width: u.total ? 100 - q + "%" : "0%" }} />
          </div>
          <div className="twonums">
            <span>{n(u.requests)} metered calls</span>
            <span>
              {last
                ? "Latest " + n(last.total) + " tokens"
                : "Awaiting first result"}
            </span>
          </div>
        </div>
        <div className="cost">
          <span>GPU electricity</span>
          <b>{cost == null ? "Rate unset" : "$" + cost.toFixed(5)}</b>
          <span>
            {s.stats.kwh == null ? "N/A" : s.stats.kwh.toFixed(4) + " kWh"}
          </span>
        </div>
      </div>
      <div className="ecobase">
        <span>
          {u.unknown ? u.unknown + " unmetered calls · " : ""}Video reviews and
          Q&A only
        </span>
        <button onClick={open}>
          Usage details <ChevronRight />
        </button>
      </div>
    </article>
  );
}
function Usage({ s, close, edit, act }) {
  const u = s.usage || {};
  return (
    <div className="shade" onClick={close}>
      <article
        role="dialog"
        aria-label="Session token usage"
        className="usageModal"
        onClick={(ev) => ev.stopPropagation()}
      >
        <div className="cardtitle">
          <h2>Local token usage</h2>
          <button onClick={close}>Close ×</button>
        </div>
        <p>
          Server session · {n(u.reviews)} video calls and {n(u.queries)}{" "}
          questions with usage reported. The local speech and pose models are
          separate. No token fee is estimated.
        </p>
        <table>
          <thead>
            <tr>
              {["Recent calls", "Input", "Output", "Total", "Model API"].map(
                (x) => (
                  <th key={x}>{x}</th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {u.recent
              ?.slice()
              .reverse()
              .map((a, i) => (
                <tr key={i}>
                  <td>{a.scope === "reviews" ? "Video review" : "Q&A"}</td>
                  <td>{n(a.prompt)}</td>
                  <td>{n(a.completion)}</td>
                  <td>{n(a.total)}</td>
                  <td>{a.seconds.toFixed(2)} s</td>
                </tr>
              ))}
          </tbody>
        </table>
        <p>
          {u.unknown ?? 0} responses without usage. Input includes video and
          text. GPU energy includes the entire GB300 board across all work since
          the gateway started.
        </p>
        {edit && (
          <form
            onSubmit={(ev) => {
              ev.preventDefault();
              act("rate", +ev.target.rate.value);
              close();
            }}
          >
            USD per kWh
            <input
              name="rate"
              type="number"
              min="0"
              max="100"
              step=".001"
              defaultValue={s.rate ?? ""}
              required
            />
            <button>Set electricity rate</button>
          </form>
        )}
      </article>
    </div>
  );
}
export function Care({
  api,
  s,
  r,
  pin,
  pose,
  P,
  Feed,
  edit,
  open,
  act,
  voice,
  openScale,
  stale,
}) {
  const [setup, showSetup] = useState(false);
  const [choice, choose] = useState("help"),
    [scene, setScene] = useState(s.showcase ? "senior" : "staged"),
    [single, focusOne] = useState(false),
    [details, show] = useState(false),
    [full, expand] = useState(false);
  const a = voice.active,
    here = a?.id === r.id,
    events = s.events.filter(
      (e) =>
        e.room === r.id &&
        (e.clientSession ?? null) === (r.clientSession ?? null),
    );
  const previousRoom = useRef(null);
  useEffect(() => {
    if (a?.live && a.session) {
      previousRoom.current = r.clientSession ? s.rooms[0].id : r.id;
      pin(a.id);
      focusOne(true);
    } else if (previousRoom.current != null) {
      pin(previousRoom.current);
      previousRoom.current = null;
      focusOne(false);
    }
  }, [a?.session]);
  const e =
      here && (!a.live || a.event)
        ? events.find((e) => e.id === a.event)
        : events[0],
    m = e?.models?.[0],
    v = e?.voice;
  const practice = e?.kind === "Practice check",
    rapid = e?.kind === "Rapid descent",
    asking = v === "Asking",
    listening = v === "Waiting",
    talk = asking || listening,
    dispatch = e?.dispatch,
    okay = v === "Reports okay" || v === "Declined help",
    problem = v === "Unclear" || v === "Audio unavailable";
  const staleRoom = stale || r.age == null || r.age > 1 || r.error,
    ready =
      !s.capacity?.active &&
      !r.paired &&
      s.asr &&
      r.source === "Replay" &&
      !staleRoom &&
      s.mode === "demo";
  const msg = e?.resolved
    ? "Reviewer closed the event"
    : dispatch
      ? e.drill
        ? "Call simulation logged"
        : e.ack
          ? "Reviewer acknowledged"
          : "Reviewer alert sent"
      : problem
        ? "Human review needed"
        : okay
          ? "Reply received"
          : listening
            ? "Listening for a reply"
            : asking
              ? e.prompt === 2
                ? "Closing the check"
                : "Checking in by voice"
              : rapid
                ? "Possible fall detected"
                : e
                  ? "Movement needs review"
                  : here
                    ? a.status
                    : "Monitoring movement";
  const words = asking
    ? s.prompts[e.prompt]
    : e?.resolved
      ? "The reviewer closed this event. No call was placed."
      : listening
        ? e.attempt === 1
          ? "Tell me what happened, or say “I need help”."
          : "Do you need help? Say yes or no."
        : dispatch
          ? e.resolved || e.drill
            ? "No call was placed in this demo."
            : "Reviewer to call emergency services in this scenario. No call placed."
          : problem
            ? "A reviewer should check in directly. No emergency call was placed."
            : okay
              ? "The reply was recorded. The incident stays open for a reviewer."
              : e
                ? "Review the recorded movement and the model’s observations."
                : a?.live
                  ? "Camera monitoring is on. A detected rapid descent will start a voice check."
                  : here
                    ? "Watch " +
                      roomName(r.id) +
                      ". Detection starts the conversation automatically."
                    : edit
                      ? "Choose a response and start the replay. A rapid descent triggers the check-in automatically."
                      : "The reviewer sees an alert as soon as a rapid descent triggers the check-in.";
  const [still, freeze] = useState(null);
  const canPin = rapid && e.age >= 1.6;
  useEffect(() => {
    let keep = true;
    freeze(null);
    if (canPin)
      api("clip/" + e.id)
        .then((r) => r.json())
        .then((frames) => {
          const idx = frames.findIndex((f) => f.t >= 1.1);
          if (keep && idx >= 0) freeze({ idx, id: e.id, t: frames[idx].t });
        })
        .catch(() => {});
    return () => {
      keep = false;
    };
  }, [e?.id, canPin]);
  const [pdfError, setPdfError] = useState(false);
  const download = async () => {
    try {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await (await api("report")).blob());
      link.download = "Fury-Vision-Fall-Review.pdf";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
      setPdfError(false);
    } catch {
      setPdfError(true);
    }
  };
  const switchOn = () => {
    if (a) voice.end();
    else {
      focusOne(false);
      voice.begin(r.id, choice, scene);
    }
  };
  const line = (label) => e?.log.find((x) => x[1].startsWith(label))?.[0];
  const times = [
    rapid || practice ? 0 : null,
    line("Asking"),
    dispatch || problem || okay ? line(v) : line("Waiting"),
    line("Review requested"),
  ];
  const steps = [
    [
      ScanLine,
      practice ? "Practice check" : "Possible fall",
      practice
        ? "Manually started · no fall inferred"
        : rapid
          ? "Rapid descent · reviewer alerted"
          : "Watching for a change in posture",
    ],
    [
      Volume2,
      "Voice check",
      asking && e.prompt < 2
        ? "Speaking now"
        : times[1] != null
          ? e.attempt === 2
            ? "Asked for details and confirmation"
            : "Asked what happened"
          : "“Can you tell me what happened?”",
    ],
    [
      Mic,
      "Response",
      listening
        ? "Listening · " + e.attempt + " of 2"
        : v === "No response"
          ? e.details
            ? "No reply to confirmation"
            : "No reply after two checks"
          : problem || okay || v === "Help requested"
            ? v
            : times[2] != null
              ? "Waiting for confirmation"
              : "Two listening periods of " + s.timeout + " seconds",
    ],
    [
      Bell,
      e?.resolved
        ? "Review closed"
        : dispatch
          ? "Emergency call queue"
          : "Human review",
      e?.resolved
        ? "Closed by reviewer"
        : dispatch
          ? e.drill
            ? "Simulated call recorded"
            : e.ack
              ? "Acknowledged · review open"
              : "Awaiting human approval · simulation"
          : problem
            ? "Check requested · audio or reply unclear"
            : okay
              ? "No call recommended · review stays open"
              : "Alert on request for help or no reply",
    ],
  ];
  const waiting = Math.max(
    0,
    Math.ceil((e?.listenWindow || s.timeout) - (e?.listened || 0)),
  );
  return (
    <div className="carepage">
      <main className="carebody">
        <div className="carehead">
          <div>
            <h1>Fall response</h1>
            <p>
              {s.rooms.every((x) => x.source === "Replay")
                ? "Demo replays"
                : "Monitoring"}{" "}
              ·{" "}
              {
                s.rooms.filter(
                  (x) => x.age != null && x.age < 1 && !x.error && !stale,
                ).length
              }{" "}
              of {s.rooms.length} feeds active ·{" "}
              {s.events.filter((x) => !x.resolved).length} open video review
              {s.events.filter((x) => !x.resolved).length === 1 ? "" : "s"}
            </p>
          </div>
          {edit && !a?.live && (
            <div className="carecontrols">
              <label className="scenePicker">
                <span>Fall scenario</span>
                <select
                  aria-label="Fall scenario"
                  value={scene}
                  disabled={!!a}
                  onChange={(ev) => setScene(ev.target.value)}
                >
                  {s.showcase && (
                    <option value="senior">Older adult · AI video</option>
                  )}
                  <option value="staged">Staged actor</option>
                </select>
              </label>
              <label>
                <span>Response source</span>
                <div>
                  {choice === "mic" ? (
                    <Mic />
                  ) : choice === "silent" ? (
                    <MicOff />
                  ) : (
                    <AudioLines />
                  )}
                  <select
                    aria-label="Response source"
                    value={choice}
                    disabled={!!a}
                    onChange={(ev) => choose(ev.target.value)}
                  >
                    {Object.entries(formats).map(([k, v]) => (
                      <option value={k} key={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </div>
              </label>
              <button
                className={a ? "stopcare" : "startcare"}
                disabled={!a && !ready}
                onClick={switchOn}
              >
                {a ? <Square /> : <Play fill="currentColor" />}
                {a ? "Stop demo" : "Run fall demo"}
              </button>
            </div>
          )}
        </div>
        {setup && (
          <CameraSetup
            cancel={() => showSetup(false)}
            connect={(stream) => {
              showSetup(false);
              voice.begin(r.id, "mic", "live", stream);
            }}
          />
        )}
        {a?.live ? (
          <CameraPanel voice={voice} r={r} stale={stale} />
        ) : (
          <div className="quickbar">
            <div>
              <strong>
                <Activity /> Monitor more rooms
              </strong>
              <span>
                See how feed count affects analysis delay and resource use.
              </span>
            </div>
            <button
              className="launchScale"
              disabled={
                !!a ||
                stale ||
                (!s.capacity.active &&
                  edit &&
                  (!s.ready ||
                    s.mode !== "demo" ||
                    s.ramp ||
                    s.rooms.some((x) => x.paired || x.source !== "Replay")))
              }
              onClick={openScale}
            >
              <ChartNoAxesColumn />
              {s.capacity.active
                ? "View stress test"
                : edit
                  ? "Quick stress test"
                  : "View capacity"}
            </button>
            {edit && (
              <button
                disabled={
                  !!a ||
                  stale ||
                  s.capacity.active ||
                  s.ramp ||
                  !s.asr ||
                  !s.ready ||
                  s.mode !== "demo" ||
                  s.rooms.some((x) => x.paired || x.clientSession)
                }
                onClick={() => showSetup(true)}
              >
                <Video />
                Connect camera
              </button>
            )}
          </div>
        )}
        {edit && (voice.error || (!a && !ready)) && (
          <p className="notecare">
            {voice.error ||
              (s.capacity?.active
                ? "A stress test is running. Stop it in Stress test to run a fall demo."
                : r.paired
                  ? "This room is paired elsewhere. Disconnect the other endpoint to run the voice demo."
                  : r.source !== "Replay"
                    ? "Choose a staged replay room to run the demo."
                    : "Waiting for the room, speech model and demo controls to be ready.")}
          </p>
        )}
        <div className="caregrid">
          <article className="videocard">
            <div className="cardtitle">
              <h2>
                <Video />
                <select
                  aria-label="Care room"
                  disabled={!!a}
                  value={r.id}
                  onChange={(ev) => pin(+ev.target.value)}
                >
                  {s.rooms.map((x) => (
                    <option key={x.id} value={x.id}>
                      {roomName(x.id)}
                    </option>
                  ))}
                </select>
              </h2>
              <div className="videoActions">
                {s.rooms.length > 1 && !a?.live && (
                  <button
                    onClick={() => focusOne(!single)}
                    aria-label="Toggle room grid"
                  >
                    <Layers />
                    {single ? "All rooms" : "Focus"}
                  </button>
                )}
                <button aria-pressed={pose} onClick={() => P(!pose)}>
                  <PersonStanding />
                  Pose <i />
                </button>
                <button aria-label="Expand video" onClick={() => expand(true)}>
                  <Maximize2 />
                </button>
              </div>
            </div>
            {!single && s.rooms.length > 1 ? (
              <div className="roomgrid">
                {[r, ...s.rooms.filter((x) => x.id !== r.id)]
                  .slice(0, 4)
                  .sort((x, y) => x.id - y.id)
                  .map((x) => {
                    const chosen = x.id === r.id;
                    const frozen =
                      chosen &&
                      !r.clientSession &&
                      still?.id === e?.id &&
                      !!still &&
                      !e.resolved &&
                      (here || talk || dispatch || problem);
                    const bad = stale || x.age == null || x.age > 1 || x.error;
                    const flagged = s.events.some(
                      (y) =>
                        y.room === x.id &&
                        (y.clientSession ?? null) ===
                          (x.clientSession ?? null) &&
                        y.kind === "Rapid descent" &&
                        !y.resolved &&
                        !y.ack,
                    );
                    return (
                      <button
                        key={x.id}
                        disabled={!!a && !chosen}
                        className={
                          "roomcell " +
                          (chosen ? "chosen " : "") +
                          (flagged ? "flagged" : "")
                        }
                        aria-pressed={chosen}
                        aria-label={"Select " + roomName(x.id)}
                        onClick={() => (chosen ? focusOne(true) : pin(x.id))}
                      >
                        {frozen ? (
                          <Feed
                            id={x.id}
                            eid={e.id}
                            idx={still.idx}
                            pose={pose}
                          />
                        ) : (
                          <Feed
                            id={x.id}
                            mini={!chosen}
                            preview={!chosen}
                            pose={chosen && pose}
                          />
                        )}
                        <b>
                          <i className={bad ? "bad" : ""} />
                          {roomName(x.id)}
                        </b>
                        <span>
                          {bad
                            ? "Stale input"
                            : frozen
                              ? "Incident still · +" + still.t.toFixed(1) + "s"
                              : x.caption}
                        </span>
                      </button>
                    );
                  })}
              </div>
            ) : (
              <div className="camera">
                {!r.clientSession &&
                still &&
                still.id === e?.id &&
                !e.resolved &&
                talk ? (
                  <Feed id={r.id} eid={e.id} idx={still.idx} pose={pose} />
                ) : (
                  <Feed id={r.id} pose={pose} />
                )}
                <div className={"sourcebadge " + (staleRoom ? "badfeed" : "")}>
                  <i />
                  {staleRoom
                    ? "Stale input"
                    : !r.clientSession &&
                        still &&
                        still.id === e?.id &&
                        !e.resolved &&
                        talk
                      ? "Incident still"
                      : r.source === "Replay"
                        ? "Demo replay"
                        : "Live input"}
                </div>
                <div className="caption">
                  <span>
                    {staleRoom
                      ? "Last observation"
                      : !r.clientSession &&
                          still &&
                          still.id === e?.id &&
                          !e.resolved &&
                          talk
                        ? "Possible fall"
                        : r.caption}
                  </span>
                  <span>
                    {r.pts == null
                      ? "—"
                      : Math.floor(r.pts / 60) +
                        ":" +
                        String(Math.floor(r.pts % 60)).padStart(2, "0")}
                  </span>
                </div>
              </div>
            )}
            <div className="readouts">
              {[
                ["Analysis", r.fps + " fps"],
                [
                  "Frame age",
                  r.age == null ? "—" : Math.round(1000 * r.age) + " ms",
                ],
                ["Buffer", r.buffer + " / 20 s"],
                ["Analyzed", n(r.frames)],
              ].map(([l, v]) => (
                <div key={l}>
                  <span>{l}</span>
                  <b>{v}</b>
                </div>
              ))}
            </div>
          </article>
          <article
            className={
              "response " +
              (dispatch ? "urgent" : talk || problem ? "attn" : "")
            }
          >
            <div className="cardtitle">
              <h2>
                <AudioLines />
                Voice check-in
              </h2>
              <span>
                {formats[e?.audioMode || r.inputMode] || "Local audio"}
              </span>
            </div>
            <div className="callout" aria-live="polite">
              <div className="voiceicon">
                {dispatch ? (
                  <Siren />
                ) : problem ? (
                  <TriangleAlert />
                ) : listening ? (
                  <Mic />
                ) : asking ? (
                  <AudioLines />
                ) : okay ? (
                  <CircleCheck />
                ) : (
                  <Activity />
                )}
              </div>
              <div>
                <h3>{staleRoom && !e ? "Input unavailable" : msg}</h3>
                <p>
                  {staleRoom && !e ? "Check the camera connection." : words}
                </p>
                {dispatch && (
                  <b>
                    {dispatch.reason} · {dispatch.time}
                  </b>
                )}
                {talk && listening && (
                  <div className="listenBar">
                    <progress
                      max={e.listenWindow}
                      value={Math.min(e.listenWindow, e.listened || 0)}
                    />
                    <b>{waiting}s</b>
                    <meter
                      aria-label="Microphone level"
                      min={0}
                      max={1}
                      value={voice.level}
                    />
                  </div>
                )}
                {e?.details && <div className="recognized">“{e.details}”</div>}
                {e?.transcript && (
                  <div className="recognized">
                    “{e.transcript}” · {e.source}
                  </div>
                )}
              </div>
            </div>
            <ol>
              {steps.map(([Icon, title, detail], i) => (
                <li
                  key={i}
                  className={
                    (times[i] != null ? "done " : "") +
                    ((!rapid && i === 0) ||
                    (asking && i === 1) ||
                    (listening && i === 2) ||
                    (dispatch && i === 3)
                      ? "now"
                      : "")
                  }
                >
                  <div className="step-icon">
                    <Icon />
                  </div>
                  <div>
                    <strong>{title}</strong>
                    <p>{detail}</p>
                  </div>
                  <time>
                    {times[i] == null ? "—" : "+" + times[i].toFixed(1) + "s"}
                  </time>
                </li>
              ))}
            </ol>
            <div className="responseFoot">
              <ShieldCheck />
              Demo only · No calls or texts leave this system.
            </div>
          </article>
          <Impact e={e} s={s} room={r.id} />
          <article className="reviewbox">
            <div className="cardtitle">
              <h2>
                <FileSearch />
                Incident review
              </h2>
              <span>{events.length} in this room</span>
            </div>
            {e ? (
              <>
                <div className="summaryText">
                  {still && still.id === e.id && (
                    <button
                      className="incidentStill"
                      aria-label="Open pinned incident"
                      onClick={() => open(e.id)}
                    >
                      <Feed id={r.id} eid={e.id} idx={still.idx} pose={pose} />
                      <span>Evidence +{still.t.toFixed(1)}s</span>
                    </button>
                  )}
                  <b>
                    {e.wall} · {e.kind}
                  </b>
                  <p title={m?.result?.brief}>
                    {practice
                      ? "Practice check started manually. No movement was classified as a fall."
                      : m?.result?.brief || m?.status || "Awaiting review"}
                  </p>
                </div>
                <div className="ecobase">
                  <span>
                    {m?.late ? "Late · " : ""}
                    {m?.usage ? n(m.usage.total) + " tokens · " : ""}
                    {e.resolved ? "Resolved" : "Review open"}
                  </span>
                  <button onClick={() => open(e.id)}>
                    Open evidence <ArrowUpRight />
                  </button>
                </div>
              </>
            ) : (
              <div className="summaryText emptycase">
                <History />
                <div>
                  <b>No incident selected</b>
                  <p>
                    Triggered clips and model observations will appear here.
                  </p>
                </div>
              </div>
            )}
          </article>
        </div>
        <div className="caregrid metering">
          <Economics s={s} open={() => show(true)} />
        </div>
        <div className="caremeta">
          <button onClick={download}>
            {pdfError ? "Report unavailable · Retry" : "Download PDF"}
          </button>
          <span>
            <Cpu /> GB300 · {s.stats.watts ?? "—"} W · {s.stats.temp ?? "—"} °C
          </span>
          <span>Nemotron Super VL · {s.stats.vl}</span>
          <span>Cosmos · {s.cosmos ? "Configured" : "Unavailable"}</span>
          <span>Parakeet · {s.asr ? "Ready" : "Unavailable"}</span>
        </div>
        {details && (
          <Usage s={s} close={() => show(false)} edit={edit} act={act} />
        )}
        {full && (
          <div className="shade largevideo" onClick={() => expand(false)}>
            <button onClick={() => expand(false)}>Close ×</button>
            <Feed id={r.id} pose={pose} />
          </div>
        )}
      </main>
    </div>
  );
}

// Mounted across the main dashboard views. The server owns the queue so two
// reviewers see the same state, even if media expires or a tab reconnects.
export function Inbox({ s, act, open, stale }) {
  const rows = s.inbox || [];
  const checking = s.events.filter(
    (e) =>
      ["Rapid descent", "Practice check"].includes(e.kind) &&
      !e.resolved &&
      ["Monitoring", "Asking", "Waiting", "Confirming"].includes(e.voice),
  );
  const watch = checking.map((e) => ({
    id: e.id + "-early",
    room: e.room,
    early: true,
    practice: e.kind === "Practice check",
  }));
  const seen = useRef(new Set());
  const [enabled, enable] = useState(false);
  const [message, tell] = useState("");
  const [more, expand] = useState(false);
  useEffect(() => {
    const pending = [...watch, ...rows.filter((x) => !x.acknowledged)];
    document.title =
      (pending.length ? "(" + pending.length + ") Review needed · " : "") +
      "Fury Vision";
    if (stale || !enabled) return;
    for (const x of pending) {
      if (seen.current.has(x.id)) continue;
      try {
        const n = new Notification("Fury Vision · Demo alert", {
          body:
            roomName(x.room) +
            (x.early
              ? x.practice
                ? " · Practice check in progress."
                : " · Possible fall. Voice check in progress."
              : " needs human review. Open the dashboard."),
          tag: "vision-" + x.id,
          requireInteraction: true,
        });
        n.onclick = () => {
          window.focus();
          n.close();
        };
        seen.current.add(x.id);
      } catch {
        enable(false);
        tell("Desktop alerts unavailable. Keep this tab visible.");
      }
    }
  }, [s, enabled, stale]);
  if (s.role !== "presenter") return null;
  async function toggle() {
    if (enabled) {
      enable(false);
      return;
    }
    try {
      if ((await Notification.requestPermission()) === "granted") {
        enable(true);
        tell("");
        return;
      }
    } catch {}
    tell("Desktop alerts unavailable. Keep this tab visible.");
  }
  const urgent = (x) => ["Help requested", "No response"].includes(x.reason);
  return (
    <aside
      className={"handoff " + (rows.length ? "pending" : "")}
      aria-label="Reviewer inbox"
    >
      {s.inboxDown && <div className="request" role="alert">Reviewer inbox unavailable. Check the room directly. Delivery is unconfirmed.</div>}
      <div className="inboxbar">
        <b>
          <Bell />
          {stale
            ? "Disconnected · alerts paused"
            : "Reviewer inbox · " + rows.length + " open"}
        </b>
        {checking.map((e) => (
          <button
            key={e.id}
            role="alert"
            className="early"
            onClick={() => open(e.id)}
          >
            {roomName(e.room)} ·{" "}
            {e.kind === "Practice check" ? "Practice" : "Possible fall"} · Voice
            check in progress · View
          </button>
        ))}
        {!rows.length && !checking.length && (
          <span>Alerts appear here in every connected presenter tab.</span>
        )}
        {message && <span>{message}</span>}
        {rows.length > 1 && (
          <button onClick={() => expand(!more)}>
            {more ? "Show priority only" : "Show all " + rows.length}
          </button>
        )}
        <button onClick={toggle} aria-pressed={enabled}>
          {enabled ? "Desktop alerts on" : "Enable desktop alerts"}
        </button>
      </div>
      <div className="inboxitems">
        {rows.slice(0, more ? rows.length : 1).map((x) => {
          const e = s.events.find((y) => y.id === x.id);
          return (
            <div
              key={x.id}
              className={"request " + (x.acknowledged ? "taken" : "")}
            >
              <div role="alert">
                <strong>
                  {e?.kind === "Practice check"
                    ? "Practice · "
                    : e?.clientSession
                      ? "Live camera · "
                      : ""}
                  {roomName(x.room)} · {x.reason} ·{" "}
                  {new Date(x.created * 1000).toLocaleTimeString()}
                </strong>
                <div>
                  {x.simulated_call
                    ? "Simulated call logged"
                    : urgent(x)
                      ? "Emergency call queued for human review · Simulation"
                      : "Check the room directly"}{" "}
                  · No call placed
                </div>
                {e && urgent(x) && !x.simulated_call && (
                  <div className="brief">
                    {e.kind} at {e.wall} ·{" "}
                    {e.voice === "No response"
                      ? "Confirmation unanswered"
                      : "Help confirmed"}{" "}
                    · Verify location before calling
                  </div>
                )}
              </div>
              {e ? (
                <button onClick={() => open(x.id)}>Review incident</button>
              ) : (
                <span>Evidence expired</span>
              )}
              {!x.acknowledged ? (
                <button
                  className="take"
                  disabled={stale}
                  onClick={() => act("ack", 0, x.id)}
                >
                  Acknowledge alert
                </button>
              ) : (
                <>
                  {urgent(x) && !x.simulated_call && (
                    <button
                      className="take"
                      disabled={stale}
                      onClick={() => act("drill", 0, x.id)}
                    >
                      Simulate call
                    </button>
                  )}
                  <button
                    disabled={stale}
                    onClick={() => act("resolve", 0, x.id)}
                  >
                    Close review
                  </button>
                </>
              )}
            </div>
          );
        })}
      </div>
    </aside>
  );
}

function Impact({ e, s, room }) {
  const settings = {
    "Assisted living": [
      "Between rounds",
      "A caregiver can see which room needs attention, read the reply and review the movement between scheduled visits.",
    ],
    "Home care": [
      "When someone is alone",
      "A person on the floor may be unable to reach a phone. A spoken request or two unanswered checks put the room in the reviewer’s queue.",
    ],
    Rehabilitation: [
      "During independent activity",
      "A reviewer can compare a rapid descent with a controlled sit using the recorded movement and the person’s own words.",
    ],
  };
  const [context, pick] = useState("Assisted living");
  const [title, description] = settings[context];
  const at = (label) => e?.log.find((x) => x[1].startsWith(label))?.[0];
  const handoff = at("Review requested"),
    answer = at(e?.voice),
    ack = at("Reviewer acknowledged");
  const stamp = (t) => (t == null ? "—" : t.toFixed(1) + " s");
  return (
    <article className="impact">
      <div className="cardtitle">
        <h2>
          <Activity />
          Response impact
        </h2>
        <select
          aria-label="Care setting"
          value={context}
          onChange={(x) => pick(x.target.value)}
        >
          {Object.keys(settings).map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
      </div>
      <div className="impactText">
        <b>{title}</b>
        <p>{description}</p>
      </div>
      <div className="impactTimes">
        <div>
          <span>Voice check</span>
          <b>{stamp(at("Asking"))}</b>
        </div>
        <div>
          <span>{e?.receipt ? "Reviewer queue" : "Reply"}</span>
          <b>{stamp(handoff ?? (e?.source ? answer : null))}</b>
        </div>
        <div>
          <span>Acknowledged</span>
          <b>{stamp(ack)}</b>
        </div>
      </div>
      <p className="impactNote">
        {roomName(room)} · Time from{" "}
        {e?.kind === "Practice check" ? "manual start" : "detection"} in this
        demo. No response time is guaranteed.
      </p>
    </article>
  );
}
