ENTRY(evo_entry)
SECTIONS {
  .text 0 : {
    KEEP(*(.text.evo_entry))
    *(.text*) *(.rodata*)
  }
  /DISCARD/ : { *(.comment*) *(.note*) *(.ARM.exidx*) *(.eh_frame*) }
}
