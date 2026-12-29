.syntax unified
.arm
.text
// GU keeps the matching angle clamp and 52/60 follow-up thresholds.
// MH4G 0x834a78..0x834bd4 sets the rate on both sides on entry only.
push {r4,r5,r6,r7,r8,lr}
mov r4,r0
mov r5,r1
movw r1,#0x1428
ldr r6,[r4,r1]
ldrb r7,[r6,#0x1a1]
ldrb r1,[r5]
ldr r12,=0x10fcc48
blx r12
cmp r7,#0
bne .Lfollow
mov r0,r4
ldr r12,=0x281790
blx r12
cmp r0,#0
vldr s0,.Lcharged
bne .Lsetrate
ldrb r1,[r6,#0x1a2]
cmp r1,#1
vmov.f32 s0,#1.0
vldreq s0,.Lwide
.Lsetrate:
mov r0,r4
ldr r12,=0x2b0870
blx r12
pop {r4,r5,r6,r7,r8,pc}
.Lcharged: .float 1.3
.Lwide: .float 1.1
.Lfollow:
ldrb r1,[r5,#1]
cmp r1,#255
popeq {r4,r5,r6,r7,r8,pc}
ldrb r1,[r6,#0x1a2]
cmp r1,#2
popne {r4,r5,r6,r7,r8,pc}
sub sp,sp,#8
mov r0,#0
str r0,[sp]
mov r0,r4
ldrb r1,[r5,#1]
ldrb r2,[r5,#2]
mov r3,#1
ldr r12,=0x276154
blx r12
add sp,sp,#8
pop {r4,r5,r6,r7,r8,pc}
.ltorg

// 4G 219 stores the opposite hand to 217. Both hit at frame 18, track
// during frames 2..12, and choose the next action at 62. Reuse the
// complete Relink impact routine including its contact effect.
.org 0x100
movw r2,#0x1428
ldr r3,[r0,r2]
ldrb r2,[r3,#0x1a1]
cmp r2,#0
bne impact
movw r2,#0xcac0
ldr r3,[r0,r2]
ldrb r2,[r3,#0x115]
cmp r2,#1
moveq r2,#0
movne r2,#1
strb r2,[r3,#0x115]
ldrb r2,[r3,#0x116]
cmp r2,#1
movne r2,#2
strbne r2,[r3,#0x116]
ldrb r2,[r3,#0x117]
cmp r2,#3
movhi r2,#0
strbhi r2,[r3,#0x117]
impact:
.word 0xea000000 | (((0x9af0 - 0x19150 - 8) >> 2) & 0xffffff)
