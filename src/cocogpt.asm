* cocogpt.asm -- a GPT that runs on a 64K Tandy Color Computer, all by itself.
*
* Two layers, four heads, 32 dimensions, 64 tokens of context, 256 word
* pieces: 35,648 parameters, 8 bits each. train/model.py defines the
* arithmetic; train/sim.py is the same thing in Python, and the tests hold
* this program to it bit for bit.
*
*   $0400  text screen          $3000  program, embeddings, word pieces
*   $0600  variables, stack     $8000  the layers' weights (RAM under the ROMs)
*   $0A00  key/value cache      BASIC is gone while this runs: BREAK restarts it
*
* -DTOPICS makes the four-disk version: topics/menu.asm asks for a topic and
* loads that brain from its disk to $4E00-$E47F; BREAK goes back to the menu.
*
* Everything is stored "offset": a signed byte n is kept as n+128, so the
* unsigned MUL can be used. (w-128)(x-128) = wx - 128w - 128x + 16384; the
* terms in w are folded into each row's bias by train/export.py, and the one
* in x (XCORR) is worked out once per vector. Sums wrap modulo 65536.

* Double speed ($FFD9) is used only inside FORWARD and PREDICT. There the SAM
* does not refresh the RAM, so the program must: the unrolled loop and the row
* loop next to it run through all 256 low address bytes, and REFRESH does it
* where other loops would take too long. test/refresh.c measures this. The
* screen is scrambled meanwhile on a CoCo 1/2, and back between words.

NCTX    equ  64
DIM     equ  32
MAXIN   equ  60             ; characters in a question
MAXQ    equ  34             ; tokens in a question
KV      equ  $0A00
KSIZE   equ  NCTX*10*4      ; per layer: 4 heads of 64 rows: correction, 8 keys
VSIZE   equ  NCTX*DIM       ; per layer: 32 rows of 64 values
LSIZE   equ  KSIZE+VSIZE
WEIGHTS equ  $8000
SCREEN  equ  $0400
LASTLN  equ  SCREEN+480

SLED90  macro               ; 30 LDD #0s, 90 bytes
        fcb  $CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0
        fcb  $CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0
        fcb  $CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0,$CC,0,0
        endm

        ifdef TOPICS
DISKFUL equ  1              ; the brain comes from disk
        endc
        ifdef WRITER
DISKFUL equ  1
        endc
        org  $0600
        setdp $06
xcorr   rmb  2
vec     rmb  2              ; matvec: input vector
entry   rmb  2              ; matvec: where to enter the unrolled loop
dst     rmb  2              ; matvec: output
rows    rmb  1
wptr    rmb  2              ; next weight row
kbase   rmb  2              ; this layer's caches
vbase   rmb  2
kptr    rmb  2
vptr    rmb  2
qptr    rmb  2
yptr    rmb  2
aentry  rmb  2
pos     rmb  1
tok     rmb  1
layer   rmb  1
head    rmb  1
cnt     rmb  1
cnt2    rmb  1
max     rmb  2
sum     rmb  2
recip   rmb  2
rnd     rmb  2
curs    rmb  2              ; cursor
wlen    rmb  1              ; letters since the last space, for word wrap
fast    rmb  1              ; double speed?
stop    rmb  1              ; BREAK pressed
clrkey  rmb  1              ; CLEAR was down last time
nq      rmb  1              ; tokens in the question
best    rmb  1
bestn   rmb  1
id      rmb  1
inptr   rmb  2
greedy  rmb  1              ; 1: always take the likeliest word (for tests)
first   rmb  1
keyold  rmb  8
tmp     rmb  2
        ifdef TOPICS
pieces  rmb  2              ; the topic's word pieces
topic   rmb  2              ; its entry in the menu's table
drive   rmb  1
trk     rmb  1
sec     rmb  1              ; sectors left in this granule
gran    rmb  1
left    rmb  1              ; sectors left to load
dest    rmb  2
onedrv  rmb  1              ; disks are being changed in drive 0
coco3   rmb  1
        endc
        ifdef WRITER
