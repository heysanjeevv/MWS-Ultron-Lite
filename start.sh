#!/bin/zsh
# ULTRON Lite: one command to set up (first run) and start.
cd "$(dirname "$0")"
RUN=()
if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ]; then RUN=(arch -arm64); fi
if [ ! -x .venv/bin/python ]; then
  PY=$(command -v python3.12 || command -v python3)
  "${RUN[@]}" "$PY" -m venv .venv && "${RUN[@]}" .venv/bin/pip install -q -r requirements.txt || exit 1
fi
export ULTRON_LITE=1
export HF_HUB_DISABLE_PROGRESS_BARS=1 TQDM_DISABLE=1 PYTHONIOENCODING=utf-8
export MARKETNOTCH_DATA="$HOME/Library/Application Support/Friday/notch"
exec "${RUN[@]}" .venv/bin/python -m friday "$@"
