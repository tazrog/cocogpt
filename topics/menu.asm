* menu.asm -- the topic menu, and its own loader: part of src/cocogpt.asm, with
* -DTOPICS. BASIC's memory is gone, so files are found and read here, a sector
* at a time by the disk ROM's DSKCON ([$C004]). That works with any drives the ROM
* knows: floppies, CoCoSDC, DriveWire, FujiNet.
*
* A topic's file is the memory from TBASE on, just as it is (topics/export.py):
* "CG", its greeting (zero-ended), its word pieces, then at fixed places the
* embeddings, the positions and, under the ROMs, the weights.

TBASE   equ  $4E00
embed   equ  $5600          ; 256 rows of 34
posemb  equ  $7800          ; 64 rows of 32
TSECS   equ  151            ; $4E00-$E4FF, in sectors
DBUF    equ  $2E00          ; one sector
FAT     equ  logits         ; the disk's granule table
RECLEN  equ  24             ; a menu entry: disk, 8 letters of file name, title

* DSKCON's own: page 0, and (Disk BASIC's) the head positions and motor switch
DCOPC   equ  $00EA          ; then drive, track, sector, buffer, status
DR0TRK  equ  $097E
DRGRAM  equ  $0986

* once, before BASIC goes: which machine? As in src/part.asm.
boot    clr  <coco3
        ldd  $FFFE
        cmpd #$8C1B
        bne  bo1
        inc  <coco3
bo1     clr  <onedrv
        rts

* ---- the menu -------------------------------------------------------------------
menu    lds  #stack
        jsr  motoff
        clr  <pieces        ; (no topic: GETLINE only forgets the keys)
        jsr  getline
        jsr  cls
        jsr  showf
        ldx  #mtitle
        jsr  puts
        ldx  #ttab
        ldu  #SCREEN+32
        ldb  #'A
mn1     stu  <curs          ; A  TITLE            DISK 0
        clr  <wlen
        tfr  b,a
        jsr  putc
        lda  #$20
        jsr  putc
        pshs x
        leax 9,x
        jsr  puts
        puls x
        leay 25,u
        sty  <curs
        clr  <wlen
        pshs x
        ldx  #mdisk
        jsr  puts
        puls x
        lda  ,x
        adda #'0
        jsr  putc
        leax RECLEN,x
        leau 32,u
        incb
        cmpx #tend
        blo  mn1
        ldd  #SCREEN+30     ; wait for a letter
        std  <curs
mn2     jsr  getkey
        cmpa #3
        lbeq quit
        cmpa #12
        bne  mn3
        jsr  speed
        bra  mn2
mn3     suba #'A
        blo  mn2
        cmpa #NTOPIC
        bhs  mn2
        ldb  #RECLEN
        mul
        addd #ttab
        std  <topic

* ---- load it --------------------------------------------------------------------
        jsr  cls
        jsr  showf
        ldx  #mload
        jsr  puts
        ldx  <topic
        leax 9,x
        jsr  puts
        jsr  newline
        jsr  newline
        ldx  <topic         ; its own drive first, then drive 0; the other way
        lda  ,x             ; round once a disk has turned up in drive 0
        tst  <onedrv
        beq  ld1
        clra
ld1     jsr  fetch
        beq  loaded
        ldx  <topic
        lda  ,x
        beq  ldbad
        tst  <onedrv
        bne  ld2
        clra
ld2     jsr  fetch
        beq  loaded
ldbad   jsr  motoff
        jsr  newline
        ldx  #mput1
        jsr  puts
        ldx  <topic
        lda  ,x
        adda #'0
        jsr  putc
        ldx  #mput2
        jsr  puts
        clr  <pieces
        jsr  getline        ; (forget the keys)
        jsr  getkey
        cmpa #3
        lbeq menu
        jsr  newline
        ldx  <topic
        lda  ,x
        tst  <onedrv
        beq  ld1
        clra
        bra  ld1

loaded  jsr  motoff
        ldx  <topic         ; found in drive 0, but not its own? Remember
        lda  ,x
        beq  lo1
        clr  <onedrv
        cmpa <drive
        beq  lo1
        inc  <onedrv
lo1     jsr  cls
        jsr  showf
        ldx  #TBASE+2       ; the greeting; the pieces follow it
        jsr  puts
        stx  <pieces
        ldx  #mhelp
        jsr  puts
        jmp  chat

* the "F" of double speed, after CLS
showf   tst  <fast
        beq  sf1
        lda  #$06
        sta  SCREEN+31
sf1     rts

* Load the topic's file from drive A. Z set if all went well.
fetch   sta  <drive
        clr  <trk
        clra                ; seek track 0: the head may be anywhere
        jsr  dsk
        bne  fe9
        lda  #17            ; the granule table
        sta  <trk
        ldd  #$0202         ; (one try: with no such drive it takes 5 seconds)
        jsr  dsk
        bne  fe9
        ldx  #DBUF
        ldu  #FAT
        ldb  #68
fe1     lda  ,x+
        sta  ,u+
        decb
        bne  fe1
        ldb  #3             ; the directory: sectors 3 to 11
fe2     jsr  read
        bne  fe9
        ldu  #DBUF
fe3     ldx  <topic
        leax 1,x
        pshs b,u
        ldb  #8
fe4     lda  ,u+
        cmpa ,x+
        bne  fe5
        decb
        bne  fe4
        ldd  ,u             ; .GPT
        cmpd #"GP
        bne  fe5
        lda  2,u
        cmpa #'T
fe5     puls b,u
        beq  fe6
        leau 32,u
        cmpu #DBUF+256
        blo  fe3
        incb
        cmpb #12
        blo  fe2
fe9     lda  #1             ; no such file, or a bad disk
        rts

fe6     lda  13,u           ; found: follow its granules
        sta  <gran
        ldd  #TBASE
        std  <dest
        lda  #TSECS
        sta  <left
fe7     lda  <gran
        cmpa #68
        bhs  fe9
        lda  #'.
        clr  <wlen
        jsr  putc
        lda  <gran
        lsra                ; two to a track, and none on track 17
        cmpa #17
        blo  fe8
        inca
fe8     sta  <trk
        ldb  #1
        lda  <gran
        bita #1
        beq  fe10
        ldb  #10
fe10    lda  #9
        sta  <sec
fe11    jsr  read
        bne  fe9
        pshs b
        ldx  #DBUF
        ldu  <dest
        clrb
fe12    lda  ,x+
        sta  ,u+
        decb
        bne  fe12
        stu  <dest
        puls b
        incb
        dec  <left
        beq  fe13
        dec  <sec
        bne  fe11
        ldx  #FAT
        lda  <gran
        lda  a,x
        sta  <gran
        bra  fe7
fe13    ldd  TBASE          ; really one of ours?
        cmpd #"CG
        rts

        include "../src/disk.asm"

mtitle  fcc  "COCOGPT  PRESS A-O  BREAK=END"
        fcb  0
mdisk   fcc  "DISK "
        fcb  0
mload   fcc  "LOADING "
        fcb  0
mput1   fcc  "PUT DISK COCOGPT"
        fcb  0
mput2   fcb  13
        fcc  "IN DRIVE 0 OR IN ITS OWN DRIVE,"
        fcb  13
        fcc  "THEN PRESS A KEY.  BREAK: MENU"
        fcb  13,0
mhelp   fcc  "CLEAR: 2X SPEED  BREAK: TOPICS"
        fcb  13
        fcc  "(2X GARBLES A COCO 1/2 SCREEN)"
        fcb  13,0
        include "../build/topics.asm"
        ifgt *-TBASE
        error "program runs into the topic"
        endc