drive   rmb  1
trk     rmb  1
sec     rmb  1
gran    rmb  1
left    rmb  1              ; sectors left to load
skip    rmb  1              ; sectors to pass over first
dest    rmb  2
coco3   rmb  1
planp   rmb  2              ; the plan so far
want    rmb  1              ; its pieces still to come
nnum    rmb  1              ; numbers in the request
brkto   rmb  2              ; where BREAK goes
raw     rmb  1              ; 1: GETLINE keeps every character
val     rmb  2
rows2   rmb  1              ; rows of listing on the screen
        endc
        ifgt *-$0660
        error "too many variables"
        endc
        org  $0660
x       rmb  32             ; the residual stream
buf     rmb  128            ; matvec results
        org  $0700
logits  rmb  512
scores  equ  logits         ; 64 words, while attending
probs   equ  logits+128     ; 64 bytes
attn    equ  logits+192     ; 64 bytes
yvec    equ  logits+256     ; attention output, 32 bytes
qvec    equ  logits+288     ; queries, 32 bytes
qtok    rmb  64
line    rmb  MAXIN+4
        org  $0A00
stack   equ  *

        org  $3000
start   orcc #$50
        lds  #stack
        lda  #$06
        tfr  a,dp
        ifdef TOPICS
        jsr  boot
        endc
        ifdef WRITER
        jsr  wboot
        endc
        ldd  #$3031         ; CoCo 3: the weights are in these MMU pages
        std  $FFA4          ; (on a CoCo 1/2 this does nothing)
        ldd  #$3233
        std  $FFA6
        sta  $FFDF          ; all RAM
        clr  <fast
        sta  $FFD8
        ldd  #$ACE1
        std  <rnd
        clr  <greedy
        ifdef TESTING
        inc  <greedy
        endc
        ifdef TOPICS
        jmp  menu
        else
        ifdef WRITER
        jsr  wload          ; the brain, from disk
        inc  <greedy        ; a plan, not small talk: always the likeliest
        else
        jsr  cls
        ldx  #banner
        jsr  puts
        endc
        endc

* ---- the conversation -------------------------------------------------------
        ifdef WRITER
chat    lds  #stack         ; (BREAK comes here from anywhere)
        jsr  newline
        else
chat    jsr  newline
        endc
        ldx  #prompt
        jsr  puts
        ifdef WRITER
        clr  <raw
        ldx  #quit
        stx  <brkto
        endc
        jsr  getline
        jsr  newline
        ifdef WRITER
        ldx  #plan
        stx  <planp
        endc
        tst  line+1         ; line holds a space, then the question
        beq  chat
        jsr  encode
        clr  <pos
        clr  <stop
        clr  <clrkey
        clr  <wlen
        lda  #1
        sta  <first
        ldx  #qtok
        stx  <inptr
ask     ldx  <inptr         ; read the question, word by word
        lda  ,x+
        stx  <inptr
        sta  <tok
        jsr  forward
        tst  <stop
        bne  halted
        inc  <pos
        lda  <pos
        cmpa <nq
        blo  ask
reply   jsr  predict        ; then keep saying the next word
        jsr  sample
        jsr  unblock
        lda  <tok
        ifdef WRITER
        jsr  collect        ; Z set: the plan is complete
        lbeq act
        else
        beq  done
        jsr  putpiece
        endc
        lda  <pos
        cmpa #NCTX
        bhs  done
        jsr  forward
        tst  <stop
        bne  halted
        inc  <pos
        bra  reply
halted  jsr  unblock
done    jsr  newline
        bra  chat

* ---- one token through the network -------------------------------------------
forward jsr  hurry
        lda  <tok           ; x = embedding + position
        ldb  #DIM+2
        mul
        addd #embed+2
        tfr  d,u
        lda  <pos
        ldb  #DIM
        mul
        addd #posemb
        tfr  d,y
        ldx  #x
        ldb  #DIM
        stb  <cnt
fw1     lda  ,u+
        eora #$80
        adda ,y+
        bvc  fw2
        jsr  satv
