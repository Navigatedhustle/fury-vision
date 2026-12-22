# Fury Vision

A supervised, local demonstration of multi-camera fall review on HP ZGX Fury with NVIDIA GB300. Follow a staged rapid descent through a two-turn voice check and a human review queue, then measure the effect of adding replay streams.

**All calls are simulated.** This research prototype can miss events and misunderstand audio. It does not contact emergency services or provide guaranteed monitoring. Keep a human reviewer present. Use the practice button or the recorded scenario. Never attempt a fall.

![Four staged and synthetic replay rooms with pose tracking and the voice check panel](docs/Dashboard.jpg)

Replay footage includes [GMDCSA-24](https://doi.org/10.5281/zenodo.12921216) and [CAUCAFall](https://doi.org/10.17632/7w7fccy7ky.5). See [credits and processing details](NOTICES.md).

## Fresh installation

Read the [installation and acceptance guide](docs/Install.pdf). Use Ubuntu 24.04 on ARM64, a working NVIDIA GB300 driver, CUDA 13, systemd user services, internet access for setup and at least 15 GiB of free space. Sign in as the user who will run the demo.

```bash
sudo apt-get update
sudo apt-get install -y git curl ca-certificates build-essential python3.12 python3.12-dev libespeak-ng1
git clone https://github.com/Navigatedhustle/fury-vision.git
cd fury-vision
./fury setup
./fury doctor
./fury start
./fury status
./fury links
```

Use the complete presenter URL on the Fury or in a browser on an SSH client. For a Windows laptop run this in PowerShell, replacing the login and hostname. Keep the SSH connection open.

```powershell
ssh -o ExitOnForwardFailure=yes -L 127.0.0.1:8787:127.0.0.1:8787 USER@FURY_HOST
```

The links are credentials. Protect them. The read-only audience can see shared video. The browser microphone and camera belong to the device where you open the page. Server ports are bound to loopback. Keep those bindings in place.

## Try it

1. **Care → Run fall demo** uses a synthetic older-adult scenario. The detector triggers the voice exchange. Try the help, silence and okay replies. Enable optional desktop alerts on a second presenter tab.
2. **Connect camera** previews a webcam or USB camera locally. With consent, start live monitoring. Move normally and look for the pose overlay. Use **Practice check** for the voice rehearsal. Say “I need help” when listening begins. Stop the camera to release both devices.
3. **Quick stress test** increases the replay load in short stages and shows current CPU, GPU, decoder, power and latency. Try 10 or 60 seconds per stage to estimate the local limit. The extra streams exercise vision only. The measurements do not validate camera, alarm or concurrent voice capacity.

## Operating the release

| Command | Purpose |
| --- | --- |
| `./fury enable` | Start now and on subsequent user logins |
| `./fury status` | Check service state, restarts and feed readiness |
| `./fury logs` | Read the most recent service messages locally |
| `./fury restart` | Restart services and discard volatile evidence |
| `./fury stop` | Stop this session |
| `./fury disable` | Stop services and disable login startup |
| `./fury remove-services` | Remove this installation’s service definitions, leaving its files intact |
| `./fury test` | Generate test features and run local checks against a running, idle demo |
| `./fury build` | Rebuild the bundled UI from TSX using the npm lockfile |

Systemd supervises the gateway and replay server. Five starts per five minutes are allowed. A watchdog covers the event loop, inference and telemetry. The gateway restores the default four replay rooms after restart. Browser cameras must be reconnected. Unfinished check-ins are placed in the reviewer queue on startup. A human must assess them. A disabled or failed user session, machine outage, blocked input, network fault or exhausted restart budget can interrupt monitoring.

Set `FURY_GPU_UUID` before setup and start if there are several GB300s. Consistently export `PORT` and `RTSP_PORT` for a nondefault deployment. Keep separate installations in separate folders. Never run two gateways against the same state directory. Re-run setup while stopped after changing drivers. For browser QA on a dedicated test instance, run `source env.sh`, `playwright install chromium --only-shell` and `python care_test.py`. This creates test reviews and screenshots. Historical benchmark helpers may reset the demo and require separate evaluation data. Keep them out of live sessions.

## Assets and optional video review

All 19 prepared replay clips, nine synthetic speech clips, browser resources and code are included. SHA-256 manifests cover replay data and core model downloads. Setup retrieves RTMDet, RTMPose, Parakeet and MediaMTX and compiles GPU-specific engines locally. The downloadable archive requires network access during first setup.

To add written scene review, first read the [model terms](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4). Allow 120 GiB additional disk space and a largely idle GB300. Run `./fury stop`, `./fury setup --review`, then `./fury start`. The optional vLLM server runs pinned upstream Python model code with its own credentials. Review is independent of speech. The optional server is not required for core readiness. The unrelated legacy Cosmos adapter requires separately obtained weights and is unverified here.

See [asset attribution and limitations](NOTICES.md) and [release checks](docs/Verification.md). The dated research PDF predates this release. It is provided for background only.

## Privacy

No real camera recordings, credentials, operator transcripts or customer state ship with this repository. Only use footage you have permission to share. A signed-in viewer can see active video. Presenters can see temporary speech results. Camera audio is sent during listening windows. The application limits in-memory incident evidence to 15 minutes or 32 incidents. Imported files, reviewer records, metrics and local test outputs can persist. Keep these private and apply your organization’s retention policy. Monitor disk space and review service logs. Do not expose the demo on a public network.

## License

The original application source in this revision is licensed under the [Apache License, Version 2.0](LICENSE) (`Apache-2.0`).

See [media and model notices](NOTICES.md) for replay footage, attribution requirements and limits on public use. This license covers no recording or likeness rights.

Separately licensed components, model weights, datasets and media retain their own terms. The license does not grant rights to use third party branding or imply endorsement.
