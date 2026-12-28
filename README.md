# CoCoGPT: a GPT that runs entirely on a 64K Color Computer

A real, if tiny, transformer language model in 6809 assembly. The CoCo does all
the thinking: no PC, no network, no FujiNet, no extended memory. It works on
the CoCo Nano's CoCo 2 and is written for any 64K CoCo with a disk drive.

```
RUN"COCOGPT"            (cocogpt.dsk in drive 0)
```

| Key | |
|---|---|
| ENTER | ask |
| LEFT ARROW | rub out |
| CLEAR | double speed on/off (F at the top right) |
| BREAK | (hold a moment) stop an answer; at the prompt, back to BASIC (cold start) |

**Double speed** (`$FFD9`) is used only while it is thinking; the prompt and the
printing always run at normal speed. On the CoCo Nano and the CoCo 3 you see
nothing of it. On a real CoCo 1 or 2 the picture is scrambled while it thinks,
because the video chip gets no data in that mode, and the text comes back
steadily when the answer is done (it only flashes by between words).

That mode also stops the RAM's refresh on a real CoCo 1 or 2, so the program
does it itself, by reading through every row in time. `make test` measures it:
the longest wait is about 1.3 ms where the chips allow 2. It works on a
real CoCo 2 (tried 2026-12-27), but some machines have chips that cannot run that fast at
all. If yours stops, switch it off and on, and leave CLEAR alone.

## The four-disk version: fifteen topics

`cocogpt0.dsk` to `cocogpt3.dsk` hold a menu and fifteen brains, one for each topic. Put them in
drives 0 to 3 and

```
RUN"COCOGPT"            (cocogpt0.dsk in drive 0)
```

then press a letter. The program loads that topic's brain from its disk.

| Disk | Topics |
|---|---|
| `cocogpt0` | A General (the brain of `cocogpt.dsk`), B Color Computer, C Science |
| `cocogpt1` | D US History, E World History, F Literature, G Geography |
| `cocogpt2` | H Space, I Animals, J Human Body, K Inventions |
| `cocogpt3` | L Music, M Art, N Myths, O Sports |

- BREAK at the `>` prompt goes back to the menu, and at the menu back to BASIC (cold start).
- With fewer than four drives, change disks: if a topic's disk is not in its own drive, the program
  looks in drive 0, and then asks for it by name.
- It needs the same 64K as the one-disk version, and each brain is the same size: 35,648 weights.
  Each knows about 70 facts of its topic, asked in many ways, and has its own 256 word pieces.
  About anything else it should say that it does not know, but like any GPT it can be sure and wrong.

A topic is a 38,528-byte file, 17 granules, so four fill a disk to the last granule. The program is
`src/cocogpt.asm` assembled with `-DTOPICS`, which adds `topics/menu.asm`: the menu, and a loader that
reads the directory and the files through the disk ROM's DSKCON, since BASIC's own memory is in use.

To change what a topic knows, edit `topics/facts/NAME.txt` (a question or a short form, `=`, the answer), then:

```bash
.venv/bin/python topics/lessons.py          # checks the facts: no question with two answers
.venv/bin/python topics/learn.py NAME       # trains that topic (some 6 to 12 minutes)
make topics                                 # builds the four disks
make test-topics                            # marks the brains and tests the disks
```

`make train-topics` trains them all. `topics/fast.c` does the training, with the same arithmetic as
`train/model.py` (`learn.py check` compares the two). `topics/topics.py` lists the topics and their disks.
The brains on the disks had two rounds: `learn.py NAME`, then `learn.py NAME 14000 4e-3 again`.

How good they are: each gives the right answer to every question in its facts file (750 to 1,280
wordings a topic). On 56 questions worded by hand that were never used in training, about 38 got a good
answer; the rest were refused, answered with the wrong fact, or, now and then, answered with nonsense.
Short plain questions work best.

| File | |
|---|---|
| `topics/facts/*.txt` | what each topic knows |
| `topics/topics.py`, `lessons.py`, `learn.py`, `fast.c` | the list of topics, lessons made from the facts, training |
| `topics/brains/` | the trained brains and their word pieces |
| `topics/menu.asm`, `export.py`, `build.sh` | menu and loader, brains to files, files to disks |
| `topics/score.py`, `test/test_topics.py`, `test/coco.c` | marks, tests, and the small CoCo 2 they run in (it needs your own ROMs) |

## The BASIC writer

`cocogptb.dsk` is a separate GPT that writes BASIC programs and saves them to disk:

```
RUN"COCOGPTB"           (cocogptb.dsk in drive 0)
> DRAW A RED CIRCLE WITH RADIUS 50
```

It shows the listing, asks for a file name and a drive, and saves an ordinary BASIC program (ASCII, as
`SAVE"X",A` does). Then press BREAK for BASIC and type `RUN"CIRCLE"`, or `RUN"CIRCLE:1"` for drive 1.

- It knows 77 kinds of program: games, quizzes, pictures, music, calculators, timers, sorting, codes, disk
  notes. HELP lists them. You can give numbers, a color, and the words to print; the rest is up to it.
- The brain does not make up BASIC letter by letter. It reads the request and makes a plan: which
  program, and which of your numbers goes where. The CoCo then builds the listing from tested BASIC. So
  what it writes runs, but it cannot invent a new kind of program; those it should turn down.
- The listing shows what it understood. If that is wrong, press BREAK and say it in other words.
- The disk has 38 granules free (87K); each program takes one. A disk of your own in drive 1, 2 or 3 works
  too, and with one drive you can change disks when it asks for the name.
