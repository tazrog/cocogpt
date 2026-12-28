#!/usr/bin/env bash
# build.sh [OUTDIR] -- cocogpt0.dsk to cocogpt3.dsk, from the trained brains in topics/brains
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=${1:-.}; PY=(.venv/bin/python -W ignore); mkdir -p build "$OUT"
if [ -z "${SKIP_EXPORT:-}" ]; then "${PY[@]}" topics/export.py; fi
lwasm --decb -DTOPICS -lbuild/gpt.lst -obuild/GPT.BIN src/cocogpt.asm
for n in 0 1 2 3; do
	d=build/cocogpt$n.dsk; rm -f "$d"; decb dskini "$d"
	if [ $n = 0 ]; then
		decb copy -0 -a -t topics/cocogpt.bas "$d,COCOGPT.BAS"
		decb copy -2 -b build/GPT.BIN "$d,GPT.BIN"
	fi
	for t in $("${PY[@]}" -c "import sys; sys.path.insert(0, 'topics'); from topics import *; print(*[t.name for t in TOPICS if t.disk == $n])"); do
		decb copy -2 -b "build/topics/$t.GPT" "$d,$t.GPT"
	done
	echo "== cocogpt$n.dsk"; decb dir "$d" | sed '/^$/d;/^Directory/d'; decb free "$d"
	[ "$d" -ef "$OUT/cocogpt$n.dsk" ] || cp "$d" "$OUT/cocogpt$n.dsk"
done
