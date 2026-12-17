#!/bin/bash
set -euo pipefail
source env.sh
export OPENCV_IO_MAX_IMAGE_PIXELS=16777216
case "$1" in
 rtsp) echo $$ >state/rtsp.pid; exec bin/mediamtx state/rtsp.yml ;;
 vl) exec ./vl.sh ;;
 app)
  echo $$ >state/app.pid
  sha256sum -c --quiet state/engines.sha256
  sha256sum -c --quiet replay.sha256
  cp voices/care-*.wav state/
  if [[ ! -e state/sources.json ]]; then export LD_PRELOAD="$PWD/bin/local.so"; fi
  export FURY_SUPERVISED=1
  exec .venv/bin/uvicorn server:app --host 127.0.0.1 --port "$PORT" --no-access-log --ws-max-size 500000 --ws-max-queue 4 --limit-concurrency 180 --timeout-keep-alive 5 --timeout-graceful-shutdown 3 ;;
 *) exit 2 ;;
esac
