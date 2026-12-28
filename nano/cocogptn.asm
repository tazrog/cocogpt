* cocogptn.asm -- CoCoGPT for the CoCo Nano, with its brain in extended memory.
*
* Two layers, five heads, 40 dimensions, 512 word pieces, 119,392 weights. Each
* layer has six feed-forward "experts", and the piece being read picks one. The
* chat is remembered: 176 pieces of keys and values fill the RAM under the ROMs.
* nano/model.py defines the arithmetic, nano/sim.py is the same in Python, and
* the tests hold this program to it bit for bit. See also ../src/cocogpt.asm.
*
* The port at $FF50-$FF53 steps on after each read, so weights just stream in:
* LDB <$53 is quicker than LDB ,U+. MATVEC runs with DP=$FF for that.
*
* Extended memory: embeddings, positions, then per layer Q K V O and 6 experts.
* $0600 variables, logits, stack   $3000 program   $8000 keys and values

NCTX    equ  176
DIM     equ  40
NFF     equ  80
NHEAD   equ  5
NVOC    equ  512
ROOM    equ  46             ; pieces kept free for an answer
MAXIN   equ  60
MAXQ    equ  43
KV      equ  $8000
KSIZE   equ  NCTX*10*NHEAD
VSIZE   equ  NCTX*DIM
LSIZE   equ  KSIZE+VSIZE
XPOS    equ  NVOC*(DIM+2)   ; positions follow the embeddings
SCREEN  equ  $0400
LASTLN  equ  SCREEN+480

MULADD    macro               ; Y += [X]*[U], both in RAM
        lda  ,x+
        ldb  ,u+
        mul
        leay d,y
        endm

        org  $0600
        setdp $06
xcorr   rmb  2
rows    rmb  1
kbase   rmb  2
vbase   rmb  2
kptr    rmb  2
vptr    rmb  2
qptr    rmb  2
yptr    rmb  2
aentry  rmb  2
dst     rmb  2
xtab    rmb  2              ; this layer's row of addresses
pos     rmb  1
pos0    rmb  1              ; where this exchange began
tok     rmb  2
expert  rmb  1
layer   rmb  1
head    rmb  1
cnt     rmb  1
cnt2    rmb  1
max     rmb  2
sum     rmb  2
recip   rmb  2
rnd     rmb  2
curs    rmb  2
wlen    rmb  1
stop    rmb  1
nq      rmb  1
best    rmb  2
bestn   rmb  1
id      rmb  2
inptr   rmb  2
greedy  rmb  1
first   rmb  1
keyold  rmb  8
tmp     rmb  2
        org  $0660
x       rmb  DIM
buf     rmb  NFF
        org  $0700
logits  rmb  NVOC*2
scores  equ  logits         ; words, while attending
probs   equ  scores+NCTX*2
attn    equ  probs+NCTX
yvec    equ  attn+NCTX
qvec    equ  yvec+DIM
qtok    rmb  (MAXQ+2)*2
line    rmb  MAXIN+4
        org  $0E00
stack   equ  *

        org  $3000
start   orcc #$50
        lda  #$06
        tfr  a,dp
        ldd  #$3031         ; CoCo 3: use spare MMU pages, not BASIC's
        std  $FFA4
        ldd  #$3233
        std  $FFA6
        sta  $FFDF          ; all RAM
        sta  $FFD9          ; double speed: the Nano's picture does not mind
        ldd  #$ACE1
        std  <rnd
start2  lds  #stack         ; a new chat
        clr  <greedy
        ifdef TESTING
        inc  <greedy
        endc
        clr  <pos
        jsr  cls
        ldx  #banner
        jsr  puts

* ---- the conversation -------------------------------------------------------
chat    jsr  newline
        ldx  #prompt
        jsr  puts
        jsr  getline
        jsr  newline
        tst  line+1
        beq  chat
        jsr  encode
        clr  <stop
        clr  <wlen
        lda  <pos           ; room for this question and an answer?
        adda <nq
        bcs  forget
        adda #ROOM
        bcs  forget
        cmpa #NCTX
        bls  chat2
