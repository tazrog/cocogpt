* part.asm -- LOADMs half of the weights low and copies them up under the ROMs.
* On a CoCo 3, where BASIC itself runs in that RAM, they go to spare MMU pages
* $30-$33 instead; cocogpt.asm maps those in. -DPART=1 or 2.
HALF    equ  13*1024
        org  $3000
        ifeq PART-1
DEST    equ  $8000
        else
DEST    equ  $8000+HALF
        endc
go      pshs cc,dp
        orcc #$50
        ldd  #$3031
        std  $FFA4
        ldd  #$3233
        std  $FFA6
        sta  $FFDF
        ldx  #data
        ldu  #DEST
c1      ldd  ,x++
        std  ,u++
        cmpx #dend
        blo  c1
        ldd  #$3C3D
        std  $FFA4
        ldd  #$3E3F
        std  $FFA6
        ldd  $FFFE          ; a CoCo 3 stays in all-RAM mode
        cmpd #$8C1B
        beq  c2
        sta  $FFDE
c2      puls cc,dp,pc
        ifeq PART-1
data    includebin "../build/weights1.bin"
        else
data    includebin "../build/weights2.bin"
        endc
dend    equ  *
        end  go
