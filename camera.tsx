import React, { useState, useEffect, useRef } from "react";
import {
  Video,
  Volume2,
  Mic,
  VideoOff,
  ScanLine,
  Activity,
} from "lucide-react";

function release(stream) {
  stream?.getTracks().forEach((t) => t.stop());
}

// No video leaves the device during setup. Only the explicit start transfers ownership.
export function CameraSetup({ cancel, connect }) {
  const local = useRef(null),
    preview = useRef(null),
    generation = useRef(0);
  const [devices, list] = useState([]),
    [camera, select] = useState(""),
    [mic, choose] = useState("");
  const [status, set] = useState(""),
    [ready, enable] = useState(false),
    [level, signal] = useState(0);
  function clear() {
    generation.current++;
    const choice = local.current;
    local.current = null;
    if (!choice) return;
    clearInterval(choice.meter);
    choice.ctx?.close();
    release(choice.stream);
  }
  useEffect(() => {
    const refresh = () =>
      navigator.mediaDevices
        .enumerateDevices()
        .then(list)
        .catch(() => {});
    const escape = (e) => {
      if (e.key === "Escape") cancel();
    };
    navigator.mediaDevices?.addEventListener("devicechange", refresh);
    window.addEventListener("keydown", escape);
    return () => {
      clear();
      navigator.mediaDevices?.removeEventListener("devicechange", refresh);
      window.removeEventListener("keydown", escape);
    };
  }, []);
  async function request(cam = "", audio = "") {
    clear();
    enable(false);
    signal(0);
    const key = generation.current;
    if (!navigator.mediaDevices?.getUserMedia) {
      set(
        "Open the forwarded localhost address in Chrome or Edge to use your devices.",
      );
      return;
    }
    set("Allow camera and microphone access in the browser.");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          ...(cam ? { deviceId: { exact: cam } } : {}),
          width: { ideal: 1280 },
          height: { ideal: 720 },
          frameRate: { ideal: 24, max: 30 },
        },
        audio: {
          ...(audio ? { deviceId: { exact: audio } } : {}),
          echoCancellation: true,
          noiseSuppression: true,
        },
      });
      if (key !== generation.current) {
        release(stream);
        return;
      }
      const held = (local.current = { stream, ctx: null, meter: null });
      const video = preview.current;
      video.srcObject = stream;
      await video.play();
      if (key !== generation.current) return;
      const choices = await navigator.mediaDevices.enumerateDevices();
      if (key !== generation.current) return;
      list(choices);
      select(stream.getVideoTracks()[0].getSettings().deviceId || "");
      choose(stream.getAudioTracks()[0].getSettings().deviceId || "");
      const ctx = (held.ctx = new AudioContext()),
        meter = ctx.createAnalyser();
      ctx.createMediaStreamSource(stream).connect(meter);
      const buf = new Uint8Array(256);
      held.meter = setInterval(() => {
        meter.getByteTimeDomainData(buf);
        signal(
          Math.min(1, Math.max(...buf.map((x) => Math.abs(x - 128))) / 42),
        );
      }, 120);
      for (const track of stream.getTracks())
        track.onended = () => {
          if (local.current === held) {
            clear();
            enable(false);
            set("Device disconnected. Reconnect it and preview again.");
          }
        };
      enable(true);
      set("");
    } catch (err) {
      if (key !== generation.current) return;
      clear();
      enable(false);
      set(
        err.name === "NotAllowedError"
          ? "Camera or microphone access was denied. Allow both for this site and retry."
          : err.name === "NotFoundError"
            ? "Connect a camera and microphone, then try again."
            : "Could not open the camera or microphone. Close other camera apps and try again.",
      );
    }
  }
  function handOver() {
    const stream = local.current?.stream;
    if (!stream) return;
    local.current.stream = null;
    clear();
    connect(stream);
  }
  return (
    <div className="shade" onClick={cancel}>
      <article
        className="deviceSetup"
        role="dialog"
        aria-modal="true"
        aria-label="Live camera setup"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="cardtitle">
          <h2>
            <Video />
            Live camera setup
          </h2>
          <button onClick={cancel}>Cancel</button>
        </div>
        <div className="localPreview">
          <video ref={preview} playsInline muted autoPlay />
          {!ready ? <VideoOff /> : <b>Private preview</b>}
        </div>
        <div className="deviceInfo">
          {ready && (
            <>
              <label>
                Camera
                <select
                  aria-label="Camera device"
                  value={camera}
                  onChange={(e) => request(e.target.value, mic)}
                >
                  {devices
                    .filter((d) => d.kind === "videoinput")
                    .map((d, i) => (
                      <option key={d.deviceId} value={d.deviceId}>
                        {d.label || "Camera " + (i + 1)}
                      </option>
                    ))}
                </select>
              </label>
              <label>
                Microphone
                <select
                  aria-label="Microphone device"
                  value={mic}
                  onChange={(e) => request(camera, e.target.value)}
                >
                  {devices
                    .filter((d) => d.kind === "audioinput")
                    .map((d, i) => (
                      <option key={d.deviceId} value={d.deviceId}>
                        {d.label || "Microphone " + (i + 1)}
                      </option>
                    ))}
                </select>
              </label>
              <div className="deviceMeter">
                <Mic />
                <meter min="0" max="1" value={level} aria-label="Input level" />
                <button
                  onClick={() => {
                    const ctx = local.current.ctx;
                    ctx.resume();
                    const o = ctx.createOscillator(),
                      g = ctx.createGain();
                    o.connect(g);
                    g.connect(ctx.destination);
                    g.gain.value = 0.05;
                    o.start();
                    o.stop(ctx.currentTime + 0.25);
                  }}
                >
                  <Volume2 />
                  Test speaker
                </button>
              </div>
            </>
          )}
          <p>
            <strong>Keep your full body and the floor in view.</strong> Use
            Practice check to rehearse the alert safely. Do not perform a fall.
          </p>
          <p>
            Preview stays on this device. Starting sends video to Fury and
            shares it with signed-in viewers. Audio is sent during reply
            windows. Presenters can see the transcript. Incident clips stay in
            memory for up to 15 minutes. Use only with consenting adults.
          </p>
          {status && <p role="alert">{status}</p>}
          <button
            className="deviceStart"
            disabled={status.startsWith("Allow camera")}
            onClick={() => (ready ? handOver() : request())}
          >
            <Video />
            {ready ? "Start live monitoring" : "Preview camera & microphone"}
          </button>
        </div>
      </article>
    </div>
  );
}