forget  clr  <pos
        ldx  #forgot
        jsr  puts
chat2   lda  <pos
        sta  <pos0
        lda  #1
        sta  <first
        ldx  #qtok
        stx  <inptr
ask     ldx  <inptr
        ldd  ,x++
        stx  <inptr
        std  <tok
        jsr  forward
        tst  <stop
        bne  halted
        inc  <pos
        dec  <nq
        bne  ask
reply   jsr  predict
        jsr  sample
        jsr  unblock
        ldd  <tok           ; "a new question starts": the answer is done
        cmpd #3
        blo  done
        jsr  putpiece
        lda  <pos
        cmpa #NCTX
        bhs  done
        jsr  forward
        tst  <stop
        bne  halted
        inc  <pos
        bra  reply
halted  jsr  unblock        ; forget an exchange that was cut short
        lda  <pos0
        sta  <pos
done    jsr  newline
        lbra chat

* ---- one piece through the network --------------------------------------------
* D = 16-bit extended memory address, in the first 64K
xset0   clr  $FF50
        std  $FF51
        rts

forward ldx  #experts       ; which expert reads this piece (times 3)
        ldd  <tok
        leax d,x
        lda  ,x
        sta  <expert
        lda  <tok+1         ; x = embedding ...
        ldb  #DIM+2
        mul
        tst  <tok
        beq  fw0
        addd #256*(DIM+2)
fw0     addd #2
        jsr  xset0
        ldx  #x
        ldb  #DIM
fw1     lda  $FF53
        sta  ,x+
        decb
        bne  fw1
        lda  <pos           ; ... + position
        ldb  #DIM
        mul
        addd #XPOS
        jsr  xset0
        ldx  #x
        ldb  #DIM
fw2     lda  ,x
        eora #$80
        adda $FF53
        bvc  fw3
        jsr  satv
fw3     eora #$80
        sta  ,x+
        decb
        bne  fw2
        ldd  #KV
        std  <kbase
        ldd  #KV+KSIZE
        std  <vbase
        ldd  #xaddrs
        std  <xtab
        lda  #2
        sta  <layer
fwlayer ldu  <xtab
        jsr  xsetu
        jsr  attend
        ldb  <expert
        ldu  <xtab
        leau b,u
        jsr  xsetu
        ldx  #x
        lda  #NFF
        jsr  mv40
        ldx  #buf
        ldb  #NFF
relu    lda  ,x
        bpl  relu1
        clra
relu1   eora #$80
        sta  ,x+
        decb
        bne  relu
        jsr  mv80
        jsr  addx
        ldd  <kbase
        addd #LSIZE
        std  <kbase
        addd #KSIZE
        std  <vbase
        ldd  <xtab
        addd #21
        std  <xtab
        dec  <layer
        lbne fwlayer
        rts
xsetu   ldd  ,u             ; the 3-byte address at U
        std  $FF50
        lda  2,u
        sta  $FF52
        rts

addx    ldx  #x             ; x += BUF, saturating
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
satv    blt  satneg         ; after an overflow: 127 or -128
        lda  #$7F
        rts
satneg  lda  #$80
        rts

* ---- attention --------------------------------------------------------------
attend  ldx  #x             ; queries
        lda  #DIM
        jsr  mv40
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
        lda  #DIM
        jsr  mv40
        lda  <pos
        ldb  #10
        mul
        addd <kbase
        tfr  d,u
        ldx  #buf
        lda  #NHEAD
        sta  <cnt
at2     clr  <sum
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
        lda  #DIM
        jsr  mv40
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
        lda  <pos           ; the blend loop, entered with pos+1 to go
        inca
        ldb  #7
        mul
        std  <tmp
        ldd  #blendx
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
        lda  #NHEAD
        sta  <head
