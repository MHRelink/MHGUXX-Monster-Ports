.syntax unified
.arm
.text
// +551c, reached after the dispatcher's species 313 check. r5 actor,
// r4 saved arguments. Do not replace an existing third-party vtable.
    ldr r1,[r4,#4]
    cmp r1,#1
    bhi 1f
    movw ip,#0x1428
    ldr ip,[r5,ip]
    cmp ip,#0
    beq 1f
    mov r2,#184
    mla ip,r1,r2,ip
    movw r2,#2456
    add ip,ip,r2
    adr r2,local_table
    ldr r3,[r2,#24]
    cmp r3,#0
    beq 1f
    ldr r1,[ip]
    ldr r3,=0x193eb2c
    cmp r1,r3
    streq r2,[ip]
1:  movw r0,#0x73e1
    bx lr
.ltorg
.org 0x60
// +e058, immediately after the custom shell's successful initialization.
    cmp r0,#1
    bne 2f
    adr r2,local_table
    movw r3,#(0x1e908-0x17d4c)
    sub r3,r2,r3
    ldr ip,[r4]
    cmp ip,r3
    subne r3,r3,#(0x17d4c-0x17bb4)
    cmpne ip,r3
    bne 2f
    ldr r3,[r2,#24]
    cmp r3,#0
    beq 2f
    movw r1,#0x13a8
    ldr ip,[r4,r1]
    ldr r3,=0x193eb2c
    cmp ip,r3
    streq r2,[r4,r1]
2:  cmp r0,#1
    bx lr
.ltorg
.org 0x108
local_table:
    .space 32
.org 0x130
// Verify execution of this exact Relink allocation before installing hooks.
    movw r0,#313
    bx lr
.org 0x140
// Private shell file. Use GU 1.4's resource manager and the XFS resource
// key in the local monster ARC. The caller supplies GU's resource number.
    ldr r0,=0x2326a64
    ldr r0,[r0]
    ldr r2,=0x707676bf
    ldr r3,=0x4aa69872
    ldr ip,[r0]
    ldr pc,[ip,#0x38]
.ltorg
