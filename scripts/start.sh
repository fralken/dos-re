#!/usr/bin/env bash
# Start the MCP servers locally.
#   start.sh ghidra [executable...]   (executables are imported into the project)
#   start.sh spice86 executable       (GUI=1 show window, DEBUG=1 start paused,
#                                      ARGS="..." DOS program arguments,
#                                      DUMPS=folder for the recorded data,
#                                      TIME=emulated time multiplier, e.g. 0.5 for half speed)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
RUN=$ROOT/work/run LOGS=$ROOT/work/logs
mkdir -p "$RUN" "$LOGS"

usage() { sed -n '2,7p' "$0"; exit 1; }
[[ $# -ge 1 ]] || usage
name=$1; shift

files=()
for f in "$@"; do
  [[ -f $f ]] || { echo "File not found: $f"; exit 1; }
  files+=("$(realpath "$f")")
done

case $name in
  ghidra)
    port=8000
    export GHIDRA_INSTALL_DIR=$ROOT/tools/ghidra_12.2_PUBLIC
    # --no-threaded: with background threads pyghidra-mcp 0.3.0 can deadlock.
    cmd=("$HOME/.local/bin/uvx" --python 3.13 --from pyghidra-mcp==0.3.0
         python "$ROOT/scripts/ghidra_mcp.py"
         --transport streamable-http --host 127.0.0.1 --port $port --no-threaded
         --project-path "$ROOT/work/ghidra" ${files[@]+"${files[@]}"}) ;;
  spice86)
    [[ ${#files[@]} -eq 1 ]] || usage
    port=8081
    cmd=(dotnet "$ROOT/tools/Spice86/src/Spice86/bin/Release/net10.0/Spice86.dll"
         -e "${files[0]}" -r "${DUMPS:-$ROOT/work/dumps}"
         --McpHttpPort $port --GdbPort 0 --HttpApiPort 0)
    [[ ${GUI:-0} == 1 ]] || cmd+=(-h Minimal)
    [[ ${DEBUG:-0} != 1 ]] || cmd+=(--Debug)
    [[ -z ${TIME:-} ]] || cmd+=(--TimeMultiplier "$TIME")
    [[ -z ${ARGS:-} ]] || cmd+=(-a "$ARGS") ;;
  *) usage ;;
esac

listening() { [[ -n $(ss -Hltn "sport = :$port") ]]; }
if listening; then echo "Port $port already in use: run stop.sh $name first"; exit 1; fi

setsid "${cmd[@]}" >"$LOGS/$name.log" 2>&1 </dev/null &
pid=$!
echo $pid >"$RUN/$name.pid"

for _ in $(seq 180); do
  if ! kill -0 $pid 2>/dev/null; then
    echo "$name exited. See $LOGS/$name.log"; rm -f "$RUN/$name.pid"; exit 1
  fi
  if listening; then echo "$name listening on port $port (PID $pid)"; exit 0; fi
  sleep 1
done
echo "$name not responding after 180 s. See $LOGS/$name.log"; exit 1
