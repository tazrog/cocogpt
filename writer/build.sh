#!/usr/bin/env bash
# build.sh [OUTDIR] -- cocogptb.dsk, from the trained brain writer/brain.pt
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=${1:-.}; mkdir -p build "$OUT"
.venv/bin/python -W ignore writer/export.py
lwasm --decb -DWRITER -lbuild/writer.lst -obuild/WRITER.BIN src/cocogpt.asm
d=build/cocogptb.dsk; rm -f "$d"; decb dskini "$d"
decb copy -0 -a -t writer/cocogptb.bas "$d,COCOGPTB.BAS"
for f in WRITER.BIN BRAIN.GPT PROGRAMS.DAT; do decb copy -2 -b "build/$f" "$d,$f"; done
decb dir "$d" | sed '/^$/d;/^Directory/d'; decb free "$d"
[ "$d" -ef "$OUT/cocogptb.dsk" ] || cp "$d" "$OUT/cocogptb.dsk"
