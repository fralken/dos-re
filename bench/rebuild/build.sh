#!/usr/bin/env bash
# Build rebuilt.exe and rebuilt.map with Open Watcom.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
export WATCOM=$HERE/../../tools/openwatcom
export PATH=$WATCOM/binl64:$PATH INCLUDE=$WATCOM/h
cd "$HERE"
# Small memory model, 8086 code, optimise for size, no stack overflow checks.
wcc -q -we -ms -0 -os -s -fo=gems.obj gems.c
wlink option quiet system dos name rebuilt.exe option map=rebuilt.map file gems.obj
