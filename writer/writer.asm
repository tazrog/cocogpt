* writer.asm -- CoCoGPT writes BASIC programs: part of src/cocogpt.asm, with -DWRITER.
*
* The brain answers a request with a plan, not words: which kind of program, and for
* each of its numbers, which of the typed ones (or which color, or the usual). Here the
* plan is carried out: that program is read from PROGRAMS.DAT, the numbers are put in,
* and the listing is shown and saved as an ordinary BASIC program (ASCII, like SAVE"X",A).
*
* BRAIN.GPT is the memory from TBASE on. PROGRAMS.DAT and the tables: writer/export.py.
* A program there: its number, file name, title, count of numbers; for each: 1 if it is
* a color, usual, least, most; then what to ask for ("" if nothing), and the lines, with
* 1 to 3 for the numbers and 4 for the words. All strings end in 0.

TBASE   equ  $4E00
embed   equ  $5600
posemb  equ  $7800
TSECS   equ  151            ; $4E00-$E4FF, in sectors
pieces  equ  TBASE+2
DBUF    equ  $2E00          ; one sector
FAT     equ  logits         ; the disk's granule table
PROG    equ  KV             ; the program as it comes from disk (the network rests)
LISTING equ  KV+$0B00       ; and as it is written; a granule holds it
LISTMAX equ  9*256-1

DEFDRV  equ  $095A          ; Disk BASIC's drive number
DCOPC   equ  $00EA
DR0TRK  equ  $097E
DRGRAM  equ  $0986

* once, while BASIC's memory is still there
wboot   clr  <coco3
        ldd  $FFFE
        cmpd #$8C1B
        bne  wb1
        inc  <coco3
wb1     lda  DEFDRV
        cmpa #3
        bls  wb2
        clra
wb2     sta  home
        rts

* ---- load the brain ----------------------------------------------------------------
wload   jsr  cls
        ldx  #mload
        jsr  puts
        ldx  #fbrain
        clra
        ldb  #TSECS
        ldu  #TBASE
        jsr  need
        ldd  TBASE
        cmpd #"CW
        beq  wl1
        ldx  #mbad
        jsr  puts
        jsr  getkey
        jmp  quit
wl1     jsr  cls
        ldx  #mhello
        jmp  puts

* Read sectors A to A+B-1 of the file named at X, on our own disk, to U. If they are
* not to be had, ask for the disk until they are.
need    stx  fname
        sta  nskip
        stb  nleft
        stu  ndest
nd1     lda  home
        sta  <drive
        lda  nskip
        sta  <skip
        lda  nleft
        sta  <left
        ldd  ndest
        std  <dest
        jsr  fetch
        pshs cc
        jsr  motoff
        puls cc
        beq  nd9
        jsr  newline
        ldx  #mput
        jsr  puts
        lda  home
        adda #'0
        jsr  putc
        ldx  #mput2
        jsr  puts
        jsr  waitkey
        cmpa #3
        lbeq quit
        jsr  newline
        bra  nd1
nd9     rts

* a new press of a key: A
waitkey ldx  #keyold
        ldd  #$7F08
wk1     sta  ,x+
        decb
        bne  wk1
wk2     jsr  getkey
        tsta
        beq  wk2
        ldx  <curs          ; (the cursor)
        ldb  #$60
        stb  ,x
        rts

* ---- the plan -----------------------------------------------------------------------
* A piece of it, A, just said. Z set when that was the last.
collect ldx  <planp
        sta  ,x+
        stx  <planp
        cmpx #plan+1
        bne  co2
        suba #KBASE         ; the first: which program?
        blo  co1
        cmpa #NKIND
        bhs  co1
        ldb  #4             ; so this many numbers follow
        mul
        addd #ktab+3
        tfr  d,x
        lda  ,x
        sta  <want
        rts
co1     clra                ; something to say
        rts
co2     dec  <want
        rts

act     lda  plan
        suba #KBASE
        blo  ac0
        cmpa #NKIND
        blo  write
        suba #NKIND
        cmpa #1             ; HELP
        beq  help
        cmpa #NREPLY
        blo  ac1
ac0     lda  #2             ; anything odd: NO
ac1     asla
        ldx  #rtab
        ldx  a,x
        jsr  puts
        jmp  chat

