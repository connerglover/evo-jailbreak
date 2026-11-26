.syntax unified
.thumb
.text
.global evo_entry
.thumb_func
evo_entry:
    /* Only a relative branch: archive placement cannot change its target. */
    b.w far_callback
    /* The validator expands this padding for the 128 KiB run. */
    .space 0x7fdc, 0xa5
far_callback:
    /* No PC-relative literal loads. MPY may place CODE at address 2 mod 4. */
    movw r2, #0xc798
    movt r2, #0x2009
    movs r3, #97
    str r3, [r2]
    movw r3, #0x43dd
    movt r3, #0x0067
    bx r3                  /* chain to original SmartPad event callback */
