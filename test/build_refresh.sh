#!/usr/bin/env bash
# builds build/refresh from test/refresh.c and XRoar's 6809 (the CoCo Nano emulator's copy)
set -euo pipefail
cd "$(dirname "$0")/.."
X=${XROAR_SRC:-$HOME/coconano/coco2/emu/build/xroar-1.12.1}
S=${REF_STUBS:-$HOME/coconano/coco2/sim/cpu/ref_stubs.c}
gcc -O2 -w -I"$X" -I"$X/src" -I"$X/portalib" test/refresh.c "$X/src/mc6809/mc6809.c" "$X/portalib/delegate.c" "$S" -o build/refresh