fw2     eora #$80
        sta  ,x+
        dec  <cnt
        bne  fw1
        jsr  refresh
        ldd  #WEIGHTS
        std  <wptr
        ldd  #KV
        std  <kbase
        ldd  #KV+KSIZE
        std  <vbase
        lda  #2
        sta  <layer
fwlayer jsr  attend
        ldx  #x             ; the feed-forward part: 32 -> 128 -> 32
        ldu  #mac32
        ldd  #128*256+32
        jsr  matvec
        ldx  #buf
        ldb  #128
relu    lda  ,x
        bpl  relu1
        clra
relu1   eora #$80
        sta  ,x+
        bitb #31
        bne  relu2
        stb  <cnt
        jsr  refresh
        ldb  <cnt
relu2   decb
        bne  relu
        jsr  refresh
        ldx  #buf
        ldu  #mac128
        ldd  #32*256+128
        jsr  matvec2
        jsr  addx
        ldd  <kbase
        addd #LSIZE
        std  <kbase
        addd #KSIZE
        std  <vbase
        dec  <layer
        lbne fwlayer
        sta  $FFD8
        rts

* double speed, if CLEAR has asked for it
hurry   tst  <fast
        beq  hu1
        sta  $FFD9
hu1     rts

* touch every row of RAM: 256 bytes of program, one a cycle. D is lost.
refresh equ  *
        SLED90
        SLED90
        SLED90
        rts

* x += buf, saturating
addx    jsr  refresh
        ldx  #x
        ldu  #buf
        ldb  #DIM
ax1     lda  ,x
        eora #$80
        adda ,u+
        bvc  ax2
        jsr  satv
ax2     eora #$80
        sta  ,x+
        decb
        bne  ax1
        rts

* after an overflowed signed add (or shift): A = 127 or -128
satv    blt  satneg         ; N xor V is the true sign
        lda  #$7F
        rts
satneg  lda  #$80
        rts

* ---- attention --------------------------------------------------------------
attend  ldx  #x             ; queries
        ldu  #mac32
        ldd  #32*256+32
        jsr  matvec
        ldx  #buf
        ldu  #qvec
        ldb  #DIM
at1     lda  ,x+
        asra
        eora #$80
        sta  ,u+
        decb
        bne  at1
        ldx  #x             ; keys, into the cache with their corrections
        ldu  #mac32
        ldd  #32*256+32
        jsr  matvec
        lda  <pos
        ldb  #10
        mul
        addd <kbase
        tfr  d,u
        ldx  #buf
        lda  #4
        sta  <cnt
at2     jsr  refresh
        clr  <sum
        clr  <sum+1
        lda  #8
        sta  <cnt2
        leau 2,u
at3     ldb  ,x+
        asrb
        eorb #$80
        stb  ,u+
        clra
        addd <sum
        std  <sum
        dec  <cnt2
        bne  at3
        jsr  corr
        std  -10,u
        leau NCTX*10-10,u
        dec  <cnt
        bne  at2
        ldx  #x             ; values
        ldu  #mac32
        ldd  #32*256+32
        jsr  matvec
        ldb  <pos
        clra
        addd <vbase
        tfr  d,u
        ldx  #buf
        ldb  #DIM
at4     lda  ,x+
        eora #$80
        sta  ,u
        leau NCTX,u
        decb
        bne  at4
        lda  <pos           ; enter the unrolled loop with pos+1 to go
        inca
        ldb  #7
        mul
        std  <tmp
        ldd  #macend
        subd <tmp
        std  <aentry
        ldd  <kbase
        std  <kptr
        ldd  <vbase
        std  <vptr
        ldd  #qvec
        std  <qptr
        ldd  #yvec
        std  <yptr
        lda  #4
        sta  <head

athead  jsr  refresh
        clr  <sum           ; the query's correction
        clr  <sum+1
        ldx  <qptr
        lda  #8
        sta  <cnt