help    lda  #NKIND
        jsr  getprog
        jsr  body
        ldx  #LISTING
        stx  shown
        ldx  #chat
        stx  <brkto
        jsr  list
        jmp  chat

* read program A
getprog sta  kind
        ldb  #4
        mul
        addd #ktab
        tfr  d,x
        lda  1,x
        sta  koff
        lda  ,x
        ldb  2,x
        ldx  #fprogs
        ldu  #PROG
        jsr  need
        ldb  koff
        clra
        addd #PROG
        tfr  d,x
        lda  ,x+
        cmpa kind
        beq  gp1
        ldx  #mbad
        jsr  puts
        leas 2,s
        jmp  chat
gp1     stx  pname
        jsr  skipz
        stx  ptitle
        jsr  skipz
        rts                 ; X: the count of numbers

skipz   tst  ,x+
        bne  skipz
        rts

* ---- write the program ----------------------------------------------------------------
write   jsr  getprog
        pshs x
        ldx  ptitle
        jsr  puts
        jsr  newline
        puls x
        lda  ,x+
        sta  <want
        ldu  #vals
        ldy  #plan+1
wr1     dec  <want
        bmi  wr9
        pshs u
        ldd  1,x            ; the usual
        std  <val
        lda  ,y+
        suba #KBASE+NKIND+NREPLY
        blo  wr6
        cmpa #3             ; #1 to #3: a typed number, if there was one
        bhs  wr4
        cmpa <nnum
        bhs  wr6
        tst  ,x             ; (a number is never a color)
        bne  wr6
        asla
        ldu  #nums
        ldd  a,u
        cmpd 3,x
        blo  wr2
        cmpd 5,x
        bls  wr3
        ldd  5,x
        bra  wr2a
wr2     ldd  3,x
wr2a    std  <val           ; it will not do: say what is used
        pshs x,y
        ldx  #mlimit
        jsr  puts
        ldd  <val
        ldu  #numbuf
        jsr  decimal
        clr  ,u
        ldx  #numbuf
        jsr  puts
        ldx  #mkey
        jsr  puts
        jsr  waitkey        ; (the listing will clear the screen)
        jsr  newline
        puls x,y
        bra  wr6
wr3     std  <val
        bra  wr6
wr4     suba #5             ; a color
        blo  wr6
        cmpa #8
        bhi  wr6
        ldb  ,x
        beq  wr6
        tfr  a,b
        clra
        cmpd 3,x
        blo  wr6
        std  <val
wr6     puls u
        ldd  <val
        std  ,u++
        leax 7,x
        bra  wr1
wr9     stx  pask
        clr  words
        tst  ,x             ; words to ask for?
        beq  wr12
wr10    ldx  #chat
        stx  <brkto
        ldx  pask
        jsr  puts
        jsr  newline
        lda  #1
        sta  <raw
        jsr  getline
        jsr  newline
        ldx  #line+1
        ldu  #words
wr11    lda  ,x+
        cmpa #'"            ; (it goes between quotes)
        beq  wr11
        sta  ,u+
        bne  wr11
        tst  words
        beq  wr10
wr12    ldx  pask
        jsr  skipz
        jsr  body1
        ldx  #LISTING
        stx  shown
        ldx  #chat
        stx  <brkto
        jsr  list
        jmp  save

* the listing, from the lines at X, with the numbers and words put in
body    leax 2,x            ; (HELP has no numbers and nothing to ask)
body1   ldu  #LISTING
bo2     lda  ,x+
        beq  bo9
        cmpa #4
        bhi  bo4
        beq  bo3
        deca
        asla
        ldy  #vals
        ldd  a,y
        jsr  decimal
        bra  bo2
bo3     ldy  #words
bo3a    ldb  ,y+
        beq  bo2
        stb  ,u+
        bra  bo3a
bo4     sta  ,u+
        bra  bo2
bo9     tfr  u,d            ; Disk BASIC and an exactly full last sector:
        tstb                ; a blank line more, and it is not (LISTING is at $xx00)
        bne  bo10
        lda  #13
        sta  ,u+
bo10    stu  lend
        clr  ,u
        rts

