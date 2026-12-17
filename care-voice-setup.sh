#!/bin/bash
set -eu
source env.sh
archive=state/kokoro-en-v0_19.tar.bz2
[[ -s $archive ]] || curl -fsSL https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-en-v0_19.tar.bz2 -o "$archive"
echo "912804855a04745fa77a30be545b3f9a5d15c4d66db00b88cbcd4921df605ac7  $archive" | sha256sum -c -
tar xjf "$archive" -C models