aq1     ldb  ,x+
        clra
        addd <sum
        std  <sum
        dec  <cnt
        bne  aq1
        jsr  corr
        std  <xcorr
        ldd  #$8000         ; scores: this query against every key so far
        std  <max
        lda  <pos
        inca
        sta  <cnt
        ldd  #scores
        std  <dst
        ldu  <kptr
as1     ldd  ,u++
        addd <xcorr
        tfr  d,y
        ldx  <qptr
        jsr  mac8
        cmpy <max
        ble  as2
        sty  <max
as2     ldx  <dst
        sty  ,x++
        stx  <dst
        lda  <cnt
        anda #3
        bne  as3
        jsr  refresh
as3     dec  <cnt
        bne  as1

        clr  <sum           ; softmax: exp(-(max-score)/256) from a table
        clr  <sum+1
        lda  <pos
        inca
        sta  <cnt
        ldx  #scores
        ldy  #probs
        ldu  #exptab
ap1     ldd  <max
        subd ,x++
        cmpa #8
        bhs  ap2
        aslb
        rola
        aslb
        rola
        aslb
        rola
        ldb  a,u
        bra  ap3
ap2     clrb
ap3     stb  ,y+
        clra
        addd <sum
        std  <sum
        lda  <cnt
        anda #15
        bne  ap4
        jsr  refresh
ap4     dec  <cnt
        bne  ap1
        jsr  refresh

        ldd  <sum           ; recip = (2^24-1)/sum
        cmpd #255
        bne  ar1
        ldd  #$FFFF
        std  <recip
        bra  ar4
ar1     lda  #16
        sta  <cnt
        ldd  #255
ar2     orcc #1
        rolb
        rola
        cmpd <sum
        blo  ar3            ; carry set: quotient bit 0
        subd <sum           ; leaves carry clear: quotient bit 1
ar3     rol  <recip+1
        rol  <recip
        dec  <cnt
        bne  ar2
        com  <recip
        com  <recip+1
ar4
        clr  <sum           ; attention weights, adding up to nearly 256
        clr  <sum+1
        lda  <pos
        inca
        sta  <cnt
        ldx  #probs
        ldu  #attn
an1     lda  ,x+
        beq  an2
        ldb  <recip+1
        mul
        sta  <tmp+1
        clr  <tmp
        lda  -1,x
        ldb  <recip
        mul
        addd <tmp
an2     sta  ,u+
        tfr  a,b
        clra
        addd <sum
        std  <sum
        lda  <cnt
        anda #15
        bne  an3
        jsr  refresh
an3     dec  <cnt
        bne  an1
        jsr  refresh
        jsr  corr
        addd #128           ; rounding
        std  <xcorr

        lda  #8             ; blend the values
        sta  <cnt
        jsr  refresh
av1     ldy  <xcorr
        ldu  <vptr
        ldx  #attn
        jsr  [aentry]
        tfr  y,d
        eora #$80
        ldx  <yptr
        sta  ,x+
        stx  <yptr
        ldd  <vptr
        addd #NCTX
        std  <vptr
        lda  <cnt
        anda #1
        bne  av2
        jsr  refresh
av2     dec  <cnt
        bne  av1
        ldd  <kptr
        addd #NCTX*10
        std  <kptr
        ldd  <qptr
        addd #8
        std  <qptr
        dec  <head
        lbne athead

        ldx  #yvec          ; mix the heads and add to x
        ldu  #mac32
        ldd  #32*256+32
        jsr  matvec
        jmp  addx

* D = -128 * SUM, modulo 65536
corr    lda  <sum
        lsra                ; bit 8 to carry
        lda  <sum+1
        ldb  #0
        rora
        rorb
        nega
        negb
        sbca #0
        rts

* ---- matrix times vector ----------------------------------------------------
* X = vector, U = entry for its length, A = rows, B = length. Weights come
* from WPTR, which moves on. Signed, rounded, saturated bytes go to BUF.
matvec2 equ  *              ; (input may be BUF itself: 32 results land in Y first)
        ldy  #yvec
        bra  mv0
