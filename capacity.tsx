import React, { useState } from "react";
import {
  Activity,
  Play,
  Square,
  Download,
  Monitor,
  ChartNoAxesColumn,
} from "lucide-react";

export function Capacity({ s, act, stale, edit, Feed, msg }) {
  const t = s.capacity,
    [seconds, set] = useState(3);
  const rooms = s.rooms;
  if (!t) return <p>Waiting for the capacity service…</p>;
  const blocked =
    s.mode !== "demo" ||
    s.ramp ||
    rooms.some((r) => r.source !== "Replay" || r.paired);
  const stats = s.stats,
    worst = Math.max(...rooms.map((x) => x.p95 || 0));
  const last = t.stages.at(-1),
    peak = Math.max(4, ...t.stages.map((x) => x.n));
  const connected = rooms.filter(
    (x) => x.age != null && x.age <= 1 && !x.error,
  ).length;
  const longer = t.lastLong || (!t.quick && t.phase === "Complete" ? t : null);
  const missed = t.stages.find((x) => x.n === t.failed);
  const story = missed
    ? "At " +
      missed.n +
      " feeds, " +
      missed.bad +
      " missed a target" +
      (missed.drops ? " and " + missed.drops + " frames were dropped" : "") +
      ". Gaps can delay a check-in. " +
      (t.best
        ? "The highest passing stage was " + t.best + " feeds."
        : "Repeat under lighter load.")
    : t.best && (t.active || t.phase === "Complete")
      ? "At " +
        t.best +
        " feeds every room met the analysis target. A reviewer can focus on a flagged room while monitoring continues in the others."
      : "Between rounds, a possible fall can trigger a voice check. A request for help or two unanswered prompts put that room in a reviewer’s queue.";
  function save() {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob([JSON.stringify(t, null, 2)], { type: "application/json" }),
    );
    link.download = t.file || "capacity.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  }
  return (
    <div className="carepage">
      <main className="carebody scaleview">
        <div className="carehead">
          <div>
            <h1>Stress test · One Fury</h1>
            <p>
              GB300 · Independent 1080p replay streams · 30 fps input · 10
              analyses per second per room
            </p>
          </div>
          {edit && (
            <div className="carecontrols">
              <select
                aria-label="Time per stage"
                disabled={t.active}
                value={t.active ? t.seconds : seconds}
                onChange={(e) => set(+e.target.value)}
              >
                <option value="3">Quick demo · 3 s stages</option>
                <option value="10">Find limit · 10 s stages</option>
                <option value="60">Find limit · 60 s stages</option>
              </select>
              <button
                className={t.active ? "stopcare" : "startcare"}
                disabled={stale || (!t.active && (blocked || !s.ready))}
                onClick={() =>
                  act(t.active ? "cancel_capacity" : "capacity", seconds)
                }
              >
                {t.active ? <Square /> : <Play />}
                {t.active ? "Stop test" : "Start stress test"}
              </button>
            </div>
          )}
        </div>
        {(stale || msg || blocked) && (
          <p className="notecare">
            {stale
              ? "Disconnected · values frozen"
              : msg ||
                "Finish the voice demo and use unpaired replay feeds to start."}
          </p>
        )}
        <div className="scaleNumbers">
          {[
            [
              "Reporting now",
              connected + " / " + rooms.length,
              "Frames received within 1 s",
            ],
            [
              "Motion analyses / s",
              Math.round(rooms.reduce((n, r) => n + (r.fps || 0), 0)),
              "All feeds · trailing 3 seconds",
            ],
            [
              "Slowest feed · p95",
              worst ? Math.round(worst) + " ms" : "—",
              "Last 5 s · target ≤ 500 ms",
            ],
            [
              "Highest passing count",
              t.best ?? "—",
              t.failed
                ? "Lowest miss · " + t.failed + " feeds"
                : t.best
                  ? t.seconds + " s per stage"
                  : "Awaiting measurements",
            ],
          ].map(([k, v, h]) => (
            <article key={k}>
              <span>{k}</span>
              <b>{v}</b>
              <small>{h}</small>
            </article>
          ))}
        </div>
        <div className="scaleStory">
          <strong>
            {t.active
              ? t.target +
                " streams · " +
                t.phase +
                (t.phase === "Measuring" && t.remaining > 0
                  ? " · " + Math.ceil(t.remaining) + "s"
                  : "")
              : t.phase === "Complete"
                ? t.quick
                  ? "Quick demo complete"
                  : "Test complete"
                : t.phase}
          </strong>
          <span>{story}</span>
          {t.active && (
            <i
              style={{
                width:
                  (t.phase === "Measuring"
                    ? 100 * (1 - t.remaining / t.seconds)
                    : 0) + "%",
              }}
            />
          )}
        </div>
        <div className="scalecols">
          <article>
            <div className="cardtitle">
              <h2>
                <Monitor />
                Live streams
              </h2>
              <span>{rooms.length} streams</span>
            </div>
            <div className="scalePreview">
              {rooms.slice(0, Math.min(rooms.length, 16)).map((r) => (
                <div key={r.id}>
                  <Feed id={r.id} mini pose={false} />
                  <b>{String(r.id).padStart(2, "0")}</b>
                </div>
              ))}
            </div>
            <div className="streamdots">
              {rooms.map((r) => (
                <span
                  key={r.id}
                  title={
                    "Room " +
                    r.id +
                    " · " +
                    r.fps +
                    " fps · " +
                    (r.p95 ?? "—") +
                    " ms"
                  }
                  className={
                    t.active && r.age == null && !r.error
                      ? "loading"
                      : r.age == null || r.age > 1 || r.error
                        ? "miss"
                        : r.p95 > 500 || r.fps < 9.9
                          ? "slow"
                          : ""
                  }
                >
                  {r.id}
                </span>
              ))}
            </div>
            {longer && (
              <div className="longResult">
                <b>
                  Latest {longer.seconds} s test · {longer.started}
                </b>
                <strong>
                  {longer.best ? longer.best + " passed" : "No pass"}
                  {longer.failed
                    ? "  /  " + longer.failed + " failed"
                    : " · Limit not reached"}
                </strong>
                <span>
                  Local replay streams per Fury under the load at that time.
                </span>
              </div>
            )}
            <p>
              Up to 16 previews. Added feeds run detection and tracking only.
              Amber marks slower analysis, gray is connecting and red means
              stale.
            </p>
          </article>
          <article>
            <div className="cardtitle">
              <h2>
                <Activity />
                Fury resources
              </h2>
              <span>Live · {stats.sample}</span>
            </div>
            <div className="resourceGrid">
              {[
                ["gpu", "GPU", "%"],
                ["cpu", "CPU", "%"],
                ["dec", "Video decoder", "%"],
                ["watts", "GPU power", " W"],
              ].map(([key, label, unit]) => {
                const samples = (t.samples || []).filter((x) => x[key] != null),
                  v = stats[key],
                  start = t.before?.[key];
                const values = [
                  ...samples.map((x) => x[key]),
                  ...t.stages
                    .map((x) => x.peaks?.[key])
                    .filter((x) => x != null),
                ];
                const high = values.length ? Math.max(...values) : null;
                const top = Math.max(1, ...values, start || 0);
                const value = (x) => (x == null ? "—" : x + unit);
                return (
                  <section key={key}>
                    <div>
                      <span>{label}</span>
                      <strong>{value(v)}</strong>
                    </div>
                    <div className="traceBars" aria-hidden="true">
                      {samples.slice(-42).map((x) => (
                        <i
                          key={x.stamp}
                          title={x.feeds + " feeds · " + value(x[key])}
                          style={{ height: (x[key] / top) * 100 + "%" }}
                        />
                      ))}
                      {start != null && (
                        <em style={{ bottom: (100 * start) / top + "%" }} />
                      )}
                    </div>
                    <small>
                      {start == null
                        ? "Start a test to track peaks"
                        : "Start " + value(start) + " → peak " + value(high)}
                    </small>
                  </section>
                );
              })}
            </div>
            <p>
              Whole system, including other workloads. Bars show the last 42
              samples of the run, scaled separately. The dashed line marks the
              starting value.
            </p>
            <div className="cardtitle">
              <h2>
                <ChartNoAxesColumn />
                Test results
              </h2>
              {!t.active && last && (
                <button onClick={save}>
                  <Download />
                  Save results
                </button>
              )}
            </div>
            <section className="scaleStatus">
              {(t.active || last ? t.quick : seconds === 3)
                ? "Quick demo · Double the streams up to 16 or a missed target. Use a longer run to estimate sustained capacity."
                : "Find limit · Double until a miss, then narrow the gap between passing and failing counts."}
            </section>
            {!last && (
              <div className="scaleEmpty">
                <Activity />
                Stage measurements will appear here.
              </div>
            )}
            {!!last && (
              <div className="scaleRows">
                <div>
                  <b>Feeds</b>
                  <b>Min fps</b>
                  <b>Worst p95</b>
                  <b>Result</b>
                </div>
                {t.stages.map((x) => (
                  <React.Fragment key={x.n}>
                    <div>
                      <b>
                        {x.n}
                        <i
                          style={{ width: (x.n / peak) * 68 + "%" }}
                          className={x.passed ? "" : "no"}
                        />
                      </b>
                      <span>{x.fps}</span>
                      <span>{x.p95 ?? "—"} ms</span>
                      <strong className={x.passed ? "" : "no"}>
                        {x.passed ? "Pass" : "Fail"}
                      </strong>
                    </div>
                    {!x.passed && (
                      <small>
                        {x.bad} affected · {x.drops} dropped · Feed {x.worst} ·{" "}
                        {x.issues.join(" · ")}
                      </small>
                    )}
                  </React.Fragment>
                ))}
              </div>
            )}
            <p>
              {t.note && (
                <>
                  <b>{t.note}</b>
                  <br />
                </>
              )}
              {t.started && "Run started " + t.started + " · "}Extra feeds are
              removed automatically after the run.
            </p>
          </article>
        </div>
        <article className="rules">
          <strong>What counts as a pass</strong>
          <p>
            Every feed must decode at least 29.7 fps and analyze at least 9.9
            fps, with p95 delay ≤ 500 ms, no gap over one second, no queue drops
            or decoder errors, and no delay growth above 100 ms between the
            first and last 20 samples in the longer tests. Quick stages skip the
            delay growth check.
          </p>
          <p>
            Longer tests use up to {t.limit} local replay feeds. This tests
            decoding, detection, pose and motion tracking. It does not measure
            network cameras, simultaneous voice sessions or emergency response
            capacity.
          </p>
        </article>
      </main>
    </div>
  );
}
