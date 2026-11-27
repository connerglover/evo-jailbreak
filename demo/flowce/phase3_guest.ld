ENTRY(evo_entry)
MEMORY {
  FLASH (rx) : ORIGIN = __image_base, LENGTH = 0x200000
  RAM (rwx) : ORIGIN = 0x200ab000, LENGTH = 0x6000
}
SECTIONS {
  .text : {
    KEEP(*(.text.evo_entry))
    *(.text*) *(.rodata*)
    . = ALIGN(4);
    __init_array_start = .;
    KEEP(*(SORT_BY_INIT_PRIORITY(.init_array.*)))
    KEEP(*(.init_array*))
    __init_array_end = .;
  } > FLASH
  .ARM.exidx : {
    __exidx_start = .;
    *(.ARM.exidx*)
    __exidx_end = .;
  } > FLASH
  .data : {
    __data_start = .;
    *(.data*) *(.got*)
    __data_end = .;
  } > RAM AT> FLASH
  __data_load_start = LOADADDR(.data);
  .bss (NOLOAD) : {
    __bss_start = .;
    *(.bss*) *(COMMON)
    __bss_end = .;
  } > RAM
  /DISCARD/ : { *(.comment*) *(.note*) *(.eh_frame*) }
}
