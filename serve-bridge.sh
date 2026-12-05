#!/usr/bin/env bash
# Handoff Bridge 引擎启动器（被 start-bridge.cmd / 手动调用；install.sh 会写好环境文件）
set -e
[ -f "$HOME/handoff-bridge.env" ] && . "$HOME/handoff-bridge.env"
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
expand_candidate() {
  case "$1" in
    '$HOME/'*) printf '%s\n' "$HOME/${1#\$HOME/}" ;;
    '~/'*) printf '%s\n' "$HOME/${1#\~/}" ;;
    *) printf '%s\n' "$1" ;;
  esac
}
BACKEND_DIR=""
for candidate in "$HB_BACKEND_WSL" "$HB_BACKEND_DIR" "$SELF_DIR/backend" "$HOME/handoff-bridge/backend" "$HOME/hb-backend"; do
  candidate="$(expand_candidate "$candidate")"
  [ -f "$candidate/main.py" ] && { BACKEND_DIR="$candidate"; break; }
done
[ -n "$BACKEND_DIR" ] || { echo "Backend not found: HB_BACKEND_WSL, HB_BACKEND_DIR, ~/handoff-bridge/backend, ~/hb-backend, $SELF_DIR/backend" >&2; exit 3; }
VENV_PY=""
for candidate in "$HB_PY_WSL" "$HB_VENV_PY" "$HOME/handoff-bridge-venv/bin/python" "$HOME/recallloop-venv/bin/python" "$(command -v python3)"; do
  candidate="$(expand_candidate "$candidate")"
  [ -x "$candidate" ] && { VENV_PY="$candidate"; break; }
done
[ -n "$VENV_PY" ] || { echo "Python not executable: HB_PY_WSL, HB_VENV_PY, handoff-bridge-venv, recallloop-venv, python3" >&2; exit 4; }
export MULTI_AI_COLLECTION="${MULTI_AI_COLLECTION:-multi_ai_events}"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
cd "$BACKEND_DIR"
exec "$VENV_PY" -m uvicorn main:app --host "${BRIDGE_HOST:-127.0.0.1}" --port "${BRIDGE_PORT:-8765}"