matvec  ldy  #buf
mv0     sty  <dst
        pshs y
        stx  <vec
        stu  <entry
        sta  <rows
        stb  <cnt
        jsr  tick
        jsr  refresh
        clr  <sum
        clr  <sum+1
        ldx  <vec
mv1     ldb  ,x+
        clra
        addd <sum
        std  <sum
        lda  <cnt
        anda #31
        bne  mv1a
        jsr  refresh
mv1a    dec  <cnt
        bne  mv1
        jsr  corr
        std  <xcorr
        ldu  <wptr
        jsr  refresh
        jmp  mvrow
mvdone  stu  <wptr
        puls y
        cmpy #buf
        beq  mvx
        ldx  #buf           ; bring YVEC back to BUF
        ldb  #DIM/2
mv2     ldu  ,y++
        stu  ,x++
        decb
        bne  mv2
mvx     rts

* The heart of it: Y += [X]*[U], unrolled. 31 cycles each.
MAC     macro
        lda  ,x+
        ldb  ,u+
        mul
        leay d,y
        endm
MAC8    macro
        MAC
        MAC
        MAC
        MAC
        MAC
        MAC
        MAC
        MAC
        endm
mac128  equ  *
        MAC8
        MAC8
        MAC8
        MAC8
        MAC8
        MAC8
        MAC8
        MAC8
        MAC8
        MAC8
        MAC8
        MAC8
mac32   equ  *
        MAC8
        MAC8
        MAC8
mac8    equ  *
        MAC8
macend  rts
* (the row loop is here so that it and mac32 span 256 bytes: see REFRESH)
mvrow   ldd  ,u++
        addd <xcorr
        tfr  d,y
        ldx  <vec
        jsr  [entry]
        tfr  y,d
        aslb
        rola
        bvs  mvsat
        aslb
        rola
        bvs  mvsat
mvput   ldx  <dst
        sta  ,x+
        stx  <dst
        dec  <rows
        bne  mvrow
        jmp  mvdone
mvsat   jsr  satv
        bra  mvput

* ---- which word next? ---------------------------------------------------------
predict jsr  hurry
        jsr  tick           ; logits = embeddings times x
        ldd  #$8000
        std  <max
        clr  <sum
        clr  <sum+1
        ldx  #x
        lda  #DIM
        sta  <cnt
pr1     ldb  ,x+
        clra
        addd <sum
        std  <sum
        dec  <cnt
        bne  pr1
        jsr  corr
        std  <xcorr
        ldd  #logits
        std  <dst
        clr  <rows          ; 256
        ldu  #embed
pr2     ldd  ,u++
        addd <xcorr
        tfr  d,y
        ldx  #x
        jsr  mac32
        cmpy <max
        ble  pr3
        sty  <max
pr3     ldx  <dst
        sty  ,x++
        stx  <dst
        lda  <rows
        anda #3
        bne  pr4
        jsr  refresh
        lda  <rows
        anda #63
        bne  pr4
        jsr  tick
pr4     dec  <rows
        lbne pr2
        sta  $FFD8
        ifdef TESTING       ; leave a copy for test/test_coco.py
        ldx  #logits
        ldu  #$2E00
pr5     ldd  ,x++
        std  ,u++
        cmpx #logits+512
        blo  pr5
        endc
        rts

* TOK = a piece drawn by its probability, at temperature 0.5, ignoring any
* less than 1/20 as likely as the best
sample  ldx  #logits
        ldy  #logits        ; the byte weights overwrite the logits
        ldu  #exptab
        clr  <sum
        clr  <sum+1
        clr  <cnt
sa1     ldd  <max
        subd ,x++
        tst  <greedy
        beq  sa1a
        cmpd #0
        beq  sa1b
        bra  sa2
sa1a    cmpa #6             ; diff >> 6 must be under 24
        bhs  sa2
        aslb
        rola
        aslb
        rola
sa1b    ldb  a,u
        bra  sa3
sa2     clrb
sa3     stb  ,y+
        clra
        addd <sum
        std  <sum
        dec  <cnt
        bne  sa1
        ldd  <sum           ; TMP = mask covering SUM
        std  <tmp
        lda  #15
        sta  <cnt