athead  ldx  <qptr
        ldb  #8
        jsr  vsum
        std  <xcorr
        ldd  #$8000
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
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        cmpy <max
        ble  as2
        sty  <max
as2     ldx  <dst
        sty  ,x++
        stx  <dst
        dec  <cnt
        bne  as1
        clr  <sum           ; softmax, from a table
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
        dec  <cnt
        bne  ap1
        ldd  <sum           ; recip = (2^24-1)/sum; the sum can pass 32767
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
        bcs  ar2a
        cmpd <sum
        blo  ar3
ar2a    subd <sum
        andcc #$FE
ar3     rol  <recip+1
        rol  <recip
        dec  <cnt
        bne  ar2
        com  <recip
        com  <recip+1
ar4     clr  <sum           ; attention weights, adding up to nearly 256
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
        dec  <cnt
        bne  an1
        jsr  corr
        addd #128
        std  <xcorr
        lda  #8             ; blend the values
        sta  <cnt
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
        dec  <cnt
        bne  av1
        ldd  <kptr
        addd #NCTX*10
        std  <kptr
        ldd  <qptr
        addd #8
        std  <qptr
        dec  <head
        lbne athead
        ldx  #yvec
        lda  #DIM
        jsr  mv40
        jmp  addx

* D = -128 * (sum of the B bytes at X), and of SUM, modulo 65536
vsum    clr  <sum
        clr  <sum+1
        stb  <cnt2
vs1     ldb  ,x+
        clra
        addd <sum
        std  <sum
        dec  <cnt2
        bne  vs1
corr    lda  <sum
        lsra
        lda  <sum+1
        ldb  #0
        rora
        rorb
        nega
        negb
        sbca #0
        rts

* ---- matrix times vector, the matrix from extended memory ------------------------
* MV40: X = 40 bytes, A = rows. MV80: BUF (80 bytes), 40 rows. Results to BUF.
* DP is $FF inside, so variables are reached by their full addresses.
mv40    sta  <rows
        jsr  tick
        pshs x
        ldb  #DIM
        jsr  vsum
        std  <xcorr
        puls x
        leax 16,x           ; short offsets reach -16 to 15
        ldu  #buf
        lda  #$FF
        tfr  a,dp
        setdp $FF
m4row   lda  <$53
        ldb  <$53
        addd >xcorr
        tfr  d,y
        lda  -16,x
        ldb  <$53
        mul
        leay d,y
        lda  -15,x
        ldb  <$53
        mul
        leay d,y
        lda  -14,x
        ldb  <$53
        mul
        leay d,y
        lda  -13,x
        ldb  <$53
        mul
        leay d,y
        lda  -12,x
        ldb  <$53
        mul
        leay d,y
        lda  -11,x
        ldb  <$53
        mul
        leay d,y
        lda  -10,x
        ldb  <$53
        mul
        leay d,y
        lda  -9,x
        ldb  <$53
        mul
        leay d,y
        lda  -8,x
        ldb  <$53
        mul
        leay d,y
        lda  -7,x
        ldb  <$53
        mul
        leay d,y
        lda  -6,x
        ldb  <$53
        mul
        leay d,y
        lda  -5,x
        ldb  <$53
        mul
        leay d,y
        lda  -4,x
        ldb  <$53
        mul
        leay d,y
        lda  -3,x
        ldb  <$53
        mul
        leay d,y
        lda  -2,x
        ldb  <$53
        mul
        leay d,y
        lda  -1,x
        ldb  <$53
        mul
        leay d,y
        lda  0,x
        ldb  <$53
        mul
        leay d,y
        lda  1,x
        ldb  <$53
        mul
        leay d,y
        lda  2,x
        ldb  <$53
        mul
        leay d,y
        lda  3,x
        ldb  <$53
        mul
        leay d,y
        lda  4,x
        ldb  <$53
        mul
        leay d,y
        lda  5,x
        ldb  <$53
        mul
        leay d,y
        lda  6,x
        ldb  <$53
        mul
        leay d,y
        lda  7,x
        ldb  <$53
        mul
        leay d,y
        lda  8,x
        ldb  <$53
        mul
        leay d,y
        lda  9,x
        ldb  <$53
        mul
        leay d,y
        lda  10,x
        ldb  <$53
        mul
        leay d,y
        lda  11,x
        ldb  <$53
        mul
        leay d,y
        lda  12,x
        ldb  <$53
        mul
        leay d,y
        lda  13,x
        ldb  <$53
        mul
        leay d,y
        lda  14,x
        ldb  <$53
        mul
        leay d,y
        lda  15,x
        ldb  <$53
        mul
        leay d,y
        lda  16,x
        ldb  <$53
        mul
        leay d,y
        lda  17,x
        ldb  <$53
        mul
        leay d,y
        lda  18,x
        ldb  <$53
        mul
        leay d,y
        lda  19,x
        ldb  <$53
        mul
        leay d,y
        lda  20,x
        ldb  <$53
        mul
        leay d,y
        lda  21,x
        ldb  <$53
        mul
        leay d,y
        lda  22,x
        ldb  <$53
        mul
        leay d,y
        lda  23,x
        ldb  <$53
        mul
        leay d,y
        tfr  y,d
        aslb
        rola
        bvs  m4sat
        aslb
        rola
        bvs  m4sat