- It never overwrites a file. A full or write-protected disk, or one that is not Disk BASIC's, is left as it
  was, and everything written is read back.
- A request takes about 25 seconds, or half that at double speed (CLEAR).

How good it is: it gets every wording in `writer/programs.txt` right. Of 86 requests worded by hand and never used
in training (`writer/final.txt`), 78 gave exactly the right plan and 79 the right kind of program.
The programs were run in an emulated CoCo 2 with the real ROMs, with the usual, smallest and largest numbers.

To add a program, put it in `writer/programs.txt` with ways to ask for it, and key words in `writer/words.txt`; then
`make train-writer` (about 4 minutes) and `make test-writer`.

| File | |
|---|---|
| `writer/programs.txt`, `words.txt`, `help.txt` | the programs, how people ask for them, the HELP text |
| `writer/learn.py`, `brain.pt`, `vocab.json` | training and marking, the brain, its word pieces |
| `writer/writer.asm`, `src/disk.asm` | carrying out the plan, listing, saving; reading and writing sectors |
| `writer/export.py`, `build.sh` | brain and programs to files, files to the disk |
| `test/test_programs.py`, `test/test_writer.py` | runs every program; asks for, saves and loads every one |

## The CoCo Nano version

`cocogptn.dsk`, `RUN"COCOGPTN"`: a bigger brain that lives in the Nano's extended
memory (`$FF50-$FF53`), which leaves the 64K free for a longer memory of the chat.

| | 64K version | Nano version |
|---|---|---|
| Weights | 35,648 | 119,392 |
| Word pieces | 256 | 512 |
| Remembers | one question | the chat, up to 176 pieces (about 6 exchanges) |
| Knows also | | capitals, planets, animals, opposites, times tables... |

Each layer has six "experts" and every piece uses one of them, so most of the
extra brain costs no time. It always runs at double speed. CLEAR starts a new
chat. It uses about 120K of the 8 MB: a disk holds no more, and a CPU this size
could not multiply its way through megabytes for each word.

It needs the Nano's CoCo 2 core, or its CoCo 3 core (same port, but that has not
been tried). The source is in `nano/`; `./build_nano.sh` builds the disk from
`build/nano_model.pt`, `test/test_nano.py` tests it and `nano/score.py` marks it.
To retrain: `nano/tok.py`, then `nano/train.py 50 5e-3 NAME`.

## What it is

- 35,648 weights of 8 bits: 2 layers, 4 attention heads, 32 dimensions, a
  128-wide feed-forward part, 256 word pieces, 64 pieces of context.
- Like any GPT, it reads the question and then repeatedly picks a likely next
  piece until it picks "end". There is no table of answers in the program.
- At 0.89 MHz it takes about 1.0 s per piece of the question and 1.3 s per
  piece of the answer (a piece is a short word or part of one); half that at
  double speed. The coloured block flickers while it thinks.

## What it is not

It learned only from the made-up conversations in `train/corpus.py`: greetings,
names, feelings, jokes, short stories, one-digit sums, and the Color Computer (its models, chips,
graphics, BASIC commands, tapes and disks). Outside
those it says it does not know, or talks nonsense. It gets things wrong, and
each question stands alone: it does not remember the last one.

## Teaching it something else

Edit `train/corpus.py`, then:

```bash
python3 -m venv .venv
.venv/bin/pip install numpy torch --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple
make train       # about 40 minutes, then writes cocogpt.dsk
make test        # the 6809 code against the simulator, in the CoCo Nano emulator
.venv/bin/python train/sim.py    # try a batch of questions on the PC
```

`make` alone rebuilds the disk from `build/model.pt`. It needs lwtools and
Toolshed's `decb`. `train/brain.pt`
is a safe copy of the brain on the disk; copy it over `build/model.pt` to go back.
That brain was trained in three rounds (about 60 minutes) as the corpus grew:
`train.py MINUTES RATE NEW OLD` continues `build/OLD.pt` as `build/NEW.pt`, and
`train/score.py` marks the result. One `make train` run from scratch may come out
a little different.

## How it fits

| Memory | |
|---|---|
| `$0400` | text screen |
| `$0600-$09FF` | variables, stack, logits |
| `$0A00-$2DFF` | key/value cache |
| `$3000-$6971` | program, embeddings, positions, word pieces |
| `$8000-$E47F` | the two layers' weights, in the RAM under the ROMs |

- The inner loop is `LDA ,X+ / LDB ,U+ / MUL / LEAY D,Y`, 31 cycles, unrolled.
  Bytes are stored plus 128 because `MUL` is unsigned; the correction is folded
  into each row's bias.
- Activations saturate at 8 bits instead of being normalised. Softmax is a
  64-entry exponential table and one 16-bit reciprocal per head.
- `train/model.py` uses this same arithmetic while training, so nothing is lost
  in conversion. `make test` checks that all 256 final scores equal
  `train/sim.py`'s, bit for bit.

| File | |
|---|---|
| `src/cocogpt.asm` | the engine, screen and keyboard |
| `src/part.asm`, `src/cocogpt.bas` | the loader |
| `train/corpus.py`, `tok.py`, `model.py`, `train.py` | what it learns, word pieces, network, training |
| `train/export.py`, `sim.py` | weights to CoCo bytes; exact simulator |
| `test/` | emulator tests |

## License

MIT; see [LICENSE](LICENSE).
