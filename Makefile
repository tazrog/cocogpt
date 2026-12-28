# make         assemble with the trained model in build/model.pt -> cocogpt.dsk
# make train   train it again (about 40 minutes on a PC)
# make topics        the four-disk version: cocogpt0.dsk to cocogpt3.dsk, from topics/brains
# make train-topics  train its 14 topic brains again, six at a time (about an hour)
# make test-topics   mark those brains, then run the four disks in a small CoCo 2 (test/coco.c)
# make writer        the version that writes BASIC programs: cocogptb.dsk, from writer/brain.pt
# make train-writer  train its brain again (about 3 minutes)
# make test-writer   mark it, run every program, then the disk in the same small CoCo 2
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
topics:
	topics/build.sh
train-topics:
	$(PY) -c "import sys; sys.path.insert(0, 'topics'); from topics import *; print(*[t.name for t in TOPICS[1:]], sep='\\n')" | nice xargs -P 6 -I{} sh -c '$(PY) topics/learn.py {} 14000 && $(PY) topics/learn.py {} 14000 4e-3 again'
	$(MAKE) topics
test-topics:
	$(PY) topics/score.py
	$(PY) test/test_topics.py
writer:
	writer/build.sh
train-writer:
	SEED=3 $(PY) writer/learn.py 26000 5e-3
	$(MAKE) writer
test-writer:
	$(PY) writer/learn.py score
	$(PY) writer/learn.py held final.txt
	$(PY) test/test_programs.py
	$(PY) test/test_writer.py
.PHONY: all train test topics train-topics test-topics writer train-writer test-writer