m4put   sta  ,u+
        dec  >rows
        lbne m4row
mvx     lda  #$06
        tfr  a,dp
        rts
m4sat   jsr  satv
        bra  m4put

        setdp $06
mv80    lda  #DIM
        sta  <rows
        jsr  tick
        ldx  #buf
        ldb  #NFF
        jsr  vsum
        std  <xcorr
        ldx  #buf+16
        ldu  #yvec          ; BUF is still being read
        lda  #$FF
        tfr  a,dp
        setdp $FF
m8row   lda  <$53
        ldb  <$53
        addd >xcorr
        tfr  d,y
        lda  -16,x
        ldb  <$53
        mul
        leay d,y
        lda  -15,x
        ldb  <$53
        mul
        leay d,y
        lda  -14,x
        ldb  <$53
        mul
        leay d,y
        lda  -13,x
        ldb  <$53
        mul
        leay d,y
        lda  -12,x
        ldb  <$53
        mul
        leay d,y
        lda  -11,x
        ldb  <$53
        mul
        leay d,y
        lda  -10,x
        ldb  <$53
        mul
        leay d,y
        lda  -9,x
        ldb  <$53
        mul
        leay d,y
        lda  -8,x
        ldb  <$53
        mul
        leay d,y
        lda  -7,x
        ldb  <$53
        mul
        leay d,y
        lda  -6,x
        ldb  <$53
        mul
        leay d,y
        lda  -5,x
        ldb  <$53
        mul
        leay d,y
        lda  -4,x
        ldb  <$53
        mul
        leay d,y
        lda  -3,x
        ldb  <$53
        mul
        leay d,y
        lda  -2,x
        ldb  <$53
        mul
        leay d,y
        lda  -1,x
        ldb  <$53
        mul
        leay d,y
        lda  0,x
        ldb  <$53
        mul
        leay d,y
        lda  1,x
        ldb  <$53
        mul
        leay d,y
        lda  2,x
        ldb  <$53
        mul
        leay d,y
        lda  3,x
        ldb  <$53
        mul
        leay d,y
        lda  4,x
        ldb  <$53
        mul
        leay d,y
        lda  5,x
        ldb  <$53
        mul
        leay d,y
        lda  6,x
        ldb  <$53
        mul
        leay d,y
        lda  7,x
        ldb  <$53
        mul
        leay d,y
        lda  8,x
        ldb  <$53
        mul
        leay d,y
        lda  9,x
        ldb  <$53
        mul
        leay d,y
        lda  10,x
        ldb  <$53
        mul
        leay d,y
        lda  11,x
        ldb  <$53
        mul
        leay d,y
        lda  12,x
        ldb  <$53
        mul
        leay d,y
        lda  13,x
        ldb  <$53
        mul
        leay d,y
        lda  14,x
        ldb  <$53
        mul
        leay d,y
        lda  15,x
        ldb  <$53
        mul
        leay d,y
        lda  16,x
        ldb  <$53
        mul
        leay d,y
        lda  17,x
        ldb  <$53
        mul
        leay d,y
        lda  18,x
        ldb  <$53
        mul
        leay d,y
        lda  19,x
        ldb  <$53
        mul
        leay d,y
        lda  20,x
        ldb  <$53
        mul
        leay d,y
        lda  21,x
        ldb  <$53
        mul
        leay d,y
        lda  22,x
        ldb  <$53
        mul
        leay d,y
        lda  23,x
        ldb  <$53
        mul
        leay d,y
        lda  24,x
        ldb  <$53
        mul
        leay d,y
        lda  25,x
        ldb  <$53
        mul
        leay d,y
        lda  26,x
        ldb  <$53
        mul
        leay d,y
        lda  27,x
        ldb  <$53
        mul
        leay d,y
        lda  28,x
        ldb  <$53
        mul
        leay d,y
        lda  29,x
        ldb  <$53
        mul
        leay d,y
        lda  30,x
        ldb  <$53
        mul
        leay d,y
        lda  31,x
        ldb  <$53
        mul
        leay d,y
        lda  32,x
        ldb  <$53
        mul
        leay d,y
        lda  33,x
        ldb  <$53
        mul
        leay d,y
        lda  34,x
        ldb  <$53
        mul
        leay d,y
        lda  35,x
        ldb  <$53
        mul
        leay d,y
        lda  36,x
        ldb  <$53
        mul
        leay d,y
        lda  37,x
        ldb  <$53
        mul
        leay d,y
        lda  38,x
        ldb  <$53
        mul
        leay d,y
        lda  39,x
        ldb  <$53
        mul
        leay d,y
        lda  40,x
        ldb  <$53
        mul
        leay d,y
        lda  41,x
        ldb  <$53
        mul
        leay d,y
        lda  42,x
        ldb  <$53
        mul
        leay d,y
        lda  43,x
        ldb  <$53
        mul
        leay d,y
        lda  44,x
        ldb  <$53
        mul
        leay d,y
        lda  45,x
        ldb  <$53
        mul
        leay d,y
        lda  46,x
        ldb  <$53
        mul
        leay d,y
        lda  47,x
        ldb  <$53
        mul
        leay d,y
        lda  48,x
        ldb  <$53
        mul
        leay d,y
        lda  49,x
        ldb  <$53
        mul
        leay d,y
        lda  50,x
        ldb  <$53
        mul
        leay d,y
        lda  51,x
        ldb  <$53
        mul
        leay d,y
        lda  52,x
        ldb  <$53
        mul
        leay d,y
        lda  53,x
        ldb  <$53
        mul
        leay d,y
        lda  54,x
        ldb  <$53
        mul
        leay d,y
        lda  55,x
        ldb  <$53
        mul
        leay d,y
        lda  56,x
        ldb  <$53
        mul
        leay d,y
        lda  57,x
        ldb  <$53
        mul
        leay d,y
        lda  58,x
        ldb  <$53
        mul
        leay d,y
        lda  59,x
        ldb  <$53
        mul
        leay d,y
        lda  60,x
        ldb  <$53
        mul
        leay d,y
        lda  61,x
        ldb  <$53
        mul
        leay d,y
        lda  62,x
        ldb  <$53
        mul
        leay d,y
        lda  63,x
        ldb  <$53
        mul
        leay d,y
        tfr  y,d
        aslb
        rola
        bvs  m8sat
        aslb
        rola
        bvs  m8sat