export function capture(a, end, current) {
  const v = document.createElement("video"),
    canvas = document.createElement("canvas");
  v.muted = true;
  v.playsInline = true;
  v.srcObject = a.stream;
  a.video = v;
  canvas.width = 960;
  canvas.height = 540;
  const ctx = canvas.getContext("2d", { alpha: false });
  let last = performance.now(),
    pending = false;
  v.play().catch(() => {
    if (current()) end("Camera playback failed. Reconnect the device.");
  });
  a.capture = setInterval(() => {
    if (!current()) return;
    if (performance.now() - last > 6500) {
      end("Camera stream stalled. Reconnect the camera.");
      return;
    }
    if (
      v.readyState < 2 ||
      a.w.readyState !== 1 ||
      a.w.bufferedAmount > (a.listening ? 32000 : 180000) ||
      pending ||
      v.currentTime === a.videoTime
    )
      return;
    a.videoTime = v.currentTime;
    const ratio = Math.min(960 / v.videoWidth, 540 / v.videoHeight);
    const w = v.videoWidth * ratio,
      h = v.videoHeight * ratio;
    ctx.fillStyle = "black";
    ctx.fillRect(0, 0, 960, 540);
    ctx.drawImage(v, (960 - w) / 2, (540 - h) / 2, w, h);
    pending = true;
    canvas.toBlob(
      (blob) => {
        pending = false;
        if (!current() || !blob || a.w.readyState !== 1 || blob.size >= 399999)
          return;
        a.w.send(new Blob(["V", blob]));
        last = performance.now();
      },
      "image/jpeg",
      0.77,
    );
  }, 96);
}

export function CameraPanel({ voice, r, stale }) {
  const live = voice.active,
    starting = !live.session || r.clientSession !== live.session,
    behind = stale || r.age == null || r.age > 1;
  return (
    <div className="livePanel">
      <div>
        <strong>
          <Activity />
          {starting
            ? "Connecting devices"
            : behind
              ? "Waiting for video"
              : r.track
                ? "Pose tracked · " + r.caption
                : "Waiting for a full body"}
        </strong>
        <p>
          Keep the camera steady. Wait for “Listening” and say “I need help” or
          “I’m okay”.
        </p>
      </div>
      <div className="deviceMeter">
        <Mic />
        <meter aria-label="Live microphone input" value={voice.level} max="1" />
      </div>
      <button
        onClick={voice.practice}
        disabled={starting || behind || !!live.event}
      >
        <ScanLine />
        Practice check
      </button>
      <button className="deviceStop" onClick={() => voice.end()}>
        <VideoOff />
        Stop camera
      </button>
    </div>
  );
}