sa4     lsr  <tmp
        ror  <tmp+1
        ldd  <tmp
        ora  <sum
        orb  <sum+1
        std  <tmp
        dec  <cnt
        bne  sa4
sa5     jsr  random
        anda <tmp
        andb <tmp+1
        cmpd <sum
        bhs  sa5
        std  <tmp
        ldx  #logits
        clr  <tok
sa6     ldb  ,x+
        clra
        std  <recip
        ldd  <tmp
        subd <recip
        blo  sa7
        std  <tmp
        inc  <tok
        bra  sa6
sa7     rts

random  lda  #8             ; a 16-bit shift register, 8 steps
        sta  <cnt2
        ldd  <rnd
rn1     lsra
        rorb
        bcc  rn2
        eora #$B4
rn2     dec  <cnt2
        bne  rn1
        std  <rnd
        rts

* ---- text to tokens and back ---------------------------------------------------
* LINE (zero-ended, starting with a space) to QTOK: always the longest piece
* that fits, as in train/tok.py
encode  ldy  #qtok
        lda  #1             ; <Q>
        sta  ,y+
        sta  <nq
        ldx  #line
        ifdef WRITER
        clr  <nnum
        endc
en1     lda  ,x
        beq  en9
        lda  <nq
        cmpa #MAXQ
        bhs  en9
        ifdef WRITER
        jsr  number         ; a number? Then its marker, and X past it
        bne  en1
        endc
        clr  <bestn
        lda  #3
        sta  <id
        ifdef TOPICS
        ldu  <pieces
        else
        ldu  #pieces
        endc
en2     ldb  ,u+            ; length of this piece
        beq  en7
        cmpb <bestn
        bls  en6
        stb  <cnt
        pshs x,u
en3     lda  ,u+
        cmpa ,x+
        bne  en5
        dec  <cnt
        bne  en3
        stb  <bestn
        lda  <id
        sta  <best
en5     puls x,u
en6     leau b,u
        inc  <id
        bne  en2
en7     ldb  <bestn
        bne  en8
        leax 1,x            ; cannot happen: every letter is a piece
        bra  en1
en8     abx
        lda  <best
        sta  ,y+
        inc  <nq
        bra  en1
en9     lda  #2             ; <A>
        sta  ,y
        inc  <nq
        rts

putpiece equ *
        ifdef TOPICS
        ldu  <pieces
        else
        ldu  #pieces
        endc
        lda  <tok
        suba #3
        bcs  pp9
        beq  pp2
pp1     ldb  ,u+
        leau b,u
        deca
        bne  pp1
pp2     ldb  ,u+
        stb  <cnt
pp3     lda  ,u+
        tst  <first
        beq  pp4
        clr  <first
        cmpa #$20           ; no space before the first word
        beq  pp5
pp4     jsr  putc
pp5     dec  <cnt
        bne  pp3
pp9     rts

* ---- screen -------------------------------------------------------------------
cls     ldx  #SCREEN
        ldd  #$6060
cl1     std  ,x++
        cmpx #SCREEN+512
        blo  cl1
        ldx  #SCREEN
        stx  <curs
        clr  <wlen
        rts

puts    lda  ,x+
        beq  pp9
        cmpa #13
        beq  ps1
        jsr  putc
        bra  puts
ps1     jsr  newline
        bra  puts

* print A, moving a word that will not fit to the next line. Keeps X, U.
putc    pshs a,b,x,u
        ldx  <curs
        cmpa #$20
        bne  pc1
        clr  <wlen
        tfr  x,d
        andb #31
        beq  pc9            ; no spaces at the start of a line
        cmpb #31            ; nor at the end: on the bottom line the cursor
        bne  pc0            ; would step off the screen, into the variables
        jsr  newline
        bra  pc9
pc0     lda  #$60
        bra  pc7