m8put   sta  ,u+
        dec  >rows
        lbne m8row
        lda  #$06
        tfr  a,dp
        ldx  #yvec
        ldu  #buf
        ldb  #DIM/2
m8c     ldy  ,x++
        sty  ,u++
        decb
        bne  m8c
        rts
m8sat   jsr  satv
        bra  m8put
        setdp $06

* ---- which piece next? ---------------------------------------------------------
predict jsr  tick
        ldx  #x
        ldb  #DIM
        jsr  vsum
        std  <xcorr
        ldd  #$8000
        std  <max
        clra
        clrb
        jsr  xset0
        ldx  #x+16
        ldu  #logits
        lda  #$FF
        tfr  a,dp
        setdp $FF
prrow   lda  <$53
        ldb  <$53
        addd >xcorr
        tfr  d,y
        lda  -16,x
        ldb  <$53
        mul
        leay d,y
        lda  -15,x
        ldb  <$53
        mul
        leay d,y
        lda  -14,x
        ldb  <$53
        mul
        leay d,y
        lda  -13,x
        ldb  <$53
        mul
        leay d,y
        lda  -12,x
        ldb  <$53
        mul
        leay d,y
        lda  -11,x
        ldb  <$53
        mul
        leay d,y
        lda  -10,x
        ldb  <$53
        mul
        leay d,y
        lda  -9,x
        ldb  <$53
        mul
        leay d,y
        lda  -8,x
        ldb  <$53
        mul
        leay d,y
        lda  -7,x
        ldb  <$53
        mul
        leay d,y
        lda  -6,x
        ldb  <$53
        mul
        leay d,y
        lda  -5,x
        ldb  <$53
        mul
        leay d,y
        lda  -4,x
        ldb  <$53
        mul
        leay d,y
        lda  -3,x
        ldb  <$53
        mul
        leay d,y
        lda  -2,x
        ldb  <$53
        mul
        leay d,y
        lda  -1,x
        ldb  <$53
        mul
        leay d,y
        lda  0,x
        ldb  <$53
        mul
        leay d,y
        lda  1,x
        ldb  <$53
        mul
        leay d,y
        lda  2,x
        ldb  <$53
        mul
        leay d,y
        lda  3,x
        ldb  <$53
        mul
        leay d,y
        lda  4,x
        ldb  <$53
        mul
        leay d,y
        lda  5,x
        ldb  <$53
        mul
        leay d,y
        lda  6,x
        ldb  <$53
        mul
        leay d,y
        lda  7,x
        ldb  <$53
        mul
        leay d,y
        lda  8,x
        ldb  <$53
        mul
        leay d,y
        lda  9,x
        ldb  <$53
        mul
        leay d,y
        lda  10,x
        ldb  <$53
        mul
        leay d,y
        lda  11,x
        ldb  <$53
        mul
        leay d,y
        lda  12,x
        ldb  <$53
        mul
        leay d,y
        lda  13,x
        ldb  <$53
        mul
        leay d,y
        lda  14,x
        ldb  <$53
        mul
        leay d,y
        lda  15,x
        ldb  <$53
        mul
        leay d,y
        lda  16,x
        ldb  <$53
        mul
        leay d,y
        lda  17,x
        ldb  <$53
        mul
        leay d,y
        lda  18,x
        ldb  <$53
        mul
        leay d,y
        lda  19,x
        ldb  <$53
        mul
        leay d,y
        lda  20,x
        ldb  <$53
        mul
        leay d,y
        lda  21,x
        ldb  <$53
        mul
        leay d,y
        lda  22,x
        ldb  <$53
        mul
        leay d,y
        lda  23,x
        ldb  <$53
        mul
        leay d,y
        sty  ,u++
        cmpy >max
        ble  pr3
        sty  >max
