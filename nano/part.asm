* part.asm -- LOADMs a piece of the brain and sends it on to extended memory,
* at PART * 11400. The build makes one of these for each piece.
        org  $3000
go      lda  #$FF           ; is the port there? $FF50 reads back without bit 7
        sta  $FF50
        lda  $FF50
        cmpa #$FF
        beq  none
        cmpa #$0F
        blo  none
        ldd  #(PART*11400)/256
        std  $FF50
        ldb  #(PART*11400)&255
        stb  $FF52
        ldx  #data
g1      lda  ,x+
        sta  $FF53
        cmpx #dend
        blo  g1
        clr  $0E00          ; tells the BASIC program all is well
        rts
none    lda  #1
        sta  $0E00
        rts
data    includebin "../build/nano_part.bin"
dend    equ  *
        end  go
