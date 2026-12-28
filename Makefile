# make         assemble with the trained model in build/model.pt -> cocogpt.dsk
# make train   train it again (about 40 minutes on a PC)
# make test    ask the simulator, and hold the 6809 code to it in the emulator
PY = .venv/bin/python -W ignore
SRC = build/weights.bin src/cocogpt.asm src/part.asm
all: cocogpt.dsk
build/weights.bin: build/model.pt train/export.py train/vocab.json
	$(PY) train/export.py
cocogpt.dsk: $(SRC) src/cocogpt.bas
	lwasm --decb -DPART=1 -o build/GPT1.BIN src/part.asm
	lwasm --decb -DPART=2 -o build/GPT2.BIN src/part.asm
	lwasm --decb -l"build/cocogpt.lst" -o build/GPT3.BIN src/cocogpt.asm
	rm -f $@
	decb dskini $@
	decb copy -0 -a -t src/cocogpt.bas $@,COCOGPT.BAS
	decb copy -2 -b build/GPT1.BIN $@,GPT1.BIN
	decb copy -2 -b build/GPT2.BIN $@,GPT2.BIN
	decb copy -2 -b build/GPT3.BIN $@,GPT3.BIN
	decb dir $@
train:
	$(PY) train/tok.py
	$(PY) train/train.py 37
	$(MAKE)
test: cocogpt.dsk
	$(PY) test/test_coco.py
.PHONY: all train test