pr3     tfr  u,d
        tstb
        bne  pr4
        jsr  tick
pr4     cmpu #logits+NVOC*2
        lblo prrow
        lda  #$06
        tfr  a,dp
        setdp $06
        ifdef TESTING       ; a copy for the tests
        ldx  #logits
        ldu  #$2800
pr5     ldd  ,x++
        std  ,u++
        cmpx #logits+NVOC*2
        blo  pr5
        endc
        rts

* TOK = a piece drawn by its probability, at temperature 0.5, ignoring any
* less than 1/20 as likely as the best
sample  ldx  #logits
        ldy  #logits
        ldu  #exptab
        clr  <sum
        clr  <sum+1
sa1     ldd  <max
        subd ,x++
        tst  <greedy
        beq  sa1a
        cmpd #0
        beq  sa1b
        bra  sa2
sa1a    cmpa #6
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
        cmpx #logits+NVOC*2
        blo  sa1
        ldd  <sum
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
sa6     ldb  ,x+
        clra
        std  <recip
        ldd  <tmp
        subd <recip
        blo  sa7
        std  <tmp
        bra  sa6
sa7     tfr  x,d
        subd #logits+1
        std  <tok
        rts

random  lda  #8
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

* ---- text to pieces and back ---------------------------------------------------
encode  ldy  #qtok
        ldd  #1             ; <Q>
        std  ,y++
        stb  <nq
        ldx  #line