* D in decimal at U. Keeps X.
decimal pshs x
        ldx  #tens
        clr  <cnt
dc1     clr  <cnt2
dc2     subd ,x
        blo  dc3
        inc  <cnt2
        bra  dc2
dc3     addd ,x++
        pshs d
        lda  <cnt2
        ora  <cnt           ; no leading zeros
        bne  dc4
        cmpx #tens+10
        blo  dc5
dc4     lda  <cnt2
        adda #'0
        sta  ,u+
        inc  <cnt
dc5     puls d
        cmpx #tens+10
        blo  dc1
        puls x,pc
tens    fdb  10000,1000,100,10,1

* ---- show it, a screenful at a time: whole lines, from SHOWN to the 0 --------------------
list    jsr  cls
        clr  <rows2
li1     ldx  shown
        lda  ,x
        beq  li9
        clrb                ; how many rows will it take?
li2     lda  ,x+
        beq  li3
        incb
        cmpa #13
        bne  li2
        decb
li3     lda  #1
        tstb
        bne  li3a
        clra                ; (that blank line of BODY's takes no row)
li3a    subb #32
        bls  li4
        inca
        bra  li3a
li4     adda <rows2
        cmpa #14
        bls  li5
        jsr  more
        jsr  cls
        clr  <rows2
        bra  li1
li5     sta  <rows2
        ldx  shown
        ldu  <curs
li6     lda  ,x+
        beq  li7a
        cmpa #13
        beq  li7
        cmpa #$40
        bhs  li6a
        adda #$40
li6a    sta  ,u+
        bra  li6
li7a    leax -1,x
li7     stx  shown
        tfr  u,d            ; to the next row, unless just there
        subd #SCREEN
        andb #31
        beq  li8
        leau 32,u
        negb
        leau b,u
li8     stu  <curs
        bra  li1
li9     lda  <rows2         ; what comes next needs 4 rows: do not let the
        cmpa #12            ; top of the listing go unread
        bls  mo9
        ldx  <curs
        pshs x
        jsr  more
        puls x
        stx  <curs
        ldx  #SCREEN+480
        ldd  #$6060
mo1     std  ,x++
        cmpx #SCREEN+512
        blo  mo1
mo9     rts

* wait for a key, on the bottom row. BREAK: leave it all
more    ldx  #SCREEN+480
        stx  <curs
        ldx  #mmore
        jsr  puts
        jsr  waitkey
        cmpa #3
        bne  mo9
        jsr  cls
        jmp  [brkto]

* ---- save it ------------------------------------------------------------------------------
save    ldx  #chat
        stx  <brkto
        jsr  newline
        ldx  #msave
        jsr  puts
        ldx  pname
        jsr  puts
        ldx  #msave2
        jsr  puts
        lda  #1
        sta  <raw
        jsr  getline
        jsr  newline
        ldx  #line+1
        tst  ,x
        bne  sv1
        ldx  pname          ; just ENTER
sv1     ldu  #sname         ; letters and digits, 8 of them, up to a / or . or :
        ldb  #8
sv2     lda  ,x+
        beq  sv4
        cmpa #'/
        beq  sv4
        cmpa #'.
        beq  sv4
        cmpa #':
        beq  sv4
        cmpa #'0
        blo  sv2
        cmpa #'9
        bls  sv3
        cmpa #'A
        blo  sv2
        cmpa #'Z
        bhi  sv2
sv3     sta  ,u+
        decb
        bne  sv2
sv4     cmpb #8             ; nothing left of it?
        beq  save
        lda  #$20
        tstb
        beq  sv6
sv5     sta  ,u+
        decb
        bne  sv5
sv6     ldd  #"BA
        std  ,u++
        lda  #'S
        sta  ,u

sv7     ldx  #mdrive
        jsr  puts
        lda  home
        adda #'0
        jsr  putc
        lda  #')
        jsr  putc
        lda  #$20
        jsr  putc
        jsr  waitkey
        cmpa #3
        bne  sv7b
        jsr  newline
        jmp  chat
sv7b    cmpa #13
        bne  sv8
        lda  home
        adda #'0
sv8     suba #'0
        cmpa #3
        bls  sv9
        jsr  newline
        bra  sv7
sv9     sta  <drive
        sta  sdrive
        adda #'0
        jsr  putc
        jsr  newline
        ldx  #msaving
        jsr  puts
        jsr  store
        pshs a
        jsr  motoff
        jsr  newline
        puls a
        tsta
        beq  saved
        asla                ; what went wrong?
        ldx  #etab-2
        ldx  a,x
        jsr  puts
        jmp  save
saved   ldx  #msaved
        jsr  puts
        ldx  #sname
        ldb  #8
sd1     lda  ,x+
        cmpa #$20
        beq  sd2
        jsr  putc
        decb
        bne  sd1
sd2     lda  sdrive
        beq  sd3
        lda  #':
        jsr  putc
        lda  sdrive
        adda #'0
        jsr  putc
sd3     lda  #'"
        jsr  putc
        jsr  newline
        jmp  chat

* Write LISTING to LEND as the file SNAME on drive DRIVE. A = 0, or 1: disk error,
* 2: that name is taken, 3: no room, 4: write protected, 5: not a Disk BASIC disk.
* A file is a granule at most. The data goes first, then the granule table, and last
* the directory; each sector is read back. What was on the disk is never touched.
store   jsr  getfat
        beq  st1
        rts
st1     ldx  #sname
        jsr  finddir
        lbmi sterr          ; error
        lda  #2
        bcs  stx            ; found: taken
        lda  freesec
        beq  stfull
        ldx  #FAT           ; a free granule
        clrb
st2     lda  ,x+
        cmpa #$FF
        beq  st3
        incb
        cmpb #68
        blo  st2
stfull  lda  #3
stx     rts
st3     stb  <gran
        jsr  gransec        ; B = its first sector
        ldx  #LISTING
        clr  secs
st4     pshs b,x
        ldu  #DBUF
        clrb
st5     lda  ,x+
        sta  ,u+
        decb
        bne  st5
        puls b,x
        jsr  wrsec
        lbne stwerr
        pshs b,x
        jsr  read
        bne  st7
        ldx  1,s
        ldu  #DBUF
        clrb
st6     lda  ,x+
        cmpa ,u+
        bne  st7
        decb
        bne  st6
st7     puls b,x            ; (they leave Z alone)
        lbne sterr
        inc  secs
        incb
        leax 256,x
        cmpx lend
        blo  st4

        lda  #17            ; the granule table: only its one byte changes
        sta  <trk
        ldb  #2
        jsr  read
        lbne sterr
        ldx  #DBUF
        ldb  <gran
        abx
        lda  ,x
        cmpa #$FF           ; (the disk was changed?)
        bne  sterr
        lda  secs
        ora  #$C0
        sta  ,x
        ldb  #2
        jsr  wrsec
        bne  stwerr
        jsr  read
        bne  sterr
        ldx  #DBUF
        ldb  <gran
        abx
        lda  secs
        ora  #$C0
        cmpa ,x
        bne  sterr

        ldb  freesec        ; the directory
        jsr  read
        bne  sterr
        ldx  freeent
        lda  ,x
        beq  st8
        cmpa #$FF
        bne  sterr
st8     ldu  #sname
        ldb  #11
st9     lda  ,u+
        sta  ,x+
        decb
        bne  st9
        ldd  #$00FF         ; BASIC, ASCII
        std  ,x++
        lda  <gran
        sta  ,x+
        clra                ; bytes in the last sector
        ldb  lend+1
        std  ,x++
        ldb  #16
st10    clr  ,x+
        decb
        bne  st10
        ldb  freesec
        jsr  wrsec
        bne  stwerr
        ldx  #sname
        jsr  finddir
        bmi  sterr
        bcc  sterr
        lda  13,u
        cmpa <gran
        bne  sterr
        clra
        rts
stwerr  lda  DCOPC+6        ; write protected?
        bita #$40
        beq  sterr
        lda  #4
        rts
sterr   lda  #1
        rts

* write DBUF to sector B, twice if need be. Z set if well. Keeps B, X.
wrsec   pshs x
        lda  #3
        jsr  dsk
        beq  ws1
        lda  DCOPC+6
        bita #$40
        bne  ws1
        lda  #3
        jsr  dsk
ws1     puls x,pc

* the granule table of drive DRIVE. Z set if well; else A = 1, or 5 if it makes no sense
getfat  clr  <trk
        clra                ; seek track 0: the head may be anywhere
        jsr  dsk
        bne  gf8
        lda  #17
        sta  <trk
        ldd  #$0202         ; (one try: with no such drive it takes 5 seconds)
        jsr  dsk
        bne  gf8
        ldx  #DBUF
        ldu  #FAT
        ldb  #68
gf1     lda  ,x+
        sta  ,u+
        cmpa #68            ; the next granule, or $C0-$C9, or free
        blo  gf2
        cmpa #$FF
        beq  gf2
        cmpa #$C0
        blo  gf9
        cmpa #$C9
        bhi  gf9
gf2     decb
        bne  gf1
        rts
gf8     lda  #1
        rts
gf9     lda  #5
        rts

* Look for the file at X (8+3 letters). N set: error. C set: found, its entry at U in
* DBUF. Else FREESEC and FREEENT have the first unused entry; FREESEC is 0 if none.
finddir stx  fname
        lda  #17
        sta  <trk
        clr  freesec
        ldb  #3
fd1     jsr  read
        bne  fderr
        ldu  #DBUF
fd2     lda  ,u
        beq  fd3
        cmpa #$FF
        bne  fd4
fd3     tst  freesec
        bne  fd4
        stb  freesec
        stu  freeent
fd4     cmpa #$FF           ; none after it have been used
        beq  fdno
        ldx  fname
        pshs b,u
        ldb  #11
fd5     lda  ,u+
        cmpa ,x+
        bne  fd6
        decb
        bne  fd5
fd6     puls b,u
        beq  fdyes
        leau 32,u
        cmpu #DBUF+256
        blo  fd2
        incb
        cmpb #12
        blo  fd1
fdno    clra                ; N, C clear
        rts
fdyes   clra
        orcc #1
        rts
fderr   lda  #$FF
        rts

* track and first sector (B) of granule GRAN
gransec lda  <gran
        lsra                ; two to a track, and none on track 17
        cmpa #17
        blo  gs1
        inca
gs1     sta  <trk
        ldb  #1
        lda  <gran
        bita #1
        beq  gs2
        ldb  #10
gs2     rts

* From the file FNAME on drive DRIVE: pass over SKIP sectors, LEFT more to DEST. Z set if well.
fetch   jsr  getfat
        bne  fe9
        ldx  fname
        jsr  finddir
        bmi  fe9
        bcc  fe9
        lda  13,u
        sta  <gran
fe1     lda  <gran
        cmpa #68
        bhs  fe9
        jsr  gransec
        lda  #9
        sta  <sec
fe2     tst  <skip
        beq  fe3
        dec  <skip
        bra  fe5
fe3     jsr  read
        bne  fe9
        pshs b
        ldx  #DBUF
        ldu  <dest
        clrb
fe4     lda  ,x+
        sta  ,u+
        decb
        bne  fe4
        stu  <dest
        puls b
        dec  <left
        beq  fe8
fe5     incb
        dec  <sec
        bne  fe2
        ldx  #FAT
        ldb  <gran
        abx
        lda  ,x
        sta  <gran
        bra  fe1
fe8     clra
        rts
fe9     lda  #1
        rts

        include "../src/disk.asm"

* ---- a number at X, after a space: digits, or a word of NTAB. Then its marker goes to Y,
* its value to NUMS, X passes over it, and Z is clear. -------------------------------------------
number  lda  ,x
        cmpa #$20
        lbne nu9
        lda  1,x
        cmpa #'0
        lblo nu9
        cmpa #'9
        bhi  nu4
        leax 1,x
        ldd  #0
        std  <val
nu1     lda  ,x             ; val = val*10 + digit, 65535 at most
        suba #'0
        blo  nu3
        cmpa #9
        bhi  nu3
        leax 1,x
        sta  <tmp+1
        clr  <tmp
        ldd  <val
        cmpd #6553
        bhi  nu2
        aslb
        rola
        std  <val
        aslb
        rola
        aslb
        rola
        addd <val
        addd <tmp
        bcs  nu2
        std  <val
        bra  nu1
nu2     ldd  #$FFFF
        std  <val
        bra  nu1
nu4     ldu  #ntab          ; value, letters, 0
nu5     ldd  ,u++
        beq  nu9
        std  <val
        pshs x
        leax 1,x
nu6     lda  ,u+
        beq  nu7
        cmpa ,x+
        beq  nu6
nu6a    lda  ,u+            ; not this one
        bne  nu6a
        puls x
        bra  nu5
nu7     lda  ,x             ; the whole word?
        beq  nu8
        cmpa #$20
        beq  nu8
        puls x
        bra  nu5
nu8     leas 2,s
nu3     lda  <nnum
        cmpa #3
        bhs  nu3b
        asla
        ldu  #nums
        leau a,u
        ldd  <val
        std  ,u
        lda  <nnum
        inc  <nnum
nu3b    adda #KBASE+NKIND+NREPLY    ; #1 to #3, and #4 for all after
        sta  ,y+
        inc  <nq
        lda  #1
        rts
nu9     clra
        rts

mload   fcc  "COCOGPT BASIC: LOADING..."
        fcb  13,0
mhello  fcc  "COCOGPT WRITES BASIC PROGRAMS"
        fcb  13
        fcc  "TELL IT WHAT YOU WANT. TRY:"
        fcb  13
        fcc  "GUESS A NUMBER FROM 1 TO 50"
        fcb  13
        fcc  "DRAW A RED CIRCLE"
        fcb  13
        fcc  "HELP       (WHAT IT CAN WRITE)"
        fcb  13
        fcc  "CLEAR: 2X SPEED  BREAK: BASIC"
        fcb  13
        fcc  "(2X GARBLES A COCO 1/2 SCREEN)"
        fcb  13,0
mbad    fcc  "A FILE ON THE DISK IS BAD."
        fcb  13,0
mput    fcc  "PUT THE COCOGPT BASIC DISK IN"
        fcb  13
        fcc  "DRIVE "
        fcb  0
mput2   fcc  " AND PRESS A KEY."
        fcb  0
mlimit  fcc  "THAT NUMBER WILL NOT DO. I USED "
        fcb  0
mkey    fcb  13
        fcc  "PRESS A KEY."
        fcb  0
mmore   fcc  "KEY: MORE   BREAK: CANCEL"
        fcb  0
msave   fcc  "SAVE IT AS? (ENTER: "
        fcb  0
msave2  fcc  ","
        fcb  13
        fcc  "BREAK: DO NOT SAVE)"
        fcb  13,0
mdrive  fcc  "DRIVE 0-3? (ENTER: "
        fcb  0
msaving fcc  "SAVING..."
        fcb  0
msaved  fcc  "SAVED. PRESS BREAK TO GO TO"
        fcb  13
        fcc  "BASIC, THEN TYPE:"
        fcb  13
        fcc  'RUN"'
        fcb  0
etab    fdb  merr1,merr2,merr3,merr4,merr5
merr1   fcc  "DISK ERROR. IT IS NOT SAVED."
        fcb  0
merr2   fcc  "THAT NAME IS TAKEN."
        fcb  0
merr3   fcc  "THAT DISK IS FULL."
        fcb  0
merr4   fcc  "THAT DISK IS WRITE PROTECTED."
        fcb  0
merr5   fcc  "NOT A DISK BASIC DISK."
        fcb  0
fbrain  fcc  "BRAIN   GPT"
fprogs  fcc  "PROGRAMSDAT"
        include "../build/writer.asm"

home    rmb  1              ; the drive we came from
sdrive  rmb  1
fname   rmb  2              ; the file looked for
nskip   rmb  1
nleft   rmb  1
ndest   rmb  2
plan    rmb  6
nums    rmb  6              ; the numbers in the request
vals    rmb  6              ; the program's numbers
numbuf  rmb  6
kind    rmb  1
koff    rmb  1
pname   rmb  2
ptitle  rmb  2
pask    rmb  2
shown   rmb  2
lend    rmb  2              ; the end of the listing
sname   rmb  11
freesec rmb  1
freeent rmb  2
secs    rmb  1
words   rmb  MAXIN+4
        ifgt *-TBASE
        error "program runs into the brain"
        endc
