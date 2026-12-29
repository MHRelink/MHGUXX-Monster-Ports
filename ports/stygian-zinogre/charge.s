.syntax unified
.arm
.text
// In +35f4, r0 points at the four saved input registers for GU 010efed0.
// Only the charged group-7 transition of our species uses this path. Let GU
// finish its own event first. This replaces the old *additional* debit.
    ldr r1,[r0]
    cmp r1,#0
    beq legacy
    movw ip,#0xb5f0
    ldrh r2,[r1,ip]
    movw ip,#313
    cmp r2,ip
    bne legacy
    ldrb r2,[r0,#4]
    cmp r2,#7
    bne legacy
    ldrb r2,[r0,#8]
    cmp r2,#220
    bhi legacy
    movw ip,#0x73e0
    ldrh ip,[r1,ip]
    lsl r3,r2,#8
    orr r3,r3,#7
    cmp ip,r3
    bne legacy
    movw ip,#0x1428
    ldr ip,[r1,ip]
    cmp ip,#0
    beq passthrough
    movw r3,#0x5df3
    ldrb r3,[ip,r3]
    cmp r3,#1
    bne passthrough
    movw ip,#0xcac0
    ldr ip,[r1,ip]
    cmp ip,#0
    beq passthrough
    ldrsh r3,[ip]
    cmp r3,#1
    blt passthrough
    cmp r3,#100
    bgt passthrough
    push {r4,r5,r6,r7,r8,lr}
    mov r4,r0
    mov r5,ip
    mov r6,r3
    mov r7,r2
    ldr r0,=0x1a8ad90
    ldr r0,[r0]
    cmp r0,#0
    beq missing
    ldr ip,=0x5a8d68
    blx ip
    adr r8,costs
    cmp r0,#2
    addge r8,r8,#256
    ldrb r8,[r8,r7]
    // Same native continuation as +3618. Never redispatch the move.
    adr ip,costs
    movw r0,#(0x1f200-0x16494)
    sub ip,ip,r0
    ldr ip,[ip]
    cmp ip,#0
    beq missing
    ldm r4,{r0-r3}
    blx ip
    ldr r0,[r4]
    movw ip,#0xcac0
    ldr ip,[r0,ip]
    cmp ip,r5
    bne done
    movw ip,#0x73e0
    ldrh ip,[r0,ip]
    lsl r7,r7,#8
    orr r7,r7,#7
    cmp ip,r7
    bne done
    movw ip,#0x1428
    ldr ip,[r0,ip]
    cmp ip,#0
    beq done
    movw r2,#0x5df3
    ldrb r2,[ip,r2]
    cmp r2,#1
    bne done
    sub r6,r6,r8
    cmp r6,#1
    movlt r6,#1
    ldrsh r1,[r5]
    cmp r1,r6
    strhne r6,[r5]
done:
    mov r0,#1
    pop {r4,r5,r6,r7,r8,pc}
missing:
    pop {r4,r5,r6,r7,r8,lr}
passthrough:
    mov r0,#0
    bx lr
legacy:
    adr ip,costs
    movw r1,#(0x1f200-0x116bc)
    sub pc,ip,r1
.ltorg
.org 0x200
costs:
    .space 512