pc1     inc  <wlen
        tfr  x,d
        andb #31
        cmpb #31            ; the last column stays empty
        bne  pc5
        ldb  <wlen
        decb
        beq  pc3
        cmpb #20
        bhi  pc3
        jsr  newline        ; carry the word's B letters over
        stb  <wlen
        inc  <wlen
        clra
        std  <tmp
        ldx  <curs
        leau -1,x           ; just past the last letter, on the line above
        ldd  <tmp
        negb
        leau b,u
        ldb  <tmp+1
pc2     lda  ,u
        sta  ,x+
        lda  #$60
        sta  ,u+
        decb
        bne  pc2
        stx  <curs
        bra  pc5
pc3     jsr  newline
pc5     lda  ,s
        cmpa #$40
        bhs  pc6
        adda #$40
pc6     ldx  <curs
pc7     sta  ,x+
        stx  <curs
pc9     puls a,b,x,u,pc

* start a new line; rows 1-15 scroll, the title stays
newline pshs a,b,x,u
        clr  <wlen
        ldd  <curs
        addd #32
        andb #$E0
        cmpd #SCREEN+512
        blo  nl3
        ldx  #SCREEN+32
nl1     ldd  32,x
        std  ,x++
        cmpx #LASTLN
        blo  nl1
        ldd  #$6060
nl2     std  ,x++
        cmpx #SCREEN+512
        blo  nl2
        ldd  #LASTLN
nl3     std  <curs
        puls a,b,x,u,pc

unblock ldx  <curs          ; take the thinking block away
        lda  #$60
        sta  ,x
        rts

* ---- while thinking: flicker the block, watch BREAK and CLEAR --------------------
tick    pshs a,b,x
        ldx  <curs
        lda  ,x
        cmpa #$8F
        beq  tk1
        lda  #$8F
        bra  tk2
tk1     lda  #$AF
tk2     sta  ,x
        lda  #%11111011     ; BREAK
        sta  $FF02
        lda  $FF00
        anda #$40
        bne  tk3
        inc  <stop
        bne  tk3
        dec  <stop
tk3     lda  #%11111101     ; CLEAR
        sta  $FF02
        lda  $FF00
        anda #$40
        bne  tk4
        tst  <clrkey
        bne  tk5
        inc  <clrkey
        jsr  speed
        bra  tk5
tk4     clr  <clrkey
tk5     puls a,b,x,pc

speed   com  <fast          ; toggle double speed
        beq  sp1
        lda  #$06           ; "F", inverse, at the end of the title
        bra  sp2
sp1     sta  $FFD8
        lda  #$20
sp2     sta  SCREEN+31
        rts

* ---- keyboard -------------------------------------------------------------------
* wait for a key: A = its character. Scans the matrix itself, as the ROMs are
* switched out. The wait also stirs the random numbers.
getkey  jsr  random
        inc  <cnt           ; blink
        ldx  <curs
        ldb  #$60
        lda  <cnt
        anda #$20
        beq  gk1
        ldb  #$8F
gk1     stb  ,x
        ldx  #1000          ; about 9 ms between scans, to debounce
gk2     leax -1,x
        bne  gk2
        ldx  #keyold
        ldb  #$FE           ; column strobe
        clr  <tmp           ; column number
gk3     stb  $FF02
        lda  $FF00
        coma                ; 1 = down
        anda #$7F
        cmpb #$7F           ; SHIFT is not a key by itself
        bne  gk4
        anda #$3F
gk4     sta  <tmp+1
        lda  ,x
        coma
        anda <tmp+1         ; down now, and not last time
        pshs a
        lda  <tmp+1
        sta  ,x+
        puls a
        tsta
        bne  gk5
        inc  <tmp
        orcc #1
        rolb
        cmpb #$FF
        bne  gk3
        bra  getkey
gk5     ldb  <tmp           ; character = row*8 + column
gk6     lsra
        bcs  gk7
        addb #8
        bra  gk6
gk7     ldx  #keytab
        abx
        lda  #$7F
        sta  $FF02
        ldb  $FF00
        bitb #$40           ; SHIFT?
        beq  gk8
        lda  ,x
        rts
