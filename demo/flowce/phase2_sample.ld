ENTRY(evo_entry)
SECTIONS {
  .text 0 : {
    KEEP(*(.text.evo_entry))
    *(.text*) *(.rodata*)
    . = ALIGN(4);
    __init_array_start = .;
    KEEP(*(.init_array*))
    __init_array_end = .;
  }
  .data 0x200ab000 : AT (LOADADDR(.text) + SIZEOF(.text)) {
    __data_start = .;
    *(.data*)
    *(.got*)
    __data_end = .;
  }
  .bss (NOLOAD) : {
    __bss_start = .;
    *(.bss*) *(COMMON)
    __bss_end = .;
  }
  /DISCARD/ : { *(.comment*) *(.note*) *(.ARM.exidx*) *(.eh_frame*) }
}
