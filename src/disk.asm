* disk.asm -- reading and writing sectors with the disk ROM's DSKCON, while BASIC is away:
* part of topics/menu.asm and writer/writer.asm. They have DRIVE, TRK, COCO3, DBUF, DCOPC, DR0TRK, DRGRAM.

* read sector B of track TRK into DBUF, twice if need be. Z set if well. Keeps B.
read    lda  #2
        jsr  dsk
        beq  rd1
        lda  #2
        jsr  dsk
rd1     rts

* DSKCON, operation A, with the ROMs back in for as long as it takes
dsk     pshs b
        ldx  #DCOPC
        sta  ,x
        lda  <drive
        sta  1,x
        lda  <trk
        sta  2,x
        stb  3,x
        ldd  #DBUF
        std  4,x
        clr  6,x
        lda  DCOPC          ; seeking track 0: nothing is known of the heads
        bne  dk0
        clr  DR0TRK
        clr  DR0TRK+1
        clr  DR0TRK+2
        clr  DR0TRK+3
dk0     ldd  #$3C3D
        std  $FFA4
        ldd  #$3E3F
        std  $FFA6
        tst  <coco3         ; a CoCo 3 has its ROMs in RAM
        bne  dk1
        sta  $FFDE
dk1     pshs dp
        clra
        tfr  a,dp
        jsr  [$C004]
        orcc #$50           ; (it lets interrupts in)
        puls dp
        ldd  #$3031
        std  $FFA4
        ldd  #$3233
        std  $FFA6
        sta  $FFDF
        puls b
        lda  DCOPC+6
        rts

* nothing else will stop the drives: BASIC's clock is not running
motoff  clr  DRGRAM
        clr  $FF40
        rts