gk8     lda  ,x
        cmpa #$21
        blo  gk9
        cmpa #$40
        bhs  gk9
        eora #$10
gk9     rts

keytab  fcc  "@ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        fcb  0,0,8,0,32
        fcc  "0123456789:;,-./"
        fcb  13,12,3,0,0,0,0,0

* read a question into LINE: a space, then A-Z 0-9 + - and single spaces.
* What is typed is shown; what the network never saw is left out.
getline ldx  #keyold        ; a key still held from before is not a new one
        ldd  #$7F08
gl0     sta  ,x+
        decb
        bne  gl0
        ifdef TOPICS
        tst  <pieces        ; the menu wants only that much
        lbeq gl13a
        endc
        lda  #$20
        sta  line
        ldu  #line+1
gl1     jsr  getkey
        tsta
        beq  gl1
        cmpa #3
        ifdef TOPICS
        lbeq menu
        else
        ifdef WRITER
        bne  gl2a
        jmp  [brkto]
gl2a    equ  *
        else
        lbeq quit
        endc
        endc
        cmpa #12
        bne  gl2
        jsr  speed
        bra  gl1
gl2     cmpa #13
        beq  gl8
        cmpa #8
        beq  gl6
        cmpu #line+MAXIN+1
        bhs  gl1
        sta  ,u+
        cmpa #$40
        bhs  gl3
        adda #$40
gl3     ldx  <curs
        sta  ,x+
        stx  <curs
        cmpx #SCREEN+511    ; off the bottom: scroll
        blo  gl1
        ldd  #LASTLN
        std  <curs
        jsr  newline
        ldd  #LASTLN-1
        std  <curs
        bra  gl1
gl6     cmpu #line+1
        beq  gl1
        leau -1,u
        ldx  <curs
        lda  #$60
        sta  ,x
        leax -1,x
        stx  <curs
        bra  gl1
gl8     clr  ,u
        ldx  <curs
        lda  #$60
        sta  ,x
        ifdef WRITER
        tst  <raw
        lbne gl13a
        endc
        ldx  #line+1        ; tidy up
        ldu  #line+1
gl9     lda  ,x+
        beq  gl12
        cmpa #$20
        beq  gl11
        cmpa #'+
        beq  gl10
        cmpa #'-
        beq  gl10
        cmpa #'0
        blo  gl9
        cmpa #'9
        bls  gl10
        cmpa #'A
        blo  gl9
        cmpa #'Z
        bhi  gl9
gl10    sta  ,u+
        bra  gl9
gl11    cmpa -1,u           ; one space at a time
        beq  gl9
        bra  gl10
gl12    cmpu #line+1
        beq  gl13
        lda  -1,u
        cmpa #$20
        bne  gl13
        leau -1,u
gl13    clr  ,u
gl13a   rts

quit    sta  $FFD8          ; back to BASIC, by a cold start
        ldd  #$3C3D
        std  $FFA4
        ldd  #$3E3F
        std  $FFA6
        sta  $FFDE
        clra
        tfr  a,dp
        clr  $0071
        jmp  [$FFFE]

        ifndef DISKFUL
banner  fcc  "COCOGPT  A TINY AI IN 64K"
        fcb  13
        fcc  "ASK ME ANYTHING, OR SAY HELLO."
        fcb  13
        fcc  "CLEAR: 2X SPEED  BREAK: STOP"
        fcb  13
        fcc  "WARNING: 2X FLASHES AND GARBLES"
        fcb  13
        fcc  "THE SCREEN ON A COCO 1 OR 2."
        fcb  13,0
        endc
prompt  fcc  "> "
        fcb  0

exptab  includebin "../build/exp.bin"
        ifdef TOPICS
        include "../topics/menu.asm"
        endc
        ifdef WRITER
        include "../writer/writer.asm"
        endc
        ifndef DISKFUL
pieces  includebin "../build/pieces.bin"
embed   includebin "../build/embed.bin"
posemb  includebin "../build/pos.bin"
        ifgt *-$8000
        error "program runs into the weights"
        endc
        endc
        end  start
