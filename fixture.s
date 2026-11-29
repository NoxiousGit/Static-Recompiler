#ifdef FIXTURE_ALTERNATE
#define LEAF_STEP rev16 r0, r0
#define ADJUST 7
#define LIMIT 17
#else
#define LEAF_STEP eor r0, r0, r1
#define ADJUST 3
#define LIMIT 9
#endif
#ifdef FIXTURE_RELOCATION_PROBE
#define LEAF leaf
#else
#define LEAF Lleaf
#endif

.text
.arm
.p2align 2
.globl _fixture_entry
_fixture_entry:
    mov r12, lr
    cmp r0, r1
    blo smaller
    subs r0, r0, r1
    b joined
smaller:
    adds r0, r0, r1
joined:
    str r0, [r3, #4]
#ifdef FIXTURE_RELOCATION_PROBE
    bl LEAF
#else
    .long 0xeb000000 | (((LEAF - . - 8) >> 2) & 0xffffff)
#endif
    blx r2
    ldr r1, [r3, #4]
    str r0, [r3, #8]
    bx r12

LEAF:
    LEAF_STEP
    bx lr

.thumb
.p2align 1
.globl _fixture_thumb
#ifdef __APPLE__
.thumb_func _fixture_thumb
#else
.thumb_func
#endif
_fixture_thumb:
    adds r0, #ADJUST
    cmp r0, #LIMIT
    bhs store_byte
    eors r0, r1
store_byte:
    strb r0, [r3, #1]
    bx lr

.globl _fixture_end
_fixture_end:
