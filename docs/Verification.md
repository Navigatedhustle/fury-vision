# Release verification

17 December 2026 · Ubuntu 24.04 ARM64 · NVIDIA GB300 · driver 595.99.02

This release was exercised on a GB300 in separate application directories, with dedicated loopback ports and isolated reviewer databases. A second clean install used an empty Python package cache and downloaded the core model files again. It started all four replay rooms and passed the 32 checks. The host had other GPU workloads. These results measure specific demonstrations. They do not establish a safe deployment capacity, clinical accuracy or an uptime guarantee.

| Exercise | Observation |
| --- | --- |
| Core install | Native TensorRT engine build, hardware decode, offline speech recognition and four independent replay rooms started. |
| Automated checks | 32 passed, covering motion fixtures, access roles, media digests, privacy, load scoring and handoffs. |
| Browser speech | Help and two unanswered turns created simulated call recommendations. The okay reply kept the event available for review without creating a call recommendation. |
| Virtual camera | A synthetic video supplied through Chromium’s camera interface triggered automatic rapid-descent detection. A prerecorded virtual microphone produced a help request. A silent practice check produced a no-response handoff. |
| Quick replay test | Four and eight passed. Sixteen missed the stage criteria and triggered restoration. Runtime was about 20 seconds. |
| Process recovery | An interrupted publisher recovered in approximately 3 seconds. The replay broker and dashboard recovered in about 10 and 8 seconds respectively, with the reviewer inbox intact. Each timing is a single observation. |
| Interrupted speech | A forced gateway exit during a prompt left one interrupted-check record after restart. The presenter reconnected and no simulated call was authorized. |

## Repeat the checks

Run the following on an idle installation with the gateway running. The automated browser cases use synthetic inputs. They create demo alerts and store local QA artifacts. Use an isolated instance for repeat tests.

```bash
./fury doctor
./fury status
./fury test
source env.sh
playwright install chromium --only-shell
python care_test.py
```

For a second installation on the same host, use a different working directory and export both `PORT` and `RTSP_PORT` before running the core installer, startup and tests. The optional review service uses port 18787. Only run one instance of that service.

## Boundaries

The package needs a site acceptance run with the intended camera, microphone, network, lighting, consent process and human staffing. The optional large-model environment was dependency-checked separately. It was not reinstalled end to end on a second physical machine. No extended uptime trial, independent security assessment, clinical validation, safety certification or external emergency integration is included. A reviewer must be present and able to act independently of this software.
