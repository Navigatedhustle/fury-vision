#!/bin/bash
set -euo pipefail
source env.sh
[[ -e /usr/include/python3.12/Python.h ]] || { echo 'Install python3.12-dev for optional review'; exit 1; }
[[ $(df --output=avail -k . | tail -1) -gt 125829120 ]] || { echo "Reserve 120 GiB for review installation."; exit 1; }
[[ -x .vl/bin/python ]] || bin/uv venv --python /usr/bin/python3.12 .vl
bin/uv pip install --python .vl/bin/python -r vl.lock
while read -r url;do bin/uv pip install --python .vl/bin/python --no-deps "$url";done <flash-url
bin/uv pip install --python .vl/bin/python --no-deps "$(cat cubin-url)"
python fetch.py
sha256sum -c --quiet audited.sha256
[[ -s state/vkey ]] || python -c 'import secrets;print(secrets.token_hex(32))' >state/vkey
touch state/review.enabled
