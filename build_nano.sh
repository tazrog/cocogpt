#!/usr/bin/env bash
# build_nano.sh -- the CoCo Nano version: cocogptn.dsk, from build/nano_model.pt
set -euo pipefail
cd "$(dirname "$0")"
.venv/bin/python -W ignore nano/export.py 2>/dev/null
lwasm --decb -l"build/cocogptn.lst" -o build/COCOGPTN.BIN nano/cocogptn.asm
lwasm --decb -DTESTING -o build/COCOGPTT.BIN nano/cocogptn.asm
rm -f cocogptn.dsk; decb dskini cocogptn.dsk
n=0
for f in build/nano_part[0-9][0-9].bin; do
	cp "$f" build/nano_part.bin
	lwasm --decb -DPART=$n -o build/B.BIN nano/part.asm
	decb copy -2 -b build/B.BIN "cocogptn.dsk,B$n.BIN"; n=$((n + 1))
done
sed "s/@LAST/$((n - 1))/" nano/cocogptn.bas > build/cocogptn.bas
decb copy -0 -a -t build/cocogptn.bas cocogptn.dsk,COCOGPTN.BAS
decb copy -2 -b build/COCOGPTN.BIN cocogptn.dsk,COCOGPTN.BIN
rm -f build/B.BIN build/nano_part.bin
decb free cocogptn.dsk