en1     lda  ,x
        beq  en9
        lda  <nq
        cmpa #MAXQ
        bhs  en9
        clr  <bestn
        ldd  #3
        std  <id
        ldu  #pieces
en2     ldb  ,u+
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
        ldx  <id
        stx  <best
en5     puls x,u
en6     leau b,u
        inc  <id+1
        bne  en2
        inc  <id
        bra  en2
en7     ldb  <bestn
        bne  en8
        leax 1,x
        bra  en1
en8     abx
        ldd  <best
        std  ,y++
        inc  <nq
        bra  en1
en9     ldd  #2             ; <A>
        std  ,y
        inc  <nq
        rts

putpiece ldu #pieces
        ldx  <tok
        leax -3,x
        beq  pp2
pp1     ldb  ,u+
        leau b,u
        leax -1,x
        bne  pp1
pp2     ldb  ,u+
        stb  <cnt
pp3     lda  ,u+
        tst  <first
        beq  pp4
        clr  <first
        cmpa #$20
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

* ---- while thinking: flicker the block, watch BREAK ------------------------------
* (called with DP=$FF too, so: full addresses)
tick    pshs a,b,x
        ldx  >curs
        lda  ,x
        cmpa #$8F
        beq  tk1
        lda  #$8F
        bra  tk2
tk1     lda  #$AF
tk2     sta  ,x
        lda  #%11111011
        sta  $FF02
        lda  $FF00
        anda #$40
        bne  tk3
        lda  #1
        sta  >stop
tk3     puls a,b,x,pc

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
        ldx  #2000          ; about 9 ms between scans, to debounce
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
        lda  #$20
        sta  line
        ldu  #line+1
gl1     jsr  getkey
        tsta
        beq  gl1
        cmpa #3
        lbeq quit
        cmpa #12
        lbeq start2         ; CLEAR: a new chat
        cmpa #13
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
        rts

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

banner  fcc  "COCOGPT NANO    8MB EDITION"
        fcb  13
        fcc  "ASK ME ANYTHING, OR SAY HELLO."
        fcb  13
        fcc  "I REMEMBER WHAT YOU TELL ME."
        fcb  13
        fcc  "CLEAR: NEW CHAT  BREAK: STOP"
        fcb  13,0
prompt  fcc  "> "
        fcb  0
forgot  fcc  "(I FORGOT HOW OUR CHAT BEGAN)"
        fcb  13,0

* the blend loop, for up to NCTX values
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
        MULADD
blendx  rts

exptab  includebin "../build/exp.bin"
xaddrs  includebin "../build/nano_tab.bin"
experts includebin "../build/nano_expert.bin"
pieces  includebin "../build/nano_pieces.bin"
        ifgt *-$8000
        error "program runs into the cache"
        endc
        end  start
