#!/usr/bin/env bash
# Stop the servers started by start.sh.   stop.sh [ghidra|spice86]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
names=("$@"); [[ $# -gt 0 ]] || names=(spice86 ghidra)

for name in "${names[@]}"; do
  case $name in
    ghidra)  match=pyghidra-mcp ;;
    spice86) match=Spice86.dll ;;
    *) echo "Unknown name: $name"; exit 1 ;;
  esac
  file=$ROOT/work/run/$name.pid
  [[ -f $file ]] || { echo "$name: not started"; continue; }
  pid=$(<"$file")
  # The PID may have been reused by another process.
  if ! ps -o args= -p "$pid" | grep -q "$match"; then
    echo "$name: already exited"; rm -f "$file"; continue
  fi
  py=
  [[ $name != ghidra ]] || py=$(pgrep -g "$pid" -f ghidra_mcp.py | grep -vx "$pid" || true)
  if [[ -n $py ]]; then
    # pyghidra-mcp saves the project only on SIGINT. Send it once, to Python only:
    # a second SIGINT forces an exit without saving.
    kill -INT $py 2>/dev/null || true
    timeout=60
  else
    # Signal the whole process group created by setsid.
    kill -TERM -- "-$pid" 2>/dev/null || true
    timeout=10
  fi
  for _ in $(seq $timeout); do pgrep -g "$pid" >/dev/null || break; sleep 1; done
  if pgrep -g "$pid" >/dev/null; then
    kill -KILL -- "-$pid" 2>/dev/null || true
    echo "$name: killed"
  else
    echo "$name: stopped"
  fi
  if [[ $name == ghidra ]] && ! grep -q "closed cleanly" "$ROOT/work/logs/ghidra.log"; then
    echo "$name: WARNING, project save not confirmed. See work/logs/ghidra.log"
  fi
  rm -f "$file"
done
